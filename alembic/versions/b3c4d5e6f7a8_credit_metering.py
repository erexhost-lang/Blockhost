"""credit metering: inference ledger reason, model prices, spend idempotency

Adds the 'inference' member to the blockcoinreason enum, the model_prices
table (USD per 1M input/output tokens, fnmatch-style model patterns) used to
price platform LLM usage, and processed_spend_keys for idempotent
/internal/credits/spend replays.

Revision ID: b3c4d5e6f7a8
Revises: a7b8c9d0e1f2
Create Date: 2026-10-02
"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "b3c4d5e6f7a8"
down_revision = "a7b8c9d0e1f2"
branch_labels = None
depends_on = None


def upgrade():
    # --- blockcoinreason enum gained the inference member ----------------------
    try:
        op.execute("ALTER TYPE blockcoinreason ADD VALUE IF NOT EXISTS 'inference'")
    except Exception:
        # SQLite (local dev) stores enums as VARCHAR — nothing to alter.
        pass

    # --- model prices -----------------------------------------------------------
    op.create_table(
        "model_prices",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("model_pattern", sa.String(120), nullable=False, unique=True),
        sa.Column("usd_per_mtok_input", sa.Numeric(12, 6), nullable=False),
        sa.Column("usd_per_mtok_output", sa.Numeric(12, 6), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )

    # --- spend idempotency -------------------------------------------------------
    op.create_table(
        "processed_spend_keys",
        sa.Column("key", sa.String(160), primary_key=True),
        sa.Column("charged_credits", sa.Integer(), nullable=False),
        sa.Column("balance_after", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )


def downgrade():
    op.drop_table("processed_spend_keys")
    op.drop_table("model_prices")
    # Enum member removal is not supported on Postgres; the 'inference' value
    # is left in place on downgrade.
