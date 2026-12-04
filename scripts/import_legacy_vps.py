#!/usr/bin/env python3
"""Idempotently import legacy customer VPS records into Core.

Run with VPS_DATABASE_URL set. Default is a dry run; pass --apply only after
reviewing the JSON reconciliation report. Rows with missing Core owners or
conflicting provider IDs are never written.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import MetaData, Table, create_engine, select

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from blockhost_backend.database.db import SessionLocal  # noqa: E402
from blockhost_backend.database.schema import (  # noqa: E402
    CustomerVpsDeploymentReference,
    CustomerVpsEvent,
    CustomerVpsInstance,
    User,
)


def _dt(value):
    if value is None:
        return datetime.now(timezone.utc)
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="write rows (default is dry-run)")
    args = parser.parse_args()
    source_url = os.getenv("VPS_DATABASE_URL", "").strip()
    if not source_url:
        parser.error("set VPS_DATABASE_URL to the legacy VPS service database")

    source = create_engine(source_url, pool_pre_ping=True)
    metadata = MetaData()
    metadata.reflect(bind=source, only=["vps_instances", "app_deploys", "instance_events"])
    if "vps_instances" not in metadata.tables:
        parser.error("legacy database has no vps_instances table")
    instances = metadata.tables["vps_instances"]
    deploys = metadata.tables.get("app_deploys")
    events = metadata.tables.get("instance_events")

    report = {"mode": "apply" if args.apply else "dry-run", "source_instances": 0, "would_import": 0, "already_imported": 0, "existing_differences": [], "missing_owner": [], "provider_id_conflicts": [], "deployment_refs": 0, "events": 0, "errors": []}
    with source.connect() as src, SessionLocal() as dst:
        rows = src.execute(select(instances)).mappings().all()
        report["source_instances"] = len(rows)
        for row in rows:
            legacy_id = UUID(str(row["id"]))
            owner_id = UUID(str(row["user_id"]))
            existing = dst.get(CustomerVpsInstance, legacy_id)
            if existing:
                report["already_imported"] += 1
                differences = {}
                for label, legacy_value, core_value in (
                    ("owner_id", str(row["user_id"]), str(existing.owner_id)),
                    ("provider_instance_id", row.get("contabo_instance_id"), existing.provider_instance_id),
                ):
                    if legacy_value != core_value:
                        differences[label] = {"legacy": legacy_value, "core": core_value}
                if differences:
                    report["existing_differences"].append({"legacy_id": str(legacy_id), "fields": differences})
                continue
            if not dst.get(User, owner_id):
                report["missing_owner"].append(str(legacy_id))
                continue
            provider_id = row.get("contabo_instance_id")
            conflict = dst.execute(select(CustomerVpsInstance).where(CustomerVpsInstance.provider_instance_id == provider_id)).scalar_one_or_none() if provider_id else None
            if conflict:
                report["provider_id_conflicts"].append({"legacy_id": str(legacy_id), "provider_instance_id": provider_id, "core_id": str(conflict.id)})
                continue
            report["would_import"] += 1
            if not args.apply:
                continue

            dst.add(CustomerVpsInstance(
                id=legacy_id,
                legacy_instance_id=legacy_id,
                owner_id=owner_id,
                plan_sku=row.get("plan_sku") or "legacy-unknown",
                region=row.get("region") or "EU",
                provider_instance_id=provider_id,
                ipv4=row.get("ipv4"),
                ipv6=row.get("ipv6"),
                hostname=row.get("hostname") or "",
                ssh_public_key=row.get("ssh_public_key"),
                status=str(row.get("state") or "failed").split(".")[-1],
                status_detail=row.get("state_detail"),
                suspend_reason=row.get("suspend_reason"),
                provider_details={"source": "legacy-vps-service", "source_table": "vps_instances"},
                legacy_bootstrap_secret_ciphertext=row.get("bootstrap_secret"),
                agent_token_hash=row.get("agent_token_hash"),
                agent_last_seen=row.get("agent_last_seen"),
                billing_subscription_id=row.get("paddle_subscription_id"),
                billing_customer_id=row.get("paddle_customer_id"),
                activated_at=row.get("activated_at"),
                created_at=_dt(row.get("created_at")),
                updated_at=_dt(row.get("updated_at")),
            ))
            if deploys is not None:
                for dep in src.execute(select(deploys).where(deploys.c.instance_id == legacy_id)).mappings():
                    dst.add(CustomerVpsDeploymentReference(
                        id=UUID(str(dep["id"])), vps_id=legacy_id, kind=dep.get("kind") or "unknown",
                        source_ref=dep.get("source_ref"), domain=dep.get("domain"),
                        status=dep.get("state") or "unknown", created_at=_dt(dep.get("created_at")),
                    ))
                    report["deployment_refs"] += 1
            if events is not None:
                for event in src.execute(select(events).where(events.c.instance_id == legacy_id)).mappings():
                    dst.add(CustomerVpsEvent(
                        id=UUID(str(event["id"])), vps_id=legacy_id,
                        event_type=event.get("type") or "legacy", payload=event.get("payload") or {},
                        created_at=_dt(event.get("created_at")),
                    ))
                    report["events"] += 1
            try:
                dst.flush()
                if args.apply:
                    dst.commit()
            except Exception as exc:
                dst.rollback()
                report["errors"].append({"legacy_id": str(legacy_id), "error": type(exc).__name__})
    source.dispose()
    print(json.dumps(report, indent=2, default=str))
    return 1 if report["missing_owner"] or report["provider_id_conflicts"] or report["existing_differences"] or report["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
