"""User-facing credit endpoints: balance and prepaid pack checkout.

Credits are the spendable currency for platform LLM usage (1 credit = $1.00).
Packs are one-time Paddle purchases; the balance is credited by the Paddle
webhook on transaction.completed.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from blockhost_backend.api.deps import get_current_user
from blockhost_backend.config.config_manager import get_settings
from blockhost_backend.database.db import get_db
from pydantic import BaseModel, Field
from blockhost_backend.database.schema import User

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/credits", tags=["credits"])

# Pack metadata is fixed in code; the Paddle one-time price ids come from
# settings.credit_pack_price_ids (env CREDITS_PACK_PRICE_IDS).
CREDIT_PACKS: dict[str, dict[str, int]] = {
    "ai_500": {"credits": 500, "usd": 6},
    "starter": {"credits": 10, "usd": 10},
    "growth": {"credits": 55, "usd": 50},
    "scale": {"credits": 120, "usd": 100},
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
            "balance": user.ai_credits_balance,
            "status": "ok",
            "mode": "byok",
        }

    cost = get_model_credit_cost(payload.model)
    if user.ai_credits_balance <= 0 or user.ai_credits_balance < cost:
        raise HTTPException(
            status_code=402,
            detail={
                "error": "insufficient_ai_credits",
                "message": "AI credits exhausted. Top up $6 for 500 credits or switch to a local BYOK key in bh.",
                "ai_credits_balance": user.ai_credits_balance,
                "required_credits": cost,
                "topup_pack": "$6 (500 credits)",
                "topup_url": "/api/credits/checkout/ai_500",
            },
        )

    user.ai_credits_balance -= cost
    db.commit()
    return {
        "charged_credits": cost,
        "balance": user.ai_credits_balance,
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
        "ai_credits_balance": user.ai_credits_balance,
        "plan_tier": plan_tier_val,
        "plan": plan_tier_val,
        "currency": "credits",
        "usd_value": round(float(user.blockcoin_balance), 2),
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
