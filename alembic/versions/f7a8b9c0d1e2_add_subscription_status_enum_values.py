"""Add subscription statuses used by the current billing model.

Revision ID: f7a8b9c0d1e2
Revises: f1a2b3c4d5e6
"""

from alembic import op


revision = "f7a8b9c0d1e2"
down_revision = "f1a2b3c4d5e6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TYPE billingsubscriptionstatus ADD VALUE IF NOT EXISTS 'past_due'")
    op.execute("ALTER TYPE billingsubscriptionstatus ADD VALUE IF NOT EXISTS 'evacuating'")


def downgrade() -> None:
    # PostgreSQL enum values are intentionally not removed; existing rows or
    # newer application code may already depend on them.
    pass
