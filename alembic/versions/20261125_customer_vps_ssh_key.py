"""Store customer SSH public keys for dedicated VPS bootstrap.

Revision ID: 20261125_vps_ssh_key
Revises: 20261125_app_activity
"""

import sqlalchemy as sa
from alembic import op


revision = "20261125_vps_ssh_key"
down_revision = "20261125_app_activity"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("nodes") as batch_op:
        batch_op.add_column(sa.Column("ssh_public_key", sa.String(length=2048), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("nodes") as batch_op:
        batch_op.drop_column("ssh_public_key")
