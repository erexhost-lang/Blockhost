"""Allow apps without persistent storage and opt selected deploys in.

Revision ID: 20261125_persistent_storage
Revises: 20261125_vps_ssh_key
"""

import sqlalchemy as sa
from alembic import op


revision = "20261125_persistent_storage"
down_revision = "20261125_vps_ssh_key"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Existing deployments keep their /data mount; new deployments opt in.
    with op.batch_alter_table("app_deployments") as batch_op:
        batch_op.alter_column(
            "volume_mount_path",
            existing_type=sa.String(length=512),
            nullable=True,
            existing_nullable=False,
        )


def downgrade() -> None:
    # Keep downgrade safe for new deployments that have no mount configured.
    op.execute("UPDATE app_deployments SET volume_mount_path = '/data' WHERE volume_mount_path IS NULL")
    with op.batch_alter_table("app_deployments") as batch_op:
        batch_op.alter_column(
            "volume_mount_path",
            existing_type=sa.String(length=512),
            nullable=False,
            existing_nullable=True,
        )
