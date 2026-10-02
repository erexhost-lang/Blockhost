"""platform paas billing (Vercel-style Hobby/Pro/Enterprise + usage metering)

Blockhost is the PaaS center: the platform subscription (resource_type='platform')
now references a PlatformPlan (hobby/pro/enterprise) instead of a Minecraft plan.
Usage-based pricing is metered into usage_events/usage_periods.

- platform_plans: pricing + entitlements JSON per tier (seeded hobby/pro/enterprise)
- usage_events / usage_periods: per-user metered compute (GB-hr) and bandwidth (GB)
- subscriptions.platform_plan_id (nullable FK); plan_id relaxed to nullable for
  platform subscriptions (Erex/Minecraft subscriptions keep using plan_id)

Revision ID: e5f6a7b8c9d0
Revises: d4e5f6a7b8c9
Create Date: 2026-09-30
"""

import json

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "e5f6a7b8c9d0"
down_revision = "d4e5f6a7b8c9"
branch_labels = None
depends_on = None


_HOBBY = {
    "max_apps": 3,
    "max_databases": 1,
    "max_ram_mb_per_app": 1024,
    "max_cpu_per_app": 1.0,
    "max_storage_mb_per_app": 5120,
    "custom_domains": False,
    "auto_sleep_minutes": 15,
    "included_bandwidth_gb": 50,
    "included_compute_gb_hr": 150,
    "monthly_credit_usd": 0.0,
    "bandwidth_overage_per_gb": None,
    "compute_overage_per_gb_hr": None,
    "teams": False,
}
_PRO = {
    "max_apps": 25,
    "max_databases": 10,
    "max_ram_mb_per_app": 4096,
    "max_cpu_per_app": 2.0,
    "max_storage_mb_per_app": 20480,
    "custom_domains": True,
    "auto_sleep_minutes": None,
    "included_bandwidth_gb": 1000,
    "included_compute_gb_hr": 2000,
    "monthly_credit_usd": 20.0,
    "bandwidth_overage_per_gb": 0.15,
    "compute_overage_per_gb_hr": 0.0125,
    "teams": True,
}
_ENTERPRISE = {
    "max_apps": -1,
    "max_databases": -1,
    "max_ram_mb_per_app": 16384,
    "max_cpu_per_app": 8.0,
    "max_storage_mb_per_app": 102400,
    "custom_domains": True,
    "auto_sleep_minutes": None,
    "included_bandwidth_gb": 10000,
    "included_compute_gb_hr": 20000,
    "monthly_credit_usd": 0.0,
    "bandwidth_overage_per_gb": None,
    "compute_overage_per_gb_hr": None,
    "teams": True,
}

_SEED = [
    {
        "id": "hobby",
        "tier": "hobby",
        "name": "Hobby",
        "tagline": "The perfect starting place for your web app or personal project.",
        "price_monthly": "0.00",
        "currency": "USD",
        "paddle_price_id": None,
        "active": True,
        "is_custom": False,
        "sort_order": 0,
        "features": [
            "Import your repo, deploy in seconds",
            "Automatic CI/CD",
            "Scale-to-zero (sleep after 15 min idle)",
            "3 apps, 1 managed database",
            "blockhost subdomains",
        ],
        "entitlements": _HOBBY,
    },
    {
        "id": "pro",
        "tier": "pro",
        "name": "Pro",
        "tagline": "Everything you need to build and scale your app.",
        "price_monthly": "20.00",
        "currency": "USD",
        "paddle_price_id": "pri_01m3ram05ypr9jmwaws5924ygw",
        "active": True,
        "is_custom": False,
        "sort_order": 1,
        "features": [
            "All Hobby features, plus:",
            "$20 of included usage credit",
            "Cold start prevention (no forced auto-sleep)",
            "Free custom domains + automated TLS",
            "Advanced spend management & usage alerts",
            "Team collaboration",
            "Usage-based overages (compute & bandwidth)",
        ],
        "entitlements": _PRO,
    },
    {
        "id": "enterprise",
        "tier": "enterprise",
        "name": "Enterprise",
        "tagline": "Critical security, performance, observability, platform SLAs and support.",
        "price_monthly": None,
        "currency": "USD",
        "paddle_price_id": None,
        "active": True,
        "is_custom": True,
        "sort_order": 2,
        "features": [
            "All Pro features, plus:",
            "Guest & team access controls (SCIM ready)",
            "Multi-region compute & failover",
            "99.99% SLA",
            "Advanced support",
        ],
        "entitlements": _ENTERPRISE,
    },
]


def upgrade():
    op.create_table(
        "platform_plans",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("tier", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("tagline", sa.Text(), nullable=True),
        sa.Column("price_monthly", sa.Numeric(12, 2), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=False, server_default="USD"),
        sa.Column("paddle_price_id", sa.String(length=64), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("is_custom", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("features", sa.JSON(), nullable=False),
        sa.Column("entitlements", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "usage_periods",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("compute_gb_hr", sa.Numeric(18, 4), nullable=False, server_default="0"),
        sa.Column("bandwidth_gb", sa.Numeric(18, 4), nullable=False, server_default="0"),
        sa.Column("overage_amount", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_usage_periods_user"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "period_start", name="uq_usage_periods_user_period"),
    )

    op.create_table(
        "usage_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("deployment_id", sa.Uuid(), nullable=True),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("quantity", sa.Numeric(18, 6), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_usage_events_user"),
        sa.ForeignKeyConstraint(
            ["deployment_id"], ["app_deployments.id"], name="fk_usage_events_deployment", ondelete="SET NULL"
        ),
    )
    op.create_index("ix_usage_events_user_period", "usage_events", ["user_id", "period_start"])
    op.create_index("ix_usage_events_kind", "usage_events", ["kind"])

    with op.batch_alter_table("subscriptions", schema=None) as batch_op:
        # Platform subscriptions reference platform_plans; Minecraft/Erex ones keep plan_id.
        batch_op.alter_column("plan_id", existing_type=sa.String(length=64), nullable=True)
        batch_op.add_column(sa.Column("platform_plan_id", sa.String(length=64), nullable=True))
        batch_op.create_foreign_key(
            "fk_subscriptions_platform_plan", "platform_plans", ["platform_plan_id"], ["id"]
        )
        batch_op.create_index("ix_subscriptions_platform_plan_id", ["platform_plan_id"])

    with op.batch_alter_table("transactions", schema=None) as batch_op:
        # Platform (PaaS) transactions are not tied to a Minecraft billing plan.
        batch_op.alter_column("target_plan_id", existing_type=sa.String(length=64), nullable=True)

    bind = op.get_bind()
    if bind.execute(sa.text("SELECT count(*) FROM platform_plans")).scalar() == 0:
        insert_sql = sa.text(
            """
            INSERT INTO platform_plans (
                id, tier, name, tagline, price_monthly, currency, paddle_price_id,
                active, is_custom, sort_order, features, entitlements, created_at, updated_at
            ) VALUES (
                :id, :tier, :name, :tagline, :price_monthly, :currency, :paddle_price_id,
                :active, :is_custom, :sort_order, CAST(:features AS JSON), CAST(:entitlements AS JSON),
                CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
            )
            """
        )
        for p in _SEED:
            bind.execute(
                insert_sql,
                {
                    "id": p["id"],
                    "tier": p["tier"],
                    "name": p["name"],
                    "tagline": p["tagline"],
                    "price_monthly": p["price_monthly"],
                    "currency": p["currency"],
                    "paddle_price_id": p["paddle_price_id"],
                    "active": p["active"],
                    "is_custom": p["is_custom"],
                    "sort_order": p["sort_order"],
                    "features": json.dumps(p["features"]),
                    "entitlements": json.dumps(p["entitlements"]),
                },
            )


def downgrade():
    with op.batch_alter_table("transactions", schema=None) as batch_op:
        op.execute(
            "UPDATE transactions SET target_plan_id = (SELECT id FROM plans LIMIT 1) WHERE target_plan_id IS NULL"
        )
        batch_op.alter_column("target_plan_id", existing_type=sa.String(length=64), nullable=False)

    with op.batch_alter_table("subscriptions", schema=None) as batch_op:
        batch_op.drop_index("ix_subscriptions_platform_plan_id")
        batch_op.drop_constraint("fk_subscriptions_platform_plan", type_="foreignkey")
        batch_op.drop_column("platform_plan_id")
        op.execute("UPDATE subscriptions SET plan_id = (SELECT id FROM plans LIMIT 1) WHERE plan_id IS NULL")
        batch_op.alter_column("plan_id", existing_type=sa.String(length=64), nullable=False)

    op.drop_index("ix_usage_events_kind", table_name="usage_events")
    op.drop_index("ix_usage_events_user_period", table_name="usage_events")
    op.drop_table("usage_events")
    op.drop_table("usage_periods")
    op.drop_table("platform_plans")
