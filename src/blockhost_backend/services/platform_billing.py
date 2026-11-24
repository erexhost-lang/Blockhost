"""Blockhost PaaS platform billing — Vercel-style tiers + usage metering.

Model:
- Every ecosystem user is on a platform plan. No subscription row = Hobby (free).
- Pro/Enterprise = an active `subscriptions` row with resource_type='platform'
  and platform_plan_id pointing at a PlatformPlan row.
- Entitlements (max apps, RAM caps, custom domains, auto-sleep, included usage,
  overage unit prices) live in PlatformPlan.entitlements JSON.
- Metered usage (compute GB-hr from reserved RAM x running time, bandwidth GB
  from container network counters) is recorded by the auto-sleeper loop into
  usage_events and aggregated into usage_periods per calendar month.

Erex (Minecraft server) billing is untouched and lives in services/billing.py.
"""

from __future__ import annotations

import logging
import threading
import time
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

import httpx
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from blockhost_backend.config.config_manager import get_settings
from blockhost_backend.database.db import SessionLocal
from blockhost_backend.database.schema import (
    AppDeployment,
    BillingSubscription,
    BillingSubscriptionStatus,
    DeploymentState,
    PlatformPlan,
    UsageEvent,
    UsageKind,
    UsagePeriod,
    utcnow,
)

logger = logging.getLogger(__name__)

GB = Decimal("1000000000")  # decimal GB, like cloud vendors

# Default overage ceiling for paid platform plans when the subscription row
# has no explicit cap (0 = explicitly uncapped). The safety net that Vercel
# famously lacks — see the $23k/$96k bill-shock horror stories.
DEFAULT_PRO_SPEND_CAP_USD = Decimal("50.00")
# Fraction of the cap at which the one-time warning email fires.
SPEND_WARNING_FRACTION = Decimal("0.8")


# ---------------------------------------------------------------------------
# Entitlements
# ---------------------------------------------------------------------------

# Keys of a plan's entitlements dict. -1 / None mean "unlimited"/"disabled"
# depending on the key (documented inline). Keep in sync with the seeded rows
# in migration e5f6a7b8c9d0 and PLATFORM_PLAN_SEED below.
DEFAULT_ENTITLEMENTS: dict = {
    "max_apps": 3,                    # concurrent apps; -1 = unlimited
    "max_databases": 1,               # managed databases; -1 = unlimited
    "max_ram_mb_per_app": 1024,
    "max_cpu_per_app": 1.0,
    "max_storage_mb_per_app": 5120,
    "custom_domains": False,
    "auto_sleep_minutes": 15,         # scale-to-zero after N idle minutes; None = never (Pro)
    "included_bandwidth_gb": 50,      # per calendar month
    "included_compute_gb_hr": 150,    # per calendar month
    "monthly_credit_usd": 0.0,        # usage credit included in the plan price
    "bandwidth_overage_per_gb": None,     # None = no overage billing (hard cap at included)
    "compute_overage_per_gb_hr": None,    # None = no overage billing (hard cap at included)
    "teams": False,
}

PLATFORM_PLAN_SEED: list[dict] = [
    {
        "id": "hobby",
        "tier": "hobby",
        "name": "Hobby",
        "tagline": "The perfect starting place for your web app or personal project.",
        "price_monthly": Decimal("0.00"),
        "currency": "USD",
        "paddle_price_id": None,
        "active": True,
        "is_custom": False,
        "sort_order": 0,
        "features": [
            "Deploy up to 3 apps",
            "1 managed database",
            "Up to 1 GB RAM and 5 GB storage per app",
            "150 compute GB-hours and 50 GB bandwidth per month",
            "Apps may sleep after 15 minutes idle",
        ],
        "entitlements": {
            "max_apps": 3, "max_databases": 1,
            "max_ram_mb_per_app": 1024, "max_cpu_per_app": 1.0, "max_storage_mb_per_app": 5120,
            "custom_domains": False, "auto_sleep_minutes": 15,
            "included_bandwidth_gb": 50, "included_compute_gb_hr": 150,
            "monthly_credit_usd": 0.0,
            "bandwidth_overage_per_gb": None, "compute_overage_per_gb_hr": None,
            "teams": False,
        },
    },
    {
        "id": "pro",
        "tier": "pro",
        "name": "Pro",
        "tagline": "Higher resource limits and custom domains.",
        "price_monthly": Decimal("20.00"),
        "currency": "USD",
        "paddle_price_id": "pri_01m3ram05ypr9jmwaws5924ygw",
        "active": True,
        "is_custom": False,
        "sort_order": 1,
        "features": [
            "All Hobby features, plus:",
            "$20 of included usage credit",
            "Apps do not automatically sleep",
            "Custom domains with automated TLS",
            "Usage alerts and account spend limits",
            "Usage overages for compute and bandwidth",
        ],
        "entitlements": {
            "max_apps": 25, "max_databases": 10,
            "max_ram_mb_per_app": 4096, "max_cpu_per_app": 2.0, "max_storage_mb_per_app": 20480,
            "custom_domains": True, "auto_sleep_minutes": None,
            "included_bandwidth_gb": 1000, "included_compute_gb_hr": 2000,
            "monthly_credit_usd": 20.0,
            "bandwidth_overage_per_gb": 0.15, "compute_overage_per_gb_hr": 0.0125,
            "teams": False,
        },
    },
    {
        "id": "enterprise",
        "tier": "enterprise",
        "name": "Enterprise",
        "tagline": "Not currently available.",
        "price_monthly": None,
        "currency": "USD",
        "paddle_price_id": None,
        "active": False,
        "is_custom": True,
        "sort_order": 2,
        "features": [
            "This plan is not currently offered.",
        ],
        "entitlements": {
            "max_apps": -1, "max_databases": -1,
            "max_ram_mb_per_app": 16384, "max_cpu_per_app": 8.0, "max_storage_mb_per_app": 102400,
            "custom_domains": True, "auto_sleep_minutes": None,
            "included_bandwidth_gb": 10000, "included_compute_gb_hr": 20000,
            "monthly_credit_usd": 0.0,
            "bandwidth_overage_per_gb": None, "compute_overage_per_gb_hr": None,
            "teams": False,
        },
    },
]

# Fallback plan object shape used when the platform_plans table is empty
# (e.g. migration not yet applied) so gates never crash open or closed.
_FALLBACK_HOBBY = {
    "id": "hobby",
    "tier": "hobby",
    "name": "Hobby",
    "tagline": PLATFORM_PLAN_SEED[0]["tagline"],
    "price_monthly": Decimal("0.00"),
    "currency": "USD",
    "active": True,
    "is_custom": False,
    "sort_order": 0,
    "features": PLATFORM_PLAN_SEED[0]["features"],
    "entitlements": dict(DEFAULT_ENTITLEMENTS),
}


class ResolvedPlan(dict):
    """Plain dict view of the user's effective plan + the live subscription."""

    __slots__ = ("subscription",)


def get_platform_subscription(db: Session, user_id: uuid.UUID) -> BillingSubscription | None:
    """Active, unexpired platform (Pro/Enterprise) subscription for a user, if any."""
    return db.execute(
        select(BillingSubscription)
        .where(
            BillingSubscription.user_id == user_id,
            BillingSubscription.resource_type == "platform",
            BillingSubscription.status.in_([
                BillingSubscriptionStatus.active,
                BillingSubscriptionStatus.grace_period,
                BillingSubscriptionStatus.past_due,
            ]),
            or_(
                BillingSubscription.expires_at > utcnow(),
                and_(
                    BillingSubscription.status == BillingSubscriptionStatus.past_due,
                    BillingSubscription.grace_period_ends_at > utcnow(),
                ),
            ),
        )
        .order_by(BillingSubscription.expires_at.desc())
        .limit(1)
    ).scalars().first()


def resolve_platform_plan(db: Session, user_id: uuid.UUID) -> ResolvedPlan:
    """Effective plan for a user: their Pro/Enterprise sub, else Hobby (free default)."""
    resolved = ResolvedPlan(_FALLBACK_HOBBY)
    resolved.subscription = None

    sub = get_platform_subscription(db, user_id)
    plan: PlatformPlan | None = None
    if sub and sub.platform_plan_id:
        plan = db.get(PlatformPlan, sub.platform_plan_id)

    if plan is not None and plan.active:
        resolved.update(
            id=plan.id, tier=plan.tier, name=plan.name, tagline=plan.tagline,
            price_monthly=plan.price_monthly, currency=plan.currency,
            active=plan.active, is_custom=plan.is_custom, sort_order=plan.sort_order,
            features=plan.features or [], entitlements=_merge_entitlements(plan.entitlements),
        )
        resolved.subscription = sub
    return resolved


def _merge_entitlements(raw: dict | None) -> dict:
    merged = dict(DEFAULT_ENTITLEMENTS)
    if isinstance(raw, dict):
        merged.update({k: v for k, v in raw.items() if k in merged})
    return merged


def get_entitlements(db: Session, user_id: uuid.UUID) -> dict:
    return resolve_platform_plan(db, user_id)["entitlements"]


# ---------------------------------------------------------------------------
# Usage metering
# ---------------------------------------------------------------------------

def _period_start(now: datetime | None = None) -> date:
    now = now or utcnow()
    return date(now.year, now.month, 1)


def record_usage(
    db: Session,
    *,
    user_id: uuid.UUID,
    kind: str,
    quantity: Decimal | float | int,
    deployment_id: uuid.UUID | None = None,
    occurred_at: datetime | None = None,
) -> None:
    """Append a usage event and roll it into the user's monthly aggregate."""
    if quantity is None or Decimal(str(quantity)) <= 0:
        return
    now = occurred_at or utcnow()
    period = _period_start(now)
    qty = Decimal(str(quantity))

    db.add(
        UsageEvent(
            user_id=user_id,
            deployment_id=deployment_id,
            kind=kind,
            quantity=qty,
            period_start=period,
            occurred_at=now,
        )
    )

    agg = db.execute(
        select(UsagePeriod).where(
            UsagePeriod.user_id == user_id, UsagePeriod.period_start == period
        )
    ).scalars().first()
    if agg is None:
        agg = UsagePeriod(user_id=user_id, period_start=period)
        db.add(agg)
        # SessionLocal runs with autoflush=False; flush so the aggregate row is
        # visible to the very next select (metering calls record_usage several
        # times per transaction).
        db.flush()

    if kind == UsageKind.compute_gb_hr.value:
        agg.compute_gb_hr = (agg.compute_gb_hr or Decimal("0")) + qty
    elif kind == UsageKind.bandwidth_gb.value:
        agg.bandwidth_gb = (agg.bandwidth_gb or Decimal("0")) + qty

    _recompute_overage(db, user_id, agg)
    # Caller commits (metering batches many deployments per transaction).


def _recompute_overage(db: Session, user_id: uuid.UUID, agg: UsagePeriod) -> None:
    """Overage = metered usage beyond included allowance, priced per plan unit rates.

    Plans with NULL unit prices (Hobby, Enterprise contract) never accrue
    overage — their included allowance acts as a hard cap enforced at the gates.
    """
    ent = get_entitlements(db, user_id)
    overage = Decimal("0")

    bw_price = ent.get("bandwidth_overage_per_gb")
    if bw_price is not None:
        extra = max(Decimal("0"), (agg.bandwidth_gb or Decimal("0")) - Decimal(str(ent["included_bandwidth_gb"])))
        overage += extra * Decimal(str(bw_price))

    cpu_price = ent.get("compute_overage_per_gb_hr")
    if cpu_price is not None:
        extra = max(Decimal("0"), (agg.compute_gb_hr or Decimal("0")) - Decimal(str(ent["included_compute_gb_hr"])))
        overage += extra * Decimal(str(cpu_price))

    # Pro includes a monthly credit that offsets accrued overage.
    credit = Decimal(str(ent.get("monthly_credit_usd") or 0))
    agg.overage_amount = max(Decimal("0"), overage - credit)


def meter_deployment(
    db: Session,
    dep: AppDeployment,
    *,
    rx_bytes: int | None,
    cycle_seconds: int,
) -> None:
    """Record one metering sample for a running deployment.

    Compute is GB reserved RAM x elapsed hours; bandwidth is the decimal-GB
    delta of the container's network RX counter (also advances dep.last_network_rx
    so the next cycle's delta is measured from this one).
    """
    if dep.state != DeploymentState.running:
        return

    interval_hours = Decimal(str(cycle_seconds)) / Decimal("3600")
    compute_gb_hr = (Decimal(str(dep.ram_limit_mb or 0)) / Decimal("1024")) * interval_hours
    record_usage(
        db, user_id=dep.owner_id, kind=UsageKind.compute_gb_hr.value,
        quantity=compute_gb_hr, deployment_id=dep.id,
    )

    if rx_bytes is not None:
        if dep.last_network_rx is not None and rx_bytes >= dep.last_network_rx:
            delta_gb = Decimal(str(rx_bytes - dep.last_network_rx)) / GB
            record_usage(
                db, user_id=dep.owner_id, kind=UsageKind.bandwidth_gb.value,
                quantity=delta_gb, deployment_id=dep.id,
            )
        dep.last_network_rx = rx_bytes


def usage_summary(db: Session, user_id: uuid.UUID) -> dict:
    """Current-month usage vs plan allowances, with overage estimate."""
    plan = resolve_platform_plan(db, user_id)
    ent = plan["entitlements"]
    period = _period_start()

    agg = db.execute(
        select(UsagePeriod).where(
            UsagePeriod.user_id == user_id, UsagePeriod.period_start == period
        )
    ).scalars().first()

    compute_used = float(agg.compute_gb_hr or 0) if agg else 0.0
    bandwidth_used = float(agg.bandwidth_gb or 0) if agg else 0.0
    cap = resolve_spend_cap(db, user_id)
    estimated_overage = float(agg.overage_amount or 0) if agg else 0.0

    def _metric(used: float, included: float | None, unit_price: float | None) -> dict:
        included_f = float(included or 0)
        return {
            "used": round(used, 4),
            "included": included_f if included_f >= 0 else None,  # -1 = unmetered
            "unit_price": unit_price,
            "billable_overage": round(max(0.0, used - included_f), 4)
            if unit_price is not None and included_f >= 0
            else 0.0,
        }

    return {
        "period": period.isoformat(),
        "plan_id": plan["id"],
        "tier": plan["tier"],
        "compute_gb_hr": _metric(compute_used, ent["included_compute_gb_hr"], ent["compute_overage_per_gb_hr"]),
        "bandwidth_gb": _metric(bandwidth_used, ent["included_bandwidth_gb"], ent["bandwidth_overage_per_gb"]),
        "estimated_overage_usd": estimated_overage,
        "hard_cap_exceeded": (
            ent["compute_overage_per_gb_hr"] is None and compute_used > float(ent["included_compute_gb_hr"])
        ) or (
            ent["bandwidth_overage_per_gb"] is None and bandwidth_used > float(ent["included_bandwidth_gb"])
        ),
        "spend_cap_usd": float(cap) if cap is not None else None,
        "cap_utilization_pct": (
            round(estimated_overage / float(cap) * 100, 1) if cap is not None and cap > 0 else None
        ),
    }


def get_current_usage_period(db: Session, user_id: uuid.UUID) -> UsagePeriod | None:
    """This month's aggregate row, if any usage has been metered yet."""
    return db.execute(
        select(UsagePeriod).where(
            UsagePeriod.user_id == user_id, UsagePeriod.period_start == _period_start()
        )
    ).scalars().first()


def resolve_spend_cap(db: Session, user_id: uuid.UUID) -> Decimal | None:
    """Effective overage ceiling in USD for the current month.

    Semantics on the subscription column: NULL = plan default ($50 for paid
    plans), 0 = explicitly uncapped, positive = hard cap. Hobby has no
    platform subscription and never accrues overage (NULL prices), so its
    cap is None — the included allowance itself is the hard cap.
    """
    plan = resolve_platform_plan(db, user_id)
    if plan["tier"] == "hobby":
        return None
    sub = plan.subscription
    if sub is None:
        return DEFAULT_PRO_SPEND_CAP_USD
    if sub.monthly_spend_cap_usd is None:
        return DEFAULT_PRO_SPEND_CAP_USD
    if Decimal(str(sub.monthly_spend_cap_usd)) <= 0:
        return None  # explicitly uncapped
    return Decimal(str(sub.monthly_spend_cap_usd))


def check_spend_cap(db: Session, user_id: uuid.UUID) -> str | None:
    """Human-readable reason when projected overage spend reached the cap, else None."""
    cap = resolve_spend_cap(db, user_id)
    if cap is None:
        return None
    summary = usage_summary(db, user_id)
    projected = Decimal(str(summary["estimated_overage_usd"]))
    if projected < cap:
        return None
    return (
        f"Monthly spend cap reached (${projected:.2f} of your ${cap:.2f} cap). "
        f"Running apps were suspended; raise or remove the cap to redeploy."
    )


def usage_hard_cap_hit(db: Session, user_id: uuid.UUID) -> str | None:
    """Which included allowance (if any) the user has exhausted on a no-overage plan.

    Returns a human-readable reason for a 402, or None when within allowance.
    """
    summary = usage_summary(db, user_id)
    if not summary["hard_cap_exceeded"]:
        return None
    if summary["compute_gb_hr"]["used"] > (summary["compute_gb_hr"]["included"] or 0):
        return (
            f"Hobby compute allowance exhausted ({summary['compute_gb_hr']['used']:.1f} GB-hr used, "
            f"{summary['compute_gb_hr']['included']:.0f} included this month). Upgrade to Pro for more."
        )
    return (
        f"Hobby bandwidth allowance exhausted ({summary['bandwidth_gb']['used']:.1f} GB used, "
        f"{summary['bandwidth_gb']['included']:.0f} included this month). Upgrade to Pro for more."
    )


def _send_spend_email(db: Session, user_id: uuid.UUID, subject: str, body: str) -> None:
    """Best-effort spend notification; a no-op when SMTP is not configured."""
    from blockhost_backend.database.schema import User
    from blockhost_backend.services.email import send_email

    user = db.get(User, user_id)
    if user is None or not user.email:
        return
    try:
        send_email(to_email=user.email, subject=subject, text_body=body)
    except Exception:
        logger.warning("Spend notification email failed for %s", user_id, exc_info=True)


def enforce_spend_limits(db: Session, user_id: uuid.UUID) -> dict:
    """Evaluate the user's spend cap / included allowance after metering.

    Sends a one-time warning email at 80% of the cap and a one-time suspension
    email once the cap (or a Hobby hard allowance) is exhausted. Alert state is
    tracked once per period on the UsagePeriod row. The caller commits.
    """
    summary = usage_summary(db, user_id)
    cap = resolve_spend_cap(db, user_id)
    agg = get_current_usage_period(db, user_id)

    capped = False
    reason: str | None = None
    if summary["hard_cap_exceeded"]:
        capped = True
        reason = usage_hard_cap_hit(db, user_id)
    else:
        cap_reason = check_spend_cap(db, user_id)
        if cap_reason:
            capped = True
            reason = cap_reason

    if agg is not None:
        now = utcnow()
        if (
            cap is not None
            and cap > 0
            and agg.spend_warning_sent_at is None
            and Decimal(str(summary["estimated_overage_usd"])) >= cap * SPEND_WARNING_FRACTION
        ):
            agg.spend_warning_sent_at = now
            _send_spend_email(
                db,
                user_id,
                subject="Blockhost: you're approaching your monthly spend cap",
                text_body=(
                    f"Projected overage this month is ${summary['estimated_overage_usd']:.2f} of your "
                    f"${float(cap):.2f} cap. Raise the cap via PATCH /api/billing/platform/spend-cap "
                    f"if this usage is expected."
                ),
            )
        if capped and agg.cap_suspended_at is None:
            agg.cap_suspended_at = now
            _send_spend_email(
                db,
                user_id,
                subject="Blockhost: monthly spend cap reached — apps suspended",
                text_body=(
                    f"{reason or 'Your monthly spend cap was reached.'} "
                    f"Running apps have been suspended. Raise or remove the cap to redeploy."
                ),
            )
        db.flush()

    return {"capped": capped, "reason": reason}


def seed_platform_plans(db: Session) -> None:
    """Idempotent seeding/refresh of the three standard tiers (kept in sync with code)."""
    changed = False
    for data in PLATFORM_PLAN_SEED:
        plan = db.get(PlatformPlan, data["id"])
        if plan is None:
            db.add(PlatformPlan(**data))
            changed = True
            continue
        for key, value in data.items():
            if key != "id" and getattr(plan, key, None) != value:
                setattr(plan, key, value)
                changed = True
    if changed:
        db.commit()


# ---------------------------------------------------------------------------
# Monthly overage invoicing (Paddle, card on file)
# ---------------------------------------------------------------------------

def _paddle_base_url() -> str:
    settings = get_settings()
    return "https://sandbox-api.paddle.com" if settings.paddle_env == "sandbox" else "https://api.paddle.com"


def close_overdue_usage_periods(db: Session) -> dict[str, int]:
    """Invoice finished months' overage to Pro subscribers and freeze the period.

    Runs daily from the background workers. A period is invoiceable when
    period_start is in a previous month, closed_at IS NULL and overage_amount
    > 0. Invoicing requires an active Paddle platform subscription, the user's
    paddle_customer_id (captured from webhooks) and PADDLE_USAGE_PRODUCT_ID
    configured. Anything not yet invoiceable stays open and is retried next
    cycle; zero-overage periods close immediately (nothing to bill, never
    double-billed thanks to closed_at).
    """
    from blockhost_backend.database.schema import User

    settings = get_settings()
    month_start = _period_start()
    periods = db.execute(
        select(UsagePeriod).where(
            UsagePeriod.period_start < month_start,
            UsagePeriod.closed_at.is_(None),
        )
    ).scalars().all()

    invoiced = closed_free = skipped = 0
    for period in periods:
        if period.overage_amount <= 0:
            period.closed_at = utcnow()
            closed_free += 1
            db.commit()
            continue

        user = db.get(User, period.user_id)
        sub = get_platform_subscription(db, period.user_id)
        if sub is None:
            sub = (
                db.execute(
                    select(BillingSubscription)
                    .where(
                        BillingSubscription.user_id == period.user_id,
                        BillingSubscription.resource_type == "platform",
                        BillingSubscription.provider_subscription_id.is_not(None),
                    )
                    .order_by(BillingSubscription.expires_at.desc())
                    .limit(1)
                )
                .scalars()
                .first()
            )
        if (
            user is None
            or sub is None
            or sub.provider != "paddle"
            or not user.paddle_customer_id
            or not settings.paddle_usage_product_id
            or not settings.paddle_api_key
        ):
            skipped += 1
            continue

        amount_cents = int((period.overage_amount * 100).quantize(Decimal("1")))
        if amount_cents < 1:
            period.closed_at = utcnow()
            closed_free += 1
            db.commit()
            continue

        plan = db.get(PlatformPlan, sub.platform_plan_id) if sub.platform_plan_id else None
        currency = plan.currency if plan else "USD"
        try:
            resp = httpx.post(
                f"{_paddle_base_url()}/transactions",
                headers={
                    "Authorization": f"Bearer {settings.paddle_api_key}",
                    "Content-Type": "application/json",
                },
                timeout=15.0,
                json={
                    "customer_id": user.paddle_customer_id,
                    "collection_mode": "automatic",
                    "currency_code": currency,
                    "items": [
                        {
                            "quantity": 1,
                            "price": {
                                "description": f"Blockhost usage overage — {period.period_start.strftime('%B %Y')}",
                                "type": "custom",
                                "product_id": settings.paddle_usage_product_id,
                                "unit_price": {"amount": str(amount_cents), "currency_code": currency},
                            },
                        }
                    ],
                    "custom_data": {
                        "resource_type": "platform",
                        "user_id": str(period.user_id),
                        "usage_period": period.period_start.isoformat(),
                    },
                },
            )
            if resp.status_code >= 400:
                logger.error("Paddle overage invoice failed for user %s: %s", period.user_id, resp.text)
                skipped += 1
                continue
        except Exception:
            logger.exception("Paddle overage invoice error for user %s", period.user_id)
            skipped += 1
            continue

        period.closed_at = utcnow()
        invoiced += 1
        db.commit()
        logger.info(
            "Invoiced usage overage of %s %s for user %s (period %s)",
            period.overage_amount, currency, period.user_id, period.period_start,
        )

    db.commit()
    if periods:
        logger.info("Usage billing pass: invoiced=%d closed_free=%d skipped=%d", invoiced, closed_free, skipped)
    return {"invoiced": invoiced, "closed_free": closed_free, "skipped": skipped}


def _usage_billing_loop() -> None:
    while True:
        db = SessionLocal()
        try:
            close_overdue_usage_periods(db)
        except Exception:
            logger.exception("Usage billing pass failed")
        finally:
            db.close()
        time.sleep(6 * 3600)


_usage_billing_started = False
_usage_billing_lock = threading.Lock()


def start_usage_billing_once() -> None:
    """Daily-ish worker that invoices finished months' overage to Paddle."""
    global _usage_billing_started
    with _usage_billing_lock:
        if _usage_billing_started:
            return
        _usage_billing_started = True
    threading.Thread(target=_usage_billing_loop, daemon=True, name="usage-billing").start()
