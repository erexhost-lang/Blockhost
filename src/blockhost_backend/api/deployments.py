"""
PaaS Deployments API.
"""
import logging
import json
import os
import re
import tempfile
import uuid
import asyncio
import stat
import tarfile
import zipfile
from datetime import datetime, timezone
from pathlib import PurePosixPath
from typing import List, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, status, BackgroundTasks, Query, WebSocket, WebSocketDisconnect, Request, File, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, computed_field, field_validator, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from blockhost_backend.api.deps import get_current_user, authenticate_ws_user, upload_rate_limit
from blockhost_backend.database.db import get_db
from blockhost_backend.services.audit import record_audit
from blockhost_backend.services.rate_limit import check_cooldown, get_cooldown_remaining
from blockhost_backend.database.schema import (
    AppDeployment, CustomDomain, DomainStatus, DeploymentState, HealthStatus,
    User, Node, NodeState, NodeType, PlanTier, DeploymentKind, SourceType, DeploymentRevision, RevisionTrigger,
    BillingSubscription, BillingSubscriptionStatus, Project, DatabaseInstance, DatabaseEngine,
)
import httpx
from blockhost_backend.config.config_manager import get_settings, resolve_data_path
try:
    from blockhost_backend.services.platform_billing import check_spend_cap, get_entitlements, usage_hard_cap_hit
except ImportError:
    from blockhost_backend.services.plan_limits import check_spend_cap, get_entitlements, usage_hard_cap_hit
from blockhost_backend.services.node_capacity import select_best_node
from blockhost_backend.services.provisioning import provision_resource
from blockhost_backend.services.agent_client import agent_headers, agent_post, agent_base_url, agent_verify_kwargs
from blockhost_backend.services.node_auth import agent_bearer
from blockhost_backend.services.agent_client import agent_ws_url as agent_ws_url_for
from blockhost_backend.services.agent_client import dispatch_task

logger = logging.getLogger(__name__)

MAX_SOURCE_UPLOAD_SIZE = 100 * 1024 * 1024  # matches the agent-side bundle limit
MAX_SOURCE_UNPACKED_SIZE = 500 * 1024 * 1024
MAX_SOURCE_FILES = 10000


def _convert_source_zip_to_tar(zip_path: str, tar_path: str) -> None:
    """Convert a bounded, regular-file-only source ZIP to the agent tar format."""
    with zipfile.ZipFile(zip_path) as archive:
        entries = archive.infolist()
        if len(entries) > MAX_SOURCE_FILES:
            raise ValueError(f"Source archive contains too many entries (max {MAX_SOURCE_FILES})")
        total_size = sum(entry.file_size for entry in entries)
        if total_size > MAX_SOURCE_UNPACKED_SIZE:
            raise ValueError("Uncompressed source archive exceeds the 500MB limit")
        for entry in entries:
            path = PurePosixPath(entry.filename)
            mode = entry.external_attr >> 16
            file_type = stat.S_IFMT(mode)
            if path.is_absolute() or ".." in path.parts or "\\" in entry.filename:
                raise ValueError("Source archive contains an unsafe path")
            if stat.S_ISLNK(mode) or (file_type and file_type not in (stat.S_IFREG, stat.S_IFDIR)):
                raise ValueError("Source archive may contain regular files and directories only")

        with tarfile.open(tar_path, "w:gz") as output:
            for entry in entries:
                name = PurePosixPath(entry.filename).as_posix().rstrip("/")
                if not name:
                    continue
                info = tarfile.TarInfo(name + ("/" if entry.is_dir() else ""))
                info.mtime = entry.date_time[0] if entry.date_time else 0
                if entry.is_dir():
                    info.type = tarfile.DIRTYPE
                    info.mode = 0o755
                    output.addfile(info)
                else:
                    info.size = entry.file_size
                    info.mode = 0o644
                    with archive.open(entry) as source:
                        output.addfile(info, source)

router = APIRouter(prefix="/api/apps", tags=["apps"])
legacy_router = APIRouter(prefix="/api/deployments", tags=["deployments"])

# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class CreateDeploymentRequest(BaseModel):
    name: str = Field(..., max_length=100)
    deployment_kind: DeploymentKind = DeploymentKind.docker_image
    source_type: SourceType = SourceType.docker_image
    
    docker_image: str | None = Field(None, max_length=200)
    github_repo_url: str | None = Field(None, max_length=512)
    github_branch: str = Field("main", max_length=128)
    
    internal_port: int | None = Field(None, ge=1, le=65535)
    ram_limit_mb: int = Field(..., ge=128)
    cpu_limit: float = Field(0.5, ge=0.1)
    storage_limit_mb: int = Field(5120, ge=64)
    
    build_command: str | None = None
    start_command: str | None = None
    install_command: str | None = None
    output_directory: str | None = None
    runtime_version: str | None = None
    health_check_path: str | None = None
    startup_timeout_seconds: int = 120
    project_id: uuid.UUID | None = None
    persistent_storage: bool = False
    env_vars: Dict[str, str] = Field(default_factory=dict)

    @field_validator("env_vars")
    @classmethod
    def validate_initial_env(cls, values: Dict[str, str]) -> Dict[str, str]:
        if len(values) > 100:
            raise ValueError("At most 100 environment variables are allowed")
        total_bytes = 0
        for key, value in values.items():
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
                raise ValueError(f"Invalid environment variable name: {key}")
            if len(value) > 16384:
                raise ValueError(f"Environment variable {key} exceeds 16 KB")
            total_bytes += len(key.encode()) + len(value.encode())
        if total_bytes > 262144:
            raise ValueError("Combined environment variables exceed 256 KB")
        return values

    @model_validator(mode="after")
    def normalize_source(self) -> "CreateDeploymentRequest":
        if self.github_repo_url and self.source_type == SourceType.docker_image and not self.docker_image:
            self.source_type = SourceType.github
        if self.source_type == SourceType.github and not self.github_repo_url:
            raise ValueError("github_repo_url is required for GitHub deployments")
        if self.source_type == SourceType.docker_image and not self.docker_image:
            raise ValueError("docker_image is required for Docker image deployments")
        return self


class DeploymentSettingsUpdate(BaseModel):
    deployment_kind: DeploymentKind | None = None
    persistent_storage: bool | None = None
    storage_limit_mb: int | None = Field(None, ge=64, le=1048576)
    build_command: str | None = Field(None, max_length=255)
    start_command: str | None = Field(None, max_length=255)
    install_command: str | None = Field(None, max_length=255)
    output_directory: str | None = Field(None, max_length=255)
    runtime_version: str | None = Field(None, max_length=64)
    health_check_path: str | None = Field(None, max_length=255)
    github_branch: str | None = Field(None, max_length=128)
    internal_port: int | None = Field(None, ge=1, le=65535)
    startup_timeout_seconds: int | None = Field(None, ge=10, le=900)

class DeploymentOut(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    owner_id: uuid.UUID
    node_id: uuid.UUID | None = None
    node_ip: str | None = None
    project_id: uuid.UUID | None = None
    name: str
    
    deployment_kind: DeploymentKind
    source_type: SourceType
    
    docker_image: str | None = None
    internal_port: int
    ram_limit_mb: int
    cpu_limit: float
    storage_limit_mb: int = 5120
    persistent_storage: bool = False
    state: str
    build_progress: str | None = None
    health_status: str = "unknown"
    restart_count: int = 0
    last_healthy_at: datetime | None = None
    error_message: str | None = None
    container_id: str | None = None
    host_port: int | None = None
    volume_path: str | None = None
    volume_mount_path: str | None = None
    last_network_rx: int | None = None
    github_repo_url: str | None = None
    github_branch: str = "main"
    
    build_command: str | None = None
    start_command: str | None = None
    install_command: str | None = None
    output_directory: str | None = None
    runtime_version: str | None = None
    health_check_path: str | None = None
    startup_timeout_seconds: int = 120

    created_at: datetime
    updated_at: datetime
    
    deploy_webhook_token: str | None = None
    template_id: str | None = None

    @computed_field(return_type=str | None)
    @property
    def default_domain(self) -> str | None:
        import os
        from blockhost_backend.config.config_manager import get_settings
        from blockhost_backend.services.ingress import IngressService
        settings = get_settings()
        base = (settings.public_app_base_domain or os.getenv("PUBLIC_APP_BASE_DOMAIN") or os.getenv("BLOCKHOST_BASE_DOMAIN") or "").strip().strip(".")
        if base and settings.production_mode:
            return IngressService.default_app_domain(str(self.id), base)
        if self.host_port:
            ip = self.node_ip or "127.0.0.1"
            if ip in ("127.0.0.1", "localhost", "0.0.0.0"):
                return f"localhost:{self.host_port}"
            return f"{ip}:{self.host_port}"
        return f"{str(self.id)[:12]}.localhost"

    @computed_field(return_type=str | None)
    @property
    def public_url(self) -> str | None:
        import os
        from blockhost_backend.config.config_manager import get_settings
        from blockhost_backend.services.ingress import IngressService
        settings = get_settings()
        base = (settings.public_app_base_domain or os.getenv("PUBLIC_APP_BASE_DOMAIN") or os.getenv("BLOCKHOST_BASE_DOMAIN") or "").strip().strip(".")
        if base and settings.production_mode:
            dom = IngressService.default_app_domain(str(self.id), base)
            return f"https://{dom}" if dom else None
        if self.host_port:
            ip = self.node_ip or "127.0.0.1"
            if ip in ("127.0.0.1", "localhost", "0.0.0.0"):
                return f"http://localhost:{self.host_port}"
            return f"http://{ip}:{self.host_port}"
        if base and settings.production_mode:
            dom = IngressService.default_app_domain(str(self.id), base)
            return f"https://{dom}" if dom else None
        return None

    @computed_field(return_type=str | None)
    @property
    def webhook_url(self) -> str | None:
        if not self.deploy_webhook_token:
            return None
        from blockhost_backend.config.config_manager import get_settings
        settings = get_settings()
        base = getattr(settings, "api_public_url", None) or (f"https://{settings.public_app_base_domain}" if settings.public_app_base_domain else "http://localhost:8000")
        return f"{base.rstrip('/')}/api/apps/{self.id}/webhook?token={self.deploy_webhook_token}"

    @computed_field(return_type=int)
    @property
    def cooldown_remaining(self) -> int:
        return get_cooldown_remaining(f"rl:deploy:{self.id}")

class RevisionOut(BaseModel):
    model_config = {"from_attributes": True}
    id: uuid.UUID
    image_tag: str | None = None
    commit_sha: str | None = None
    status: DeploymentState
    is_active: bool = False
    trigger: str = "manual"
    error_message: str | None = None
    deployed_at: datetime | None = None
    created_at: datetime

class EnvVarOut(BaseModel):
    key: str
    value: str

class RollbackRequest(BaseModel):
    revision_id: uuid.UUID | None = None

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_SECRET_PATTERNS = re.compile(
    r"(password|secret|token|key|private|credential|auth)",
    re.IGNORECASE,
)

def _mask_value(key: str, value: str) -> str:
    """Mask values that look like credentials, including connection URLs."""
    lowered = key.lower()
    contains_url_credentials = "://" in value and "@" in value.split("://", 1)[-1]
    if _SECRET_PATTERNS.search(key) or lowered.endswith(("_url", "_uri")) or contains_url_credentials:
        if len(value) <= 4:
            return "****"
        return value[:2] + "*" * (len(value) - 4) + value[-2:]
    # Show non-secret values in full
    return value


def _redact_log_text(text: str, env_vars: dict | None) -> str:
    """Remove configured secret values from logs returned through the API."""
    result = str(text)
    for key, value in (env_vars or {}).items():
        if value and len(str(value)) >= 4 and (_SECRET_PATTERNS.search(str(key)) or str(key).lower().endswith(("_url", "_uri"))):
            result = result.replace(str(value), "[REDACTED]")
    return result

def _get_deployment(db: Session, deployment_id: uuid.UUID, user: User) -> AppDeployment:
    dep = db.get(AppDeployment, deployment_id)
    if not dep or dep.owner_id != user.id:
        raise HTTPException(status_code=404, detail="Not Found")
    return dep

def _deactivate_old_revisions(db: Session, deployment_id: uuid.UUID) -> None:
    """Mark all revisions for this deployment as inactive."""
    old_revisions = db.execute(
        select(DeploymentRevision).where(
            DeploymentRevision.deployment_id == deployment_id,
            DeploymentRevision.is_active == True,
        )
    ).scalars().all()
    for rev in old_revisions:
        rev.is_active = False

# ---------------------------------------------------------------------------
# CRUD Routes
# ---------------------------------------------------------------------------

@router.get("", response_model=List[DeploymentOut])
def list_deployments(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    deployments = db.execute(
        select(AppDeployment).where(AppDeployment.owner_id == user.id)
    ).scalars().all()
    if deployments:
        revisions = db.execute(
            select(DeploymentRevision)
            .where(DeploymentRevision.deployment_id.in_([dep.id for dep in deployments]))
            .order_by(DeploymentRevision.created_at.desc())
        ).scalars().all()
        latest = {}
        for revision in revisions:
            latest.setdefault(revision.deployment_id, revision)
        for deployment in deployments:
            revision = latest.get(deployment.id)
            deployment.build_progress = revision.build_logs if revision else None
    return deployments


def resolve_deployment_target(
    user: User,
    requested_ram_mb: int,
    db: Session,
    is_database: bool = False,
) -> Node:
    """Smart deployment router & plan quota enforcement.

    Step A (Check Dedicated VPS first):
      Query Node where owner_user_id == user.id and node_type == "DEDICATED_VPS" and status == "ONLINE".
      If found: Route deployment directly to this user's VPS node! Only check that
      node.allocated_ram_mb + requested_ram_mb <= node.total_ram_mb - 512 (reserve 512MB for OS/Caddy/Agent).
      Allow unlimited apps and databases.

    Step B (Fallback to Shared Pool for Hobby / Sandbox users):
      - If user.plan == "SANDBOX": Enforce max 1 app, requested_ram_mb <= 256, and enable auto_sleep=True.
      - If user.plan == "HOBBY": Enforce max 3 apps, max 1 Managed Postgres DB, and sum(user_apps_ram_mb) + requested_ram_mb <= 1536 (1.5GB total pool).
      - Select the least-loaded ONLINE node where node_type == "SHARED_POOL" and owner_user_id IS NULL.
    """
    user_id = getattr(user, "id", None)

    # Step A (Check Dedicated VPS first)
    if user_id:
        vps_node = db.execute(
            select(Node).where(
                Node.owner_user_id == user_id,
                Node.node_type.in_([NodeType.DEDICATED_VPS, "DEDICATED_VPS"]),
            )
        ).scalars().first()

        if vps_node:
            vps_status = str(getattr(vps_node.status, "value", vps_node.status)).lower()
            if vps_status in ("reclaimable", "node_state.reclaimable"):
                raise HTTPException(
                    status_code=400,
                    detail="Dedicated VPS node is in reclaimable state. It must be wiped and re-registered with a new token before deployments can resume.",
                )
            if vps_status not in ("online", "node_state.online"):
                raise HTTPException(
                    status_code=400,
                    detail=f"Dedicated VPS node is not online (current status: {vps_node.status}).",
                )

            total_ram = vps_node.total_ram_mb if vps_node.total_ram_mb > 0 else 8192
            if vps_node.allocated_ram_mb + requested_ram_mb > total_ram - 512:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        f"Insufficient RAM on dedicated VPS node: {vps_node.allocated_ram_mb}MB allocated + "
                        f"{requested_ram_mb}MB requested exceeds {total_ram - 512}MB available (512MB reserved for OS/Caddy/Agent)."
                    ),
                )
            vps_node._auto_sleep = False
            return vps_node

    # Step B (Fallback to Shared Pool for Hobby / Sandbox users)
    raw_plan = getattr(user, "plan", None) or getattr(user, "plan_tier", "SANDBOX")
    if hasattr(raw_plan, "value"):
        raw_plan = raw_plan.value
    plan_tier = str(raw_plan).upper()

    enable_auto_sleep = False

    if plan_tier in ("SANDBOX", "FREE"):
        if is_database:
            raise HTTPException(
                status_code=403,
                detail="Managed databases require a Hobby or Dedicated plan. Sandbox users cannot deploy databases.",
            )
        app_count = 0
        if user_id:
            app_count = db.execute(
                select(func.count(AppDeployment.id)).where(
                    AppDeployment.owner_id == user_id,
                    AppDeployment.state != DeploymentState.stopped,
                )
            ).scalar() or 0

        if not is_database and app_count >= 1:
            raise HTTPException(
                status_code=402,
                detail="Sandbox plan limit reached (max 1 app). Upgrade to Hobby ($7) or Professional ($19).",
            )
        if requested_ram_mb > 256:
            raise HTTPException(
                status_code=400,
                detail=f"Sandbox plan allows maximum 256MB RAM per app (requested {requested_ram_mb}MB).",
            )
        enable_auto_sleep = True

    elif plan_tier == "HOBBY":
        app_count = 0
        if user_id:
            app_count = db.execute(
                select(func.count(AppDeployment.id)).where(
                    AppDeployment.owner_id == user_id,
                    AppDeployment.state != DeploymentState.stopped,
                )
            ).scalar() or 0

        if not is_database and app_count >= 3:
            raise HTTPException(
                status_code=402,
                detail="Hobby plan limit reached (max 3 apps). Upgrade to Professional ($19).",
            )

        if is_database and user_id:
            pg_count = db.execute(
                select(func.count(DatabaseInstance.id))
                .join(Project, DatabaseInstance.project_id == Project.id)
                .where(
                    Project.owner_id == user_id,
                    DatabaseInstance.engine == DatabaseEngine.postgresql,
                )
            ).scalar() or 0
            if pg_count >= 1:
                raise HTTPException(
                    status_code=402,
                    detail="Hobby plan allows maximum 1 Managed Postgres DB. Upgrade to Professional.",
                )

        user_apps_ram = 0
        if user_id:
            user_apps_ram = db.execute(
                select(func.coalesce(func.sum(AppDeployment.ram_limit_mb), 0)).where(
                    AppDeployment.owner_id == user_id,
                    AppDeployment.state.in_([DeploymentState.running, DeploymentState.building, DeploymentState.created]),
                )
            ).scalar() or 0

        if user_apps_ram + requested_ram_mb > 1536:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Hobby plan RAM quota exceeded: currently using {user_apps_ram}MB + requested {requested_ram_mb}MB "
                    f"exceeds 1536MB total pool limit. Upgrade to Professional."
                ),
            )

    # Select least-loaded ONLINE node where node_type == SHARED_POOL and owner_user_id IS NULL
    candidate_nodes = db.execute(
        select(Node).where(
            Node.status == NodeState.online,
            Node.node_type == NodeType.SHARED_POOL,
            Node.owner_user_id.is_(None),
        ).order_by(Node.allocated_ram_mb.asc(), Node.used_ram_mb.asc())
    ).scalars().all()
    candidate_nodes = [
        n for n in candidate_nodes
        if str(getattr(n.status, "value", n.status)).lower() in ("online", "node_state.online")
    ]
    candidate_nodes.sort(
        key=lambda n: (getattr(n, "allocated_ram_mb", 0) or 0, getattr(n, "used_ram_mb", 0) or 0)
    )

    best_node = None
    for n in candidate_nodes:
        if n.total_ram_mb > 0 and (n.allocated_ram_mb + requested_ram_mb > n.total_ram_mb - 512):
            continue
        best_node = n
        break

    if not best_node:
        if candidate_nodes:
            raise HTTPException(
                status_code=503,
                detail=(
                    "All online shared workers are at their safe RAM limit. "
                    "Try a smaller instance or ask an administrator to add capacity."
                ),
            )
        raise HTTPException(
            status_code=503,
            detail=(
                "No online shared worker is configured. An administrator must "
                "register and start a shared BlockHost node agent before apps can deploy."
            ),
        )

    best_node._auto_sleep = enable_auto_sleep
    return best_node


def existing_project_node(db: Session, project_id: uuid.UUID) -> Node | None:
    """Return the single node already backing a project's apps or databases."""
    app_node_ids = db.execute(
        select(AppDeployment.node_id).where(
            AppDeployment.project_id == project_id,
            AppDeployment.node_id.is_not(None),
            AppDeployment.state.notin_([DeploymentState.stopped, DeploymentState.error]),
        )
    ).scalars().all()
    db_node_ids = db.execute(
        select(DatabaseInstance.node_id).where(
            DatabaseInstance.project_id == project_id,
            DatabaseInstance.node_id.is_not(None),
            DatabaseInstance.state.notin_([DeploymentState.stopped, DeploymentState.error]),
        )
    ).scalars().all()
    node_ids = set(app_node_ids + db_node_ids)
    if len(node_ids) > 1:
        raise HTTPException(
            status_code=409,
            detail="This project already has resources on multiple nodes. Move them to one node before attaching more resources.",
        )
    return db.get(Node, next(iter(node_ids))) if node_ids else None


def ensure_node_capacity(node: Node, requested_ram_mb: int) -> None:
    status_value = str(getattr(node.status, "value", node.status)).lower()
    if status_value not in ("online", "node_state.online"):
        raise HTTPException(status_code=409, detail="The project's assigned node is unavailable.")
    total_ram = node.total_ram_mb if node.total_ram_mb > 0 else 8192
    if node.allocated_ram_mb + requested_ram_mb > total_ram - 512:
        raise HTTPException(status_code=409, detail="The project's assigned node has insufficient capacity for this resource.")


@router.post("", response_model=DeploymentOut, status_code=status.HTTP_201_CREATED)
def create_deployment(
    payload: CreateDeploymentRequest,
    background_tasks: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.project_id is not None:
        project = db.get(Project, payload.project_id)
        if not project or project.owner_id != user.id:
            raise HTTPException(status_code=404, detail="Project not found")

    # Billing gate — plan entitlements decide (Hobby = free default, Pro = platform sub).
    # REQUIRE_BILLING_FOR_APPS=false (local dev) bypasses plans and applies a flat cap.
    settings = get_settings()
    owned_apps = db.execute(
        select(func.count()).select_from(AppDeployment).where(AppDeployment.owner_id == user.id)
    ).scalar_one()
    if settings.require_billing_for_apps:
        ent = get_entitlements(db, user.id)
        max_apps = int(ent["max_apps"])
        if max_apps >= 0 and owned_apps >= max_apps:
            raise HTTPException(
                status_code=402,
                detail=f"Your plan allows {max_apps} app(s). Upgrade to Pro for 25 apps.",
            )
        max_ram = int(ent["max_ram_mb_per_app"])
        if payload.ram_limit_mb > max_ram:
            raise HTTPException(
                status_code=402,
                detail=f"Your plan allows up to {max_ram} MB RAM per app (requested {payload.ram_limit_mb}). Upgrade to Pro for 4 GB.",
            )
        max_cpu = float(ent["max_cpu_per_app"])
        if payload.cpu_limit > max_cpu:
            raise HTTPException(
                status_code=402,
                detail=f"Your plan allows up to {max_cpu} vCPU per app (requested {payload.cpu_limit}). Upgrade to Pro for 2 vCPU.",
            )
        max_storage = int(ent.get("max_storage_mb_per_app", 5120))
        if payload.deployment_kind == DeploymentKind.studio_web and payload.storage_limit_mb > max_storage and max_storage >= 64:
            payload.storage_limit_mb = max_storage
        elif payload.storage_limit_mb > max_storage:
            raise HTTPException(
                status_code=402,
                detail=f"Your plan allows up to {max_storage} MB storage per app (requested {payload.storage_limit_mb}).",
            )
        cap_reason = usage_hard_cap_hit(db, user.id) or check_spend_cap(db, user.id)
        if cap_reason:
            raise HTTPException(status_code=402, detail=cap_reason)
    elif owned_apps >= settings.max_apps_per_user:
        raise HTTPException(
            status_code=402,
            detail=f"App limit reached ({settings.max_apps_per_user}). Enable billing or raise MAX_APPS_PER_USER.",
        )

    node = resolve_deployment_target(user, payload.ram_limit_mb, db)
    if payload.project_id:
        colocated = existing_project_node(db, payload.project_id)
        if colocated:
            ensure_node_capacity(colocated, payload.ram_limit_mb)
            node = colocated
    node.allocated_ram_mb += payload.ram_limit_mb
    is_auto_sleep = getattr(node, "_auto_sleep", False) or (getattr(user, "plan", "") == "SANDBOX")

    dep_id = uuid.uuid4()
    
    resolved_image = payload.docker_image
    if payload.source_type == SourceType.github:
        resolved_image = f"blockhost-build-{dep_id}"
    elif payload.source_type == SourceType.upload:
        resolved_image = payload.docker_image or f"blockhost-upload-{dep_id}"
    if not resolved_image:
        resolved_image = f"blockhost-pending-{dep_id}"

    # Default framework settings
    build_cmd = payload.build_command
    start_cmd = payload.start_command
    install_cmd = payload.install_command
    port = payload.internal_port
    
    if payload.deployment_kind == DeploymentKind.nextjs:
        if not build_cmd: build_cmd = "npm run build"
        if not install_cmd: install_cmd = "npm install"
        if not start_cmd: start_cmd = "npm start"
        if not port: port = 3000
    elif payload.deployment_kind == DeploymentKind.fastapi:
        if not start_cmd: start_cmd = "uvicorn main:app --host 0.0.0.0 --port $PORT"
        if not port: port = 8000
    elif payload.deployment_kind == DeploymentKind.xania:
        if not start_cmd: start_cmd = "uvicorn main:app --host 0.0.0.0 --port $PORT"
        if not install_cmd: install_cmd = "pip install --no-cache-dir xania uvicorn"
        if not port: port = 8000
    elif payload.deployment_kind == DeploymentKind.static_site:
        if not port: port = 80
    elif payload.deployment_kind == DeploymentKind.studio_web:
        # Fixed, platform-managed build/runtime; don't accept caller shell commands.
        build_cmd = install_cmd = start_cmd = None
        if not port: port = 8000
        
    if not port:
        port = 8080 # default fallback

    dep = AppDeployment(
        id=dep_id,
        owner_id=user.id,
        node_id=node.id,
        project_id=payload.project_id,
        name=payload.name,
        deployment_kind=payload.deployment_kind,
        source_type=payload.source_type,
        docker_image=resolved_image,
        internal_port=port,
        ram_limit_mb=payload.ram_limit_mb,
        cpu_limit=payload.cpu_limit,
        storage_limit_mb=payload.storage_limit_mb,
        state=DeploymentState.created,
        volume_path=f"/opt/blockhost/agent_storage/deployments/{dep_id}",
        volume_mount_path="/data" if payload.persistent_storage else None,
        github_repo_url=payload.github_repo_url,
        github_branch=payload.github_branch,
        build_command=build_cmd,
        start_command=start_cmd,
        install_command=install_cmd,
        output_directory=payload.output_directory,
        runtime_version=payload.runtime_version,
        health_check_path=payload.health_check_path,
        startup_timeout_seconds=payload.startup_timeout_seconds,
        env_vars=payload.env_vars,
        auto_sleep=is_auto_sleep,
        deploy_webhook_token=uuid.uuid4().hex
    )
    db.add(dep)
    
    revision = DeploymentRevision(
        deployment_id=dep_id,
        status=DeploymentState.created,
        is_active=True,
        trigger=RevisionTrigger.manual,
    )
    db.add(revision)
    
    db.commit()
    db.refresh(dep)

    # Upload-source deployments are provisioned by POST /{id}/deploy only after
    # the source bundle has been uploaded; provisioning now would start a
    # nonexistent image. GitHub/image sources still provision immediately.
    if payload.source_type != SourceType.upload:
        dispatch_task("blockhost_backend.worker.tasks.provision_resource", "app_deployment", str(dep.id))

    return dep

@router.get("/{deployment_id}", response_model=DeploymentOut)
def get_deployment(
    deployment_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    deployment = _get_deployment(db, deployment_id, user)
    revision = db.execute(
        select(DeploymentRevision)
        .where(DeploymentRevision.deployment_id == deployment.id)
        .order_by(DeploymentRevision.created_at.desc())
    ).scalars().first()
    deployment.build_progress = revision.build_logs if revision else None
    return deployment


@router.post("/{deployment_id}/source")
async def upload_deployment_source(
    deployment_id: uuid.UUID,
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(upload_rate_limit()),
):
    """Receive a bounded .zip or .tar.gz source bundle for upload deployments.

    Clients (Trivia studio, CI) bundle the workspace and post it here before
    calling POST /{id}/deploy; provisioning then forwards the bundle to the
    node agent, which extracts it and builds the image.
    """
    dep = _get_deployment(db, deployment_id, user)
    if dep.source_type != SourceType.upload:
        raise HTTPException(status_code=409, detail="Source archives can only be uploaded to upload-source deployments")
    filename = file.filename or ""
    lower_filename = filename.lower()
    is_zip = lower_filename.endswith(".zip")
    if not (is_zip or lower_filename.endswith((".tar.gz", ".tgz"))):
        raise HTTPException(status_code=415, detail="Upload a .zip, .tar.gz, or .tgz source archive")

    uploads_dir = resolve_data_path(get_settings().source_uploads_dir)
    uploads_dir.mkdir(parents=True, exist_ok=True)

    final_path = uploads_dir / f"{dep.id}.tar.gz"
    total_size = 0
    tmp_fd, tmp_name = tempfile.mkstemp(prefix=f"source-{dep.id}-", suffix=".zip" if is_zip else ".tar.gz", dir=str(uploads_dir))
    os.close(tmp_fd)
    try:
        with open(tmp_name, "wb") as buffer:
            while chunk := await file.read(1024 * 1024):
                total_size += len(chunk)
                if total_size > MAX_SOURCE_UPLOAD_SIZE:
                    raise HTTPException(
                        status_code=413,
                        detail=f"Source bundle too large (max {MAX_SOURCE_UPLOAD_SIZE // 1024 // 1024}MB)",
                    )
                buffer.write(chunk)
        if is_zip:
            converted_path = f"{tmp_name}.tar.gz"
            try:
                await asyncio.to_thread(_convert_source_zip_to_tar, tmp_name, converted_path)
            except (zipfile.BadZipFile, ValueError) as exc:
                raise HTTPException(status_code=400, detail=f"Invalid source archive: {exc}") from exc
            os.replace(converted_path, final_path)
            os.unlink(tmp_name)
        else:
            os.replace(tmp_name, final_path)
    except HTTPException:
        os.unlink(tmp_name)
        if is_zip:
            try:
                os.unlink(f"{tmp_name}.tar.gz")
            except OSError:
                pass
        raise
    except Exception as exc:
        os.unlink(tmp_name)
        if is_zip:
            try:
                os.unlink(f"{tmp_name}.tar.gz")
            except OSError:
                pass
        raise HTTPException(status_code=500, detail=f"Failed to store source bundle: {exc}")

    # Provisioning keys off this tag to send the bundle to the agent for build.
    dep.docker_image = f"blockhost-build-{dep.id}"
    db.commit()

    logger.info("Stored source bundle for deployment %s (%d bytes) from %s", dep.id, total_size, filename)
    return {
        "status": "uploaded",
        "deployment_id": str(dep.id),
        "size_bytes": total_size,
        "docker_image": dep.docker_image,
        "state": dep.state.value if hasattr(dep.state, "value") else dep.state,
    }


@router.patch("/{deployment_id}", response_model=DeploymentOut)
def update_deployment(
    deployment_id: uuid.UUID,
    payload: CreateDeploymentRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    dep = _get_deployment(db, deployment_id, user)
    settings = get_settings()
    if settings.require_billing_for_apps:
        ent = get_entitlements(db, user.id)
        max_ram = int(ent["max_ram_mb_per_app"])
        if payload.ram_limit_mb is not None and payload.ram_limit_mb > max_ram:
            raise HTTPException(
                status_code=402,
                detail=f"Your plan allows up to {max_ram} MB RAM per app (requested {payload.ram_limit_mb}). Upgrade to Pro for 4 GB.",
            )
        max_cpu = float(ent["max_cpu_per_app"])
        if payload.cpu_limit is not None and payload.cpu_limit > max_cpu:
            raise HTTPException(
                status_code=402,
                detail=f"Your plan allows up to {max_cpu} vCPU per app (requested {payload.cpu_limit}). Upgrade to Pro for 2 vCPU.",
            )
    # Update mutable fields
    for field in ("name", "build_command", "start_command", "install_command",
                  "output_directory", "runtime_version", "health_check_path",
                  "internal_port", "ram_limit_mb", "cpu_limit", "github_branch",
                  "startup_timeout_seconds"):
        val = getattr(payload, field, None)
        if val is not None:
            setattr(dep, field, val)
    db.commit()
    db.refresh(dep)
    return dep


@router.patch("/{deployment_id}/settings", response_model=DeploymentOut)
def update_deployment_settings(
    deployment_id: uuid.UUID,
    payload: DeploymentSettingsUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    dep = _get_deployment(db, deployment_id, user)
    if dep.state == DeploymentState.building:
        raise HTTPException(status_code=409, detail="Wait for the current deployment to finish before changing settings")
    if payload.storage_limit_mb is not None and get_settings().require_billing_for_apps:
        ent = get_entitlements(db, user.id)
        max_storage = int(ent.get("max_storage_mb_per_app", 5120))
        if (dep.deployment_kind == DeploymentKind.studio_web or payload.deployment_kind == DeploymentKind.studio_web) and payload.storage_limit_mb > max_storage and max_storage >= 64:
            payload.storage_limit_mb = max_storage
        elif payload.storage_limit_mb > max_storage:
            raise HTTPException(status_code=402, detail=f"Your plan allows up to {max_storage} MB storage per app")
    for field in payload.model_fields_set:
        if field == "persistent_storage":
            dep.volume_mount_path = "/data" if payload.persistent_storage else None
        else:
            setattr(dep, field, getattr(payload, field))
    db.commit()
    db.refresh(dep)
    return dep


# ---------------------------------------------------------------------------
# Deploy / Stop / Rollback
# ---------------------------------------------------------------------------

@router.post("/{deployment_id}/deploy", response_model=DeploymentOut)
@router.post("/{deployment_id}/restart", response_model=DeploymentOut)
def restart_deployment(
    deployment_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    dep = _get_deployment(db, deployment_id, user)
    if dep.state == DeploymentState.building:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A deployment is already in progress for this application. Please wait for it to finish.",
        )

    settings = get_settings()
    if settings.require_billing_for_apps:
        cap_reason = usage_hard_cap_hit(db, user.id) or check_spend_cap(db, user.id)
        if cap_reason:
            raise HTTPException(status_code=402, detail=cap_reason)
    check_cooldown(f"rl:deploy:{dep.id}", cooldown_seconds=settings.rate_limit_deploy_cooldown_seconds)

    dep.state = DeploymentState.building

    _deactivate_old_revisions(db, dep.id)
    revision = DeploymentRevision(
        deployment_id=dep.id,
        status=DeploymentState.building,
        is_active=True,
        trigger=RevisionTrigger.manual,
        env_snapshot=dict(dep.env_vars) if dep.env_vars else None,
    )
    db.add(revision)
    db.commit()

    if not dep.node_id:
        node = resolve_deployment_target(user, dep.ram_limit_mb, db)
        dep.node_id = node.id
        node.allocated_ram_mb += dep.ram_limit_mb
        db.commit()

    # Provision in the background so deploy clients (Trivia studio, Tiaga) get an
    # immediate response with state=building and can poll GET /{id} for progress.
    dispatch_task("blockhost_backend.worker.tasks.provision_resource", "app_deployment", str(dep.id))
    db.refresh(dep)
    return dep

@router.post("/{deployment_id}/stop", response_model=DeploymentOut)
def stop_deployment(
    deployment_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    dep = _get_deployment(db, deployment_id, user)
    settings = get_settings()
    dep.state = DeploymentState.stopped
    db.commit()
    if dep.node_id:
        try:
            node = db.get(Node, dep.node_id)
            if node and node.ip_address:
                agent_url = f"{agent_base_url(node)}/agent/deployments/{dep.id}/stop"
                httpx.post(agent_url, headers=agent_headers(node), timeout=10.0, trust_env=False, **agent_verify_kwargs())
        except Exception as e:
            logger.error("Failed to stop deployment %s: %s", dep.id, e)
    # Unregister default app domain route from Caddy
    from blockhost_backend.services.ingress import IngressService, ingress_service
    import asyncio
    default_dom = IngressService.default_app_domain(str(dep.id), settings.public_app_base_domain)
    if default_dom:
        try:
            asyncio.run(ingress_service.unregister_route(default_dom))
        except Exception as e:
            logger.warning("Failed to unregister default domain %s on stop: %s", default_dom, e)
    dep.state = DeploymentState.suspended
    db.commit()
    db.refresh(dep)
    return dep

@router.post("/{deployment_id}/rollback", response_model=DeploymentOut)
def rollback_deployment(
    deployment_id: uuid.UUID,
    payload: RollbackRequest = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    dep = _get_deployment(db, deployment_id, user)
    if dep.state == DeploymentState.building:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A deployment is already in progress for this application. Please wait for it to finish.",
        )

    settings = get_settings()
    if settings.require_billing_for_apps:
        cap_reason = usage_hard_cap_hit(db, user.id) or check_spend_cap(db, user.id)
        if cap_reason:
            raise HTTPException(status_code=402, detail=cap_reason)
    
    target_revision = None
    if payload and payload.revision_id:
        # Rollback to a specific revision
        target_revision = db.get(DeploymentRevision, payload.revision_id)
        if not target_revision or target_revision.deployment_id != dep.id:
            raise HTTPException(status_code=404, detail="Revision not found")
        if not target_revision.image_tag:
            raise HTTPException(status_code=400, detail="Revision has no image tag to roll back to")
    else:
        # Rollback to the last successful revision that is not the current active one
        revisions = db.execute(
            select(DeploymentRevision).where(
                DeploymentRevision.deployment_id == dep.id,
                DeploymentRevision.status == DeploymentState.running,
                DeploymentRevision.is_active == False,
                DeploymentRevision.image_tag.isnot(None),
            ).order_by(DeploymentRevision.created_at.desc())
        ).scalars().all()
        if not revisions:
            raise HTTPException(status_code=400, detail="No previous successful revision to roll back to")
        target_revision = revisions[0]

    # Set the deployment image to the target revision's image
    dep.docker_image = target_revision.image_tag
    dep.state = DeploymentState.building
    
    # Restore env vars from snapshot if available
    if target_revision.env_snapshot:
        dep.env_vars = target_revision.env_snapshot
    
    _deactivate_old_revisions(db, dep.id)
    new_revision = DeploymentRevision(
        deployment_id=dep.id,
        image_tag=target_revision.image_tag,
        status=DeploymentState.building,
        is_active=True,
        trigger=RevisionTrigger.rollback,
        env_snapshot=dict(dep.env_vars) if dep.env_vars else None,
    )
    db.add(new_revision)
    db.commit()

    provision_resource("app_deployment", str(dep.id))
    db.refresh(dep)
    return dep

# ---------------------------------------------------------------------------
# Complete Delete Flow
# ---------------------------------------------------------------------------

@router.delete("/{deployment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_deployment(
    deployment_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    dep = _get_deployment(db, deployment_id, user)
    settings = get_settings()

    if dep.node_id is None and dep.state in (DeploymentState.running, DeploymentState.building):
        raise HTTPException(status_code=409, detail="The active deployment has no assigned node; its container cannot be safely removed")
    
    # 1. Stop and remove the container on the agent before deleting its record.
    if dep.node_id:
        node = db.get(Node, dep.node_id)
        if not node or not node.ip_address:
            raise HTTPException(status_code=502, detail="Deployment node is unavailable; the app was not deleted")
        try:
            response = agent_post(node, f"/agent/deployments/{dep.id}/stop", timeout=40.0)
            response.raise_for_status()
            volume_response = agent_post(node, f"/agent/deployments/{dep.id}/delete-volume", timeout=30.0)
            volume_response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            logger.exception("Agent rejected deletion for deployment %s", dep.id)
            raise HTTPException(status_code=502, detail="The node could not confirm app cleanup; the app record was kept") from exc
        except httpx.RequestError as exc:
            logger.exception("Agent unreachable while deleting deployment %s", dep.id)
            raise HTTPException(status_code=502, detail="Could not reach the deployment node; the app record was kept") from exc

    # 2. Unregister default domain and all custom domains from Caddy
    from blockhost_backend.services.ingress import IngressService, ingress_service
    import asyncio
    default_dom = IngressService.default_app_domain(str(dep.id), settings.public_app_base_domain)
    if default_dom:
        try:
            asyncio.run(ingress_service.unregister_route(default_dom))
        except Exception as e:
            logger.warning("Failed to unregister default domain %s: %s", default_dom, e)
    domains = db.execute(
        select(CustomDomain).where(CustomDomain.deployment_id == dep.id)
    ).scalars().all()
    for d in domains:
        try:
            asyncio.run(ingress_service.unregister_route(d.domain))
        except Exception as e:
            logger.warning("Failed to unregister domain %s: %s", d.domain, e)

    # 3. Cancel any billing subscriptions linked to this resource
    if BillingSubscription is not None:
        try:
            subs = db.execute(
                select(BillingSubscription).where(
                    BillingSubscription.resource_type == "app_deployment",
                    BillingSubscription.resource_id == dep.id,
                )
            ).scalars().all()
            for sub in subs:
                sub.status = BillingSubscriptionStatus.cancelled
        except Exception as e:
            logger.warning("Failed to cancel billing for deployment %s: %s", dep.id, e)

    # 4. Clean up archived source bundles
    try:
        source_uploads_dir = resolve_data_path(settings.source_uploads_dir)
        for old_archive in source_uploads_dir.glob(f"{dep.id}*.tar.gz"):
            old_archive.unlink(missing_ok=True)
    except Exception as e:
        logger.warning("Failed to clean up source uploads for deployment %s: %s", dep.id, e)

    # 5. Delete all revisions, domains, and the deployment itself (cascade handles revisions + domains)
    record_audit(db, actor=user, action="deployment.delete", resource_type="app_deployment",
                 resource_id=str(dep.id), meta={"name": dep.name}, request=None)
    db.delete(dep)
    db.commit()
    return None

# ---------------------------------------------------------------------------
# Revisions & Deploy History
# ---------------------------------------------------------------------------

@router.get("/{deployment_id}/revisions", response_model=List[RevisionOut])
def get_revisions(
    deployment_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    dep = _get_deployment(db, deployment_id, user)
    revisions = db.execute(
        select(DeploymentRevision).where(
            DeploymentRevision.deployment_id == dep.id
        ).order_by(DeploymentRevision.created_at.desc())
    ).scalars().all()
    return revisions

# ---------------------------------------------------------------------------
# Environment Variables (Encrypted + Masked)
# ---------------------------------------------------------------------------

@router.get("/{deployment_id}/env")
def get_env_vars(
    deployment_id: uuid.UUID,
    request: Request,
    reveal: bool = Query(False, description="Explicitly reveal values; audited"),
    decrypt: bool = Query(False, description="Backward-compatible explicit reveal; audited"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    dep = _get_deployment(db, deployment_id, user)
    env = dep.env_vars or {}
    if reveal or decrypt:
        record_audit(
            db, actor=user, action="deployment.env.reveal", resource_type="app_deployment",
            resource_id=str(dep.id), meta={"keys": sorted(env.keys()), "via": "legacy_get"}, request=request,
        )
        db.commit()
        return JSONResponse({"env_vars": env}, headers={"Cache-Control": "no-store"})
    # Ordinary reads never disclose environment values.
    masked = {k: _mask_value(k, v) for k, v in env.items()}
    return JSONResponse({"env_vars": masked}, headers={"Cache-Control": "no-store"})


@router.post("/{deployment_id}/env/reveal")
def reveal_env_vars(
    deployment_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Explicit owner-initiated reveal, recorded in the security audit trail."""
    dep = _get_deployment(db, deployment_id, user)
    record_audit(
        db, actor=user, action="deployment.env.reveal", resource_type="app_deployment",
        resource_id=str(dep.id), meta={"keys": sorted((dep.env_vars or {}).keys())}, request=request,
    )
    db.commit()
    return JSONResponse({"env_vars": dep.env_vars or {}}, headers={"Cache-Control": "no-store"})

@router.put("/{deployment_id}/env")
def update_env_vars(
    deployment_id: uuid.UUID,
    env_vars: Dict[str, str],
    background_tasks: BackgroundTasks,
    redeploy: bool = True,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    dep = _get_deployment(db, deployment_id, user)
    settings = get_settings()
    if settings.require_billing_for_apps:
        cap_reason = usage_hard_cap_hit(db, user.id) or check_spend_cap(db, user.id)
        if cap_reason:
            raise HTTPException(status_code=402, detail=cap_reason)
    
    old_env = dep.env_vars or {}
    dep.env_vars = env_vars
    
    # Auto-redeploy when env vars change (like Render/Railway)
    if redeploy and old_env != env_vars and dep.state == DeploymentState.running and dep.node_id:
        dep.state = DeploymentState.building
        _deactivate_old_revisions(db, dep.id)
        revision = DeploymentRevision(
            deployment_id=dep.id,
            image_tag=dep.docker_image,
            status=DeploymentState.building,
            is_active=True,
            trigger=RevisionTrigger.env_change,
            env_snapshot=dict(env_vars),
        )
        db.add(revision)
        db.commit()
        dispatch_task("blockhost_backend.worker.tasks.provision_resource", "app_deployment", str(dep.id))
    else:
        db.commit()
    
    return {
        "keys": sorted(env_vars),
        "env_vars": {key: _mask_value(key, value) for key, value in env_vars.items()},
        "redeploying": dep.state == DeploymentState.building,
    }


@router.patch("/{deployment_id}/env")
def merge_env_vars(
    deployment_id: uuid.UUID,
    env_vars: Dict[str, str],
    background_tasks: BackgroundTasks,
    redeploy: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Merge selected environment keys without reading existing secret values."""
    if len(env_vars) > 100 or any(not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", k) for k in env_vars):
        raise HTTPException(status_code=400, detail="Invalid environment variable set")
    if any(not isinstance(v, str) or len(v) > 16384 for v in env_vars.values()):
        raise HTTPException(status_code=400, detail="Environment variable value exceeds 16 KB")
    dep = _get_deployment(db, deployment_id, user)
    if get_settings().require_billing_for_apps:
        cap_reason = usage_hard_cap_hit(db, user.id) or check_spend_cap(db, user.id)
        if cap_reason:
            raise HTTPException(status_code=402, detail=cap_reason)
    merged = {**(dep.env_vars or {}), **env_vars}
    if sum(len(k.encode()) + len(v.encode()) for k, v in merged.items()) > 262144:
        raise HTTPException(status_code=400, detail="Combined environment variables exceed 256 KB")
    changed = merged != (dep.env_vars or {})
    dep.env_vars = merged
    if redeploy and changed and dep.state == DeploymentState.running and dep.node_id:
        dep.state = DeploymentState.building
        _deactivate_old_revisions(db, dep.id)
        db.add(DeploymentRevision(
            deployment_id=dep.id, image_tag=dep.docker_image,
            status=DeploymentState.building, is_active=True,
            trigger=RevisionTrigger.env_change, env_snapshot=dict(merged),
        ))
        db.commit()
        dispatch_task("blockhost_backend.worker.tasks.provision_resource", "app_deployment", str(dep.id))
    else:
        db.commit()
    return {"keys": sorted(merged), "env_vars": {key: _mask_value(key, value) for key, value in merged.items()}, "redeploying": dep.state == DeploymentState.building}

@router.delete("/{deployment_id}/env/{key}")
def delete_env_var(
    deployment_id: uuid.UUID,
    key: str,
    background_tasks: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    dep = _get_deployment(db, deployment_id, user)
    env = dict(dep.env_vars or {})
    if key not in env:
        raise HTTPException(status_code=404, detail=f"Env var '{key}' not found")
    del env[key]
    dep.env_vars = env
    
    if dep.state == DeploymentState.running and dep.node_id:
        dep.state = DeploymentState.building
        _deactivate_old_revisions(db, dep.id)
        revision = DeploymentRevision(
            deployment_id=dep.id,
            image_tag=dep.docker_image,
            status=DeploymentState.building,
            is_active=True,
            trigger=RevisionTrigger.env_change,
            env_snapshot=dict(env),
        )
        db.add(revision)
        db.commit()
        dispatch_task("blockhost_backend.worker.tasks.provision_resource", "app_deployment", str(dep.id))
    else:
        db.commit()
    
    return {"status": "deleted", "key": key}

# ---------------------------------------------------------------------------
# Logs (Build / Runtime / Crash)
# ---------------------------------------------------------------------------

@router.get("/{deployment_id}/logs")
def get_deployment_logs(
    deployment_id: uuid.UUID,
    type: str = Query("runtime", description="Log type: runtime, build, or crash"),
    tail: int = Query(100, ge=1, le=5000),
    revision_id: uuid.UUID | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    dep = _get_deployment(db, deployment_id, user)
    
    if type == "build":
        # Return build logs from the latest (or specified) revision
        if revision_id:
            rev = db.get(DeploymentRevision, revision_id)
            if not rev or rev.deployment_id != dep.id:
                raise HTTPException(status_code=404, detail="Revision not found")
        else:
            rev = db.execute(
                select(DeploymentRevision).where(
                    DeploymentRevision.deployment_id == dep.id
                ).order_by(DeploymentRevision.created_at.desc())
            ).scalars().first()
        if not rev or not rev.build_logs:
            return {"lines": [], "type": "build"}
        lines = rev.build_logs.splitlines()[-tail:]
        return {"lines": lines, "type": "build"}
    
    if type == "crash":
        # Return logs from the most recent failed revision
        rev = db.execute(
            select(DeploymentRevision).where(
                DeploymentRevision.deployment_id == dep.id,
                DeploymentRevision.status.in_([DeploymentState.error, DeploymentState.crash_loop]),
            ).order_by(DeploymentRevision.created_at.desc())
        ).scalars().first()
        if not rev:
            return {"lines": [], "type": "crash"}
        logs = rev.build_logs or rev.runtime_logs or rev.error_message or ""
        lines = logs.splitlines()[-tail:]
        return {"lines": lines, "type": "crash"}

    # type == "runtime": fetch live logs from agent
    if not dep.node_id:
        return {"lines": [], "type": "runtime"}

    node = db.get(Node, dep.node_id)
    if not node or not node.ip_address:
        return {"lines": [], "type": "runtime"}

    try:
        settings = get_settings()
        agent_url = f"{agent_base_url(node)}/agent/deployments/{dep.id}/logs?type={type}&tail={tail}"
        response = httpx.get(agent_url, headers=agent_headers(node), timeout=5.0, trust_env=False, **agent_verify_kwargs())
        response.raise_for_status()
        data = response.json()
        # Normalize response format
        if isinstance(data, dict) and isinstance(data.get("lines"), list):
            return {"lines": [_redact_log_text(line, dep.env_vars) for line in data["lines"]], "type": "runtime"}
        if isinstance(data, list):
            return {"lines": [_redact_log_text(line, dep.env_vars) for line in data], "type": "runtime"}
        return {"lines": [], "type": "runtime"}
    except Exception as e:
        logger.warning("Failed to fetch logs for deployment %s: %s", dep.id, e)
        return {"lines": [], "type": "runtime", "error": str(e)}

@router.websocket("/{deployment_id}/logs/ws")
@legacy_router.websocket("/{deployment_id}/logs/ws")
async def ws_deployment_logs_proxy(
    websocket: WebSocket,
    deployment_id: str,
    token: str | None = None,
    db: Session = Depends(get_db),
):
    user = authenticate_ws_user(token=token, db=db)
    if user is None:
        await websocket.close(code=4001, reason="Authentication failed")
        return

    try:
        dep_uuid = uuid.UUID(deployment_id)
    except ValueError:
        await websocket.close(code=4004, reason="Invalid deployment ID")
        return

    dep = db.get(AppDeployment, dep_uuid)
    if not dep or dep.owner_id != user.id:
        await websocket.close(code=4003, reason="Not authorized")
        return

    if not dep.node_id:
        await websocket.close(code=4000, reason="Deployment is not assigned to a node")
        return

    node = db.get(Node, dep.node_id)
    if not node or not node.ip_address:
        await websocket.close(code=4000, reason="Node is offline or missing IP")
        return

    await websocket.accept()
    settings = get_settings()

    agent_ws_url = agent_ws_url_for(node, f"/agent/deployments/{dep.id}/logs/ws") + f"?token={agent_bearer(node)}"

    import websockets
    try:
        async with websockets.connect(agent_ws_url, ping_interval=20, ping_timeout=20) as agent_ws:
            import asyncio
            async def forward_from_agent():
                try:
                    async for message in agent_ws:
                        try:
                            payload = json.loads(message)
                            for field in ("line", "logs"):
                                value = payload.get(field) if isinstance(payload, dict) else None
                                if isinstance(value, str):
                                    payload[field] = _redact_log_text(value, dep.env_vars)
                                elif isinstance(value, list):
                                    payload[field] = [_redact_log_text(line, dep.env_vars) for line in value]
                            await websocket.send_json(payload)
                        except (ValueError, TypeError):
                            await websocket.send_text(_redact_log_text(message, dep.env_vars))
                except websockets.ConnectionClosed:
                    pass
                except Exception as e:
                    logger.warning(f"Error forwarding from agent for dep {dep.id}: {e}")

            async def forward_from_client():
                try:
                    while True:
                        await websocket.receive_text()
                except WebSocketDisconnect:
                    await agent_ws.close()
                except Exception:
                    pass

            task1 = asyncio.create_task(forward_from_agent())
            task2 = asyncio.create_task(forward_from_client())
            done, pending = await asyncio.wait([task1, task2], return_when=asyncio.FIRST_COMPLETED)
            for p in pending:
                p.cancel()

    except Exception as e:
        logger.warning(f"Failed to connect to agent WS for {dep.id}: {e}")
        try:
            await websocket.send_json({"type": "error", "error": "Agent connection failed"})
            await websocket.close(code=1011, reason="Agent connection failed")
        except Exception:
            pass

# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------

@router.get("/{deployment_id}/metrics")
def get_metrics(
    deployment_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    dep = _get_deployment(db, deployment_id, user)
    if not dep.node_id:
        return {"running": False}
    node = db.get(Node, dep.node_id)
    if not node or not node.ip_address:
        return {"running": False}
    try:
        settings = get_settings()
        agent_url = f"{agent_base_url(node)}/agent/deployments/{dep.id}/metrics"
        response = httpx.get(agent_url, headers=agent_headers(node), timeout=5.0, trust_env=False, **agent_verify_kwargs())
        response.raise_for_status()
        return response.json()
    except Exception as e:
        logger.warning("Failed to fetch metrics for deployment %s: %s", dep.id, e)
        return {"running": False, "error": str(e)}

@router.post("/{deployment_id}/webhook", status_code=status.HTTP_202_ACCEPTED)
async def github_webhook(
    deployment_id: uuid.UUID,
    request: Request,
    background_tasks: BackgroundTasks,
    token: str | None = None,
    db: Session = Depends(get_db),
):
    """
    Receive GitHub webhook push events and trigger a deployment.
    Requires ?token= match to deploy_webhook_token.
    """
    dep = db.get(AppDeployment, deployment_id)
    if not dep:
        raise HTTPException(status_code=404, detail="Not Found")
        
    if not dep.deploy_webhook_token:
        raise HTTPException(status_code=400, detail="Webhook not configured for this app")

    raw_body = await request.body()
    hub_sig = request.headers.get("x-hub-signature-256", "").strip()
    authenticated = False

    if token and token == dep.deploy_webhook_token:
        authenticated = True
    elif hub_sig.startswith("sha256="):
        import hmac
        import hashlib
        expected_sig = "sha256=" + hmac.new(
            dep.deploy_webhook_token.encode("utf-8"),
            raw_body,
            hashlib.sha256,
        ).hexdigest()
        if hmac.compare_digest(hub_sig, expected_sig):
            authenticated = True

    if not authenticated:
        raise HTTPException(status_code=401, detail="Invalid webhook token or signature")

    import json
    try:
        payload = json.loads(raw_body.decode("utf-8")) if raw_body else {}
    except Exception:
        payload = {}

    # Check if this is a push event (GitHub sets x-github-event header, or we can just infer by ref)
    event_type = request.headers.get("x-github-event", "push")
    if event_type == "ping":
        return {"status": "pong"}
        
    if event_type != "push":
        return {"status": "ignored", "reason": f"ignoring {event_type} event"}

    ref = payload.get("ref", "")
    target_ref = f"refs/heads/{dep.github_branch}"
    if ref and ref != target_ref:
        return {"status": "ignored", "reason": f"push to {ref} ignored, expected {target_ref}"}
    
    # Extract commit sha if available
    commit_sha = payload.get("after")

    # Trigger deployment
    _deactivate_old_revisions(db, deployment_id)
    
    rev = DeploymentRevision(
        deployment_id=dep.id,
        status=DeploymentState.created,
        is_active=True,
        trigger=RevisionTrigger.github_push,
        commit_sha=commit_sha
    )
    db.add(rev)
    dep.state = DeploymentState.created
    db.commit()
    db.refresh(dep)
    
    dispatch_task("blockhost_backend.worker.tasks.provision_resource", "app_deployment", str(dep.id))
    logger.info("Triggered auto-deploy for %s via webhook (commit: %s)", dep.id, commit_sha)
    
    return {"status": "accepted", "message": "Deployment triggered"}

# ---------------------------------------------------------------------------
# Legacy router aliases
# ---------------------------------------------------------------------------

legacy_router.add_api_route("", list_deployments, methods=["GET"], response_model=List[DeploymentOut])
legacy_router.add_api_route("", create_deployment, methods=["POST"], response_model=DeploymentOut, status_code=status.HTTP_201_CREATED)
legacy_router.add_api_route("/{deployment_id}", get_deployment, methods=["GET"], response_model=DeploymentOut)
legacy_router.add_api_route("/{deployment_id}/start", restart_deployment, methods=["POST"], response_model=DeploymentOut)
legacy_router.add_api_route("/{deployment_id}/stop", stop_deployment, methods=["POST"], response_model=DeploymentOut)
legacy_router.add_api_route("/{deployment_id}/logs", get_deployment_logs, methods=["GET"])
legacy_router.add_api_route("/{deployment_id}/env", get_env_vars, methods=["GET"])
legacy_router.add_api_route("/{deployment_id}/env", update_env_vars, methods=["PUT"])
legacy_router.add_api_route("/{deployment_id}/env/reveal", reveal_env_vars, methods=["POST"])
legacy_router.add_api_route("/{deployment_id}/env/{key}", delete_env_var, methods=["DELETE"])
