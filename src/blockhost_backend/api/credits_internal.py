"""Internal credit metering API for ecosystem products (Trivia, Tiaga).

Authenticated with the shared worker token (same trust model as
/api/internal/servers). Products report token usage; Blockhost prices it
 against model_prices, deducts from the user's credit balance, and writes a
 ledger row. 100 credits = $1.00 USD.
"""

from __future__ import annotations

import fnmatch
import logging
import math
import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from blockhost_backend.api.internal import verify_internal_token
from blockhost_backend.config.config_manager import get_settings
from blockhost_backend.database.db import get_db
from blockhost_backend.database.schema import (
    BlockcoinReason,
    BlockcoinTransaction,
    ModelPrice,
    ProcessedSpendKey,
    User,
)
from blockhost_backend.services.credit_ledger import append_credit_entry
from blockhost_backend.services.rate_limit import check_rate_limit

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/internal/credits", tags=["credits-internal"])

# 100 credits = $1.00 USD (one credit is one cent).
_CREDITS_PER_USD = 100

# Editable defaults, upserted at startup (prices are USD per 1M tokens).
MODEL_PRICE_SEED: list[dict[str, str]] = [
    {"model_pattern": "gpt-4o", "usd_per_mtok_input": "2.50", "usd_per_mtok_output": "10.00"},
    {"model_pattern": "gpt-4o-mini", "usd_per_mtok_input": "0.15", "usd_per_mtok_output": "0.60"},
    {"model_pattern": "glm-*", "usd_per_mtok_input": "0.60", "usd_per_mtok_output": "2.20"},
]


def seed_model_prices(db: Session) -> None:
    """Idempotent upsert of default model prices."""
    for data in MODEL_PRICE_SEED:
        existing = db.execute(
            select(ModelPrice).where(ModelPrice.model_pattern == data["model_pattern"])
        ).scalars().first()
        if existing is None:
            db.add(ModelPrice(active=True, **data))
        elif (
            str(existing.usd_per_mtok_input) != data["usd_per_mtok_input"]
            or str(existing.usd_per_mtok_output) != data["usd_per_mtok_output"]
        ):
            existing.usd_per_mtok_input = Decimal(data["usd_per_mtok_input"])
            existing.usd_per_mtok_output = Decimal(data["usd_per_mtok_output"])
    db.commit()


class SpendRequest(BaseModel):
    user_id: uuid.UUID
    model: str = Field(min_length=1, max_length=120)
    prompt_tokens: int = Field(ge=0)
    completion_tokens: int = Field(ge=0)
    idempotency_key: str = Field(min_length=8, max_length=160)
    product: str = Field(default="studio", max_length=40)


class SpendResponse(BaseModel):
    balance: int
    charged_credits: int


def find_model_price(db: Session, model: str) -> ModelPrice | None:
    """Exact pattern match first, then the first active wildcard row."""
    model = (model or "").strip()
    prices = db.execute(
        select(ModelPrice).where(ModelPrice.active == True).order_by(ModelPrice.created_at.asc())  # noqa: E712
    ).scalars().all()
    for price in prices:
        if price.model_pattern == model:
            return price
    for price in prices:
        if fnmatch.fnmatch(model.lower(), price.model_pattern.lower()):
            return price
    return None


def price_spend(price: ModelPrice, prompt_tokens: int, completion_tokens: int) -> int:
    """Convert token counts to whole credits (minimum 1 credit per spend)."""
    usd = (
        (Decimal(prompt_tokens) / Decimal(1_000_000)) * price.usd_per_mtok_input
        + (Decimal(completion_tokens) / Decimal(1_000_000)) * price.usd_per_mtok_output
    )
    credits = math.ceil(usd * _CREDITS_PER_USD)
    return max(1, credits)


@router.post("/spend", response_model=SpendResponse)
def spend_credits(
    body: SpendRequest,
    db: Session = Depends(get_db),
    _: None = Depends(verify_internal_token),
) -> SpendResponse:
    settings = get_settings()
    check_rate_limit(
        f"rl:internal-credits:{body.user_id}",
        limit=settings.rate_limit_auth_per_minute,
        window_seconds=60,
    )

    # Row-lock the user FIRST so concurrent spends cannot race on idempotency or balance.
    db.execute(select(User).where(User.id == body.user_id).with_for_update())

    replay = db.get(ProcessedSpendKey, body.idempotency_key)
    if replay is not None:
        return SpendResponse(balance=replay.balance_after, charged_credits=replay.charged_credits)

    user = db.get(User, body.user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    price = find_model_price(db, body.model)
    if price is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"No active price configured for model '{body.model}'",
        )

    requested = price_spend(price, body.prompt_tokens, body.completion_tokens)
    if user.blockcoin_balance <= 0:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail="Insufficient credit balance",
        )

    charged = requested
    if charged > user.blockcoin_balance:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=f"Insufficient credit balance: need {requested}, have {user.blockcoin_balance}",
        )
    append_credit_entry(
        db,
        user=user,
        amount_credits=-charged,
        entry_type="charge",
        product=body.product,
        idempotency_key=f"spend:{body.idempotency_key}",
        metadata={"model": body.model, "prompt_tokens": body.prompt_tokens, "completion_tokens": body.completion_tokens},
    )

    db.add(
        BlockcoinTransaction(
            user_id=user.id,
            amount=-charged,
            reason=BlockcoinReason.inference,
            meta={
                "model": body.model,
                "prompt_tokens": body.prompt_tokens,
                "completion_tokens": body.completion_tokens,
                "product": body.product,
                "idempotency_key": body.idempotency_key,
                "model_price_id": str(price.id),
                "requested_credits": requested,
            },
        )
    )
    db.add(
        ProcessedSpendKey(
            key=body.idempotency_key,
            charged_credits=charged,
            balance_after=user.blockcoin_balance,
        )
    )
    db.commit()

    key_hash = getattr(user, "openrouter_key_hash", None)
    if isinstance(key_hash, str) and key_hash:
        try:
            from blockhost_backend.services.openrouter_service import OpenRouterService
            OpenRouterService.sync_limit_with_balance(user, db)
        except Exception as exc:
            logger.warning("Failed to sync OpenRouter limit after spend for user %s: %s", user.id, exc)

    return SpendResponse(balance=user.blockcoin_balance, charged_credits=charged)


class SpendFlatRequest(BaseModel):
    """Flat-credit spend for non-metered products (e.g. VPS orders).

    Unlike /spend, the caller decides the amount: the product has already
    priced the order and Blockhost just settles the wallet.
    """

    user_id: uuid.UUID
    credits: int = Field(ge=1)
    idempotency_key: str = Field(min_length=8, max_length=160)
    product: str = Field(default="vps", max_length=40)
    meta: dict | None = None


@router.post("/spend-flat", response_model=SpendResponse)
def spend_flat_credits(
    body: SpendFlatRequest,
    db: Session = Depends(get_db),
    _: None = Depends(verify_internal_token),
) -> SpendResponse:
    settings = get_settings()
    check_rate_limit(
        f"rl:internal-credits:{body.user_id}",
        limit=settings.rate_limit_auth_per_minute,
        window_seconds=60,
    )

    db.execute(select(User).where(User.id == body.user_id).with_for_update())

    replay = db.get(ProcessedSpendKey, body.idempotency_key)
    if replay is not None:
        return SpendResponse(balance=replay.balance_after, charged_credits=replay.charged_credits)

    user = db.get(User, body.user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if user.blockcoin_balance < body.credits:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=f"Insufficient credit balance: need {body.credits}, have {user.blockcoin_balance}",
        )

    append_credit_entry(
        db,
        user=user,
        amount_credits=-body.credits,
        entry_type="charge",
        product=body.product,
        idempotency_key=f"spend:{body.idempotency_key}",
        metadata=body.meta or {},
    )
    db.add(
        BlockcoinTransaction(
            user_id=user.id,
            amount=-body.credits,
            reason=BlockcoinReason.server_hosting,
            meta={
                "product": body.product,
                "idempotency_key": body.idempotency_key,
                **(body.meta or {}),
            },
        )
    )
    db.add(
        ProcessedSpendKey(
            key=body.idempotency_key,
            charged_credits=body.credits,
            balance_after=user.blockcoin_balance,
        )
    )
    db.commit()

    key_hash = getattr(user, "openrouter_key_hash", None)
    if isinstance(key_hash, str) and key_hash:
        try:
            from blockhost_backend.services.openrouter_service import OpenRouterService
            OpenRouterService.sync_limit_with_balance(user, db)
        except Exception as exc:
            logger.warning("Failed to sync OpenRouter limit after flat spend for user %s: %s", user.id, exc)

    return SpendResponse(balance=user.blockcoin_balance, charged_credits=body.credits)


class InternalMeterPromptRequest(BaseModel):
    user_id: uuid.UUID
    model: str = "google/gemini-2.5-flash"
    is_byok: bool = False
    byok_key: str | None = None
    idempotency_key: str | None = None


@router.post("/meter-prompt")
def internal_meter_prompt(
    body: InternalMeterPromptRequest,
    db: Session = Depends(get_db),
    _: None = Depends(verify_internal_token),
):
    from blockhost_backend.api.credits import get_model_credit_cost

    user = db.get(User, body.user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    if body.is_byok or body.byok_key:
        return {
            "charged_credits": 0,
            "balance": user.blockcoin_balance,
            "status": "ok",
            "mode": "byok",
        }

    cost = get_model_credit_cost(body.model)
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

    # Preflight only: Studio settles the measured token cost through /spend.
    # Deducting here as well caused prompts to be charged twice.
    return {
        "charged_credits": 0,
        "balance": user.blockcoin_balance,
        "estimated_credits": cost,
        "status": "ok",
        "mode": "managed",
    }


@router.get("/balance/{user_id}")
def get_balance(
    user_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: None = Depends(verify_internal_token),
) -> dict:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    plan_tier_val = user.plan_tier.value if hasattr(user.plan_tier, "value") else str(user.plan_tier)
    return {
        "balance": user.blockcoin_balance,
        "ai_credits_balance": user.blockcoin_balance,
        "credits_unit": "USD cent",
        "credits_per_usd": 100,
        "plan_tier": plan_tier_val,
        "plan": plan_tier_val,
    }


@router.get("/prices")
def list_prices(
    db: Session = Depends(get_db),
    _: None = Depends(verify_internal_token),
) -> list[dict]:
    prices = db.execute(
        select(ModelPrice).where(ModelPrice.active == True).order_by(ModelPrice.model_pattern.asc())  # noqa: E712
    ).scalars().all()
    return [
        {
            "model_pattern": p.model_pattern,
            "usd_per_mtok_input": str(p.usd_per_mtok_input),
            "usd_per_mtok_output": str(p.usd_per_mtok_output),
        }
        for p in prices
    ]


@router.get("/user-key/{user_id}")
def get_internal_user_openrouter_key(
    user_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: None = Depends(verify_internal_token),
) -> dict:
    """Internal endpoint for Studio/services to retrieve the user's OpenRouter key."""
    from blockhost_backend.services.openrouter_service import OpenRouterService

    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return OpenRouterService.get_or_create_user_key(user, db)


@router.post("/sync-openrouter/{user_id}")
def sync_internal_user_openrouter_usage(
    user_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: None = Depends(verify_internal_token),
) -> dict:
    """Internal endpoint to trigger an OpenRouter usage sync for a user."""
    from blockhost_backend.services.openrouter_service import OpenRouterService

    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return OpenRouterService.sync_user_usage(user, db)
