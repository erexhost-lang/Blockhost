"""Complete production schema alignment for all core and reseller models.

Revision ID: ea1b2c3d4e5f
Revises: d9e0f1a2b3c4
Create Date: 2026-10-18
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision = "ea1b2c3d4e5f"
down_revision = "d9e0f1a2b3c4"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"

    def add_missing_columns(table: str, columns: list[sa.Column]) -> None:
        present = {column["name"] for column in sa.inspect(bind).get_columns(table)}
        for column in columns:
            if column.name not in present:
                op.add_column(table, column)
                present.add(column.name)

    # 1. Enums (PostgreSQL-specific)
    if is_postgres:
        # Extend nodestate enum with 'reclaimable'
        op.execute("ALTER TYPE nodestate ADD VALUE IF NOT EXISTS 'reclaimable'")

        # Create plantier enum
        op.execute(
            """
            DO $$
            BEGIN
                IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'plantier') THEN
                    CREATE TYPE plantier AS ENUM ('SANDBOX', 'HOBBY', 'PRO_VPS');
                END IF;
            END$$;
            """
        )

        # Create nodetype enum
        op.execute(
            """
            DO $$
            BEGIN
                IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'nodetype') THEN
                    CREATE TYPE nodetype AS ENUM ('SHARED_POOL', 'DEDICATED_VPS');
                END IF;
            END$$;
            """
        )

        plantier_type = postgresql.ENUM("SANDBOX", "HOBBY", "PRO_VPS", name="plantier", create_type=False)
        nodetype_type = postgresql.ENUM("SHARED_POOL", "DEDICATED_VPS", name="nodetype", create_type=False)
        serverflavor_type = postgresql.ENUM(
            "BEDROCK", "JAVA_VANILLA", "PAPER", "PURPUR", "FABRIC", "FORGE", "NEOFORGE",
            name="serverflavor",
            create_type=False,
        )
    else:
        plantier_type = sa.String(length=16)
        nodetype_type = sa.String(length=16)
        serverflavor_type = sa.String(length=32)

    # 2. Table: runtime_binaries (Core)
    if not sa.inspect(bind).has_table("runtime_binaries"):
        op.create_table(
            "runtime_binaries",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column("game", sa.String(length=64), nullable=False, server_default="minecraft"),
            sa.Column("edition", sa.String(length=64), nullable=False),
            sa.Column("flavor", serverflavor_type, nullable=False),
            sa.Column("version", sa.String(length=64), nullable=False),
            sa.Column("executable_path", sa.String(length=512), nullable=False),
            sa.Column("checksum_sha256", sa.String(length=64), nullable=True),
            sa.Column("installed", sa.Boolean(), nullable=False, server_default=sa.text("false" if is_postgres else "0")),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint("flavor", "version", name="uq_runtime_binaries_flavor_version"),
        )

    # 3. Table: user_archives (Reseller)
    if not sa.inspect(bind).has_table("user_archives"):
        op.create_table(
            "user_archives",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("archive_name", sa.String(length=255), nullable=False),
            sa.Column("storage_path", sa.String(length=512), nullable=False),
            sa.Column("checksum_sha256", sa.String(length=64), nullable=False),
            sa.Column("size_bytes", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
            sa.Column("node_id", sa.Uuid(), sa.ForeignKey("nodes.id"), nullable=True),
            sa.Column("manifest_data", sa.JSON(), nullable=True),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="completed"),
            sa.Column("encryption_key", sa.String(length=255), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        )

    # 4. Columns: app_deployments
    add_missing_columns("app_deployments", [
        sa.Column("auto_sleep", sa.Boolean(), nullable=False, server_default=sa.text("false" if is_postgres else "0")),
    ])

    # 5. Columns: nodes
    add_missing_columns("nodes", [
        sa.Column("node_type", nodetype_type, nullable=False, server_default=sa.text("'SHARED_POOL'")),
        sa.Column("owner_user_id", sa.Uuid(), nullable=True),
        sa.Column("registration_token_hash", sa.String(length=64), nullable=True),
        sa.Column("allocated_ram_mb", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("public_ipv4", sa.String(length=64), nullable=True),
        sa.Column("ssh_port", sa.Integer(), nullable=False, server_default=sa.text("22")),
    ])
    if is_postgres and not any(
        fk.get("constrained_columns") == ["owner_user_id"]
        for fk in sa.inspect(bind).get_foreign_keys("nodes")
    ):
        op.create_foreign_key("nodes_owner_user_id_fkey", "nodes", "users", ["owner_user_id"], ["id"])

    # 6. Columns: subscriptions
    add_missing_columns("subscriptions", [
        sa.Column("plan_tier", sa.String(length=32), nullable=True),
    ])

    # 7. Columns: users
    add_missing_columns("users", [
        sa.Column("ai_credits_balance", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("plan_tier", plantier_type, nullable=False, server_default=sa.text("'SANDBOX'")),
        sa.Column("openrouter_key_hash", sa.String(length=128), nullable=True),
        sa.Column("openrouter_api_key_encrypted", sa.Text(), nullable=True),
        sa.Column("openrouter_limit_usd", sa.Float(), nullable=False, server_default=sa.text("0.0")),
        sa.Column("openrouter_synced_usage_usd", sa.Float(), nullable=False, server_default=sa.text("0.0")),
    ])


def downgrade():
    op.drop_table("user_archives")
    op.drop_table("runtime_binaries")

    with op.batch_alter_table("users") as batch:
        batch.drop_column("openrouter_synced_usage_usd")
        batch.drop_column("openrouter_limit_usd")
        batch.drop_column("openrouter_api_key_encrypted")
        batch.drop_column("openrouter_key_hash")
        batch.drop_column("plan_tier")
        batch.drop_column("ai_credits_balance")

    with op.batch_alter_table("subscriptions") as batch:
        batch.drop_column("plan_tier")

    with op.batch_alter_table("nodes") as batch:
        batch.drop_constraint("nodes_owner_user_id_fkey", type_="foreignkey")
        batch.drop_column("ssh_port")
        batch.drop_column("public_ipv4")
        batch.drop_column("allocated_ram_mb")
        batch.drop_column("registration_token_hash")
        batch.drop_column("owner_user_id")
        batch.drop_column("node_type")

    with op.batch_alter_table("app_deployments") as batch:
        batch.drop_column("auto_sleep")
