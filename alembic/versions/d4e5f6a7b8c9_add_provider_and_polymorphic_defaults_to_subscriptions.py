"""add provider and polymorphic defaults to subscriptions

Completes the polymorphic billing schema:
- `provider` identifies the Merchant of Record that owns the subscription
  ('paddle' in production, 'manual' for locally seeded / comped subscriptions).
- `resource_type` becomes NOT NULL with a 'minecraft_server' server default,
  because every legacy row created before the polymorphic refactor was a
  Minecraft (Erex) server subscription. resource_id stays nullable so that
  user-level 'platform' (Blockhost Pro) subscriptions have no resource target.

Revision ID: d4e5f6a7b8c9
Revises: c10d569de78e
Create Date: 2026-09-30
"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "d4e5f6a7b8c9"
down_revision = "c10d569de78e"
branch_labels = None
depends_on = None


def upgrade():
    # Backfill legacy NULLs before enforcing NOT NULL.
    op.execute(
        "UPDATE subscriptions SET resource_type = 'minecraft_server' WHERE resource_type IS NULL"
    )

    with op.batch_alter_table("subscriptions", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("provider", sa.String(length=64), nullable=False, server_default="paddle")
        )
        batch_op.alter_column(
            "resource_type",
            existing_type=sa.String(length=64),
            nullable=False,
            server_default="minecraft_server",
        )


def downgrade():
    with op.batch_alter_table("subscriptions", schema=None) as batch_op:
        batch_op.alter_column(
            "resource_type",
            existing_type=sa.String(length=64),
            nullable=True,
            server_default=None,
        )
        batch_op.drop_column("provider")
