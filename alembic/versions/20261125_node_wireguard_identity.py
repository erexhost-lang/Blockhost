"""Record private WireGuard node identity."""
import sqlalchemy as sa
from alembic import op

revision = "20261125_node_wireguard"
down_revision = "20261125_studio_web_runtime"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("nodes") as batch_op:
        batch_op.add_column(sa.Column("wireguard_address", sa.String(64), nullable=True))
        batch_op.add_column(sa.Column("wireguard_public_key", sa.String(64), nullable=True))
        batch_op.create_index("ix_nodes_wireguard_address", ["wireguard_address"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("nodes") as batch_op:
        batch_op.drop_index("ix_nodes_wireguard_address")
        batch_op.drop_column("wireguard_public_key")
        batch_op.drop_column("wireguard_address")
