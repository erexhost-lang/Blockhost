"""Add the Studio server runtime deployment kind."""
from alembic import op
from sqlalchemy.engine import Connection

revision = "20261125_studio_web_runtime"
down_revision = "20261125_persistent_storage"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn: Connection = op.get_bind()
    if conn.dialect.name == "postgresql":
        op.execute("ALTER TYPE deploymentkind ADD VALUE IF NOT EXISTS 'studio_web'")


def downgrade() -> None:
    # PostgreSQL enum values cannot be removed safely while rows may use them.
    pass
