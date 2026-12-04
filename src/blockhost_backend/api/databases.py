import logging
import uuid
import secrets
from datetime import datetime, timezone
from typing import List
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, status, BackgroundTasks, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from blockhost_backend.api.deps import get_current_user, api_rate_limit
from blockhost_backend.services.audit import record_audit
from blockhost_backend.database.db import get_db
from blockhost_backend.database.schema import (
    BillingSubscription,
    BillingSubscriptionStatus,
    DatabaseInstance,
    DatabaseEngine,
    DeploymentState,
    User,
    Node,
    Project,
)
import httpx
from blockhost_backend.config.config_manager import get_settings
try:
    from blockhost_backend.services.platform_billing import check_spend_cap, get_entitlements, usage_hard_cap_hit
except ImportError:
    from blockhost_backend.services.plan_limits import check_spend_cap, get_entitlements, usage_hard_cap_hit
from blockhost_backend.services.node_capacity import select_best_node
from blockhost_backend.api.deployments import resolve_deployment_target, existing_project_node, ensure_node_capacity
from blockhost_backend.services.provisioning import provision_resource
from blockhost_backend.services.agent_client import (
    agent_base_url,
    agent_headers,
    agent_verify_kwargs,
    dispatch_task,
)

logger = logging.getLogger(__name__)

router = APIRouter(dependencies=[Depends(api_rate_limit)], prefix="/api/databases", tags=["databases"])

class CreateDatabaseRequest(BaseModel):
    name: str = Field(..., max_length=100)
    engine: DatabaseEngine
    version: str = Field(..., max_length=32)
    ram_limit_mb: int = Field(512, ge=256)
    cpu_limit: float = Field(0.5, ge=0.1)
    storage_limit_mb: int = Field(1024, ge=512)
    project_id: uuid.UUID
    password: str | None = Field(None, min_length=8, max_length=128)

class DatabaseOut(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    project_id: uuid.UUID
    name: str
    engine: DatabaseEngine
    version: str
    internal_hostname: str
    internal_port: int
    db_name: str
    db_username: str
    ram_limit_mb: int
    cpu_limit: float
    storage_limit_mb: int
    state: str
    created_at: datetime
    updated_at: datetime

def _connection_scheme(engine: DatabaseEngine) -> str:
    if engine == DatabaseEngine.postgresql:
        return "postgresql"
    return engine.value


def _build_connection_url(
    engine: DatabaseEngine,
    username: str,
    password: str | None,
    hostname: str,
    port: int,
    db_name: str,
) -> str:
    pwd = quote(password or "", safe="")
    encoded_user = quote(username, safe="")
    encoded_db = quote(db_name, safe="")
    if engine == DatabaseEngine.redis:
        # Standard Redis production URI format: redis://default:<password>@<host>:<port>/0
        # Redis uses numeric database index (0-15) and authenticates with default user.
        return f"redis://default:{pwd}@{hostname}:{port}/0"
    scheme = _connection_scheme(engine)
    return f"{scheme}://{encoded_user}:{pwd}@{hostname}:{port}/{encoded_db}"


def _generate_password(length: int = 16) -> str:
    alphabet = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_"
    return "".join(secrets.choice(alphabet) for _ in range(length))

def _get_database(db: Session, database_id: uuid.UUID, user: User) -> DatabaseInstance:
    db_instance = db.get(DatabaseInstance, database_id)
    if not db_instance or db_instance.project.owner_id != user.id:
        raise HTTPException(status_code=404, detail="Not Found")
    return db_instance

@router.get("", response_model=List[DatabaseOut])
def list_databases(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    databases = db.execute(
        select(DatabaseInstance).join(DatabaseInstance.project).where(Project.owner_id == user.id)
    ).scalars().all()
    return databases

@router.post("", response_model=DatabaseOut, status_code=status.HTTP_201_CREATED)
def create_database(
    payload: CreateDatabaseRequest,
    background_tasks: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = db.get(Project, payload.project_id)
    if not project or project.owner_id != user.id:
        raise HTTPException(status_code=404, detail="Project not found")

    # Billing gate — plan entitlements decide (Hobby includes 1 small database).
    # REQUIRE_BILLING_FOR_DATABASES=false (local dev) applies a flat cap instead.
    settings = get_settings()
    if settings.require_billing_for_databases:
        ent = get_entitlements(db, user.id)
        max_dbs = int(ent["max_databases"])
        if max_dbs >= 0:
            owned_dbs = db.execute(
                select(func.count())
                .select_from(DatabaseInstance)
                .join(DatabaseInstance.project)
                .where(Project.owner_id == user.id)
            ).scalar_one()
            if owned_dbs >= max_dbs:
                raise HTTPException(
                    status_code=402,
                    detail=f"Your plan allows {max_dbs} managed database(s). Upgrade to Pro for 10.",
                )
        if payload.ram_limit_mb > int(ent["max_ram_mb_per_app"]):
            raise HTTPException(
                status_code=402,
                detail=f"Your plan allows up to {ent['max_ram_mb_per_app']} MB RAM per database. Upgrade to Pro for more.",
            )
        if payload.cpu_limit > float(ent.get("max_cpu_per_app", 1.0)):
            raise HTTPException(
                status_code=402,
                detail=f"Your plan allows up to {ent['max_cpu_per_app']} vCPU per database.",
            )
        max_storage = int(ent.get("max_storage_mb_per_app", 5120))
        if payload.storage_limit_mb > max_storage:
            raise HTTPException(
                status_code=402,
                detail=f"Your plan allows up to {max_storage} MB storage per database.",
            )
        cap_reason = usage_hard_cap_hit(db, user.id) or check_spend_cap(db, user.id)
        if cap_reason:
            raise HTTPException(status_code=402, detail=cap_reason)
    else:
        owned_dbs = db.execute(
            select(func.count())
            .select_from(DatabaseInstance)
            .join(DatabaseInstance.project)
            .where(Project.owner_id == user.id)
        ).scalar_one()
        if owned_dbs >= settings.max_databases_per_user:
            raise HTTPException(
                status_code=402,
                detail=f"Database limit reached ({settings.max_databases_per_user}). Enable billing or raise MAX_DATABASES_PER_USER.",
            )

    node = resolve_deployment_target(user, payload.ram_limit_mb, db, is_database=True)
    colocated = existing_project_node(db, project.id)
    if colocated:
        ensure_node_capacity(colocated, payload.ram_limit_mb)
        node = colocated
    node.allocated_ram_mb += payload.ram_limit_mb

    db_id = uuid.uuid4()
    
    password = payload.password or _generate_password(24)
    if payload.engine == DatabaseEngine.redis:
        internal_port = 6379
        db_username = "default"
        db_name = "0"
    elif payload.engine == DatabaseEngine.mysql or payload.engine == DatabaseEngine.mariadb:
        internal_port = 3306
        db_name = payload.name.lower().replace(" ", "_").replace("-", "_") + "_db"
        db_username = payload.name.lower().replace(" ", "_")[:16]
    else:
        internal_port = 5432
        db_name = payload.name.lower().replace(" ", "_").replace("-", "_") + "_db"
        db_username = payload.name.lower().replace(" ", "_")[:16]

    internal_hostname = f"db-{db_id.hex[:8]}.internal"
    
    db_instance = DatabaseInstance(
        id=db_id,
        project_id=project.id,
        node_id=node.id,
        name=payload.name,
        engine=payload.engine,
        version=payload.version,
        db_name=db_name,
        db_username=db_username,
        db_password=password,
        internal_hostname=internal_hostname,
        internal_port=internal_port,
        ram_limit_mb=payload.ram_limit_mb,
        cpu_limit=payload.cpu_limit,
        storage_limit_mb=payload.storage_limit_mb,
        volume_path=f"/var/lib/blockhost/databases/{db_id}",
        state=DeploymentState.created,
    )
    db.add(db_instance)
    db.commit()
    db.refresh(db_instance)

    dispatch_task("blockhost_backend.worker.tasks.provision_resource", "database_instance", str(db_instance.id))

    return db_instance

@router.get("/{database_id}", response_model=DatabaseOut)
def get_database(
    database_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _get_database(db, database_id, user)


@router.post("/{database_id}/credentials/reveal")
@router.get("/{database_id}/credentials")  # backward-compatible explicit reveal
def get_database_credentials(
    database_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    database = _get_database(db, database_id, user)
    record_audit(
        db, actor=user, action="database.credentials.reveal", resource_type="database_instance",
        resource_id=str(database.id), meta={"engine": database.engine.value}, request=request,
    )
    db.commit()
    connection_url = _build_connection_url(
        database.engine,
        database.db_username,
        database.db_password,
        database.internal_hostname,
        database.internal_port,
        database.db_name,
    )
    return JSONResponse(
        {"db_password": database.db_password, "connection_url": connection_url},
        headers={"Cache-Control": "no-store"},
    )


@router.post("/{database_id}/start", response_model=DatabaseOut)
def start_database(
    database_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    db_instance = _get_database(db, database_id, user)
    if db_instance.state == DeploymentState.running:
        return db_instance
    db_instance.state = DeploymentState.building
    db.commit()
    provision_resource("database_instance", str(db_instance.id))
    db.refresh(db_instance)
    return db_instance


@router.post("/{database_id}/stop", response_model=DatabaseOut)
def stop_database(
    database_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    db_instance = _get_database(db, database_id, user)
    if db_instance.node and db_instance.node.ip_address:
        agent_url = f"{agent_base_url(db_instance.node)}/agent/databases/{db_instance.id}/stop"
        try:
            with httpx.Client(timeout=10.0, trust_env=False, **agent_verify_kwargs()) as client:
                response = client.post(agent_url, headers=agent_headers(db_instance.node))
                response.raise_for_status()
        except httpx.HTTPError as e:
            logger.exception("Failed to stop DB %s on agent", db_instance.id)
            raise HTTPException(status_code=502, detail="Hosting worker could not stop the database. It is still listed; retry after checking worker connectivity.") from e
    db_instance.state = DeploymentState.suspended
    db.commit()
    db.refresh(db_instance)
    return db_instance

@router.post("/{database_id}/restart", response_model=DatabaseOut)
def restart_database(
    database_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    db_instance = _get_database(db, database_id, user)
    if not db_instance.node or not db_instance.node.ip_address:
        raise HTTPException(status_code=409, detail="Database is not assigned to an available hosting node.")
    db_instance.state = DeploymentState.building
    db.commit()
    restart_url = f"{agent_base_url(db_instance.node)}/agent/databases/{db_instance.id}/restart"
    try:
        with httpx.Client(timeout=75.0, trust_env=False, **agent_verify_kwargs()) as client:
            response = client.post(restart_url, headers=agent_headers(db_instance.node))
            response.raise_for_status()
    except httpx.HTTPError as e:
        logger.exception("Failed to restart DB %s on agent", db_instance.id)
        db_instance.state = DeploymentState.error
        db.commit()
        raise HTTPException(status_code=502, detail="Hosting worker could not restart the database. Check its logs and retry.") from e
    db_instance.state = DeploymentState.running
    db.commit()
    db.refresh(db_instance)
    return db_instance

@router.delete("/{database_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_database(
    database_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    db_instance = _get_database(db, database_id, user)
    node = db_instance.node
    if node and node.ip_address:
        # Keep the control-plane record if the worker could not remove the data.
        try:
            delete_url = f"{agent_base_url(node)}/agent/databases/{db_instance.id}/delete"
            with httpx.Client(timeout=10.0, trust_env=False, **agent_verify_kwargs()) as client:
                response = client.delete(delete_url, headers=agent_headers(node))
                response.raise_for_status()
        except Exception as e:
            logger.exception("Failed to delete DB %s on agent", db_instance.id)
            raise HTTPException(status_code=502, detail="Hosting worker could not delete the database container and data. The database record was retained; retry after checking worker connectivity.") from e
    
    # 3. Cancel any billing subscriptions
    try:
        from blockhost_backend.database.schema import BillingSubscription
        if BillingSubscription is not None:
            subs = db.execute(
                select(BillingSubscription).where(
                    # Must match the webhook vocabulary: BillingResourceType.database_instance
                    BillingSubscription.resource_type == "database_instance",
                    BillingSubscription.resource_id == db_instance.id,
                )
            ).scalars().all()
            for sub in subs:
                sub.status = BillingSubscriptionStatus.cancelled
    except Exception as e:
        logger.warning("Failed to cancel billing for database %s: %s", db_instance.id, e)

    # 4. Delete the record (S3 backups are retained with prefix databases/{id}/backups/)
    db.delete(db_instance)
    db.commit()
    return None

