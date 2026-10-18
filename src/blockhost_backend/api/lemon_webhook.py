"""Optional Lemon Squeezy Webhook Endpoint.

Receives and cryptographically verifies `order_created` and `license_key_created`
webhooks from Lemon Squeezy. Disabled by default unless LEMON_WEBHOOK_SECRET is set.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
from typing import Any

from fastapi import APIRouter, Header, HTTPException, Request, Response, status

from blockhost_backend.services.license_guard import mask_license_key

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/webhooks/lemonsqueezy", tags=["Lemon Squeezy Webhooks"])


@router.post("", status_code=status.HTTP_200_OK)
async def handle_lemonsqueezy_webhook(
    request: Request,
    x_signature: str = Header(None, alias="X-Signature"),
) -> dict[str, Any]:
    """Receives and verifies Lemon Squeezy webhooks."""
    webhook_secret = os.getenv("LEMON_WEBHOOK_SECRET", "").strip()

    # Disabled by default
    if not webhook_secret:
        logger.debug("Received Lemon Squeezy webhook call, but LEMON_WEBHOOK_SECRET is not configured.")
        return {
            "status": "ignored",
            "message": "Lemon Squeezy webhook handler is disabled. Set LEMON_WEBHOOK_SECRET to enable.",
        }

    raw_body = await request.body()

    if not x_signature:
        logger.warning("Lemon Squeezy webhook rejected: Missing X-Signature header.")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing X-Signature header")

    # Verify HMAC-SHA256 signature
    expected_sig = hmac.new(webhook_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected_sig, x_signature):
        logger.warning("Lemon Squeezy webhook rejected: Invalid signature.")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid webhook signature")

    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except Exception as exc:
        logger.error("Failed to parse Lemon Squeezy webhook body: %s", exc)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid JSON body") from exc

    event_name = (payload.get("meta") or {}).get("event_name", "unknown")
    custom_data = (payload.get("meta") or {}).get("custom_data") or {}
    data = payload.get("data") or {}
    attributes = data.get("attributes") or {}

    order_id = attributes.get("order_number") or attributes.get("first_order_item", {}).get("order_id") or data.get("id")
    customer_email = attributes.get("user_email") or attributes.get("customer_id")
    raw_key = attributes.get("key") or attributes.get("license_key")
    masked_key = mask_license_key(raw_key) if raw_key else "none"

    logger.info(
        "Lemon Squeezy Event '%s' verified! Order: %s | Customer: %s | Key: %s",
        event_name,
        order_id,
        customer_email,
        masked_key,
    )

    return {
        "status": "processed",
        "event_name": event_name,
        "order_id": order_id,
        "masked_key": masked_key,
    }
