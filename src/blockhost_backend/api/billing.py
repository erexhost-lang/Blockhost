from __future__ import annotations

import hashlib
import hmac
import json
import logging
import uuid
from datetime import datetime, timedelta
from decimal import Decimal

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from blockhost_backend.api.deps import get_current_user
from blockhost_backend.config.config_manager import get_settings
from blockhost_backend.database.db import get_db
from blockhost_backend.database.schema import (
    AppDeployment,
    BillingPlan,
    BillingSubscription,
    BillingSubscriptionStatus,
    BillingTransaction,
    BillingTransactionStatus,
    BlockcoinReason,
    BlockcoinTransaction,
    DatabaseInstance,
    DeploymentState,
    ProcessedWebhookEvent,
    Server,
    ServerState,
    User,
    utcnow,
)
from blockhost_backend.services.provisioning import provision_resource, suspend_resource
from blockhost_backend.services.agent_client import dispatch_task
from blockhost_backend.services.credit_ledger import append_credit_entry

logger = logging.getLogger(__name__)

PAYMENT_FAILURE_GRACE_DAYS = 7

router = APIRouter(prefix="/api/billing", tags=["billing"])
v1_router = APIRouter(prefix="/api/v1/billing", tags=["billing-v1"])

_VALID_RESOURCE_TYPES = frozenset({"minecraft_server", "app_deployment", "database_instance", "platform"})


def _resource_id_from_custom_data(resource_type: str, custom_data: dict) -> str | None:
    if resource_type == "minecraft_server":
        return custom_data.get("server_id")
    if resource_type == "app_deployment":
        return custom_data.get("deployment_id")
    if resource_type == "database_instance":
        return custom_data.get("database_id")
    if resource_type == "platform":
        # User-level Blockhost Pro plan: the "resource" is the user themself.
        return custom_data.get("user_id")
    return None


def _get_billable_resource(db: Session, resource_type: str, resource_id: uuid.UUID):
    if resource_type == "minecraft_server":
        return db.get(Server, resource_id)
    if resource_type == "app_deployment":
        return db.get(AppDeployment, resource_id)
    if resource_type == "database_instance":
        return db.get(DatabaseInstance, resource_id)
    if resource_type == "platform":
        return db.get(User, resource_id)
    return None


def _resource_owner_id(resource) -> uuid.UUID | None:
    if isinstance(resource, User):
        return resource.id
    if isinstance(resource, DatabaseInstance):
        return resource.project.owner_id if resource.project else None
    return getattr(resource, "owner_id", None)


def _resource_belongs_to_user(resource, user: User) -> bool:
    return _resource_owner_id(resource) == user.id


def _custom_data_for_resource(resource_type: str, resource_id: uuid.UUID) -> dict:
    custom_data = {"resource_type": resource_type}
    if resource_type == "minecraft_server":
        custom_data["server_id"] = str(resource_id)
    elif resource_type == "app_deployment":
        custom_data["deployment_id"] = str(resource_id)
    elif resource_type == "database_instance":
        custom_data["database_id"] = str(resource_id)
    elif resource_type == "platform":
        custom_data["user_id"] = str(resource_id)
    return custom_data


def _resolve_platform_plan_id(custom_data: dict) -> str | None:
    """Platform plan for a Paddle event; defaults to Pro (the only self-serve paid tier)."""
    plan_id = custom_data.get("platform_plan_id")
    if plan_id:
        return str(plan_id)
    return "pro" if custom_data.get("resource_type") == "platform" else None


def _expires_at_from_paddle(data: dict, fallback: datetime) -> datetime:
    """Paddle reports the next billing date on renewals (subscription.updated).

    Trust it when present so renewals extend the local expiry; otherwise keep
    the fallback (e.g. the existing expiry or now + 30 days on first purchase).
    """
    raw = str(data.get("next_billed_at") or "").strip()
    if raw:
        try:
            return datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            logger.warning("Unparseable next_billed_at from Paddle: %s", raw)
    return fallback


def _event_time(payload: dict) -> datetime | None:
    raw = str(payload.get("occurred_at") or "").strip()
    if not raw:
        return None
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except ValueError:
        logger.warning("Unparseable Paddle occurred_at: %s", raw)
        return None


def _stamp_paddle_customer(db: Session, owner_id, data: dict) -> None:
    """Persist the Paddle customer id on the user so usage overages can be invoiced."""
    customer_id = data.get("customer_id") or (data.get("customer") or {}).get("id")
    if not customer_id or not owner_id:
        return
    user = db.get(User, owner_id)
    if user is not None and user.paddle_customer_id != customer_id:
        user.paddle_customer_id = customer_id


def _find_subscription(
    db: Session,
    *,
    subscription_id: str | None,
    resource_type: str,
    resource_id: uuid.UUID,
    owner_id: uuid.UUID | None = None,
) -> BillingSubscription | None:
    if subscription_id:
        sub = db.execute(
            select(BillingSubscription).where(
                BillingSubscription.provider_subscription_id == subscription_id
            )
        ).scalars().first()
        if sub:
            return sub

    if resource_type == "platform":
        # Platform (Pro) subscriptions are user-level: resource_id is NULL.
        sub_query = select(BillingSubscription).where(
            BillingSubscription.resource_type == "platform",
            BillingSubscription.resource_id.is_(None),
        )
        if owner_id is not None:
            sub_query = sub_query.where(BillingSubscription.user_id == owner_id)
    elif resource_type == "minecraft_server":
        sub_query = select(BillingSubscription).where(
            (BillingSubscription.server_id == resource_id)
            | (
                (BillingSubscription.resource_id == resource_id)
                & (BillingSubscription.resource_type == resource_type)
            )
        )
    else:
        sub_query = select(BillingSubscription).where(
            BillingSubscription.resource_id == resource_id,
            BillingSubscription.resource_type == resource_type,
        )
    return db.execute(sub_query.order_by(BillingSubscription.created_at.desc())).scalars().first()


def _suspend_resource_state(resource, resource_type: str) -> None:
    if resource_type == "platform":
        return  # User-level plan: nothing physical to suspend here.
    if resource_type == "minecraft_server":
        resource.state = ServerState.suspended
    elif resource_type in {"app_deployment", "database_instance"}:
        resource.state = DeploymentState.suspended


def verify_paddle_signature(signature_header: str, body: bytes, secret: str) -> bool:
    if not signature_header or not secret:
        return False

    parts = signature_header.split(";")
    ts = ""
    h1_hashes = []

    for part in parts:
        if part.startswith("ts="):
            ts = part[3:]
        elif part.startswith("h1="):
            h1_hashes.append(part[3:])

    if not ts or not h1_hashes:
        return False

    try:
        import time
        if abs(time.time() - int(ts)) > 300:
            return False
    except ValueError:
        return False

    payload = f"{ts}:{body.decode('utf-8')}"
    computed_hash = hmac.new(
        secret.encode("utf-8"),
        payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return any(hmac.compare_digest(computed_hash, h) for h in h1_hashes)


@router.get("/plans", response_model=list[dict])
def list_billing_plans(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    plans = db.execute(
        select(BillingPlan).where(BillingPlan.active == True).order_by(BillingPlan.price.asc())
    ).scalars().all()
    return [
        {
            "id": plan.id,
            "name": plan.name,
            "ram_mb": plan.ram_mb,
            "cpu_limit": plan.cpu_limit,
            "storage_mb": plan.storage_mb,
            "player_limit": plan.player_limit,
            "price": str(plan.price),
            "duration_days": plan.duration_days,
            "active": plan.active,
        }
        for plan in plans
    ]


@router.post("/paddle/webhook")
async def paddle_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    settings = get_settings()
    secret = settings.paddle_webhook_secret

    body = await request.body()
    signature_header = request.headers.get("Paddle-Signature")

    if not signature_header or not verify_paddle_signature(signature_header, body, secret):
        logger.warning("Paddle webhook: invalid signature")
        raise HTTPException(status_code=401, detail="Invalid signature")

    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="Invalid JSON body")

    event_id = payload.get("event_id")
    event_type = payload.get("event_type")

    if not event_id or not event_type:
        return {"status": "ok"}

    existing_event = db.get(ProcessedWebhookEvent, event_id)
    if existing_event:
        logger.info("Paddle webhook: event %s already processed. Skipping.", event_id)
        return {"status": "ok"}

    db.add(
        ProcessedWebhookEvent(
            event_id=event_id,
            provider="paddle",
            event_type=event_type,
            processed_at=utcnow(),
        )
    )

    data = payload.get("data", {})
    occurred_at = _event_time(payload)
    logger.info("Paddle webhook received event: %s (%s)", event_type, event_id)

    if event_type in ("subscription.created", "subscription.updated", "subscription.canceled"):
        subscription_id = data.get("id")
        status = data.get("status")
        custom_data = data.get("custom_data", {}) or {}

        resource_type = custom_data.get("resource_type", "minecraft_server")
        resource_id_str = _resource_id_from_custom_data(resource_type, custom_data)

        if not subscription_id or not resource_id_str:
            db.commit()
            return {"status": "ok"}

        try:
            resource_id = uuid.UUID(resource_id_str)
        except ValueError:
            db.commit()
            return {"status": "ok"}

        resource = _get_billable_resource(db, resource_type, resource_id)
        if not resource:
            logger.warning("Paddle webhook: %s %s not found.", resource_type, resource_id)
            db.commit()
            return {"status": "ok"}

        owner_id = _resource_owner_id(resource)
        if owner_id is None:
            logger.warning("Paddle webhook: %s %s has no owner.", resource_type, resource_id)
            db.commit()
            return {"status": "ok"}

        _stamp_paddle_customer(db, owner_id, data)

        sub = _find_subscription(
            db,
            subscription_id=subscription_id,
            resource_type=resource_type,
            resource_id=resource_id,
            owner_id=owner_id,
        )

        if sub and occurred_at and sub.provider_event_at and occurred_at <= sub.provider_event_at:
            # Paddle retries can arrive out of order; do not resurrect a newer
            # cancellation or overwrite a more recent subscription state.
            db.commit()
            return {"status": "ok", "ignored": "stale_event"}

        if event_type == "subscription.canceled" or status == "canceled":
            if sub:
                sub.status = BillingSubscriptionStatus.cancelled
                sub.provider_subscription_id = subscription_id
                sub.cancel_at_period_end = False
                sub.provider_event_at = occurred_at

            _suspend_resource_state(resource, resource_type)
            # Stop the physical container / unroute so canceled users do not keep burning compute.
            if resource_type != "platform":
                dispatch_task("blockhost_backend.worker.tasks.suspend_resource", resource_type, resource_id)
        else:
            provider_status = str(status or "active").lower()
            target_status = (
                BillingSubscriptionStatus.past_due
                if provider_status in {"past_due", "paused"}
                else BillingSubscriptionStatus.active
            )
            platform_plan_id = _resolve_platform_plan_id(custom_data)
            if not sub:
                now = utcnow()
                if resource_type == "platform":
                    # Platform (Pro/Enterprise): no Minecraft plan, usage-based entitlements.
                    expires_at = _expires_at_from_paddle(data, now + timedelta(days=30))
                    grace_ends_at = (
                        expires_at + timedelta(days=PAYMENT_FAILURE_GRACE_DAYS)
                        if target_status == BillingSubscriptionStatus.past_due
                        else None
                    )
                    db.add(
                        BillingSubscription(
                            user_id=owner_id,
                            plan_id=None,
                            platform_plan_id=platform_plan_id,
                            status=target_status,
                            provider_subscription_id=subscription_id,
                            provider="paddle",
                            starts_at=now,
                            expires_at=expires_at,
                            resource_type="platform",
                            resource_id=None,
                            server_id=None,
                            cancel_at_period_end=(data.get("scheduled_change") or {}).get("action") == "cancel",
                            provider_event_at=occurred_at,
                            grace_period_ends_at=grace_ends_at,
                        )
                    )
                else:
                    plan = None
                    target_plan_id = custom_data.get("plan_id")
                    if target_plan_id:
                        plan = db.get(BillingPlan, str(target_plan_id))

                    if not plan:
                        items = data.get("items", [])
                        price_id = items[0].get("price", {}).get("id") if items and isinstance(items[0], dict) else None
                        if price_id:
                            plan = db.execute(
                                select(BillingPlan).where(BillingPlan.provider_price_id == price_id, BillingPlan.active == True)
                            ).scalars().first()

                    if not plan:
                        plan = db.execute(
                            select(BillingPlan).where(BillingPlan.active == True).order_by(BillingPlan.price.asc()).limit(1)
                        ).scalars().first()

                    if plan:
                        expires_at = _expires_at_from_paddle(
                            data, now + timedelta(days=plan.duration_days)
                        )
                        grace_ends_at = (
                            expires_at + timedelta(days=PAYMENT_FAILURE_GRACE_DAYS)
                            if target_status == BillingSubscriptionStatus.past_due
                            else None
                        )
                        db.add(
                            BillingSubscription(
                                user_id=owner_id,
                                plan_id=plan.id,
                                status=target_status,
                                provider_subscription_id=subscription_id,
                                provider="paddle",
                                starts_at=now,
                                expires_at=expires_at,
                                resource_type=resource_type,
                                resource_id=resource_id,
                                server_id=resource_id if resource_type == "minecraft_server" else None,
                                cancel_at_period_end=(data.get("scheduled_change") or {}).get("action") == "cancel",
                                provider_event_at=occurred_at,
                                grace_period_ends_at=grace_ends_at,
                            )
                        )
                        if target_status == BillingSubscriptionStatus.active:
                            dispatch_task("blockhost_backend.worker.tasks.provision_resource", resource_type, resource_id)
            else:
                was_active = sub.status == BillingSubscriptionStatus.active
                sub.status = target_status
                sub.provider_subscription_id = subscription_id
                sub.cancel_at_period_end = (data.get("scheduled_change") or {}).get("action") == "cancel"
                sub.provider_event_at = occurred_at
                # Renewals and plan changes: Paddle tells us the next billing date.
                sub.expires_at = _expires_at_from_paddle(data, sub.expires_at)
                sub.grace_period_ends_at = (
                    sub.expires_at + timedelta(days=PAYMENT_FAILURE_GRACE_DAYS)
                    if target_status == BillingSubscriptionStatus.past_due
                    else None
                )
                if resource_type == "platform" and platform_plan_id:
                    sub.platform_plan_id = platform_plan_id
                if not was_active and target_status == BillingSubscriptionStatus.active and resource_type != "platform":
                    dispatch_task("blockhost_backend.worker.tasks.provision_resource", resource_type, resource_id)

        db.commit()

    elif event_type == "transaction.completed":
        custom_data = data.get("custom_data", {}) or {}
        resource_type = custom_data.get("resource_type", "minecraft_server")

        # --- prepaid credit packs: one-time purchase, no billable resource ------
        if resource_type == "credit_pack":
            from blockhost_backend.api.credits import CREDIT_PACKS

            pack = custom_data.get("pack")
            owner_id_str = custom_data.get("user_id")
            pack_meta = CREDIT_PACKS.get(pack or "")
            try:
                owner_id = uuid.UUID(str(owner_id_str))
            except (TypeError, ValueError):
                owner_id = None

            if not pack_meta or owner_id is None:
                logger.warning(
                    "Paddle webhook: credit_pack event missing pack/user_id (%s)", pack
                )
                db.commit()
                return {"status": "ok"}

            buyer = db.get(User, owner_id)
            if buyer is None:
                logger.warning("Paddle webhook: credit_pack user %s not found", owner_id)
                db.commit()
                return {"status": "ok"}

            _stamp_paddle_customer(db, buyer.id, data)
            credits = pack_meta["credits"]
            append_credit_entry(
                db,
                user=buyer,
                amount_credits=credits,
                entry_type="grant",
                product="credit_pack",
                idempotency_key=f"paddle-credit:{event_id}",
                metadata={"pack": pack, "paddle_event_id": event_id},
            )
            db.add(
                BlockcoinTransaction(
                    user_id=buyer.id,
                    amount=credits,
                    reason=BlockcoinReason.purchase,
                    meta={"pack": pack, "paddle_event_id": event_id},
                )
            )
            logger.info(
                "Paddle webhook: credited %d credits to user %s (pack %s)",
                credits,
                buyer.id,
                pack,
            )
            # Top up OpenRouter key limit if user has an OpenRouter key provisioned
            try:
                from blockhost_backend.services.openrouter_service import OpenRouterService
                pack_usd = round(float(credits) / 100, 2)
                OpenRouterService.top_up_user_limit(buyer, pack_usd, db)
            except Exception as exc:
                logger.warning("Failed to top up OpenRouter limit for user %s: %s", buyer.id, exc)

            db.commit()
            return {"status": "ok"}

        resource_id_str = _resource_id_from_custom_data(resource_type, custom_data)
        subscription_id = data.get("subscription_id")

        if not resource_id_str:
            db.commit()
            return {"status": "ok"}

        try:
            resource_id = uuid.UUID(resource_id_str)
        except ValueError:
            db.commit()
            return {"status": "ok"}

        resource = _get_billable_resource(db, resource_type, resource_id)
        if not resource:
            db.commit()
            return {"status": "ok"}

        _stamp_paddle_customer(db, _resource_owner_id(resource), data)

        sub: BillingSubscription | None = None
        plan: BillingPlan | None = None

        if subscription_id:
            sub = _find_subscription(
                db,
                subscription_id=subscription_id,
                resource_type=resource_type,
                resource_id=resource_id,
                owner_id=_resource_owner_id(resource),
            )

            if not sub:
                now = utcnow()
                if resource_type == "platform":
                    sub = BillingSubscription(
                        user_id=_resource_owner_id(resource),
                        plan_id=None,
                        platform_plan_id=_resolve_platform_plan_id(custom_data),
                        status=BillingSubscriptionStatus.active,
                        provider_subscription_id=subscription_id,
                        provider="paddle",
                        starts_at=now,
                        expires_at=now + timedelta(days=30),
                        resource_type="platform",
                        resource_id=None,
                        server_id=None,
                    )
                    db.add(sub)
                else:
                    plan = db.execute(
                        select(BillingPlan).where(BillingPlan.active == True).limit(1)
                    ).scalars().first()
                    if plan:
                        sub = BillingSubscription(
                            user_id=_resource_owner_id(resource),
                            plan_id=plan.id,
                            status=BillingSubscriptionStatus.active,
                            provider_subscription_id=subscription_id,
                            provider="paddle",
                            starts_at=now,
                            expires_at=now + timedelta(days=plan.duration_days),
                            resource_type=resource_type,
                            resource_id=resource_id,
                            server_id=resource_id if resource_type == "minecraft_server" else None,
                        )
                        db.add(sub)
            else:
                sub.status = BillingSubscriptionStatus.active
                sub.provider_subscription_id = subscription_id
                if resource_type == "platform":
                    sub.platform_plan_id = _resolve_platform_plan_id(custom_data) or sub.platform_plan_id

        transaction_id_str = data.get("id") or f"txn_unknown_{uuid.uuid4().hex[:8]}"
        existing_tx = db.execute(
            select(BillingTransaction).where(
                BillingTransaction.provider_order_id == transaction_id_str
            )
        ).scalars().first()

        if not existing_tx:
            try:
                currency = data.get("currency_code", "USD")
                totals = data.get("details", {}).get("totals", {})
                grand_total = totals.get("grand_total", "0")
                # Paddle Billing (v2) returns amounts as decimal strings in
                # major units, e.g. "12.00" — already dollars. Do NOT divide
                # by 100; that convention is for integer minor-unit APIs and
                # corrupts revenue tracking 100x (audit C-8).
                amount = Decimal(grand_total)
            except Exception:
                currency = "USD"
                amount = Decimal("0")

            target_plan_id = (
                sub.plan_id if sub else (plan.id if plan else None)
            )
            if resource_type == "platform":
                # PaaS platform transactions are not tied to a Minecraft plan.
                target_plan_id = None
            elif not target_plan_id:
                fallback_plan = db.execute(
                    select(BillingPlan).where(BillingPlan.active == True).limit(1)
                ).scalars().first()
                target_plan_id = fallback_plan.id if fallback_plan else "unknown"

            db.add(
                BillingTransaction(
                    user_id=_resource_owner_id(resource),
                    server_id=resource_id if resource_type == "minecraft_server" else None,
                    resource_type=resource_type,
                    resource_id=None if resource_type == "platform" else resource_id,
                    subscription_id=sub.id if sub else None,
                    provider="paddle",
                    provider_order_id=transaction_id_str,
                    provider_payment_id=transaction_id_str,
                    amount=amount,
                    currency=currency,
                    status=BillingTransactionStatus.paid,
                    completed_at=utcnow(),
                    target_plan_id=target_plan_id,
                )
            )

        if resource_type != "platform":
            dispatch_task("blockhost_backend.worker.tasks.provision_resource", resource_type, resource_id)
        db.commit()

    else:
        db.commit()

    return {"status": "ok"}


@router.get("/paddle/checkout/{resource_type}/{resource_id}")
async def generate_paddle_checkout_unified(
    resource_type: str,
    resource_id: uuid.UUID,
    plan_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()

    if resource_type not in _VALID_RESOURCE_TYPES:
        raise HTTPException(status_code=400, detail="Invalid resource type")

    resource = _get_billable_resource(db, resource_type, resource_id)
    if resource is None or not _resource_belongs_to_user(resource, user):
        raise HTTPException(status_code=404, detail="Resource not found")

    plan = db.get(BillingPlan, plan_id)
    if not plan or not plan.active:
        raise HTTPException(status_code=404, detail="Plan not found")

    if not settings.paddle_api_key:
        logger.error("Paddle API key is not configured.")
        raise HTTPException(status_code=500, detail="Billing is not configured on this server")

    paddle_price_id = plan.provider_price_id or plan.id
    if not paddle_price_id.startswith("pri_"):
        logger.error("Invalid paddle_price_id derived: %s", paddle_price_id)
        raise HTTPException(status_code=500, detail="Invalid Paddle price configuration.")

    base_url = (
        "https://sandbox-api.paddle.com"
        if settings.paddle_env == "sandbox"
        else "https://api.paddle.com"
    )
    custom_data = _custom_data_for_resource(resource_type, resource.id)

    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{base_url}/transactions",
            headers={
                "Authorization": f"Bearer {settings.paddle_api_key}",
                "Content-Type": "application/json",
            },
            json={
                "items": [{"price_id": paddle_price_id, "quantity": 1}],
                "custom_data": custom_data,
            },
        )

        if response.status_code >= 400:
            logger.error("Paddle API error: %s", response.text)
            raise HTTPException(status_code=400, detail="Failed to generate checkout")

        data = response.json()
        checkout_url = data.get("data", {}).get("checkout", {}).get("url")
        if not checkout_url:
            raise HTTPException(status_code=500, detail="No checkout URL returned from Paddle")

        return {"checkout_url": checkout_url}


@router.get("/paddle/checkout/{server_id}")
async def generate_paddle_checkout_legacy(
    server_id: uuid.UUID,
    plan_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Deprecated legacy route. Redirects to the polymorphic route."""
    _ = user, db  # auth still enforced via Depends
    return RedirectResponse(
        url=f"/api/billing/paddle/checkout/minecraft_server/{server_id}?plan_id={plan_id}",
        status_code=307,
    )


class ReactivateRequest(BaseModel):
    user_id: uuid.UUID | None = None
    plan_tier: str | None = None
    requested_ram_mb: int = 512


@router.post("/reactivate")
@v1_router.post("/reactivate")
def reactivate_subscription(
    payload: ReactivateRequest = ReactivateRequest(),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Resurrection Flow:
    When a previously archived user pays for a new plan (Hobby or VPS), automatically
    assign a target node, call agent.restore_node_archive(user_id), and redeploy their Studio/CLI apps.
    """
    from blockhost_backend.orchestrator.billing_lifecycle import BillingLifecycleOrchestrator

    target_user_id = payload.user_id if (current_user.is_admin and payload.user_id) else current_user.id
    orchestrator = BillingLifecycleOrchestrator()
    try:
        return orchestrator.reactivate_user(
            user_id=target_user_id,
            db=db,
            plan_tier=payload.plan_tier,
            requested_ram_mb=payload.requested_ram_mb,
        )
    except Exception as exc:
        logger.error("Reactivation failed for user %s: %s", target_user_id, exc)
        raise HTTPException(status_code=400, detail=str(exc))

