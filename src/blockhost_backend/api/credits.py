"""User-facing credit endpoints: balance and prepaid pack checkout.

Credits are the spendable currency for platform LLM usage (1 credit = $0.01).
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
from blockhost_backend.database.schema import User

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/credits", tags=["credits"])

# Pack metadata is fixed in code; the Paddle one-time price ids come from
# settings.credit_pack_price_ids (env CREDITS_PACK_PRICE_IDS).
CREDIT_PACKS: dict[str, dict[str, int]] = {
    "starter": {"credits": 1000, "usd": 10},
    "growth": {"credits": 5500, "usd": 50},
    "scale": {"credits": 12000, "usd": 100},
}


@router.get("/balance")
def get_my_credits(user: User = Depends(get_current_user)) -> dict[str, Any]:
    return {
        "balance": user.blockcoin_balance,
        "currency": "credits",
        "usd_value": round(user.blockcoin_balance / 100.0, 2),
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
