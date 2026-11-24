"""Cross-node workload migration entry point.

Migration stays fail-closed until snapshots can recreate and verify complete
app and database configurations on a target node before traffic cutover.
"""

from __future__ import annotations

from typing import Any
import uuid

from sqlalchemy.orm import Session

from blockhost_backend.services.ingress import IngressService


def migrate_user_between_nodes(
    user_id: uuid.UUID | str,
    source_node_id: uuid.UUID | str,
    target_node_id: uuid.UUID | str,
    db: Session,
    ingress_service: IngressService | None = None,
    verify_health: bool = True,
) -> dict[str, Any]:
    """Reject the legacy unsafe migration path without touching customer data."""
    raise RuntimeError(
        "Cross-node migration is temporarily unavailable: verified workload "
        "snapshots and target cutover are not implemented. No workloads were "
        "stopped or changed."
    )
