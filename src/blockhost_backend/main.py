from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from blockhost_backend.api import jwks as jwks_routes
from blockhost_backend.api import admin as admin_routes
from blockhost_backend.api import auth as auth_routes
from blockhost_backend.api import backups as backup_routes
from blockhost_backend.api import files as files_routes
from blockhost_backend.api import legal as legal_routes
from blockhost_backend.api import nodes as nodes_routes
from blockhost_backend.api import mods as mods_routes
from blockhost_backend.api import servers as server_routes
from blockhost_backend.api import servers_commands as server_commands_routes
from blockhost_backend.api import servers_bans as server_bans_routes
from blockhost_backend.api import servers_collaborators as server_collaborators_routes
from blockhost_backend.api import versions as versions_routes
from blockhost_backend.api.software import router as software_router
from blockhost_backend.config.config_manager import get_cors_origins, get_settings
from blockhost_backend.database.db import get_db

from blockhost_backend.services.health import check_system_health
from blockhost_backend.services.startup import bootstrap_application_data, bootstrap_database

logger = logging.getLogger(__name__)


async def _reconcile_ingress_routes() -> None:
    """Rebuild Caddy routes from persisted deployment/domain state at startup."""
    from sqlalchemy import select
    from blockhost_backend.database.db import SessionLocal
    from blockhost_backend.database.schema import (
        AppDeployment, CustomDomain, DeploymentState, DomainStatus,
    )
    from blockhost_backend.services.ingress import IngressService, ingress_service

    settings = get_settings()
    with SessionLocal() as db:
        running = db.execute(
            select(AppDeployment).where(
                AppDeployment.state == DeploymentState.running,
                AppDeployment.node_id.is_not(None),
                AppDeployment.host_port.is_not(None),
            )
        ).scalars().all()
        for deployment in running:
            node = deployment.node
            if not node:
                continue
            domains = db.execute(
                select(CustomDomain.domain).where(
                    CustomDomain.deployment_id == deployment.id,
                    CustomDomain.status == DomainStatus.active,
                )
            ).scalars().all()
            default_domain = IngressService.default_app_domain(
                str(deployment.id), settings.public_app_base_domain
            )
            if default_domain:
                domains.append(default_domain)
            for domain in set(domains):
                from blockhost_backend.services.ingress import node_ingress_address
                ok = await ingress_service.register_route(domain, node_ingress_address(node), deployment.host_port)
                if not ok:
                    logger.error("Could not reconcile ingress route %s for deployment %s", domain, deployment.id)


def _reconcile_stuck_deployments() -> None:
    """Reconcile orphaned or stuck deployments upon server startup."""
    from blockhost_backend.database.db import SessionLocal
    from blockhost_backend.database.schema import AppDeployment, DeploymentState
    from sqlalchemy import select

    logger = logging.getLogger(__name__)
    try:
        with SessionLocal() as db:
            stuck = db.execute(
                select(AppDeployment).where(
                    AppDeployment.state.in_([DeploymentState.building, DeploymentState.created])
                )
            ).scalars().all()
            if stuck:
                logger.warning("Found %d orphaned deployments in building/created state. Reconciling...", len(stuck))
                for dep in stuck:
                    logger.info("Marking orphaned deployment %s as failed (server restarted during build)", dep.id)
                    dep.state = DeploymentState.error
                    dep.error_message = "Provisioning interrupted by server restart. Please trigger a redeploy."
                db.commit()
    except Exception as exc:
        logger.error("Error during deployment startup reconciliation: %s", exc)


@asynccontextmanager
async def lifespan(app: FastAPI):
    bootstrap_database()
    bootstrap_application_data()
    _reconcile_stuck_deployments()
    await _reconcile_ingress_routes()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    from blockhost_backend.observability import (
        MetricsMiddleware,
        RequestIDMiddleware,
        configure_logging,
        metrics_response,
    )

    configure_logging(settings.log_format)
    app = FastAPI(title="BlockHost Backend", version="0.1.0", lifespan=lifespan)

    app.add_middleware(RequestIDMiddleware)
    app.add_middleware(MetricsMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_cors_origins(settings),
        allow_credentials=settings.cors_allow_credentials,
        allow_methods=["*"],
        allow_headers=["*"],
        max_age=600,
    )

    @app.get("/ping", include_in_schema=False)
    def ping() -> dict:
        """Lightweight liveness probe — no DB or Redis required."""
        return {"status": "ok"}

    @app.get("/health")
    def health(db: Session = Depends(get_db)) -> dict:
        return check_system_health(db)

    @app.get("/metrics", include_in_schema=False)
    def metrics() -> Response:
        # Prometheus scrape target. Intended to be reached over the internal
        # docker network only — the Caddyfile blocks /metrics from the edge.
        return metrics_response()

    app.include_router(auth_routes.router)
    app.include_router(admin_routes.router)
    app.include_router(backup_routes.router)
    if settings.minecraft_enabled:
        app.include_router(server_routes.router)
        app.include_router(server_commands_routes.router)
        app.include_router(server_bans_routes.router)
        app.include_router(server_collaborators_routes.router)
        app.include_router(versions_routes.router)
        app.include_router(files_routes.router)
        app.include_router(mods_routes.router)
        app.include_router(software_router)
    app.include_router(nodes_routes.router)
    app.include_router(nodes_routes.v1_router)
    app.include_router(legal_routes.router)

    from blockhost_backend.api import domains as domains_routes
    from blockhost_backend.api import internal as internal_routes
    from blockhost_backend.api import wake_proxy as wake_proxy_routes
    from blockhost_backend.api import deployments as deployments_routes
    from blockhost_backend.api import databases as databases_routes
    from blockhost_backend.api import databases_backups as databases_backups_routes
    from blockhost_backend.api import projects as projects_routes
    from blockhost_backend.api import volumes as volumes_routes
    from blockhost_backend.api import customer_vps as customer_vps_routes
    from blockhost_backend.api import templates as templates_routes

    app.include_router(deployments_routes.router)
    app.include_router(deployments_routes.legacy_router)
    app.include_router(databases_routes.router)
    app.include_router(databases_backups_routes.router)
    app.include_router(projects_routes.router)
    app.include_router(domains_routes.router)
    app.include_router(volumes_routes.router)
    app.include_router(customer_vps_routes.router)
    app.include_router(customer_vps_routes.legacy_agent_router)
    app.include_router(templates_routes.router)
    app.include_router(internal_routes.router, prefix="/api")
    app.include_router(wake_proxy_routes.router, prefix="/api")
    app.include_router(jwks_routes.router, prefix="/api")
    # Billing and wallet APIs are core parts of BlockHost's hosted platform.
    from blockhost_backend.api import servers_migration as server_migration_routes
    from blockhost_backend.api import billing as billing_routes
    from blockhost_backend.api import platform_billing as platform_billing_routes
    from blockhost_backend.api import credits as credits_routes
    from blockhost_backend.api import credits_internal as credits_internal_routes

    app.include_router(server_migration_routes.router)
    app.include_router(billing_routes.router)
    app.include_router(billing_routes.v1_router)
    app.include_router(platform_billing_routes.router)
    app.include_router(credits_routes.router)
    app.include_router(credits_routes.v1_router)
    app.include_router(credits_internal_routes.router, prefix="/api")

    return app


app = create_app()


