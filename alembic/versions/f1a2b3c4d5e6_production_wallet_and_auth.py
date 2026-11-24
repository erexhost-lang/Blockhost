"""Use cent-denominated wallet credits and add production auth/billing state.

Revision ID: f1a2b3c4d5e6
Revises: ea1b2c3d4e5f
"""

from __future__ import annotations

import uuid
import json

import sqlalchemy as sa
from alembic import op

revision = "f1a2b3c4d5e6"
down_revision = "ea1b2c3d4e5f"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()

    with op.batch_alter_table("users") as batch:
        batch.alter_column("blockcoin_balance", existing_type=sa.Integer(), type_=sa.BigInteger(), nullable=False)
        batch.add_column(sa.Column("password_reset_token_hash", sa.String(64), nullable=True))
        batch.add_column(sa.Column("password_reset_expires_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("admin_totp_secret", sa.String(255), nullable=True))
        batch.add_column(sa.Column("admin_totp_pending_secret", sa.String(255), nullable=True))
        batch.add_column(sa.Column("admin_totp_enabled", sa.Boolean(), nullable=False, server_default=sa.false()))

    with op.batch_alter_table("blockcoin_ledger") as batch:
        batch.alter_column("amount", existing_type=sa.Integer(), type_=sa.BigInteger(), nullable=False)

    with op.batch_alter_table("processed_spend_keys") as batch:
        batch.alter_column("charged_credits", existing_type=sa.Integer(), type_=sa.BigInteger(), nullable=False)
        batch.alter_column("balance_after", existing_type=sa.Integer(), type_=sa.BigInteger(), nullable=False)

    with op.batch_alter_table("personal_access_tokens") as batch:
        batch.add_column(
            sa.Column("scopes", sa.JSON(), nullable=False, server_default=sa.text("'[\"*\"]'"))
        )

    with op.batch_alter_table("subscriptions") as batch:
        batch.add_column(sa.Column("cancel_at_period_end", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch.add_column(sa.Column("provider_event_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("grace_period_ends_at", sa.DateTime(timezone=True), nullable=True))

    # Preserve the old wallet's documented face value (1 old credit = $1)
    # while switching to the new denomination (100 credits = $1). VPS SKUs
    # already use cents and therefore now share the same unit.
    bind.execute(sa.text("UPDATE users SET blockcoin_balance = blockcoin_balance * 100"))
    bind.execute(sa.text("UPDATE blockcoin_ledger SET amount = amount * 100"))
    bind.execute(sa.text("UPDATE processed_spend_keys SET charged_credits = charged_credits * 100, balance_after = balance_after * 100"))

    op.create_table(
        "credit_ledger_entries",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("amount_credits", sa.BigInteger(), nullable=False),
        sa.Column("entry_type", sa.String(32), nullable=False),
        sa.Column("product", sa.String(40), nullable=False, server_default="platform"),
        sa.Column("idempotency_key", sa.String(160), nullable=True),
        sa.Column("metadata", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key", name="uq_credit_ledger_idempotency_key"),
    )
    op.create_index("ix_credit_ledger_entries_user_id", "credit_ledger_entries", ["user_id"])

    # Copy legacy history, then record a reconciliation entry for any historical
    # direct balance edits so ledger sum == wallet balance at cutover.
    rows = bind.execute(sa.text("SELECT id, user_id, amount, reason, metadata, created_at FROM blockcoin_ledger")).mappings()
    copied_by_user: dict[str, int] = {}
    for row in rows:
        amount = int(row["amount"] or 0)
        legacy_meta = row["metadata"] or {}
        if isinstance(legacy_meta, str):
            try:
                legacy_meta = json.loads(legacy_meta)
            except (TypeError, ValueError):
                legacy_meta = {}
        pack = legacy_meta.get("pack") if isinstance(legacy_meta, dict) else None
        pack_usd = {"ai_500": 6, "starter": 10, "growth": 50, "scale": 100}.get(pack)
        if str(row["reason"]).lower().endswith("purchase") and pack_usd is not None:
            # Old webhook pack quantities did not use a single USD conversion.
            # Preserve their documented purchase price, not an arbitrary 100x.
            amount = pack_usd * 100
            bind.execute(sa.text("UPDATE blockcoin_ledger SET amount=:amount WHERE id=:id"), {"amount": amount, "id": row["id"]})
        user_id = str(row["user_id"])
        copied_by_user[user_id] = copied_by_user.get(user_id, 0) + amount
        bind.execute(
            sa.text(
                "INSERT INTO credit_ledger_entries "
                "(id,user_id,amount_credits,entry_type,product,idempotency_key,metadata,created_at) "
                "VALUES (:id,:user_id,:amount,:entry_type,:product,:key,:metadata,:created_at)"
            ),
            {
                "id": str(uuid.uuid4()),
                "user_id": row["user_id"],
                "amount": amount,
                "entry_type": "legacy_import",
                "product": "legacy",
                "key": None,
                "metadata": json.dumps({"legacy_transaction_id": str(row["id"]), "reason": str(row["reason"]), "metadata": legacy_meta}),
                "created_at": row["created_at"],
            },
        )

    for row in bind.execute(sa.text("SELECT id, blockcoin_balance FROM users")).mappings():
        user_id = str(row["id"])
        expected = int(row["blockcoin_balance"] or 0)
        adjustment = expected - copied_by_user.get(user_id, 0)
        if adjustment:
            bind.execute(
                sa.text(
                    "INSERT INTO credit_ledger_entries "
                    "(id,user_id,amount_credits,entry_type,product,idempotency_key,metadata,created_at) "
                    "VALUES (:id,:user_id,:amount,'opening_balance','migration',NULL,:metadata,CURRENT_TIMESTAMP)"
                ),
                {"id": str(uuid.uuid4()), "user_id": row["id"], "amount": adjustment,
                 "metadata": json.dumps({"reconciles_legacy_balance": True})},
            )


def downgrade() -> None:
    # Reversing denomination after customers have received or spent cent-based
    # credits would destroy value. Keep this migration forward-only.
    raise RuntimeError("Wallet denomination migration is irreversible; restore a pre-migration backup instead")
