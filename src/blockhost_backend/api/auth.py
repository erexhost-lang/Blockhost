from __future__ import annotations

import logging
import uuid
import secrets
from datetime import datetime, timedelta, timezone
import hashlib

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from google.oauth2 import id_token
from google.auth.transport import requests as google_requests
from blockhost_backend.api.deps import auth_rate_limit, get_current_user
from blockhost_backend.services.rate_limit import check_rate_limit
from blockhost_backend.api.schemas import (
    AuthResponse,
    EmailVerificationRequiredResponse,
    LoginRequest,
    RefreshRequest,
    ResendVerificationRequest,
    SignupRequest,
    UserOut,
    VerifyEmailRequest,
)
from blockhost_backend.config.config_manager import get_settings
from blockhost_backend.core.security import (
    TokenError,
    create_access_token,
    decode_token,
    hash_password,
    verify_password,
)
from blockhost_backend.database.db import get_db
from blockhost_backend.database.schema import BlockcoinReason, BlockcoinTransaction, PersonalAccessToken, User, utcnow
from blockhost_backend.services.email import send_verification_email
from blockhost_backend.services.pat_service import generate_pat
from blockhost_backend.services.auth_tokens import (
    issue_refresh_token,
    revoke_all_refresh_tokens,
    revoke_refresh_token,
    rotate_refresh_token,
    validate_refresh_token,
)
from blockhost_backend.utils import generate_referrer_code
from blockhost_backend.services.agent_client import dispatch_task


router = APIRouter(prefix="/api/auth", tags=["auth"])

logger = logging.getLogger(__name__)

# Referral economics: the bonus is worth $1 of credits, so an uncapped,
# unverified grant is direct farmland for disposable emails. Verify first,
# credit once per user, and cap the total per referrer.
_MAX_CREDITED_REFERRALS_PER_REFERRER = 25


def _grant_referral_bonus(db: Session, user: User) -> None:
    """+100 credits for completing signup via a referral code.

    Called only once the account's email is verified (OTP or Google). Idempotent
    per user and capped per referrer so verification farms stop paying.
    """
    if user.referred_by_id is None:
        return
    try:
        from blockhost_backend.edition import EDITION
        if EDITION == "personal":
            return
    except ImportError:
        pass
    if BlockcoinTransaction is None:
        return
    already = db.execute(
        select(BlockcoinTransaction.id).where(
            BlockcoinTransaction.user_id == user.id,
            BlockcoinTransaction.reason == BlockcoinReason.referral,
        )
    ).first()
    if already:
        return
    credited = db.execute(
        select(func.count()).select_from(User).where(
            User.referred_by_id == user.referred_by_id,
            User.email_verified_at.is_not(None),
        )
    ).scalar() or 0
    if credited > _MAX_CREDITED_REFERRALS_PER_REFERRER:
        logger.warning(
            "Referral cap reached for referrer %s; skipping bonus for user %s",
            user.referred_by_id,
            user.id,
        )
        return
    user.blockcoin_balance += 10
    db.add(
        BlockcoinTransaction(
            user_id=user.id,
            amount=10,
            reason=BlockcoinReason.referral,
            meta={"referred_by": str(user.referred_by_id)},
        )
    )


def _count_failed_otp_attempt(email: str) -> None:
    """Per-ACCOUNT cap on failed verification-code guesses.

    Unlike per-IP throttling this cannot be rotated by spoofing client IPs,
    and because it only counts failures it never locks a legitimate user out.
    10 wrong codes per day makes brute-forcing the 6-digit OTP space
    infeasible even in a distributed attack.
    """
    check_rate_limit(
        f"rl:verify-fail:{email.lower().strip()}",
        limit=10,
        window_seconds=86400,
    )


def _unique_referrer_code(db: Session) -> str:
    for _ in range(20):
        code = generate_referrer_code()
        exists = db.execute(select(User).where(User.referrer_code == code)).scalar_one_or_none()
        if not exists:
            return code
    raise RuntimeError("Failed to generate unique referrer code")


class LogoutRequest(BaseModel):
    refresh_token: str


def _user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        nickname=user.nickname,
        name=user.nickname,
        referrer_code=user.referrer_code,
        blockcoin_balance=user.blockcoin_balance,
        email_verified=user.email_verified_at is not None,
    )


def _generate_email_otp() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def _verification_otp_hash(*, email: str, otp: str) -> str:
    normalized_email = email.lower().strip()
    return hashlib.sha256(f"{normalized_email}:{otp}".encode("utf-8")).hexdigest()


def _issue_email_verification(user: User, background_tasks: BackgroundTasks) -> None:
    settings = get_settings()
    otp = _generate_email_otp()
    user.email_verification_otp_hash = _verification_otp_hash(email=user.email, otp=otp)
    user.email_verification_expires_at = utcnow() + timedelta(
        seconds=settings.email_verification_otp_expire_seconds
    )
    dispatch_task(
        "blockhost_backend.worker.tasks.send_verification_email",
        to_email=user.email,
        nickname=user.nickname,
        otp=otp,
    )


def _issue_auth_response(*, db: Session, user: User) -> AuthResponse:
    settings = get_settings()
    access_token = create_access_token(subject=str(user.id), expires_seconds=settings.jwt_access_token_expire_seconds)
    refresh_token = issue_refresh_token(db=db, user=user)
    return AuthResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        user=_user_out(user),
    )


def _is_expired(expires_at: datetime | None) -> bool:
    if expires_at is None:
        return True
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    return expires_at < utcnow()


@router.post("/signup", response_model=EmailVerificationRequiredResponse, status_code=status.HTTP_201_CREATED)
def signup(
    payload: SignupRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    _: None = Depends(auth_rate_limit()),
) -> EmailVerificationRequiredResponse:
    from blockhost_backend.edition import EDITION, REGISTRATION_ENABLED
    if not REGISTRATION_ENABLED or EDITION == "personal":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Public registration is disabled in Personal Edition. Owner account is managed via ADMIN_EMAIL.",
        )

    email = str(payload.email).lower()
    existing = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=409, detail="Email already registered")

    referred_by_id: uuid.UUID | None = None
    if payload.referrer_code:
        referrer = db.execute(select(User).where(User.referrer_code == payload.referrer_code)).scalar_one_or_none()
        if referrer:
            referred_by_id = referrer.id

    user = User(
        email=email,
        phone=payload.phone,
        nickname=payload.nickname,
        auth_hash=hash_password(payload.password),
        referrer_code=_unique_referrer_code(db),
        referred_by_id=referred_by_id,
        blockcoin_balance=0,
    )
    db.add(user)
    db.flush()
    _issue_email_verification(user, background_tasks)

    # Referral bonus is granted on email verification (_grant_referral_bonus),
    # not here: an account that can never verify must not be worth $1 of
    # credits to a farmer.

    db.commit()

    return EmailVerificationRequiredResponse(
        status="verification_required",
        email=user.email,
        message="Check your email to verify your account.",
    )


@router.post("/login")
def login(
    payload: LoginRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    _: None = Depends(auth_rate_limit()),
) -> AuthResponse | EmailVerificationRequiredResponse:
    user = db.execute(select(User).where(User.email == str(payload.email).lower())).scalar_one_or_none()
    if not user or user.deleted_at is not None:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    if not verify_password(payload.password, user.auth_hash):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    if user.auth_provider == "local" and user.email_verified_at is None:
        # Instead of a dead-end 403, re-send the OTP and tell the client
        # to show the verification screen so the user can complete signup.
        _issue_email_verification(user, background_tasks)
        db.commit()
        raise HTTPException(
            status_code=403,
            detail={
                "status": "verification_required",
                "email": user.email,
                "message": "Email not verified. A new verification code has been sent to your email.",
            },
        )

    response = _issue_auth_response(db=db, user=user)
    db.commit()
    db.refresh(user)
    return response


@router.post("/verify-email", response_model=AuthResponse)
def verify_email(
    payload: VerifyEmailRequest,
    db: Session = Depends(get_db),
    _: None = Depends(auth_rate_limit()),
) -> AuthResponse:
    email = str(payload.email).lower()
    user = db.execute(
        select(User).where(User.email == email)
    ).scalar_one_or_none()
    if not user or user.deleted_at is not None:
        raise HTTPException(status_code=400, detail="Invalid or expired verification code")
    otp_hash = _verification_otp_hash(email=email, otp=payload.otp)
    if user.email_verification_otp_hash != otp_hash:
        _count_failed_otp_attempt(email)
        raise HTTPException(status_code=400, detail="Invalid or expired verification code")
    if _is_expired(user.email_verification_expires_at):
        _count_failed_otp_attempt(email)
        raise HTTPException(status_code=400, detail="Invalid or expired verification code")

    user.email_verified_at = utcnow()
    user.email_verification_otp_hash = None
    user.email_verification_expires_at = None
    _grant_referral_bonus(db, user)
    response = _issue_auth_response(db=db, user=user)
    db.commit()
    db.refresh(user)
    return response


@router.post("/resend-verification")
def resend_verification(
    payload: ResendVerificationRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    _: None = Depends(auth_rate_limit()),
) -> dict:
    user = db.execute(
        select(User).where(User.email == str(payload.email).lower())
    ).scalar_one_or_none()
    if user and user.deleted_at is None and user.auth_provider == "local" and user.email_verified_at is None:
        _issue_email_verification(user, background_tasks)
        db.commit()
    return {"status": "ok", "message": "If this email exists, a verification email was sent."}


@router.post("/refresh")
def refresh(payload: RefreshRequest, db: Session = Depends(get_db)) -> dict:
    settings = get_settings()
    try:
        user, new_refresh = rotate_refresh_token(db=db, token=payload.refresh_token)
    except TokenError:
        raise HTTPException(status_code=401, detail="Invalid refresh token")
    db.commit()
    new_access = create_access_token(subject=str(user.id), expires_seconds=settings.jwt_access_token_expire_seconds)
    # The presented refresh token was revoked and replaced (rotation): a
    # replayed token now fails validation instead of silently extending access.
    return {"access_token": new_access, "refresh_token": new_refresh}


@router.post("/logout")
def logout(payload: LogoutRequest, db: Session = Depends(get_db)) -> dict:
    revoke_refresh_token(db=db, token=payload.refresh_token)
    db.commit()
    return {"status": "ok"}


@router.post("/logout-all")
def logout_all(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    count = revoke_all_refresh_tokens(db=db, user_id=user.id)
    db.commit()
    return {"status": "ok", "revoked": count}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> UserOut:
    """Shared identity profile for Trivia, Tiaga, and Blockhost dashboards."""
    return _user_out(user)


class GoogleLoginRequest(BaseModel):
    id_token: str
    referrer_code: str | None = None


@router.post("/google", response_model=AuthResponse)
def google_login(
    payload: GoogleLoginRequest,
    db: Session = Depends(get_db),
    _: None = Depends(auth_rate_limit()),
) -> AuthResponse:
    settings = get_settings()

    try:
        token_info = id_token.verify_oauth2_token(
            payload.id_token,
            google_requests.Request(),
            audience=settings.google_client_id,
        )
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid Google token")

    if "sub" not in token_info or "email" not in token_info:
        raise HTTPException(status_code=401, detail="Incomplete Google token payload")

    if not token_info.get("email_verified", False):
        raise HTTPException(status_code=401, detail="Google email not verified")

    email: str = str(token_info["email"]).lower()
    google_sub: str = token_info["sub"]
    nickname: str = token_info.get("name") or email.split("@")[0]

    user = db.execute(
        select(User).where(User.google_sub == google_sub)
    ).scalar_one_or_none()

    if user is None:
        user = db.execute(
            select(User).where(User.email == email)
        ).scalar_one_or_none()

        if user is not None:
            user.google_sub = google_sub
            user.auth_provider = "google"
            user.email_verified_at = user.email_verified_at or utcnow()
            db.commit()
            db.refresh(user)
        else:
            referred_by_id: uuid.UUID | None = None
            if payload.referrer_code:
                referrer = db.execute(
                    select(User).where(User.referrer_code == payload.referrer_code)
                ).scalar_one_or_none()
                if referrer:
                    referred_by_id = referrer.id

            user = User(
                email=email,
                nickname=nickname,
                auth_hash="",
                google_sub=google_sub,
                auth_provider="google",
                email_verified_at=utcnow(),
                referrer_code=_unique_referrer_code(db),
                referred_by_id=referred_by_id,
                blockcoin_balance=0,
            )
            db.add(user)
            db.flush()
            _grant_referral_bonus(db, user)

            db.commit()
            db.refresh(user)

    if user.deleted_at is not None:
        raise HTTPException(status_code=403, detail="Account suspended")

    user.email_verified_at = user.email_verified_at or utcnow()
    response = _issue_auth_response(db=db, user=user)
    db.commit()
    db.refresh(user)
    return response


# ---------------------------------------------------------------------------
# Personal access tokens (CLI/CI — used by Tiaga headless mode)
# ---------------------------------------------------------------------------

class PATCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    expires_in_days: int | None = Field(default=None, ge=1, le=3650)


class PATOut(BaseModel):
    id: uuid.UUID
    name: str
    token_prefix: str
    created_at: datetime
    expires_at: datetime | None = None
    last_used_at: datetime | None = None
    revoked_at: datetime | None = None


@router.post("/tokens", status_code=status.HTTP_201_CREATED)
def create_pat(
    payload: PATCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Create a personal access token. The raw `bh_pat_...` value is returned
    exactly once — only its SHA-256 hash is stored."""
    raw, prefix, token_hash = generate_pat()
    expires_at = (
        datetime.now(timezone.utc) + timedelta(days=payload.expires_in_days)
        if payload.expires_in_days
        else None
    )
    row = PersonalAccessToken(
        user_id=user.id,
        name=payload.name,
        token_prefix=prefix,
        token_hash=token_hash,
        expires_at=expires_at,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {
        "id": str(row.id),
        "name": row.name,
        "token": raw,
        "token_prefix": row.token_prefix,
        "created_at": row.created_at,
        "expires_at": row.expires_at,
        "note": "Store this token now — it is not retrievable later. Use it as a Bearer token or via `tiaga deploy --token`.",
    }


@router.get("/tokens", response_model=list[PATOut])
def list_pats(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[PersonalAccessToken]:
    return db.execute(
        select(PersonalAccessToken)
        .where(PersonalAccessToken.user_id == user.id)
        .order_by(PersonalAccessToken.created_at.desc())
    ).scalars().all()


@router.delete("/tokens/{token_id}")
def revoke_pat(
    token_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    row = db.get(PersonalAccessToken, token_id)
    if row is None or row.user_id != user.id:
        raise HTTPException(status_code=404, detail="Token not found")
    if row.revoked_at is None:
        row.revoked_at = utcnow()
        db.commit()
    return {"status": "revoked", "id": str(row.id)}
