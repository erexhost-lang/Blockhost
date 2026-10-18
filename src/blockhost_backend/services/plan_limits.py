"""Helpers to apply billing plan limits and degradation stubs."""

from __future__ import annotations

from typing import Any
from sqlalchemy.orm import Session

from blockhost_backend.database.schema import Server
from blockhost_backend.orchestrator.resources import get_effective_server_resource_limits


def plan_player_limit(*, db: Session | None, server: Server) -> int:
    limits = get_effective_server_resource_limits(db=db, server=server)
    return max(0, int(limits.get("player_limit") or 0))


def clamp_max_players(
    requested: int | None,
    *,
    db: Session | None,
    server: Server,
    default: int | None = None,
) -> int | None:
    """Cap max_players to the active plan. In Personal edition, returns requested/default."""
    from blockhost_backend.edition import EDITION
    if EDITION == "personal":
        return requested or default or 20
    limit = plan_player_limit(db=db, server=server)
    if limit <= 0:
        return None
    base = requested if requested is not None else default
    if base is None:
        return limit
    return max(1, min(int(base), limit))


# ── Personal Edition Fallback Stubs ──────────────────────────────────────────
# Used by deployments, databases, domains, and templates when platform_billing
# is stripped at build time.

def check_spend_cap(user: Any, db: Any, *args: Any, **kwargs: Any) -> None:
    """Personal Edition stub: spend caps do not apply to self-hosted owners."""
    pass


def usage_hard_cap_hit(user: Any, db: Any, *args: Any, **kwargs: Any) -> bool:
    """Personal Edition stub: hard caps never triggered for self-hosted owners."""
    return False


def get_entitlements(user: Any = None, db: Any = None) -> dict[str, Any]:
    """Personal Edition stub: full unmetered hardware entitlements."""
    return {
        "tier": "personal",
        "max_apps": 999999,
        "max_databases": 999999,
        "custom_domains_enabled": True,
        "custom_domains": True,
        "analytics_enabled": True,
        "max_ram_mb": 65536,
        "max_ram_mb_per_app": 65536,
        "max_cpu": 64.0,
        "max_cpu_per_app": 64.0,
        "max_storage_mb_per_app": 1024000,
    }
