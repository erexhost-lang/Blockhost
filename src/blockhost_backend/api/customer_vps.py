"""Owner-facing read and SSH-key APIs for migrated customer VPS records."""
import logging
import os
import uuid
import json
from datetime import datetime, timezone

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Query, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from blockhost_backend.api.deps import get_current_user, api_rate_limit
from blockhost_backend.database.db import SessionLocal, get_db
from blockhost_backend.database.schema import CustomerVpsEvent, CustomerVpsInstance, Node, User
from blockhost_backend.services.agent_client import agent_base_url, agent_headers, agent_verify_kwargs
from blockhost_backend.services.audit import record_audit
from blockhost_backend.services.node_auth import hash_agent_token
from blockhost_backend.services.vps_bootstrapper import validate_ssh_public_key

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/vps", tags=["customer_vps"], dependencies=[Depends(api_rate_limit)])
legacy_agent_router = APIRouter(tags=["customer_vps_agent_compat"])


class SshKeyRequest(BaseModel):
    public_key: str = Field(..., min_length=20, max_length=2048)


def _owned_vps(db: Session, vps_id: uuid.UUID, user: User) -> CustomerVpsInstance:
    row = db.execute(select(CustomerVpsInstance).where(
        CustomerVpsInstance.id == vps_id,
        CustomerVpsInstance.owner_id == user.id,
    )).scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="VPS not found")
    return row


def _public_data(row: CustomerVpsInstance) -> dict:
    return {
        "id": str(row.id), "plan_sku": row.plan_sku, "region": row.region,
        "provider_instance_id": row.provider_instance_id, "ipv4": row.ipv4,
        "ipv6": row.ipv6, "hostname": row.hostname, "status": row.status,
        "status_detail": row.status_detail, "suspend_reason": row.suspend_reason,
        "ssh_public_key": row.ssh_public_key, "agent_last_seen": row.agent_last_seen,
        "billing_subscription_id": row.billing_subscription_id,
        "created_at": row.created_at, "updated_at": row.updated_at,
    }


@router.get("")
def list_customer_vps(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.execute(select(CustomerVpsInstance).where(
        CustomerVpsInstance.owner_id == user.id
    ).order_by(CustomerVpsInstance.created_at.desc())).scalars().all()
    return {"items": [_public_data(row) for row in rows]}


@router.get("/{vps_id}")
def get_customer_vps(vps_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _public_data(_owned_vps(db, vps_id, user))


@router.get("/{vps_id}/status")
def get_customer_vps_status(vps_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = _owned_vps(db, vps_id, user)
    return {"id": str(row.id), "status": row.status, "status_detail": row.status_detail, "agent_last_seen": row.agent_last_seen, "updated_at": row.updated_at}


@router.get("/{vps_id}/events")
def list_customer_vps_events(vps_id: uuid.UUID, limit: int = 100, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = _owned_vps(db, vps_id, user)
    events = db.execute(select(CustomerVpsEvent).where(
        CustomerVpsEvent.vps_id == row.id
    ).order_by(CustomerVpsEvent.created_at.desc()).limit(min(max(limit, 1), 200))).scalars().all()
    return {"items": [{"id": str(event.id), "type": event.event_type, "payload": event.payload, "created_at": event.created_at} for event in events]}


@router.put("/{vps_id}/ssh-key")
def update_customer_vps_ssh_key(
    vps_id: uuid.UUID,
    payload: SshKeyRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = _owned_vps(db, vps_id, user)
    try:
        public_key = validate_ssh_public_key(payload.public_key)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not row.provider_instance_id:
        raise HTTPException(status_code=409, detail="VPS has no provider instance yet")
    node = db.execute(select(Node).where(
        Node.provider_instance_id == row.provider_instance_id,
        Node.owner_user_id == user.id,
    )).scalar_one_or_none()
    if not node:
        raise HTTPException(status_code=503, detail="VPS management agent is not registered in Core")
    try:
        response = httpx.post(
            f"{agent_base_url(node)}/agent/customer-vps/ssh-key",
            headers=agent_headers(node), json={"public_key": public_key}, timeout=15,
            trust_env=False, **agent_verify_kwargs(),
        )
        if response.status_code >= 400:
            raise HTTPException(status_code=502, detail="VPS agent could not install the SSH key")
    except HTTPException:
        raise
    except (httpx.HTTPError, RuntimeError) as exc:
        logger.warning("VPS SSH key update could not reach the agent: %s", type(exc).__name__)
        raise HTTPException(status_code=503, detail="VPS management agent is unavailable") from exc

    row.ssh_public_key = public_key
    node.ssh_public_key = public_key
    db.add(CustomerVpsEvent(vps_id=row.id, event_type="ssh_key_updated", payload={"actor_user_id": str(user.id)}))
    record_audit(db, actor=user, action="customer_vps.ssh_key.update", resource_type="customer_vps", resource_id=str(row.id), meta={}, request=request)
    db.commit()
    return {"status": "updated", "ssh_public_key": public_key}


@router.post("/orders")
def create_customer_vps_order(user: User = Depends(get_current_user)):
    # The Core lifecycle/order/billing flow is not enabled until the importer,
    # supplier billing, provisioning retries, and reconciliation have passed
    # the staging gate. Never fall through to the legacy service implicitly.
    if os.getenv("PUBLIC_VPS_ORDERS_ENABLED", "false").lower() not in {"1", "true", "yes"}:
        raise HTTPException(status_code=403, detail="VPS ordering is currently closed")
    raise HTTPException(status_code=503, detail="Core VPS ordering is not enabled for this deployment")


@legacy_agent_router.websocket("/api/agent/ws")
async def legacy_customer_agent_ws(websocket: WebSocket, token: str = Query(default="")):
    """Compatibility bridge for existing VPS agents during Core migration."""
    if not token:
        header = websocket.headers.get("authorization", "")
        token = header[7:].strip() if header.lower().startswith("bearer ") else header.strip()
    token_hash = hash_agent_token(token) if token else ""
    with SessionLocal() as db:
        instance = db.execute(select(CustomerVpsInstance).where(CustomerVpsInstance.agent_token_hash == token_hash)).scalars().first()
        instance_id = instance.id if instance else None
    if instance_id is None:
        await websocket.close(code=1008, reason="Invalid VPS agent token")
        return

    await websocket.accept()
    try:
        while True:
            message = await websocket.receive_json()
            message_type = message.get("type")
            if message_type in {"heartbeat", "metrics"}:
                metrics = message.get("metrics")
                if metrics is not None and (not isinstance(metrics, dict) or len(json.dumps(metrics)) > 32768):
                    await websocket.send_json({"type": "error", "detail": "invalid metrics"})
                    continue
                with SessionLocal() as db:
                    instance = db.get(CustomerVpsInstance, instance_id)
                    if instance is None:
                        await websocket.close(code=1008, reason="VPS record removed")
                        return
                    instance.agent_last_seen = datetime.now(timezone.utc)
                    if isinstance(metrics, dict):
                        instance.agent_metrics = metrics
                    db.commit()
                await websocket.send_json({"type": "ok"})
            elif message_type == "event":
                event_name = str(message.get("event") or "unknown")[:50]
                payload = message.get("payload") if isinstance(message.get("payload"), dict) else {}
                if len(json.dumps(payload)) > 32768:
                    await websocket.send_json({"type": "error", "detail": "event payload too large"})
                    continue
                with SessionLocal() as db:
                    db.add(CustomerVpsEvent(vps_id=instance_id, event_type=f"agent:{event_name}", payload=payload))
                    db.commit()
                await websocket.send_json({"type": "ok"})
            else:
                await websocket.send_json({"type": "error", "detail": "unknown message type"})
    except WebSocketDisconnect:
        logger.info("Legacy VPS agent disconnected for instance %s", instance_id)
    except Exception:
        logger.exception("Legacy VPS agent bridge failed for instance %s", instance_id)
