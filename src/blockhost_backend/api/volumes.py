import logging
import re
import uuid
from typing import Any, List

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
import httpx

from blockhost_backend.api.deps import get_current_user, api_rate_limit
from blockhost_backend.config.config_manager import get_settings
from blockhost_backend.database.db import get_db
from blockhost_backend.database.schema import AppDeployment, DeploymentKind, DeploymentState, User
from blockhost_backend.services.s3_storage import list_s3_objects
from blockhost_backend.services.agent_client import agent_base_url, agent_headers, agent_verify_kwargs

logger = logging.getLogger(__name__)

router = APIRouter(dependencies=[Depends(api_rate_limit)], prefix="/api/apps", tags=["app_volumes"])


def _studio_sqlite_request(app_dep: AppDeployment, path: str, *, method: str = "GET", body: dict | None = None) -> Any:
    """Proxy Studio SQLite access through Core to the authenticated node agent."""
    if app_dep.deployment_kind != DeploymentKind.studio_web:
        raise HTTPException(status_code=409, detail="Managed SQLite is available for published Studio apps")
    if not app_dep.volume_mount_path or app_dep.volume_mount_path != "/data":
        raise HTTPException(status_code=409, detail="This app does not have managed SQLite storage")
    node = app_dep.node
    if not node or not node.ip_address:
        raise HTTPException(status_code=503, detail="App node is unavailable")
    try:
        request_body = dict(body) if body is not None else None
        if method.upper() == "POST" and request_body is not None:
            request_body["storage_limit_mb"] = min(max(int(app_dep.storage_limit_mb or 128), 1), 128)
        response = httpx.request(
            method,
            f"{agent_base_url(node)}/agent/deployments/{app_dep.id}/sqlite/{path}",
            headers=agent_headers(node), json=request_body, timeout=15.0, trust_env=False,
            **agent_verify_kwargs(),
        )
        if response.status_code == 404:
            raise HTTPException(status_code=404, detail="Published SQLite database is not available")
        if response.status_code >= 400:
            raise HTTPException(status_code=502, detail="Node could not complete the SQLite operation")
        return response.json()
    except HTTPException:
        raise
    except httpx.HTTPError as exc:
        logger.warning("Published SQLite request failed for app %s: %s", app_dep.id, type(exc).__name__)
        raise HTTPException(status_code=503, detail="App node is unavailable") from exc


@router.get("/{deployment_id}/sqlite/info")
def get_studio_sqlite_info(deployment_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _studio_sqlite_request(_get_app(db, deployment_id, user), "info")


@router.get("/{deployment_id}/sqlite/tables")
def get_studio_sqlite_tables(deployment_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _studio_sqlite_request(_get_app(db, deployment_id, user), "tables")


@router.get("/{deployment_id}/sqlite/tables/{table_name}")
def get_studio_sqlite_table(deployment_id: uuid.UUID, table_name: str, limit: int = 50, offset: int = 0, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _studio_sqlite_request(_get_app(db, deployment_id, user), f"tables/{table_name}", method="GET") if limit == 50 and offset == 0 else _studio_sqlite_request(_get_app(db, deployment_id, user), f"tables/{table_name}?limit={min(max(limit,1),200)}&offset={max(offset,0)}")


class StudioSqliteQuery(BaseModel):
    query: str = Field(..., min_length=1, max_length=10000)


@router.post("/{deployment_id}/sqlite/query")
def run_studio_sqlite_query(deployment_id: uuid.UUID, payload: StudioSqliteQuery, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _studio_sqlite_request(_get_app(db, deployment_id, user), "query", method="POST", body=payload.model_dump())

def _get_app(db: Session, deployment_id: uuid.UUID, user: User) -> AppDeployment:
    app_dep = db.get(AppDeployment, deployment_id)
    if not app_dep or app_dep.owner_id != user.id:
        raise HTTPException(status_code=404, detail="App not found")
    return app_dep


class VolumeSizeOut(BaseModel):
    size_bytes: int
    size_mb: int


@router.get("/{deployment_id}/volume", response_model=VolumeSizeOut)
def get_volume_info(
    deployment_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Any:
    app_dep = _get_app(db, deployment_id, user)
    node = app_dep.node
    if not node or not node.ip_address:
        return {"size_bytes": 0, "size_mb": 0}

    try:
        settings = get_settings()
        agent_url = f"{agent_base_url(node)}/agent/deployments/{app_dep.id}/volume-size"
        resp = httpx.get(agent_url, headers=agent_headers(node), timeout=10.0, trust_env=False)
        resp.raise_for_status()
        size_bytes = resp.json().get("size_bytes", 0)
        return {"size_bytes": size_bytes, "size_mb": size_bytes // (1024 * 1024)}
    except Exception as e:
        logger.warning("Failed to get volume size from agent: %s", e)
        return {"size_bytes": 0, "size_mb": 0}


class SnapshotRequest(BaseModel):
    name: str | None = None

class SnapshotResponse(BaseModel):
    status: str
    s3_key: str


class SnapshotItem(BaseModel):
    s3_key: str
    timestamp: int
    created_at: str

@router.get("/{deployment_id}/volume/snapshots", response_model=List[SnapshotItem])
def list_volume_snapshots(
    deployment_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    app_dep = _get_app(db, deployment_id, user)
    prefix = f"deployments/{app_dep.id}/snapshots/"
    keys = list_s3_objects(prefix)
    
    results = []
    for k in keys:
        basename = k.split("/")[-1]
        ts_str = basename.replace(".tar.gz", "")
        try:
            ts = int(ts_str)
            from datetime import datetime
            import pytz
            created_at = datetime.fromtimestamp(ts, pytz.utc).isoformat()
        except Exception:
            ts = 0
            created_at = ""
        results.append({
            "s3_key": k,
            "timestamp": ts,
            "created_at": created_at
        })
    results.sort(key=lambda x: x["timestamp"], reverse=True)
    return results


@router.post("/{deployment_id}/volume/snapshot", response_model=SnapshotResponse)
def create_volume_snapshot(
    deployment_id: uuid.UUID,
    payload: SnapshotRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Any:
    app_dep = _get_app(db, deployment_id, user)
    node = app_dep.node
    if not node or not node.ip_address:
        raise HTTPException(status_code=400, detail="App is not assigned to a node")
        
    if app_dep.state == DeploymentState.running:
        raise HTTPException(status_code=400, detail="Please stop the app before taking a snapshot to prevent data corruption")

    try:
        settings = get_settings()
        # Format: deployments/{id}/snapshots/{timestamp}.tar.gz
        import time
        ts = int(time.time())
        s3_key = f"deployments/{app_dep.id}/snapshots/{ts}.tar.gz"
        
        agent_url = f"{agent_base_url(node)}/agent/deployments/{app_dep.id}/volume-snapshot"
        resp = httpx.post(
            agent_url, 
            json={"s3_key": s3_key},
            headers=agent_headers(node), 
            timeout=300.0, trust_env=False
        )
        resp.raise_for_status()
        return {"status": "success", "s3_key": s3_key}
    except Exception as e:
        logger.error("Failed to create snapshot via agent: %s", e)
        raise HTTPException(status_code=500, detail="Failed to create volume snapshot")


class RestoreRequest(BaseModel):
    s3_key: str

@router.post("/{deployment_id}/volume/restore")
def restore_volume_snapshot(
    deployment_id: uuid.UUID,
    payload: RestoreRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Any:
    app_dep = _get_app(db, deployment_id, user)
    node = app_dep.node
    if not node or not node.ip_address:
        raise HTTPException(status_code=400, detail="App is not assigned to a node")

    if app_dep.state == DeploymentState.running:
        raise HTTPException(status_code=400, detail="Please stop the app before restoring a snapshot")

    # Ownership check: the client must reference a snapshot that belongs to
    # this deployment. Snapshot keys are server-generated with the format
    # deployments/{id}/snapshots/{timestamp}.tar.gz, so accept nothing else —
    # otherwise a tenant could restore another tenant's snapshot by key
    # (cross-tenant data access, audit C-5).
    expected_prefix = f"deployments/{app_dep.id}/snapshots/"
    basename = payload.s3_key.split("/")[-1]
    if (
        not payload.s3_key.startswith(expected_prefix)
        or "/" in payload.s3_key[len(expected_prefix):]
        or not re.fullmatch(r"\d{10}\.tar\.gz", basename)
    ):
        raise HTTPException(status_code=403, detail="Invalid snapshot key")

    try:
        settings = get_settings()
        agent_url = f"{agent_base_url(node)}/agent/deployments/{app_dep.id}/volume-restore"
        resp = httpx.post(
            agent_url, 
            json={"s3_key": payload.s3_key},
            headers=agent_headers(node), 
            timeout=300.0, trust_env=False
        )
        resp.raise_for_status()
        return {"status": "success"}
    except Exception as e:
        logger.error("Failed to restore snapshot via agent: %s", e)
        raise HTTPException(status_code=500, detail="Failed to restore volume snapshot")
