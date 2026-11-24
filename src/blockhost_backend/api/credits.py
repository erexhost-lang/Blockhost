"""User-facing credit endpoints: balance and prepaid pack checkout.

Credits are the spendable currency for platform usage (100 credits = $1.00).
Packs are one-time Paddle purchases; the balance is credited by the Paddle
webhook on transaction.completed.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from blockhost_backend.api.deps import get_current_user
from blockhost_backend.config.config_manager import get_settings
from blockhost_backend.database.db import get_db
from pydantic import BaseModel, Field
from blockhost_backend.database.schema import CreditLedgerEntry, User

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/credits", tags=["credits"])

# Pack metadata is fixed in code; the Paddle one-time price ids come from
# settings.credit_pack_price_ids (env CREDITS_PACK_PRICE_IDS).
CREDIT_PACKS: dict[str, dict[str, int]] = {
    "ai_500": {"credits": 600, "usd": 6},
    "starter": {"credits": 1_000, "usd": 10},
    "growth": {"credits": 5_000, "usd": 50},
    "scale": {"credits": 10_000, "usd": 100},
}


def get_model_credit_cost(model: str) -> int:
    """Fast models (Gemini Flash / DeepSeek V3) = 1 credit; Heavy coding models (Claude Sonnet) = 5 credits."""
    m = (model or "").lower()
    if any(h in m for h in ("sonnet", "claude-3-5-sonnet", "claude-3.5-sonnet", "claude-3-7-sonnet", "opus", "gpt-4", "heavy")):
        return 5
    return 1


class MeterPromptRequest(BaseModel):
    model: str = "google/gemini-2.5-flash"
    is_byok: bool = False
    byok_key: str | None = None
    idempotency_key: str | None = None


@router.post("/meter-prompt")
def meter_prompt(
    payload: MeterPromptRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Meters an AI prompt before execution.
    - BYOK key provided: 0 credits charged.
    - Managed AI: 1 credit for fast models (Gemini Flash / DeepSeek V3), 5 credits for heavy models (Claude Sonnet).
    - If ai_credits_balance <= 0: returns HTTP 402 with $6 (500 credits) top-up prompt.
    """
    if payload.is_byok or payload.byok_key:
        return {
            "charged_credits": 0,
            "balance": user.blockcoin_balance,
            "status": "ok",
            "mode": "byok",
        }

    cost = get_model_credit_cost(payload.model)
    if user.blockcoin_balance <= 0 or user.blockcoin_balance < cost:
        raise HTTPException(
            status_code=402,
            detail={
                "error": "insufficient_ai_credits",
                "message": "AI credits exhausted. Top up $6 for 600 credits or switch to a local BYOK key in bh.",
                "credits_balance": user.blockcoin_balance,
                "required_credits": cost,
                "topup_pack": "$6 (600 credits)",
                "topup_url": "/api/credits/checkout/ai_500",
            },
        )

    # Preflight only. Studio settles measured token usage through /spend;
    # charging here as well charged each managed prompt twice.
    return {
        "charged_credits": 0,
        "estimated_credits": cost,
        "balance": user.blockcoin_balance,
        "status": "ok",
        "mode": "managed",
    }


@router.get("/balance")
def get_my_credits(user: User = Depends(get_current_user)) -> dict[str, Any]:
    plan_tier_val = (
        user.plan_tier.value if hasattr(user.plan_tier, "value") else str(user.plan_tier)
    )
    return {
        "balance": user.blockcoin_balance,
        "ai_credits_balance": user.blockcoin_balance,
        "plan_tier": plan_tier_val,
        "plan": plan_tier_val,
        "currency": "credits",
        "usd_value": round(float(user.blockcoin_balance) / 100, 2),
        "credits_per_usd": 100,
        "credit_unit": "USD cent",
    }


@router.get("/packs")
def list_credit_packs() -> list[dict[str, Any]]:
    settings = get_settings()
    packs = []
    for name, meta in CREDIT_PACKS.items():
        packs.append(
            {
                "id": name,
                "credits": meta["credits"],
                "usd": meta["usd"],
                "price_id_configured": bool(settings.credit_pack_price_ids.get(name)),
            }
        )
    return packs


@router.post("/checkout/{pack}")
async def credits_pack_checkout(
    pack: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    _ = db  # reserved for purchase-limit checks
    settings = get_settings()

    if pack not in CREDIT_PACKS:
        raise HTTPException(status_code=404, detail="Unknown credit pack")

    price_id = settings.credit_pack_price_ids.get(pack, "")
    if not settings.paddle_api_key:
        raise HTTPException(status_code=503, detail="Billing is not configured on this server")
    if not price_id.startswith("pri_"):
        raise HTTPException(
            status_code=503,
            detail=f"Credit pack '{pack}' has no Paddle price configured yet",
        )

    base_url = (
        "https://sandbox-api.paddle.com"
        if settings.paddle_env == "sandbox"
        else "https://api.paddle.com"
    )

    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{base_url}/transactions",
            headers={
                "Authorization": f"Bearer {settings.paddle_api_key}",
                "Content-Type": "application/json",
            },
            json={
                "items": [{"price_id": price_id, "quantity": 1}],
                "custom_data": {
                    "resource_type": "credit_pack",
                    "pack": pack,
                    "user_id": str(user.id),
                },
            },
        )
        if response.status_code >= 400:
            logger.error("Paddle credit-pack checkout failed: %s", response.text)
            raise HTTPException(status_code=400, detail="Failed to generate checkout")
        data = response.json()
        checkout_url = data.get("data", {}).get("checkout", {}).get("url")
        if not checkout_url:
            raise HTTPException(status_code=500, detail="No checkout URL returned from Paddle")
        return {"checkout_url": checkout_url}


v1_router = APIRouter(prefix="/api/v1/credits", tags=["credits-v1"])


@v1_router.get("/balance")
def get_credit_balance_v1(user: User = Depends(get_current_user)) -> dict[str, Any]:
    return {
        "credits": user.blockcoin_balance,
        "usd": f"{user.blockcoin_balance / 100:.2f}",
        "unit": "USD cent",
        "credits_per_usd": 100,
    }


@v1_router.get("/ledger")
def get_credit_ledger_v1(
    limit: int = Query(default=50, ge=1, le=100),
    before: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    query = select(CreditLedgerEntry).where(CreditLedgerEntry.user_id == user.id)
    if before:
        import uuid
        try:
            cursor_id = uuid.UUID(before)
        except ValueError:
            raise HTTPException(status_code=422, detail="before must be a ledger entry UUID")
        cursor = db.get(CreditLedgerEntry, cursor_id)
        if cursor is None or cursor.user_id != user.id:
            raise HTTPException(status_code=404, detail="Ledger cursor not found")
        query = query.where(
            (CreditLedgerEntry.created_at < cursor.created_at)
            | (
                (CreditLedgerEntry.created_at == cursor.created_at)
                & (CreditLedgerEntry.id < cursor.id)
            )
        )
    rows = db.execute(
        query.order_by(CreditLedgerEntry.created_at.desc(), CreditLedgerEntry.id.desc()).limit(limit)
    ).scalars().all()
    return {
        "items": [
            {
                "id": str(row.id),
                "amount_credits": row.amount_credits,
                "amount_usd": f"{row.amount_credits / 100:.2f}",
                "type": row.entry_type,
                "product": row.product,
                "metadata": row.metadata_json,
                "created_at": row.created_at.isoformat(),
            }
            for row in rows
        ],
        "next_before": str(rows[-1].id) if len(rows) == limit else None,
    }


@router.get("/openrouter-key")
def get_user_openrouter_key(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Retrieve or provision the user's dedicated OpenRouter API key.

    When the user hasn't configured BYOK in Studio or CLI, this provisioned key
    powers LLM inferences with spend limits enforced by OpenRouter.
    """
    from blockhost_backend.services.openrouter_service import OpenRouterService

    result = OpenRouterService.get_or_create_user_key(user, db)
    return result


@router.post("/sync-openrouter")
def sync_openrouter_usage(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Sync real-time usage and remaining balance from OpenRouter."""
    from blockhost_backend.services.openrouter_service import OpenRouterService

    return OpenRouterService.sync_user_usage(user, db)
