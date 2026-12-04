from __future__ import annotations

import logging
import uuid
import httpx
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session

from blockhost_backend.config.config_manager import get_settings, resolve_data_path
from blockhost_backend.database.db import SessionLocal
from blockhost_backend.database.schema import (
    AppDeployment,
    DatabaseEngine,
    DatabaseInstance,
    DeploymentRevision,
    DeploymentState,
    HealthStatus,
    Node,
    Server,
    ServerState,
    utcnow,
)
from blockhost_backend.orchestrator.lifecycle_manager import get_server_lifecycle_orchestrator
from blockhost_backend.services.node_capacity import select_best_node
from blockhost_backend.services.agent_client import agent_base_url, agent_headers, agent_verify_kwargs

logger = logging.getLogger(__name__)


def _latest_revision(db: Session, deployment_id: uuid.UUID) -> DeploymentRevision | None:
    return db.execute(
        select(DeploymentRevision)
        .where(DeploymentRevision.deployment_id == deployment_id)
        .order_by(DeploymentRevision.created_at.desc())
    ).scalars().first()


def provision_resource(resource_type: str, resource_id: uuid.UUID) -> None:
    """
    Asynchronously provision a paid resource (Minecraft server or PaaS deployment).
    This runs in a background task to keep webhooks responsive.
    """
    logger.info("Starting background provisioning for %s %s", resource_type, resource_id)
    with SessionLocal() as db:
        try:
            if resource_type == "minecraft_server":
                _provision_minecraft_server(db, resource_id)
            elif resource_type == "app_deployment":
                _provision_app_deployment(db, resource_id)
            elif resource_type == "database_instance":
                _provision_database_instance(db, resource_id)
            else:
                logger.error("Unknown resource type: %s", resource_type)
        except Exception:
            logger.exception("Provisioning failed for %s %s", resource_type, resource_id)
            # The individual functions handle updating the DB state on failure,
            # but this catch-all ensures the background worker never crashes.


def _provision_minecraft_server(db: Session, server_id: uuid.UUID) -> None:
    server = db.get(Server, server_id)
    if not server:
        logger.error("Minecraft server %s not found for provisioning", server_id)
        return

    orchestrator = get_server_lifecycle_orchestrator()
    settings = get_settings()
    
    # Needs a dummy path, as it relies on SERVERS_ROOT_DIR internally
    # For now, start_server handles validation based on mc_config.
    import pathlib
    servers_dir = pathlib.Path(settings.servers_root_dir) if hasattr(settings, 'servers_root_dir') else pathlib.Path("/var/lib/blockhost/servers")

    try:
        orchestrator.start_server(
            server=server,
            settings=settings,
            servers_dir=servers_dir,
            db=db,
        )
        db.commit()
    except Exception as exc:
        logger.exception("Failed to provision minecraft server %s", server_id)
        server.state = ServerState.error
        db.add(server)
        db.commit()


def _wait_for_agent_build(
    db: Session,
    node: Node,
    deployment: AppDeployment,
    revision: DeploymentRevision | None,
    settings,
    source_label: str,
) -> str:
    """Poll the agent's build-status endpoint until the image is built.

    Returns the built image tag; raises on error/timeout. Keeps the deployment
    row in `building` state while polling so status pollers see progress.
    """
    import time

    status_url = f"{agent_base_url(node)}/agent/deployments/{deployment.id}/build-status"
    start_poll = time.time()
    max_poll_seconds = getattr(settings, "MAX_BUILD_TIMEOUT_SECONDS", 900)
    poll_interval = 3.0

    while True:
        if time.time() - start_poll > max_poll_seconds:
            timeout_msg = f"Build timed out on worker node agent after {max_poll_seconds} seconds."
            if revision:
                revision.build_logs = timeout_msg
                revision.error_message = timeout_msg
                db.commit()
            raise TimeoutError(timeout_msg)

        # Ensure the UI knows we are building
        if deployment.state != DeploymentState.building:
            deployment.state = DeploymentState.building
            db.commit()

        try:
            with httpx.Client(timeout=10.0, trust_env=False, **agent_verify_kwargs()) as client:
                resp = client.get(
                    status_url,
                    headers=agent_headers(node)
                )
                resp.raise_for_status()
                status_data = resp.json()
                build_status = status_data.get("status")
        except Exception as poll_err:
            logger.warning("Error checking build status for %s (will retry): %s", deployment.id, poll_err)
            build_status = "running"
            status_data = {}

        if revision and build_status not in ("success", "error", "unknown"):
            progress = status_data.get("phase") or (
                "Cloning repository from GitHub" if source_label == "GitHub" else "Building image from source"
            )
            if revision.build_logs != progress:
                revision.build_logs = progress
                db.commit()

        if build_status == "success":
            image_tag = status_data.get("image_tag")
            if not image_tag:
                raise RuntimeError(f"{source_label} build succeeded but the agent returned no image tag.")
            logger.info("%s build succeeded for %s (%s)", source_label, deployment.id, image_tag)
            build_log_text = status_data.get("build_logs", "")
            if revision:
                revision.image_tag = image_tag
                revision.status = DeploymentState.building
                revision.build_logs = build_log_text or f"Build succeeded. Image: {image_tag}"
            db.commit()
            return image_tag
        elif build_status == "error":
            error_msg = status_data.get("error") or f"{source_label} build failed on the agent. Check agent logs."
            if revision:
                revision.build_logs = error_msg
                revision.error_message = error_msg
                db.commit()
            raise RuntimeError(error_msg)
        elif build_status == "unknown":
            raise RuntimeError(f"{source_label} build status unknown.")

        logger.info("Build for %s still in progress... waiting %.1f seconds.", deployment.id, poll_interval)
        time.sleep(poll_interval)
        poll_interval = min(5.0, poll_interval * 1.2)


def _provision_app_deployment(db: Session, deployment_id: uuid.UUID) -> None:
    deployment = db.get(AppDeployment, deployment_id)
    if not deployment:
        logger.error("App deployment %s not found for provisioning", deployment_id)
        return

    try:
        # Step 1: Assign a Node if it doesn't have one
        if not deployment.node_id:
            logger.info("Selecting node for deployment %s", deployment_id)
            # Find best node with enough RAM
            node = select_best_node(db, required_ram_mb=deployment.ram_limit_mb)
            if not node:
                raise RuntimeError("No available nodes with sufficient capacity")
            
            deployment.node_id = node.id
            deployment.state = DeploymentState.building
            db.commit()
            db.refresh(deployment)
        else:
            node = db.get(Node, deployment.node_id)
            if not node:
                raise RuntimeError(f"Assigned node {deployment.node_id} no longer exists")

        # Step 1.5: Build the image on the agent (GitHub clone or uploaded bundle)
        settings = get_settings()
        revision = _latest_revision(db, deployment.id)
        if deployment.github_repo_url:
            logger.info("Triggering GitHub build for %s on node %s", deployment.id, node.id)
            if revision:
                revision.build_logs = "Queued: preparing GitHub source"
                db.commit()
            build_url = f"{agent_base_url(node)}/agent/deployments/{deployment.id}/build-github"
            build_payload = {
                "repo_url": deployment.github_repo_url,
                "branch": deployment.github_branch,
                "deployment_kind": deployment.deployment_kind.value if deployment.deployment_kind else "dockerfile",
                "internal_port": deployment.internal_port,
                "install_command": deployment.install_command,
                "build_command": deployment.build_command,
                "start_command": deployment.start_command,
                "output_directory": deployment.output_directory,
                "runtime_version": deployment.runtime_version,
            }
            with httpx.Client(timeout=10.0, trust_env=False, **agent_verify_kwargs()) as client:
                resp = client.post(
                    build_url,
                    headers=agent_headers(node),
                    json=build_payload
                )
                resp.raise_for_status()

            image_tag = _wait_for_agent_build(db, node, deployment, revision, settings, "GitHub")
            deployment.docker_image = image_tag
            db.commit()
        else:
            # Uploaded-source deployments: the control plane holds a .tar.gz saved by
            # POST /api/apps/{id}/source; stream it to the agent for build.
            source_uploads_dir = resolve_data_path(settings.source_uploads_dir)
            bundle_path = source_uploads_dir / f"{deployment.id}.tar.gz"
            rev_bundle_path = (source_uploads_dir / f"{deployment.id}_{revision.id}.tar.gz") if revision else None

            target_bundle = None
            if bundle_path.exists():
                target_bundle = bundle_path
                # Retain revision-keyed bundle archive for zero-friction rollback & migration
                if rev_bundle_path:
                    import shutil
                    try:
                        shutil.copy2(bundle_path, rev_bundle_path)
                    except Exception as e:
                        logger.warning("Could not archive revision bundle: %s", e)
            elif rev_bundle_path and rev_bundle_path.exists():
                target_bundle = rev_bundle_path

            if target_bundle and target_bundle.exists():
                logger.info("Uploading source bundle for %s to node %s (using %s)", deployment.id, node.id, target_bundle.name)
                build_url = f"{agent_base_url(node)}/agent/deployments/{deployment.id}/build-upload"
                build_data = {
                    "deployment_kind": deployment.deployment_kind.value if deployment.deployment_kind else "xania",
                    "internal_port": str(deployment.internal_port),
                    "install_command": deployment.install_command or "",
                    "build_command": deployment.build_command or "",
                    "start_command": deployment.start_command or "",
                    "output_directory": deployment.output_directory or "",
                    "runtime_version": deployment.runtime_version or "",
                }
                with target_bundle.open("rb") as bundle_fh:
                    with httpx.Client(timeout=60.0, trust_env=False, **agent_verify_kwargs()) as client:
                        resp = client.post(
                            build_url,
                            headers=agent_headers(node),
                            files={"file": (f"{deployment.id}.tar.gz", bundle_fh, "application/gzip")},
                            data=build_data,
                        )
                        resp.raise_for_status()

                image_tag = _wait_for_agent_build(db, node, deployment, revision, settings, "Source upload")
                deployment.docker_image = image_tag
                db.commit()

                # Clean transient unversioned upload, keeping revision archive
                bundle_path.unlink(missing_ok=True)

                # Prune older revision bundles keeping last 5
                try:
                    all_rev_files = sorted(source_uploads_dir.glob(f"{deployment.id}_*.tar.gz"), key=lambda p: p.stat().st_mtime)
                    if len(all_rev_files) > 5:
                        for old_p in all_rev_files[:-5]:
                            old_p.unlink(missing_ok=True)
                except Exception:
                    pass
            elif (deployment.docker_image or "").startswith(("blockhost-upload-", "blockhost-pending-")):
                raise RuntimeError(
                    "No source bundle uploaded for this deployment yet. Upload source before deploying."
                )

        # Step 1.8: Pre-deploy database snapshot & migration guard
        if deployment.project_id:
            try:
                from blockhost_backend.database.schema import DatabaseInstance
                from blockhost_backend.services.migration_guards import (
                    scan_archive_for_schema_changes,
                    create_pre_deploy_database_snapshot,
                )
                db_inst = db.execute(
                    select(DatabaseInstance).where(DatabaseInstance.project_id == deployment.project_id)
                ).scalars().first()
                if db_inst:
                    # Scan source bundle if available for destructive migrations
                    has_destructive = False
                    if target_bundle and target_bundle.exists():
                        has_destructive, warnings = scan_archive_for_schema_changes(target_bundle)
                        if has_destructive:
                            logger.warning(
                                "Destructive schema migrations detected for app %s (db %s): %s",
                                deployment.id,
                                db_inst.id,
                                warnings,
                            )
                    # Create atomic snapshot before container cutover
                    snap_key = create_pre_deploy_database_snapshot(db, db_inst, tag=f"{deployment.id}")
                    if snap_key:
                        logger.info("Pre-deploy snapshot confirmed for %s: %s", deployment.id, snap_key)
            except Exception as e:
                logger.warning("Could not complete pre-deploy DB snapshot check for %s: %s", deployment.id, e)

        # Step 2: Make HTTP call to Agent to start container (defer old container removal for blue/green zero-downtime)
        agent_url = f"{agent_base_url(node)}/agent/deployments/{deployment.id}/start"
        
        logger.info("Sending start request to agent at %s for deployment %s", agent_url, deployment.id)
        if revision:
            revision.build_logs = "Starting application container"
            db.commit()
        
        payload = {
            "docker_image": deployment.docker_image,
            "internal_port": deployment.internal_port,
            "env_vars": deployment.env_vars,
            "volume_path": deployment.volume_path,
            "volume_mount_path": deployment.volume_mount_path,
            "ram_limit_mb": deployment.ram_limit_mb,
            "cpu_limit": deployment.cpu_limit,
            "storage_limit_mb": getattr(deployment, "storage_limit_mb", 5120),
            "project_id": str(deployment.project_id) if deployment.project_id else None,
            "health_check_path": deployment.health_check_path,
            "startup_timeout_seconds": deployment.startup_timeout_seconds,
            "cleanup_old": False,  # Blue/green: keep previous container until ingress cutover succeeds
        }

        with httpx.Client(timeout=300.0, trust_env=False, **agent_verify_kwargs()) as client: # Generous timeout for docker pull
            resp = client.post(
                agent_url,
                headers=agent_headers(node),
                json=payload
            )
            resp.raise_for_status()
            
            data = resp.json()
            
        # Step 3: Update DB with successful start
        deployment.container_id = data.get("container_id")
        deployment.host_port = data.get("host_port")
        deployment.state = DeploymentState.running
        deployment.last_activity_at = utcnow()
        deployment.error_message = None
        deployment.health_status = HealthStatus.unknown
        deployment.restart_count = 0
        if revision:
            revision.status = DeploymentState.running
            revision.build_logs = "Deployment is running"
            revision.image_tag = deployment.docker_image
            revision.deployed_at = datetime.now(timezone.utc)
            revision.is_active = True
        db.commit()
        logger.info("Successfully provisioned deployment %s on node %s (host_port=%s)", deployment.id, node.id, deployment.host_port)

        # Step 4: Register default and active custom domain routes with Ingress Proxy
        from blockhost_backend.database.schema import CustomDomain, DomainStatus
        from blockhost_backend.services.ingress import IngressService, ingress_service, node_ingress_address
        from sqlalchemy import select
        default_domain = IngressService.default_app_domain(str(deployment.id), settings.public_app_base_domain)
        if default_domain and deployment.host_port:
            try:
                import asyncio
                asyncio.run(ingress_service.register_route(default_domain, node_ingress_address(node), deployment.host_port))
            except Exception as e:
                logger.warning("Failed to register default route for %s: %s", default_domain, e)
        active_domains = db.execute(
            select(CustomDomain).where(
                CustomDomain.deployment_id == deployment.id,
                CustomDomain.status == DomainStatus.active,
            )
        ).scalars().all()
        for d in active_domains:
            try:
                import asyncio
                asyncio.run(ingress_service.register_route(d.domain, node_ingress_address(node), deployment.host_port))
            except Exception as e:
                logger.warning("Failed to register dynamic route for domain %s: %s", d.domain, e)

        # Step 5: Blue/Green cutover complete — clean up superseded containers on the node
        try:
            cleanup_url = f"{agent_base_url(node)}/agent/deployments/{deployment.id}/cleanup-old"
            with httpx.Client(timeout=15.0, trust_env=False, **agent_verify_kwargs()) as client:
                client.post(
                    cleanup_url,
                    headers=agent_headers(node),
                    json={"keep_container_id": deployment.container_id},
                )
        except Exception as e:
            logger.warning("Post-cutover cleanup warning for %s: %s", deployment.id, e)

    except Exception as exc:
        logger.exception("Failed to provision app deployment %s", deployment_id)
        deployment.state = DeploymentState.error
        deployment.error_message = str(exc)
        revision = _latest_revision(db, deployment.id)
        if revision:
            revision.status = DeploymentState.error
            revision.error_message = str(exc)
            revision.build_logs = (revision.build_logs or "") + "\n" + str(exc) if revision.build_logs else str(exc)
        db.commit()


def _database_image_and_env(database: DatabaseInstance) -> tuple[str, dict[str, str], str, list[str] | None]:
    password = database.db_password or ""
    if database.engine == DatabaseEngine.postgresql:
        return (
            f"postgres:{database.version}",
            {
                "POSTGRES_DB": database.db_name,
                "POSTGRES_USER": database.db_username,
                "POSTGRES_PASSWORD": password,
            },
            "/var/lib/postgresql/data",
            None,
        )
    if database.engine == DatabaseEngine.mysql:
        return (
            f"mysql:{database.version}",
            {
                "MYSQL_DATABASE": database.db_name,
                "MYSQL_USER": database.db_username,
                "MYSQL_PASSWORD": password,
                "MYSQL_ROOT_PASSWORD": password,
            },
            "/var/lib/mysql",
            None,
        )
    if database.engine == DatabaseEngine.mariadb:
        return (
            f"mariadb:{database.version}",
            {
                "MARIADB_DATABASE": database.db_name,
                "MARIADB_USER": database.db_username,
                "MARIADB_PASSWORD": password,
                "MARIADB_ROOT_PASSWORD": password,
            },
            "/var/lib/mysql",
            None,
        )
    if database.engine == DatabaseEngine.redis:
        command = ["redis-server", "--appendonly", "yes"]
        env_vars: dict[str, str] = {}
        if password:
            command.extend(["--requirepass", password])
            env_vars["REDISCLI_AUTH"] = password
        return (f"redis:{database.version}", env_vars, "/data", command)
    raise RuntimeError(f"Unsupported database engine: {database.engine}")


def _provision_database_instance(db: Session, database_id: uuid.UUID) -> None:
    database = db.get(DatabaseInstance, database_id)
    if not database:
        logger.error("Database instance %s not found for provisioning", database_id)
        return

    try:
        if not database.node_id:
            node = select_best_node(db, required_ram_mb=database.ram_limit_mb)
            if not node:
                raise RuntimeError("No available nodes with sufficient capacity")
            database.node_id = node.id
            database.state = DeploymentState.building
            db.commit()
            db.refresh(database)
        else:
            node = db.get(Node, database.node_id)
            if not node:
                raise RuntimeError(f"Assigned node {database.node_id} no longer exists")

        settings = get_settings()
        image, env_vars, mount_path, command = _database_image_and_env(database)
        agent_url = f"{agent_base_url(node)}/agent/databases/{database.id}/start"
        payload = {
            "docker_image": image,
            "internal_port": database.internal_port,
            "env_vars": env_vars,
            "volume_path": database.volume_path,
            "volume_mount_path": mount_path,
            "ram_limit_mb": database.ram_limit_mb,
            "cpu_limit": database.cpu_limit,
            "storage_limit_mb": getattr(database, "storage_limit_mb", 5120),
            "project_id": str(database.project_id),
            "command": command,
            "network_aliases": [database.internal_hostname],
        }

        with httpx.Client(timeout=300.0, trust_env=False, **agent_verify_kwargs()) as client:
            resp = client.post(
                agent_url,
                headers=agent_headers(node),
                json=payload,
            )
            resp.raise_for_status()

        database.state = DeploymentState.running
        db.commit()
        logger.info("Successfully provisioned database %s on node %s", database.id, node.id)
    except Exception as exc:
        logger.exception("Failed to provision database %s", database_id)
        database.state = DeploymentState.error
        db.commit()


def suspend_resource(resource_type: str, resource_id: uuid.UUID) -> None:
    """
    Asynchronously deprovisions / stops a canceled or expired resource container/process.
    Ensures compute on worker agent nodes is shut down when subscriptions end.
    """
    logger.info("Starting background teardown/suspension for %s %s", resource_type, resource_id)
    with SessionLocal() as db:
        try:
            if resource_type == "minecraft_server":
                _suspend_minecraft_server(db, resource_id)
            elif resource_type == "app_deployment":
                _suspend_app_deployment(db, resource_id)
            elif resource_type == "database_instance":
                _suspend_database_instance(db, resource_id)
            else:
                logger.error("Unknown resource type for suspension: %s", resource_type)
        except Exception:
            logger.exception("Suspension failed for %s %s", resource_type, resource_id)


def _suspend_minecraft_server(db: Session, server_id: uuid.UUID) -> None:
    server = db.get(Server, server_id)
    if not server:
        logger.error("Minecraft server %s not found for suspension", server_id)
        return
    orchestrator = get_server_lifecycle_orchestrator()
    try:
        orchestrator.stop_server(server)
        logger.info("Successfully stopped minecraft server %s", server_id)
    except Exception as e:
        logger.warning("Error stopping minecraft server %s: %s", server_id, e)
    server.state = ServerState.suspended
    db.commit()


def _suspend_app_deployment(db: Session, deployment_id: uuid.UUID) -> None:
    dep = db.get(AppDeployment, deployment_id)
    if not dep:
        logger.error("App deployment %s not found for suspension", deployment_id)
        return
    if dep.node_id:
        try:
            node = db.get(Node, dep.node_id)
            if node and node.ip_address:
                settings = get_settings()
                agent_url = f"{agent_base_url(node)}/agent/deployments/{dep.id}/stop"
                httpx.post(agent_url, headers=agent_headers(node), timeout=10.0, trust_env=False, **agent_verify_kwargs())
                logger.info("Successfully dispatched stop to agent node %s for deployment %s", node.id, dep.id)
        except Exception as e:
            logger.error("Failed to stop app deployment %s on agent: %s", dep.id, e)
    dep.state = DeploymentState.suspended
    db.commit()


def _suspend_database_instance(db: Session, database_id: uuid.UUID) -> None:
    db_instance = db.get(DatabaseInstance, database_id)
    if not db_instance:
        logger.error("Database instance %s not found for suspension", database_id)
        return
    if db_instance.node_id:
        try:
            node = db.get(Node, db_instance.node_id)
            if node and node.ip_address:
                settings = get_settings()
                agent_url = f"{agent_base_url(node)}/agent/databases/{db_instance.id}/stop"
                httpx.post(agent_url, headers=agent_headers(node), timeout=10.0, trust_env=False, **agent_verify_kwargs())
                logger.info("Successfully dispatched stop to agent node %s for database %s", node.id, db_instance.id)
        except Exception as e:
            logger.error("Failed to stop database %s on agent: %s", db_instance.id, e)
    db_instance.state = DeploymentState.suspended
    db.commit()
