"""add paddle_customer_id to users

Captured from Paddle webhooks so the monthly usage-overage invoice job can
charge the customer's payment method on file (collection_mode=automatic).

Revision ID: f6a7b8c9d0e1
Revises: e5f6a7b8c9d0
Create Date: 2026-09-30
"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "f6a7b8c9d0e1"
down_revision = "e5f6a7b8c9d0"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.add_column(sa.Column("paddle_customer_id", sa.String(length=128), nullable=True))


def downgrade():
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.drop_column("paddle_customer_id")
