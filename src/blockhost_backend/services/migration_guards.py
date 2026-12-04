"""Guards for cross-node migrations (cooldown + hourly rate limit)."""

from __future__ import annotations

import logging
from collections import deque
from datetime import datetime, timedelta, timezone
from threading import Lock

from sqlalchemy.orm import Session

from blockhost_backend.config.config_manager import get_settings
from blockhost_backend.database.schema import Server, utcnow

logger = logging.getLogger(__name__)

_LAST_MIGRATED_KEY = "last_migrated_at"

_migration_times: deque[datetime] = deque()
_migration_lock = Lock()


def _parse_iso(value: object) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def server_last_migrated_at(server: Server) -> datetime | None:
    cfg = server.mc_config or {}
    return _parse_iso(cfg.get(_LAST_MIGRATED_KEY))


def mark_server_migrated(db: Session, server: Server) -> None:
    """Record migration time on the server for per-server cooldown."""
    cfg = dict(server.mc_config or {})
    cfg[_LAST_MIGRATED_KEY] = utcnow().isoformat()
    server.mc_config = cfg
    db.add(server)


def server_in_migration_cooldown(server: Server) -> bool:
    settings = get_settings()
    cooldown = max(0, settings.migration_cooldown_seconds)
    if cooldown <= 0:
        return False
    last = server_last_migrated_at(server)
    if last is None:
        return False
    return utcnow() - last < timedelta(seconds=cooldown)


def can_run_migration_now(*, record: bool = False) -> bool:
    """Global hourly migration budget (process-local; one worker assumed)."""
    settings = get_settings()
    limit = max(0, settings.max_migrations_per_hour)
    if limit <= 0:
        return True

    now = utcnow()
    cutoff = now - timedelta(hours=1)
    with _migration_lock:
        while _migration_times and _migration_times[0] < cutoff:
            _migration_times.popleft()
        if len(_migration_times) >= limit:
            logger.warning(
                "Migration hourly cap reached (%d/%d in last hour)",
                len(_migration_times),
                limit,
            )
            return False
        if record:
            _migration_times.append(now)
        return True


def record_migration() -> None:
    can_run_migration_now(record=True)


import tarfile
import re
from pathlib import Path
import httpx
from blockhost_backend.database.schema import DatabaseInstance, Node

DESTRUCTIVE_DDL_PATTERNS = [
    re.compile(r"\bDROP\s+TABLE\b", re.IGNORECASE),
    re.compile(r"\bDROP\s+COLUMN\b", re.IGNORECASE),
    re.compile(r"\bTRUNCATE\s+(TABLE\s+)?", re.IGNORECASE),
    re.compile(r"\bop\.drop_column\(", re.IGNORECASE),
    re.compile(r"\bop\.drop_table\(", re.IGNORECASE),
    re.compile(r"\bmigrations\.DeleteModel\(", re.IGNORECASE),
    re.compile(r"\bmigrations\.RemoveField\(", re.IGNORECASE),
]

MIGRATION_FILE_EXTS = {".py", ".sql", ".prisma"}


def scan_archive_for_schema_changes(tar_path: Path | str) -> tuple[bool, list[str]]:
    """Scan archive (.tar.gz) for potential destructive schema migrations."""
    tar_path = Path(tar_path)
    if not tar_path.exists() or not tar_path.is_file():
        return False, []

    warnings: list[str] = []
    has_destructive = False

    try:
        with tarfile.open(tar_path, mode="r:gz") as tar:
            for member in tar.getmembers():
                if not member.isreg():
                    continue
                name_lower = member.name.lower()
                suffix = Path(name_lower).suffix
                # Check migration dirs or relevant file types
                is_migration = (
                    "migration" in name_lower
                    or "alembic" in name_lower
                    or "prisma" in name_lower
                    or suffix in MIGRATION_FILE_EXTS
                )
                if not is_migration or member.size > 2 * 1024 * 1024:
                    continue

                try:
                    f = tar.extractfile(member)
                    if not f:
                        continue
                    text = f.read().decode("utf-8", errors="ignore")
                    for pat in DESTRUCTIVE_DDL_PATTERNS:
                        match = pat.search(text)
                        if match:
                            has_destructive = True
                            warnings.append(f"{member.name}: detected destructive pattern '{match.group(0)}'")
                except Exception:
                    continue
    except Exception as exc:
        logger.warning("Failed to scan archive %s for schema changes: %s", tar_path, exc)

    return has_destructive, warnings


def create_pre_deploy_database_snapshot(
    db: Session,
    db_instance: DatabaseInstance,
    tag: str,
) -> str | None:
    """Trigger an atomic pre-deploy database snapshot before container cutover."""
    from blockhost_backend.services.agent_client import agent_headers, agent_base_url, agent_verify_kwargs
    from blockhost_backend.api.databases_backups import _get_s3_prefix, _database_password

    node = db.get(Node, db_instance.node_id) if db_instance.node_id else None
    if not node or not node.ip_address:
        logger.warning("Cannot snapshot DB %s: no node assigned", db_instance.id)
        return None

    timestamp = utcnow().strftime("%Y%m%d_%H%M%S")
    clean_tag = re.sub(r"[^a-zA-Z0-9_\-]", "", tag)[:40]
    s3_key = f"{_get_s3_prefix(db_instance.id)}{timestamp}_pre_deploy_{clean_tag}.backup"

    agent_url = f"{agent_base_url(node)}/agent/databases/{db_instance.id}/backup"
    payload = {
        "engine": db_instance.engine.value,
        "username": db_instance.db_username,
        "password": _database_password(db_instance),
        "database": db_instance.db_name,
        "s3_key": s3_key,
    }

    try:
        with httpx.Client(timeout=120.0, trust_env=False, **agent_verify_kwargs()) as client:
            resp = client.post(agent_url, headers=agent_headers(node), json=payload)
            resp.raise_for_status()
            logger.info("Pre-deploy snapshot created for DB %s: %s", db_instance.id, s3_key)
            return s3_key
    except Exception as exc:
        logger.error("Failed to create pre-deploy snapshot for DB %s: %s", db_instance.id, exc)
        return None

