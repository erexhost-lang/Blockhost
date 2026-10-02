from __future__ import annotations

import logging
import threading
import time
import uuid
from datetime import timedelta


from sqlalchemy import select
from sqlalchemy.orm import Session

from blockhost_backend.config.config_manager import get_settings
from blockhost_backend.database.db import SessionLocal
from blockhost_backend.database.schema import (
    BillingAuditLog,
    BillingPlan,
    BillingSubscription,
    BillingSubscriptionStatus,
    Server,
    ServerState,
    User,
    utcnow,
)

from blockhost_backend.orchestrator.lifecycle_manager import get_server_lifecycle_orchestrator
from blockhost_backend.services.api_cache import get_api_cache

logger = logging.getLogger(__name__)

_EXPIRATION_STARTED = False
_EXPIRATION_GUARD = threading.Lock()


class BillingError(RuntimeError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def get_active_subscription(db: Session, user_id: uuid.UUID) -> BillingSubscription | None:
    """Newest active, unexpired subscription for a user, across all resource types.

    Any active subscription unlocks the PaaS paid tier: an Erex Minecraft plan
    (resource_type='minecraft_server'), a per-app/per-database plan, or a
    user-level Blockhost Pro plan (resource_type='platform', resource_id NULL).
    Once the Erex split completes, narrow this to resource_type == 'platform'.
    """
    return db.execute(
        select(BillingSubscription)
        .where(
            BillingSubscription.user_id == user_id,
            BillingSubscription.status == BillingSubscriptionStatus.active,
            BillingSubscription.expires_at > utcnow(),
        )
        .order_by(BillingSubscription.expires_at.desc())
        .limit(1)
    ).scalars().first()


def user_has_active_subscription(db: Session, user_id: uuid.UUID) -> bool:
    return get_active_subscription(db, user_id) is not None


# ---------------------------------------------------------------------------
# Helpers (still used by Paddle webhook + subscription expiration worker)
# ---------------------------------------------------------------------------

def invalidate_billing_caches(*, user_id: uuid.UUID, server_id: uuid.UUID) -> None:
    cache = get_api_cache()
    cache.delete(f"servers:list:{user_id}")
    cache.delete(f"servers:detail:{user_id}:{server_id}")
    cache.delete(f"servers:config:{user_id}:{server_id}")
    cache.delete(f"servers:stats:{server_id}")
    cache.delete_prefix(f"billing:{user_id}")
    cache.delete_prefix(f"subscription:{server_id}")


def _apply_plan_limits_to_server(server: Server, plan: BillingPlan) -> None:
    cfg = dict(server.mc_config or {})
    cfg["billing_plan_id"] = plan.id
    cfg["resource_limits"] = {
        "ram_mb": plan.ram_mb,
        "cpu_quota_pct": plan.cpu_limit,
        "storage_mb": plan.storage_mb,
        "player_limit": plan.player_limit,
    }
    server.mc_config = cfg


def ensure_server_not_billing_suspended(*, db: Session, server: Server) -> None:
    suspended = db.execute(
        select(BillingSubscription).where(
            BillingSubscription.server_id == server.id,
            BillingSubscription.status == BillingSubscriptionStatus.suspended,
        )
    ).scalars().first()
    if suspended is not None:
        raise BillingError("subscription_suspended", "Subscription is suspended. Renew before starting this server.")


def ensure_active_subscription_for_start(*, db: Session, server: Server) -> None:
    """Require a paid, non-expired subscription before starting a server."""
    from blockhost_backend.orchestrator.resources import active_subscription_for_server

    ensure_server_not_billing_suspended(db=db, server=server)
    subscription = active_subscription_for_server(db, server.id)
    if subscription is None:
        raise BillingError(
            "subscription_required",
            "An active subscription is required to start this server. Choose a plan in Billing.",
        )
    if subscription.plan is None or subscription.plan.ram_mb <= 0:
        raise BillingError(
            "subscription_invalid",
            "Active subscription has no resource limits. Contact support.",
        )


def process_subscription_expirations(db: Session) -> dict[str, int]:
    settings = get_settings()
    now = utcnow()
    grace_delta = timedelta(days=max(0, settings.subscription_grace_period_days))
    moved_to_grace = 0
    suspended_count = 0
    to_invalidate: set[tuple[uuid.UUID, uuid.UUID]] = set()

    stmt_active = select(BillingSubscription).where(
        BillingSubscription.status == BillingSubscriptionStatus.active,
        BillingSubscription.expires_at <= now,
    )
    bind = db.get_bind()
    if bind and bind.dialect.name == "postgresql":
        stmt_active = stmt_active.with_for_update(skip_locked=True)
    else:
        stmt_active = stmt_active.with_for_update()

    expired_active = db.execute(stmt_active).scalars().all()

    for sub in expired_active:
        sub.status = BillingSubscriptionStatus.grace_period
        sub.updated_at = now
        db.add(sub)
        moved_to_grace += 1
        to_invalidate.add((sub.user_id, sub.server_id))

    stmt_grace = select(BillingSubscription).where(
        BillingSubscription.status == BillingSubscriptionStatus.grace_period,
        BillingSubscription.expires_at + grace_delta <= now,
    )
    if bind and bind.dialect.name == "postgresql":
        stmt_grace = stmt_grace.with_for_update(skip_locked=True)
    else:
        stmt_grace = stmt_grace.with_for_update()

    expired_grace = db.execute(stmt_grace).scalars().all()

    orchestrator = get_server_lifecycle_orchestrator()
    for sub in expired_grace:
        sub.status = BillingSubscriptionStatus.suspended
        sub.updated_at = now
        db.add(sub)

        resource_type = sub.resource_type or "minecraft_server"
        resource_id = sub.resource_id or sub.server_id

        if resource_type == "minecraft_server" and sub.server_id:
            server = db.get(Server, sub.server_id)
            if server is not None:
                try:
                    orchestrator.stop_server(server)
                except Exception:
                    logger.exception("Failed to stop suspended server %s", server.id)
                server.state = ServerState.suspended
                # Clear resource limits — server is no longer on a paid plan
                cfg = dict(server.mc_config or {})
                cfg.pop("resource_limits", None)
                cfg.pop("billing_plan_id", None)
                server.mc_config = cfg
                db.add(server)
        elif resource_id:
            try:
                from blockhost_backend.services.provisioning import suspend_resource
                suspend_resource(resource_type, resource_id)
            except Exception:
                logger.exception("Failed to stop suspended %s %s", resource_type, resource_id)

        db.add(
            BillingAuditLog(
                user_id=sub.user_id,
                server_id=sub.server_id,
                transaction_id=None,
                action="subscription_suspended",
                details={"subscription_id": str(sub.id), "expired_at": sub.expires_at.isoformat()},
            )
        )
        suspended_count += 1
        to_invalidate.add((sub.user_id, sub.server_id))

    db.commit()

    for user_id, server_id in to_invalidate:
        invalidate_billing_caches(user_id=user_id, server_id=server_id)

    return {"grace_period": moved_to_grace, "suspended": suspended_count}


def _expiration_loop() -> None:
    settings = get_settings()
    interval = max(10, int(settings.subscription_expiration_poll_seconds))
    while True:
        db = SessionLocal()
        try:
            process_subscription_expirations(db)
        except Exception:
            logger.exception("Subscription expiration pass failed")
            db.rollback()
        finally:
            db.close()
        time.sleep(interval)


def start_subscription_expiration_worker_once() -> None:
    settings = get_settings()
    if not settings.subscription_expiration_enabled:
        return
    global _EXPIRATION_STARTED
    with _EXPIRATION_GUARD:
        if _EXPIRATION_STARTED:
            return
        _EXPIRATION_STARTED = True
        thread = threading.Thread(target=_expiration_loop, name="subscription-expiration", daemon=True)
        thread.start()
