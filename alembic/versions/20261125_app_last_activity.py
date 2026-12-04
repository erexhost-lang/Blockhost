"""Track app activity time for plan-based idle suspension.

Revision ID: 20261125_app_activity
Revises: f7a8b9c0d1e2
"""

import sqlalchemy as sa
from alembic import op


revision = "20261125_app_activity"
down_revision = "f7a8b9c0d1e2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("app_deployments") as batch_op:
        batch_op.add_column(sa.Column("last_activity_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("app_deployments") as batch_op:
        batch_op.drop_column("last_activity_at")
