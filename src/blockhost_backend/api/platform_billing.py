"""Blockhost platform billing API — Vercel-style Hobby/Pro/Enterprise.

Mounted at /api/billing/platform. Erex (Minecraft) billing stays on /api/billing.
"""

from __future__ import annotations

import logging
import uuid
from decimal import Decimal

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from blockhost_backend.api.deps import get_current_user
from blockhost_backend.config.config_manager import get_settings
from blockhost_backend.database.db import get_db
from blockhost_backend.database.schema import BillingSubscription, BillingSubscriptionStatus, PlatformPlan, User, utcnow
from blockhost_backend.services.platform_billing import (
    get_platform_subscription,
    resolve_platform_plan,
    seed_platform_plans,
    usage_summary,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/billing/platform", tags=["platform-billing"])


def _plan_out(plan: PlatformPlan) -> dict:
    return {
        "id": plan.id,
        "tier": plan.tier,
        "name": plan.name,
        "tagline": plan.tagline,
        "price_monthly": str(plan.price_monthly) if plan.price_monthly is not None else None,
        "currency": plan.currency,
        "active": plan.active,
        "is_custom": plan.is_custom,
        "sort_order": plan.sort_order,
        "features": plan.features or [],
        "entitlements": plan.entitlements or {},
    }


@router.get("/plans", response_model=list[dict])
def list_platform_plans(db: Session = Depends(get_db)) -> list[dict]:
    """Public pricing page data. Seeds the standard tiers on first call."""
    seed_platform_plans(db)
    plans = db.execute(
        select(PlatformPlan).where(PlatformPlan.active == True).order_by(PlatformPlan.sort_order.asc())
    ).scalars().all()
    return [_plan_out(p) for p in plans]


@router.get("/subscription")
def get_my_platform_subscription(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """The caller's effective plan, entitlements, and current-month usage."""
    plan = resolve_platform_plan(db, user.id)
    sub = plan.subscription
    return {
        "plan": {
            "id": plan["id"], "tier": plan["tier"], "name": plan["name"],
            "tagline": plan["tagline"],
            "price_monthly": str(plan["price_monthly"]) if plan["price_monthly"] is not None else None,
            "currency": plan["currency"],
            "features": plan["features"],
        },
        "entitlements": plan["entitlements"],
        "subscription": {
            "id": str(sub.id),
            "status": sub.status.value if sub else None,
            "provider": sub.provider if sub else None,
            "provider_subscription_id": sub.provider_subscription_id if sub else None,
            "expires_at": sub.expires_at if sub else None,
            "cancel_at_period_end": sub.cancel_at_period_end if sub else False,
            "grace_period_ends_at": sub.grace_period_ends_at if sub else None,
        } if sub else None,
        "usage": usage_summary(db, user.id),
    }


@router.get("/usage")
def get_my_usage(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return usage_summary(db, user.id)


class SpendCapRequest(BaseModel):
    # Monthly hard ceiling on overage USD. 0 = explicitly uncapped.
    monthly_spend_cap_usd: float = Field(ge=0)


@router.patch("/spend-cap")
def set_my_spend_cap(
    payload: SpendCapRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Set a hard ceiling on overage charged per month (the anti-bill-shock control).

    Exceeding it suspends running apps until the cap is raised or the next
    period starts. Hobby accounts are always capped at their included
    allowance and cannot accrue overage.
    """
    sub = get_platform_subscription(db, user.id)
    if not sub:
        raise HTTPException(
            status_code=404,
            detail="No active platform subscription — Hobby is hard-capped at its included allowance already.",
        )
    sub.monthly_spend_cap_usd = (
        Decimal("0.00") if payload.monthly_spend_cap_usd == 0 else Decimal(str(payload.monthly_spend_cap_usd)).quantize(Decimal("0.01"))
    )
    db.commit()
    from blockhost_backend.services.platform_billing import resolve_spend_cap

    effective = resolve_spend_cap(db, user.id)
    return {
        "monthly_spend_cap_usd": float(sub.monthly_spend_cap_usd),
        "effective_cap_usd": float(effective) if effective is not None else None,
        "uncapped": effective is None,
    }


@router.get("/checkout/{plan_id}")
async def create_platform_checkout(
    plan_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Start a Paddle checkout for a paid platform plan (Pro)."""
    plan = db.get(PlatformPlan, plan_id)
    if not plan or not plan.active:
        raise HTTPException(status_code=404, detail="Plan not found")

    if plan.tier == "hobby":
        raise HTTPException(status_code=400, detail="Hobby is free — no checkout needed")
    if plan.is_custom or plan.tier == "enterprise":
        raise HTTPException(status_code=400, detail="Enterprise is a custom contract. Contact sales.")

    existing = get_platform_subscription(db, user.id)
    if existing and existing.platform_plan_id == plan.id:
        raise HTTPException(status_code=409, detail=f"You are already subscribed to {plan.name}")

    settings = get_settings()
    if not settings.paddle_api_key:
        logger.error("Paddle API key is not configured.")
        raise HTTPException(status_code=500, detail="Billing is not configured on this server")

    # Create the $20/mo price in Paddle once, then store its pri_ id on the plan.
    paddle_price_id = plan.paddle_price_id
    if not paddle_price_id or not paddle_price_id.startswith("pri_"):
        raise HTTPException(
            status_code=500,
            detail=f"Plan '{plan.id}' has no Paddle price configured. Create the monthly price in Paddle and set platform_plans.paddle_price_id.",
        )

    base_url = (
        "https://sandbox-api.paddle.com" if settings.paddle_env == "sandbox" else "https://api.paddle.com"
    )
    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{base_url}/transactions",
            headers={
                "Authorization": f"Bearer {settings.paddle_api_key}",
                "Content-Type": "application/json",
            },
            json={
                "items": [{"price_id": paddle_price_id, "quantity": 1}],
                "custom_data": {
                    "resource_type": "platform",
                    "user_id": str(user.id),
                    "platform_plan_id": plan.id,
                },
            },
        )
    if response.status_code >= 400:
        logger.error("Paddle API error: %s", response.text)
        raise HTTPException(status_code=400, detail="Failed to generate checkout")

    checkout_url = response.json().get("data", {}).get("checkout", {}).get("url")
    if not checkout_url:
        raise HTTPException(status_code=500, detail="No checkout URL returned from Paddle")
    return {"checkout_url": checkout_url}


@router.delete("/subscription")
def cancel_platform_subscription(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Schedule cancellation for renewal; retain paid entitlements through expiry."""
    sub = get_platform_subscription(db, user.id)
    if not sub:
        raise HTTPException(status_code=404, detail="No active platform subscription")

    if sub.cancel_at_period_end:
        return {
            "cancelled": False,
            "scheduled": True,
            "effective_at": sub.expires_at.isoformat(),
            "plan_remains_active_until": sub.expires_at.isoformat(),
        }

    settings = get_settings()
    if not sub.provider_subscription_id or not settings.paddle_api_key:
        raise HTTPException(status_code=503, detail="Subscription provider is unavailable; no local cancellation was made")
    if sub.provider_subscription_id and settings.paddle_api_key:
        base_url = (
            "https://sandbox-api.paddle.com"
            if settings.paddle_env == "sandbox"
            else "https://api.paddle.com"
        )
        try:
            resp = httpx.post(
                f"{base_url}/subscriptions/{sub.provider_subscription_id}/cancel",
                headers={
                    "Authorization": f"Bearer {settings.paddle_api_key}",
                    "Content-Type": "application/json",
                },
                json={"effective_from": "next_billing_period"},
                timeout=10.0,
            )
            if resp.status_code >= 400:
                logger.warning(
                    "Paddle subscription cancellation returned %s for %s: %s",
                    resp.status_code,
                    sub.provider_subscription_id,
                    resp.text,
                )
                raise HTTPException(status_code=502, detail="Paddle did not accept the cancellation request")
        except Exception as e:
            if isinstance(e, HTTPException):
                raise
            logger.warning(
                "Failed to cancel Paddle subscription %s: %s",
                sub.provider_subscription_id,
                e,
            )
            raise HTTPException(status_code=502, detail="Could not schedule cancellation with Paddle")

    sub.cancel_at_period_end = True
    db.commit()
    return {
        "cancelled": False,
        "scheduled": True,
        "effective_at": sub.expires_at.isoformat(),
        "plan_remains_active_until": sub.expires_at.isoformat(),
    }

