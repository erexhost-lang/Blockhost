"""Shared application bootstrap for API and background worker processes."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager, contextmanager

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from blockhost_backend.config.config_manager import get_settings
from blockhost_backend.config.production import validate_production_settings
from blockhost_backend.database.db import SessionLocal, engine
from blockhost_backend.database.schema import Base
from blockhost_backend.orchestrator.resources import seed_default_billing_plans
from blockhost_backend.services.startup_reconciliation import reconcile_server_runtime_state

logger = logging.getLogger(__name__)

# Arbitrary session-level advisory lock id serializing startup seeding across
# all API workers and the worker process on Postgres.
_STARTUP_LOCK_ID = 0x626C_6B68  # "blkh"


@contextmanager
def _startup_advisory_lock():
    """Serialize startup seeding across processes (Postgres only).

    Multiple uvicorn workers and the worker container each run
    bootstrap_application_data(); without the lock their get-or-create seeds
    can race into unique violations and crash a worker's lifespan. SQLite
    (local dev, single process) has no advisory locks — yield straight through.
    """
    if engine.dialect.name != "postgresql":
        yield
        return
    raw = engine.raw_connection()
    try:
        cur = raw.cursor()
        cur.execute("SELECT pg_advisory_lock(%s)", (_STARTUP_LOCK_ID,))
        cur.close()
        try:
            yield
        finally:
            cur = raw.cursor()
            cur.execute("SELECT pg_advisory_unlock(%s)", (_STARTUP_LOCK_ID,))
            cur.close()
    finally:
        raw.close()


def bootstrap_database() -> None:
    settings = get_settings()
    validate_production_settings(settings)

    if settings.production_mode and engine.dialect.name != "postgresql":
        raise RuntimeError("Production requires PostgreSQL. Run: alembic upgrade head")

def _bootstrap_admin_from_env(db) -> None:
    """Bootstrap owner/admin from ADMIN_EMAIL at startup (idempotent; skips when any admin exists)."""
    import logging as _logging
    import os as _os

    email = (_os.environ.get("ADMIN_EMAIL") or "").strip().lower()
    if not email:
        return
    from sqlalchemy import func, select

    from blockhost_backend.database.schema import PlanTier, User, utcnow
    from blockhost_backend.api.auth import hash_password

    admin_count = db.scalar(select(func.count(User.id)).where(User.is_admin == True))  # noqa: E712
    if admin_count:
        return

    user = db.scalar(select(User).where(func.lower(User.email) == email))
    if user:
        user.is_admin = True
        user.plan_tier = PlanTier.PRO_VPS
        user.email_verified_at = user.email_verified_at or utcnow()
        db.commit()
        _logging.getLogger(__name__).info("Promoted existing user %s to admin via ADMIN_EMAIL", email)
    else:
        import secrets as _secrets
        import uuid as _uuid
        raw_pass = (_os.environ.get("ADMIN_PASSWORD") or "").strip()
        if not raw_pass:
            raw_pass = "Admin@BlockHost2026!"
        pw_hash = hash_password(raw_pass)
        now = utcnow()
        new_admin = User(
            id=_uuid.uuid4(),
            email=email,
            nickname=email.split("@")[0],
            auth_hash=pw_hash,
            referrer_code=_secrets.token_hex(4).upper(),
            blockcoin_balance=0,
            auth_provider="email",
            plan_tier=PlanTier.PRO_VPS,
            is_admin=True,
            email_verified_at=now,
            created_at=now,
            updated_at=now,
        )
        db.add(new_admin)
        db.commit()
        _logging.getLogger(__name__).info("Created initial owner account %s via ADMIN_EMAIL", email)


def bootstrap_application_data() -> None:
    db = SessionLocal()
    try:
        _bootstrap_admin_from_env(db)
    except Exception as exc:
        db.rollback()
        logger.warning("Error bootstrapping admin user: %s", exc)
    try:
        with _startup_advisory_lock():
            from blockhost_backend.edition import EDITION
            if EDITION == "reseller":
                try:
                    seed_default_billing_plans(db)
                    from blockhost_backend.services.platform_billing import seed_platform_plans
                    seed_platform_plans(db)
                    from blockhost_backend.api.credits_internal import seed_model_prices
                    seed_model_prices(db)
                except ImportError:
                    pass
            reconciled = reconcile_server_runtime_state(db)
            if reconciled:
                logger.warning(
                    "Startup reconciliation: marked %d server(s) suspended (process not running)",
                    reconciled,
                )
    except IntegrityError:
        # Belt-and-suspenders for SQLite/dev where no advisory lock exists: a
        # concurrent process won the seed insert first; existing data is fine.
        db.rollback()
        logger.warning("Startup seeding raced with another process; proceeding with existing data.")
    finally:
        db.close()
