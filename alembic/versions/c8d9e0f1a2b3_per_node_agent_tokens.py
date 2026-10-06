"""per-node agent tokens (encrypted) + failed_jobs dead-letter table

nodes.agent_token_encrypted stores the Fernet-encrypted per-node agent token
(EncryptedString) so the control plane can authenticate to each node's agent
individually instead of sharing WORKER_AGENT_TOKEN fleet-wide. failed_jobs is
the dead-letter record for Celery tasks that exhausted retries.

Revision ID: c8d9e0f1a2b3
Revises: b3c4d5e6f7a8
Create Date: 2026-10-03
"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "c8d9e0f1a2b3"
down_revision = "b3c4d5e6f7a8"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("nodes", sa.Column("agent_token_encrypted", sa.String(length=2048), nullable=True))
    op.create_table(
        "failed_jobs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("task", sa.String(length=255), nullable=False, index=True),
        sa.Column("task_id", sa.String(length=64), nullable=True),
        sa.Column("args_json", sa.JSON(), nullable=False),
        sa.Column("error", sa.Text(), nullable=False),
        sa.Column("failed_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    op.drop_table("failed_jobs")
    op.drop_column("nodes", "agent_token_encrypted")
