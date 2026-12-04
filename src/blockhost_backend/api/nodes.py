import hashlib
import ipaddress
import json
import logging
import secrets
import re
import threading
import time
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from blockhost_backend.api.deps import get_admin_user, api_rate_limit
from blockhost_backend.config.config_manager import get_settings
from blockhost_backend.services.audit import record_audit
from blockhost_backend.database.db import SessionLocal, get_db
from blockhost_backend.database.schema import (
    Node,
    NodeState,
    NodeType,
    Server,
    ServerState,
    User,
    utcnow,
    AppDeployment,
    DatabaseInstance,
    DeploymentState,
    HealthStatus,
)
import httpx
from blockhost_backend.services.node_auth import (
    generate_agent_token,
    hash_agent_token,
    verify_node_agent_token,
)
from blockhost_backend.services.agent_client import agent_base_url, agent_headers, agent_verify_kwargs
from blockhost_backend.services.node_capacity import (
    HEARTBEAT_STALE_SECONDS,
    is_node_heartbeat_fresh,
    mark_stale_nodes_offline,
    refresh_node_allocated_ram,
    suspend_running_servers_on_node,
)

logger = logging.getLogger(__name__)
router = APIRouter(dependencies=[Depends(api_rate_limit)], prefix="/api/nodes", tags=["nodes"])
v1_router = APIRouter(dependencies=[Depends(api_rate_limit)], prefix="/api/v1/nodes", tags=["nodes-v1"])

_watchdog_started = False


class ProvisionTokenRequest(BaseModel):
    owner_user_id: uuid.UUID | None = None
    node_type: NodeType | str | None = None
    node_name: str | None = None
    ssh_port: int = 22


class RegisterNodeRequest(BaseModel):
    registration_token: str | None = None
    public_ipv4: str | None = None
    total_ram_mb: int | None = None
    cpu_cores: float | None = None
    agent_port: int = 9000
    ssh_port: int = 22
    name: str | None = None
    ip_address: str | None = None
    node_name: str | None = None
    wireguard_address: str | None = None
    wireguard_public_key: str | None = None


class HeartbeatRequest(BaseModel):
    ram_used_mb: int = Field(default=0)
    total_ram_mb: int | None = None
    cpu_usage_percent: float = Field(default=0.0)
    cpu_cores: float | None = None
    disk_used_gb: float | None = None
    disk_total_gb: float | None = None
    container_health: dict | None = None
    containers: list | None = None
    deployment_health: dict | None = None


def _stale_node_watchdog_loop() -> None:
    while True:
        try:
            time.sleep(10)
            with SessionLocal() as db:
                affected = mark_stale_nodes_offline(db)
                if affected:
                    logger.warning("Marked %d stale node(s) offline: %s", len(affected), affected)
        except Exception:
            logger.exception("Stale node watchdog error")


def start_node_watchdog_once() -> None:
    global _watchdog_started
    if _watchdog_started:
        return
    _watchdog_started = True
    threading.Thread(target=_stale_node_watchdog_loop, daemon=True, name="node-watchdog").start()


def _resolve_node_ip(register_data: dict, websocket: WebSocket) -> str:
    reported_ip = str(register_data.get("ip_address") or "").strip()
    if reported_ip:
        return reported_ip
    if websocket.client and websocket.client.host:
        return websocket.client.host
    return "127.0.0.1"


def _validate_wireguard_identity(address: str | None, public_key: str | None) -> tuple[str | None, str | None]:
    if not address and not public_key:
        return None, None
    try:
        parsed = ipaddress.ip_address(address or "")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid WireGuard private address") from exc
    if not (parsed.is_private and not parsed.is_loopback and not parsed.is_link_local):
        raise HTTPException(status_code=400, detail="WireGuard address must be a private unicast IP")
    key = (public_key or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9+/]{43}=", key):
        raise HTTPException(status_code=400, detail="Invalid WireGuard public key")
    return str(parsed), key


@router.websocket("/ws")
async def node_agent_websocket(
    websocket: WebSocket,
    token: str = Query(default=""),
):
    # Support token in Authorization header (Bearer <token>) to prevent token leaks in query logs
    if not token:
        auth_header = websocket.headers.get("authorization", "").strip()
        if auth_header:
            if auth_header.lower().startswith("bearer "):
                token = auth_header[7:].strip()
            else:
                token = auth_header

    if not token:
        await websocket.close(code=1008, reason="Missing token")
        return

    await websocket.accept()
    node_name = "unknown"
    authenticated_node_name: str | None = None
    node_id = None
    settings = get_settings()

    try:
        init_data = await websocket.receive_text()
        msg = json.loads(init_data)

        if msg.get("type") != "register":
            await websocket.close(code=4001, reason="Must register first")
            return

        register_data = msg.get("data") or {}
        node_name = register_data.get("name")
        if not node_name:
            await websocket.close(code=4001, reason="Missing node name")
            return

        node_ip = _resolve_node_ip(register_data, websocket)
        try:
            node_port = int(register_data.get("agent_port") or 9000)
        except (TypeError, ValueError):
            await websocket.close(code=4001, reason="Invalid agent port")
            return
        if node_port < 1 or node_port > 65535:
            await websocket.close(code=4001, reason="Invalid agent port")
            return

        with SessionLocal() as db:
            node_obj = db.execute(select(Node).where(Node.name == node_name)).scalars().first()
            is_new_node = False
            if not node_obj:
                if not settings.allow_auto_node_registration:
                    await websocket.close(code=4003, reason="Node not registered by admin")
                    return
                node_obj = Node(
                    name=node_name,
                    ip_address=node_ip,
                    agent_port=node_port,
                    approved=True,
                )
                is_new_node = True

            if not verify_node_agent_token(node=node_obj, token=token):
                logger.warning(
                    "Node '%s' rejected: invalid token (has_agent_token=%s, production_mode=%s)",
                    node_name,
                    bool(node_obj.agent_token_hash),
                    settings.production_mode,
                )
                await websocket.close(code=1008, reason="Invalid token")
                return

            if not node_obj.approved:
                logger.warning("Node '%s' rejected: not approved", node_name)
                await websocket.close(code=4003, reason="Node not approved")
                return

            authenticated_node_name = node_name
            if is_new_node:
                db.add(node_obj)
                db.commit()
                db.refresh(node_obj)
            else:
                if node_obj.ip_address != node_ip:
                    node_obj.ip_address = node_ip
                    # Sync new IP to all servers on this node
                    db.execute(update(Server).where(Server.node_id == node_obj.id).values(vm_ipv4=node_ip))
                node_obj.agent_port = node_port

            if node_obj.status == NodeState.offline:
                logger.warning("Node '%s' reconnecting from offline state. Initiating split-brain recovery.", node_name)
                agent_port = register_data.get("agent_port", 9000)
                try:
                    # Agent traffic is private node-to-control-plane traffic; do
                    # not route loopback/private addresses through host proxies.
                    async with httpx.AsyncClient(timeout=10.0, trust_env=False) as client:
                        resp = await client.post(
                            f"{agent_base_url(ip=node_ip, port=agent_port)}/agent/halt-all",
                            headers=agent_headers(ip=node_ip, port=agent_port)
                        )
                        resp.raise_for_status()
                        logger.info("Split-brain recovery successful for node '%s'. Orphaned processes halted.", node_name)
                except Exception as e:
                    logger.error("Failed to halt orphaned processes on node '%s': %r", node_name, e)
                    await websocket.close(code=4003, reason="Split-brain recovery failed")
                    return
                
                # Update DB state for all active servers on this node to suspended
                db.execute(
                    update(Server)
                    .where(
                        Server.node_id == node_obj.id,
                        Server.state.in_([ServerState.running, ServerState.provisioning, ServerState.syncing])
                    )
                    .values(state=ServerState.suspended)
                )

            node_obj.status = NodeState.online
            node_obj.status_updated_at = utcnow()
            node_obj.last_heartbeat = utcnow()
            db.commit()
            node_id = node_obj.id
            refresh_node_allocated_ram(db, node_id)
            db.commit()

        logger.info("Node '%s' connected (%s)", node_name, node_id)

        while True:
            data = await websocket.receive_text()
            msg = json.loads(data)

            if msg["type"] != "heartbeat":
                continue

            stats = msg["data"]
            with SessionLocal() as db:
                node_obj = db.get(Node, node_id)
                if not node_obj:
                    continue

                if node_obj.status == NodeState.offline:
                    await websocket.close(code=4002, reason="Node marked offline")
                    return

                node_obj.total_ram_mb = stats["total_ram_mb"]
                node_obj.cpu_usage_percent = stats["cpu_usage_percent"]
                node_obj.cpu_cores = stats["cpu_cores"]
                node_obj.last_heartbeat = utcnow()
                
                # Update last_activity and players_online for active servers
                running_servers = stats.get("running_servers", {})
                running_uuids = []
                
                # First reset players_online to 0 for all servers on this node
                db.execute(
                    update(Server)
                    .where(Server.node_id == node_obj.id)
                    .values(players_online=0)
                )

                if running_servers:
                    for sid, count in running_servers.items():
                        try:
                            server_uuid = uuid.UUID(sid)
                            running_uuids.append(server_uuid)
                            # Update players_online for all, but last_activity only if count > 0
                            if count > 0:
                                db.execute(
                                    update(Server)
                                    .where(Server.id == server_uuid)
                                    .values(players_online=count, last_activity=utcnow())
                                )
                            else:
                                db.execute(
                                    update(Server)
                                    .where(Server.id == server_uuid)
                                    .values(players_online=0)
                                )
                        except ValueError:
                            pass
                            
                # Suspend any server that DB thinks is active but agent says is not running
                if running_uuids:
                    db.execute(
                        update(Server)
                        .where(
                            Server.node_id == node_obj.id,
                            Server.state.in_([ServerState.running, ServerState.provisioning, ServerState.syncing]),
                            Server.id.notin_(running_uuids)
                        )
                        .values(state=ServerState.suspended)
                    )
                else:
                    db.execute(
                        update(Server)
                        .where(
                            Server.node_id == node_obj.id,
                            Server.state.in_([ServerState.running, ServerState.provisioning, ServerState.syncing]),
                        )
                        .values(state=ServerState.suspended)
                    )
                
                # Now that states are reconciled, refresh RAM
                refresh_node_allocated_ram(db, node_obj.id)
                
                # Process deployment health status from agent
                deployment_health = stats.get("deployment_health", {})
                for dep_id_str, health_data in deployment_health.items():
                    try:
                        dep_uuid = uuid.UUID(dep_id_str)
                        dep = db.get(AppDeployment, dep_uuid)
                        if dep and dep.node_id == node_obj.id:
                            h_status = health_data.get("status", "unknown")
                            if h_status == "healthy":
                                dep.health_status = HealthStatus.healthy
                            elif h_status == "unhealthy":
                                dep.health_status = HealthStatus.unhealthy
                            elif h_status == "crash_loop":
                                dep.health_status = HealthStatus.crash_loop
                                dep.state = DeploymentState.crash_loop
                            elif h_status == "quota_exceeded":
                                dep.health_status = HealthStatus.quota_exceeded
                                dep.state = DeploymentState.quota_exceeded
                            dep.restart_count = health_data.get("restart_count", 0)
                            last_healthy = health_data.get("last_healthy_at")
                            if last_healthy:
                                from datetime import datetime, timezone
                                try:
                                    dep.last_healthy_at = datetime.fromisoformat(last_healthy)
                                except (ValueError, TypeError):
                                    pass
                    except (ValueError, Exception) as e:
                        logger.debug("Failed to process deployment health for %s: %s", dep_id_str, e)

                # Reconcile live host_port and state for running deployments on this node
                running_deployments = stats.get("running_deployments", [])
                for rd in running_deployments:
                    dep_id_str = rd.get("deployment_id")
                    if not dep_id_str:
                        continue
                    try:
                        dep_uuid = uuid.UUID(dep_id_str)
                        dep = db.get(AppDeployment, dep_uuid)
                        if dep and dep.node_id == node_obj.id:
                            # Do not overwrite state or port while an active build is underway
                            if dep.state == DeploymentState.building:
                                continue
                            # If the deployment has a designated container_id, ONLY reconcile from that exact container (prevents superseded blue/green containers from rolling back the host_port)
                            rd_cid = rd.get("container_id")
                            if dep.container_id and rd_cid:
                                if not (rd_cid == dep.container_id or rd_cid.startswith(dep.container_id) or dep.container_id.startswith(rd_cid)):
                                    continue
                            rd_host_port = rd.get("host_port")
                            if rd_host_port and dep.host_port != rd_host_port:
                                dep.host_port = rd_host_port
                            if rd.get("state") == "running" and dep.state != DeploymentState.running:
                                dep.state = DeploymentState.running
                    except (ValueError, Exception) as e:
                        logger.debug("Failed to reconcile running deployment %s: %s", dep_id_str, e)

                # Reconcile managed database status against Docker's actual
                # state instead of leaving stale "running" rows after a crash.
                containers_by_deployment = {
                    str(item.get("deployment_id")): item
                    for item in running_deployments
                    if item.get("deployment_id")
                }
                databases = db.execute(
                    select(DatabaseInstance).where(DatabaseInstance.node_id == node_obj.id)
                ).scalars().all()
                for database in databases:
                    if database.state == DeploymentState.suspended:
                        continue
                    container = containers_by_deployment.get(str(database.id))
                    if not container:
                        if database.state == DeploymentState.running:
                            database.state = DeploymentState.error
                        continue

                    docker_state = container.get("state")
                    health_state = container.get("health_status")
                    if docker_state == "running" and health_state in (None, "healthy"):
                        database.state = DeploymentState.running
                    elif health_state == "starting" or database.state == DeploymentState.building:
                        continue
                    else:
                        database.state = DeploymentState.error
                
                db.commit()

    except WebSocketDisconnect:
        logger.info("Node '%s' disconnected.", node_name)
    finally:
        if authenticated_node_name:
            with SessionLocal() as db:
                node_obj = db.execute(select(Node).where(Node.name == authenticated_node_name)).scalars().first()
                if node_obj:
                    node_obj.status = NodeState.offline
                    suspend_running_servers_on_node(db, node_obj.id)
                    db.commit()



def _extract_bearer_token(request: Request) -> str:
    auth_header = request.headers.get("authorization", "").strip()
    if auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip()
    if "x-agent-key" in request.headers:
        return request.headers["x-agent-key"].strip()
    return auth_header


def _verify_admin_or_internal(request: Request, db: Session) -> User | None:
    settings = get_settings()
    token = _extract_bearer_token(request) or request.query_params.get("token", "")

    if token:
        if settings.internal_api_token and secrets.compare_digest(token, settings.internal_api_token):
            return None
        if settings.worker_agent_token and secrets.compare_digest(token, settings.worker_agent_token):
            return None
        try:
            from blockhost_backend.core.security import decode_token
            payload = decode_token(token)
            user_id = uuid.UUID(payload.get("sub"))
            user = db.get(User, user_id)
            if user and user.is_admin:
                return user
        except Exception:
            pass

    raise HTTPException(status_code=403, detail="Admin or internal billing authorization required")


def _get_admin_from_request_or_raise(request: Request, db: Session) -> User:
    token = _extract_bearer_token(request)
    if token:
        try:
            from blockhost_backend.core.security import decode_token
            payload = decode_token(token)
            user_id = uuid.UUID(payload.get("sub"))
            user = db.get(User, user_id)
            if user and user.is_admin:
                return user
        except Exception:
            pass
    raise HTTPException(status_code=403, detail="Admin access required")


@router.post("/provision-token")
@v1_router.post("/provision-token")
def provision_node_token(
    payload: ProvisionTokenRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Generates a one-time registration token (bh_node_<random_hex>) tied to a specific
    owner_user_id (for Pro/Enterprise VPS buyers) or owner_user_id=None (for Shared Pool nodes).
    Internal/Admin endpoint.
    """
    _verify_admin_or_internal(request, db)

    token = f"bh_node_{secrets.token_hex(16)}"
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()

    if payload.owner_user_id:
        user = db.get(User, payload.owner_user_id)
        if not user:
            raise HTTPException(status_code=404, detail="Owner user not found")
        node_type = NodeType.DEDICATED_VPS
    elif payload.node_type:
        node_type = (
            NodeType.DEDICATED_VPS
            if str(payload.node_type).upper() == "DEDICATED_VPS"
            else NodeType.SHARED_POOL
        )
        if node_type == NodeType.DEDICATED_VPS and not payload.owner_user_id:
            raise HTTPException(status_code=400, detail="owner_user_id is required for DEDICATED_VPS nodes")
    else:
        node_type = NodeType.SHARED_POOL

    from blockhost_backend.edition import EDITION, MAX_NODES
    if MAX_NODES is not None:
        count = db.scalar(select(func.count(Node.id))) or 0
        if count >= MAX_NODES:
            raise HTTPException(
                status_code=403,
                detail=f"This hosted deployment is capped at {MAX_NODES} nodes.",
            )

    node_name = payload.node_name or f"node-{secrets.token_hex(4)}"
    existing = db.execute(select(Node).where(Node.name == node_name)).scalars().first()
    if existing:
        node_name = f"{node_name}-{secrets.token_hex(2)}"

    node = Node(
        name=node_name,
        ip_address="0.0.0.0",
        agent_port=9000,
        ssh_port=payload.ssh_port or 22,
        node_type=node_type,
        owner_user_id=payload.owner_user_id,
        registration_token_hash=token_hash,
        approved=True,
        status=NodeState.offline,
    )
    db.add(node)
    db.commit()
    db.refresh(node)

    return {
        "node_id": str(node.id),
        "node_name": node.name,
        "token": token,
        "registration_token": token,
        "node_type": node.node_type.value if hasattr(node.node_type, "value") else str(node.node_type),
        "owner_user_id": str(node.owner_user_id) if node.owner_user_id else None,
        "status": node.status.value if hasattr(node.status, "value") else str(node.status),
    }


@router.post("/register")
@v1_router.post("/register")
def register_node(
    payload: RegisterNodeRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Node registration endpoint.
    When called by blockhost_agent with registration_token:
      Validates registration_token, marks node ONLINE, records telemetry, and returns persistent agent_api_key.
    When called without registration_token (legacy admin pre-registration):
      Requires admin JWT.
    """
    if payload.registration_token:
        raw_token = payload.registration_token.strip()
        token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()

        node = db.execute(
            select(Node).where(Node.registration_token_hash == token_hash)
        ).scalars().first()

        if not node:
            alt_hash = hash_agent_token(raw_token)
            node = db.execute(
                select(Node).where(Node.registration_token_hash == alt_hash)
            ).scalars().first()

        if not node:
            raise HTTPException(status_code=401, detail="Invalid or expired registration token")

        wg_address, wg_key = _validate_wireguard_identity(payload.wireguard_address, payload.wireguard_public_key)

        ip = payload.public_ipv4 or payload.ip_address
        if not ip and request.client and request.client.host:
            ip = request.client.host
        ip = ip or "127.0.0.1"

        node.public_ipv4 = ip
        node.ip_address = ip
        if wg_address and wg_key:
            conflict = db.execute(select(Node).where(Node.wireguard_address == wg_address, Node.id != node.id)).scalars().first()
            if conflict:
                raise HTTPException(status_code=409, detail="WireGuard address is already assigned")
            node.wireguard_address = wg_address
            node.wireguard_public_key = wg_key
        if payload.total_ram_mb is not None and payload.total_ram_mb > 0:
            node.total_ram_mb = payload.total_ram_mb
        if payload.cpu_cores is not None and payload.cpu_cores > 0:
            node.cpu_cores = payload.cpu_cores
        if payload.agent_port:
            node.agent_port = payload.agent_port
        if payload.ssh_port:
            node.ssh_port = payload.ssh_port

        custom_name = payload.node_name or payload.name
        if custom_name and custom_name != node.name:
            existing = db.execute(
                select(Node).where(Node.name == custom_name, Node.id != node.id)
            ).scalars().first()
            if not existing:
                node.name = custom_name

        node.status = NodeState.online
        node.approved = True
        node.status_updated_at = utcnow()
        node.last_heartbeat = utcnow()

        # Invalidate one-time registration token
        node.registration_token_hash = None

        agent_api_key = f"bh_agent_{secrets.token_hex(24)}"
        node.agent_token_hash = hash_agent_token(agent_api_key)
        node.agent_token_encrypted = agent_api_key

        db.commit()
        db.refresh(node)

        return {
            "status": "online",
            "node_id": str(node.id),
            "node_name": node.name,
            "agent_api_key": agent_api_key,
            "node_type": node.node_type.value,
            "owner_user_id": str(node.owner_user_id) if node.owner_user_id else None,
            "public_ipv4": node.public_ipv4,
            "wireguard_address": node.wireguard_address,
            "total_ram_mb": node.total_ram_mb,
            "cpu_cores": node.cpu_cores,
        }

    # Legacy admin pre-registration flow
    admin = _get_admin_from_request_or_raise(request, db)
    node_name = payload.name or payload.node_name
    if not node_name:
        raise HTTPException(status_code=400, detail="Node name required")

    existing = db.execute(select(Node).where(Node.name == node_name)).scalars().first()
    if existing:
        raise HTTPException(status_code=409, detail="Node name already exists")

    from blockhost_backend.edition import EDITION, MAX_NODES
    if MAX_NODES is not None:
        count = db.scalar(select(func.count(Node.id))) or 0
        if count >= MAX_NODES:
            raise HTTPException(
                status_code=403,
                detail=f"This hosted deployment is capped at {MAX_NODES} nodes.",
            )

    plain_token = generate_agent_token()
    node = Node(
        name=node_name,
        ip_address=payload.ip_address or payload.public_ipv4 or "0.0.0.0",
        agent_port=payload.agent_port,
        ssh_port=payload.ssh_port or 22,
        approved=True,
        agent_token_hash=hash_agent_token(plain_token),
        agent_token_encrypted=plain_token,
        total_ram_mb=payload.total_ram_mb or 0,
        cpu_cores=payload.cpu_cores or 0.0,
    )
    db.add(node)
    db.commit()
    db.refresh(node)
    return {
        "id": node.id,
        "name": node.name,
        "ip_address": node.ip_address,
        "agent_port": node.agent_port,
        "approved": node.approved,
        "agent_token": plain_token,
        "agent_api_key": plain_token,
        "message": "Save agent_token now — it will not be shown again.",
    }


@router.post("/{node_id}/heartbeat")
@v1_router.post("/{node_id}/heartbeat")
def node_heartbeat(
    node_id: str,
    payload: HeartbeatRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Heartbeat reporter every 30 seconds reporting real-time RAM usage, disk usage, and container health."""
    try:
        nid = uuid.UUID(node_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid node UUID")

    node = db.get(Node, nid)
    if not node:
        raise HTTPException(status_code=404, detail="Node not found")

    token = _extract_bearer_token(request)
    if not token or not verify_node_agent_token(node=node, token=token):
        raise HTTPException(status_code=401, detail="Invalid agent authentication token")

    node.last_heartbeat = utcnow()
    node.status = NodeState.online
    node.status_updated_at = utcnow()

    if payload.total_ram_mb is not None and payload.total_ram_mb > 0:
        node.total_ram_mb = payload.total_ram_mb
    if payload.ram_used_mb is not None:
        node.used_ram_mb = payload.ram_used_mb
    if payload.cpu_usage_percent is not None:
        node.cpu_usage_percent = payload.cpu_usage_percent
    if payload.cpu_cores is not None and payload.cpu_cores > 0:
        node.cpu_cores = payload.cpu_cores

    refresh_node_allocated_ram(db, node.id)

    health_data = payload.deployment_health or payload.container_health or {}
    for dep_id_str, h_info in health_data.items():
        try:
            dep_uuid = uuid.UUID(dep_id_str)
            dep = db.get(AppDeployment, dep_uuid)
            if dep and dep.node_id == node.id:
                if isinstance(h_info, dict):
                    status_str = h_info.get("status")
                    if status_str == "healthy":
                        dep.health_status = HealthStatus.healthy
                    elif status_str == "unhealthy":
                        dep.health_status = HealthStatus.unhealthy
                    elif status_str == "crash_loop":
                        dep.health_status = HealthStatus.crash_loop
                        dep.state = DeploymentState.crash_loop
                    elif status_str == "quota_exceeded":
                        dep.health_status = HealthStatus.quota_exceeded
                        dep.state = DeploymentState.quota_exceeded
                    dep.restart_count = h_info.get("restart_count", dep.restart_count)
                    last_h = h_info.get("last_healthy_at")
                    if last_h:
                        try:
                            from datetime import datetime
                            dep.last_healthy_at = datetime.fromisoformat(last_h)
                        except Exception:
                            pass
        except Exception:
            pass

    db.commit()
    return {
        "status": "ok",
        "node_id": str(node.id),
        "last_heartbeat": node.last_heartbeat.isoformat() if node.last_heartbeat else None,
    }


@router.post("/{node_id}/approve")
def approve_node(
    node_id: str,
    admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
):
    node = db.get(Node, uuid.UUID(node_id))
    if not node:
        raise HTTPException(status_code=404, detail="Node not found")
    node.approved = True
    record_audit(db, actor=admin, action="node.approve", resource_type="node",
                 resource_id=str(node.id), request=None)
    db.commit()
    return {"status": "approved", "id": node.id}


@router.post("/{node_id}/rotate-token")
def rotate_node_token(
    node_id: str,
    admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
):
    node = db.get(Node, uuid.UUID(node_id))
    if not node:
        raise HTTPException(status_code=404, detail="Node not found")
    plain_token = generate_agent_token()
    node.agent_token_hash = hash_agent_token(plain_token)
    node.agent_token_encrypted = plain_token
    node.approved = True
    record_audit(db, actor=admin, action="node.rotate_token", resource_type="node",
                 resource_id=str(node.id), request=None)
    db.commit()
    return {
        "id": node.id,
        "name": node.name,
        "agent_token": plain_token,
        "message": "Save agent_token now — it will not be shown again.",
    }


@router.get("")
def list_nodes(
    admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
):
    nodes = db.execute(select(Node)).scalars().all()
    return [
        {
            "id": n.id,
            "name": n.name,
            "ip": n.ip_address,
            "agent_port": n.agent_port,
            "status": n.status,
            "approved": n.approved,
            "has_agent_token": bool(n.agent_token_hash),
            "tier": n.tier.value if n.tier else "shared",
            "ram_mb": n.total_ram_mb,
            "used_ram_mb": n.used_ram_mb,
            "heartbeat_fresh": is_node_heartbeat_fresh(n),
        }
        for n in nodes
    ]


@router.get("/{node_id}")
def get_node(
    node_id: str,
    admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
):
    node = db.get(Node, uuid.UUID(node_id))
    if not node:
        raise HTTPException(status_code=404, detail="Node not found")
    return {
        "id": node.id,
        "name": node.name,
        "ip_address": node.ip_address,
        "agent_port": node.agent_port,
        "status": node.status,
        "approved": node.approved,
        "has_agent_token": bool(node.agent_token_hash),
        "tier": node.tier.value if node.tier else "shared",
        "total_ram_mb": node.total_ram_mb,
        "used_ram_mb": node.used_ram_mb,
        "cpu_usage_percent": node.cpu_usage_percent,
        "server_count": len(node.servers),
        "last_heartbeat": node.last_heartbeat,
        "heartbeat_fresh": is_node_heartbeat_fresh(node),
        "heartbeat_stale_seconds": HEARTBEAT_STALE_SECONDS,
    }


@router.post("/{node_id}/drain")
def drain_node(
    node_id: str,
    admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
):
    """Mark a node as draining — no new servers will be placed on it."""
    node = db.get(Node, uuid.UUID(node_id))
    if not node:
        raise HTTPException(status_code=404, detail="Node not found")
    if node.status == NodeState.offline:
        raise HTTPException(status_code=400, detail="Cannot drain an offline node")
    node.status = NodeState.draining
    record_audit(db, actor=admin, action="node.drain", resource_type="node",
                 resource_id=str(node.id), request=None)
    db.commit()
    return {"status": "draining", "id": node.id, "server_count": len(node.servers)}


@router.post("/{node_id}/undrain")
def undrain_node(
    node_id: str,
    admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
):
    """Return a draining node to online status (requires fresh heartbeat)."""
    node = db.get(Node, uuid.UUID(node_id))
    if not node:
        raise HTTPException(status_code=404, detail="Node not found")
    if node.status != NodeState.draining:
        raise HTTPException(status_code=400, detail="Node is not draining")
    if not is_node_heartbeat_fresh(node):
        raise HTTPException(status_code=400, detail="Node heartbeat is stale; agent must reconnect first")
    node.status = NodeState.online
    record_audit(db, actor=admin, action="node.undrain", resource_type="node",
                 resource_id=str(node.id), request=None)
    db.commit()
    return {"status": "online", "id": node.id}


@router.delete("/{node_id}")
def delete_node(
    node_id: str,
    admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
):
    node = db.get(Node, uuid.UUID(node_id))
    if not node:
        raise HTTPException(status_code=404, detail="Node not found")
    if node.servers:
        raise HTTPException(status_code=400, detail="Cannot delete node with assigned servers. Drain it first.")
    record_audit(db, actor=admin, action="node.delete", resource_type="node",
                 resource_id=str(node.id), meta={"name": node.name}, request=None)
    db.delete(node)
    db.commit()
    return {"status": "deleted"}


class MigrateUserRequest(BaseModel):
    user_id: uuid.UUID
    source_node_id: uuid.UUID
    target_node_id: uuid.UUID
    verify_health: bool = True


@router.post("/migrate-user")
@v1_router.post("/migrate-user")
def migrate_user(
    payload: MigrateUserRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Zero-headache live upgrade & node migration:
    1. Pre-builds app Docker images on target_node while source_node continues serving.
    2. Maintenance pause (`docker stop`), archives on source, restores on target.
    3. Updates App.node_id in control plane and switches Caddy/Ingress upstream routing.
    4. Verifies HTTP health on target_node, then cleans up containers on source_node.
    """
    _verify_admin_or_internal(request, db)
    from blockhost_backend.services.node_migrator import migrate_user_between_nodes
    try:
        return migrate_user_between_nodes(
            user_id=payload.user_id,
            source_node_id=payload.source_node_id,
            target_node_id=payload.target_node_id,
            db=db,
            verify_health=payload.verify_health,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=501, detail=str(exc))
    except Exception as exc:
        logger.error("Migration failed for user %s: %s", payload.user_id, exc)
        raise HTTPException(status_code=400, detail=str(exc))

