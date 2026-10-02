"""spend caps, personal access tokens, and schema drift repair

Aligns fresh databases with the current models (EncryptedJSON columns were
created as json by older migrations; the deploymentkind enum was missing the
xania value) and adds: subscriptions.monthly_spend_cap_usd, usage-period
alert tracking, and the personal_access_tokens table for CLI/CI auth.

Revision ID: a7b8c9d0e1f2
Revises: f6a7b8c9d0e1
Create Date: 2026-09-30
"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "a7b8c9d0e1f2"
down_revision = "f6a7b8c9d0e1"
branch_labels = None
depends_on = None


def upgrade():
    # --- drift repair: models use EncryptedJSON (Fernet-encrypted text) -------
    with op.batch_alter_table("app_deployments", schema=None) as batch_op:
        batch_op.alter_column(
            "env_vars",
            existing_type=sa.JSON(),
            type_=sa.Text(),
            postgresql_using="env_vars::text",
        )
    with op.batch_alter_table("deployment_revisions", schema=None) as batch_op:
        batch_op.alter_column(
            "env_snapshot",
            existing_type=sa.JSON(),
            type_=sa.Text(),
            postgresql_using="env_snapshot::text",
        )

    # --- drift repair: deploymentkind enum gained the xania member ------------
    try:
        op.execute("ALTER TYPE deploymentkind ADD VALUE IF NOT EXISTS 'xania'")
    except Exception:
        # SQLite (local dev) stores enums as VARCHAR — nothing to alter.
        pass

    # --- spend caps ------------------------------------------------------------
    with op.batch_alter_table("subscriptions", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("monthly_spend_cap_usd", sa.Numeric(12, 2), nullable=True)
        )
    with op.batch_alter_table("usage_periods", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("spend_warning_sent_at", sa.DateTime(), nullable=True)
        )
        batch_op.add_column(
            sa.Column("cap_suspended_at", sa.DateTime(), nullable=True)
        )

    # --- personal access tokens -------------------------------------------------
    op.create_table(
        "personal_access_tokens",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", name="fk_pat_user_id_users"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("token_prefix", sa.String(length=16), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=True),
        sa.Column("last_used_at", sa.DateTime(), nullable=True),
        sa.Column("revoked_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash", name="uq_personal_access_tokens_token_hash"),
    )
    op.create_index(
        "ix_personal_access_tokens_user_id",
        "personal_access_tokens",
        ["user_id"],
    )


def downgrade():
    op.drop_index(
        "ix_personal_access_tokens_user_id", table_name="personal_access_tokens"
    )
    op.drop_table("personal_access_tokens")

    with op.batch_alter_table("usage_periods", schema=None) as batch_op:
        batch_op.drop_column("cap_suspended_at")
        batch_op.drop_column("spend_warning_sent_at")
    with op.batch_alter_table("subscriptions", schema=None) as batch_op:
        batch_op.drop_column("monthly_spend_cap_usd")

    # Env-column type changes are intentionally not reverted: the models
    # require text columns and downgrading would break writes immediately.
