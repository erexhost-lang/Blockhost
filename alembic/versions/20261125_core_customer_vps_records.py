"""Create Core-owned customer VPS lifecycle and legacy reference tables."""
import sqlalchemy as sa
from alembic import op

revision = "20261125_core_vps_records"
down_revision = "20261125_node_wireguard"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "customer_vps_instances",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("legacy_instance_id", sa.Uuid(), nullable=False, unique=True),
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("plan_sku", sa.String(40), nullable=False),
        sa.Column("region", sa.String(20), nullable=False),
        sa.Column("provider_instance_id", sa.String(40), nullable=True, unique=True),
        sa.Column("ipv4", sa.String(45)),
        sa.Column("ipv6", sa.String(120)),
        sa.Column("hostname", sa.String(120), nullable=False),
        sa.Column("ssh_public_key", sa.String(2048)),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("status_detail", sa.String(200)),
        sa.Column("suspend_reason", sa.String(200)),
        sa.Column("provider_details", sa.Text(), nullable=False),
        sa.Column("legacy_bootstrap_secret_ciphertext", sa.Text()),
        sa.Column("agent_token_hash", sa.String(64)),
        sa.Column("agent_last_seen", sa.DateTime(timezone=True)),
        sa.Column("agent_metrics", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("billing_subscription_id", sa.String(100)),
        sa.Column("billing_customer_id", sa.String(100)),
        sa.Column("activated_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    for name, column in (("ix_customer_vps_instances_legacy_instance_id", "legacy_instance_id"), ("ix_customer_vps_instances_owner_id", "owner_id"), ("ix_customer_vps_instances_provider_instance_id", "provider_instance_id"), ("ix_customer_vps_instances_status", "status")):
        op.create_index(name, "customer_vps_instances", [column], unique=False)

    op.create_table(
        "customer_vps_deployment_references",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("vps_id", sa.Uuid(), sa.ForeignKey("customer_vps_instances.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("source_ref", sa.Text()),
        sa.Column("domain", sa.String(200)),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_customer_vps_deployment_references_vps_id", "customer_vps_deployment_references", ["vps_id"])

    op.create_table(
        "customer_vps_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("vps_id", sa.Uuid(), sa.ForeignKey("customer_vps_instances.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_type", sa.String(60), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_customer_vps_events_vps_id", "customer_vps_events", ["vps_id"])


def downgrade() -> None:
    op.drop_table("customer_vps_events")
    op.drop_table("customer_vps_deployment_references")
    op.drop_table("customer_vps_instances")
