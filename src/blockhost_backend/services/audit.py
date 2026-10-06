"""General audit trail: one call per security-relevant mutation.

Usage inside a route (after auth, before/with the route's commit):

    record_audit(db, actor=admin, action="node.rotate_token",
                 resource_type="node", resource_id=str(node.id), request=request)

The row is added to the caller's session — it commits atomically with the
mutation itself, so the trail can never say "done" when the DB says "no".
"""

from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from blockhost_backend.database.schema import AuditLog, User

logger = logging.getLogger(__name__)


def _client_ip(request) -> str:
    if request is None:
        return ""
    fwd = request.headers.get("x-forwarded-for", "")
    if fwd:
        return fwd.split(",")[0].strip()
    client = getattr(request, "client", None)
    return client.host if client else ""


def record_audit(
    db: Session,
    *,
    actor: User | None,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    meta: dict | None = None,
    request=None,
) -> None:
    try:
        db.add(
            AuditLog(
                actor_user_id=getattr(actor, "id", None),
                actor_email=getattr(actor, "email", "") or "",
                action=action,
                resource_type=resource_type,
                resource_id=str(resource_id) if resource_id else None,
                meta=meta or {},
                ip=_client_ip(request),
            )
        )
    except Exception:
        # Audit must never break the mutation; log loudly instead.
        logger.exception("Failed to record audit event %s/%s", resource_type, action)
