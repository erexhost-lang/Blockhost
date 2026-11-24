"""Cent-denominated wallet helpers.

Wallet amounts are integer cents: 100 credits = USD $1.00. Callers must keep
the user row locked for spend operations and commit the entry with its product
state change in the same database transaction.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from blockhost_backend.database.schema import CreditLedgerEntry, User


def append_credit_entry(
    db: Session,
    *,
    user: User,
    amount_credits: int,
    entry_type: str,
    product: str,
    idempotency_key: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> CreditLedgerEntry:
    """Append a wallet entry and update the materialized balance atomically."""
    if amount_credits == 0:
        raise ValueError("Credit ledger entries must be non-zero")
    if idempotency_key:
        existing = db.execute(
            select(CreditLedgerEntry).where(CreditLedgerEntry.idempotency_key == idempotency_key)
        ).scalars().first()
        if existing:
            return existing

    entry = CreditLedgerEntry(
        user_id=user.id,
        amount_credits=int(amount_credits),
        entry_type=entry_type,
        product=product,
        idempotency_key=idempotency_key,
        metadata_json=metadata or {},
    )
    user.blockcoin_balance += int(amount_credits)
    db.add(entry)
    return entry
