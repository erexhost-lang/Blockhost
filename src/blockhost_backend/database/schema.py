from __future__ import annotations

import enum
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    Uuid,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
import os
from sqlalchemy.types import JSON, TypeDecorator
from cryptography.fernet import Fernet

try:
    ENCRYPTION_KEY = os.environ.get("DB_ENCRYPTION_KEY", "").strip()
    fernet = Fernet(ENCRYPTION_KEY.encode()) if ENCRYPTION_KEY else None
except Exception:
    fernet = None

class EncryptedString(TypeDecorator):
    impl = String
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is not None and fernet:
            return fernet.encrypt(value.encode()).decode()
        return value

    def process_result_value(self, value, dialect):
        if value is not None and fernet:
            return fernet.decrypt(value.encode()).decode()
        return value


import json as _json

class EncryptedJSON(TypeDecorator):
    """Encrypts a Python dict/list as a JSON string at rest using Fernet."""
    impl = Text
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        json_str = _json.dumps(value)
        if fernet:
            return fernet.encrypt(json_str.encode()).decode()
        return json_str

    def process_result_value(self, value, dialect):
        if value is None:
            return {}
        try:
            if fernet:
                decrypted = fernet.decrypt(value.encode()).decode()
                return _json.loads(decrypted)
            return _json.loads(value)
        except Exception:
            return {}



def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class BillingSubscriptionStatus(str, enum.Enum):
    active = "active"
    grace_period = "grace_period"
    suspended = "suspended"
    cancelled = "cancelled"
    past_due = "past_due"
    evacuating = "evacuating"
    # Aliases
    ACTIVE = "active"
    GRACE_PERIOD = "grace_period"
    SUSPENDED = "suspended"
    CANCELLED = "cancelled"
    PAST_DUE = "past_due"
    EVACUATING = "evacuating"


class BillingResourceType(str, enum.Enum):
    """What a subscription pays for. Erex = Minecraft hosting; Blockhost = PaaS."""

    minecraft_server = "minecraft_server"    # Erex (Minecraft Bedrock/Java hosting)
    app_deployment = "app_deployment"        # Blockhost PaaS app
    database_instance = "database_instance"  # Blockhost managed database
    platform = "platform"                    # Blockhost Pro — user-level plan, resource_id NULL


class PlatformPlanTier(str, enum.Enum):
    hobby = "hobby"
    pro = "pro"
    enterprise = "enterprise"


class UsageKind(str, enum.Enum):
    compute_gb_hr = "compute_gb_hr"  # GB of RAM reserved x hours running
    bandwidth_gb = "bandwidth_gb"    # network egress+ingress bytes as decimal GB


class BillingTransactionStatus(str, enum.Enum):
    pending = "pending"
    paid = "paid"
    failed = "failed"
    refunded = "refunded"


class ServerState(str, enum.Enum):
    created = "created"
    provisioning = "provisioning"
    running = "running"
    syncing = "syncing"
    suspended = "suspended"
    suspending = "suspending"
    migrating = "migrating"


class VMProvider(str, enum.Enum):
    oracle_free = "oracle_free"
    hetzner = "hetzner"
    local_bedrock = "local_bedrock"
    local_java = "local_java"


class BackupStatus(str, enum.Enum):
    pending = "pending"
    running = "running"
    held_saves = "held_saves"
    copying = "copying"
    compressing = "compressing"
    verifying = "verifying"
    completed = "completed"
    failed = "failed"
    cancelled = "cancelled"
    deleting = "deleting"
    deleted = "deleted"
    expired = "expired"


class RestoreStatus(str, enum.Enum):
    pending = "pending"
    running = "running"
    validating_backup = "validating_backup"
    stopping_server = "stopping_server"
    extracting = "extracting"
    validating_restore = "validating_restore"
    swapping = "swapping"
    starting_server = "starting_server"
    completed = "completed"
    failed = "failed"
    rolled_back = "rolled_back"
    cancelled = "cancelled"


class BackupKind(str, enum.Enum):
    manual = "manual"
    scheduled = "scheduled"
    system = "system"


class BackupStorageBackend(str, enum.Enum):
    local = "local"
    s3 = "s3"


class BackupConsistencyMethod(str, enum.Enum):
    save_hold = "save_hold"
    server_stop = "server_stop"
    filesystem_snapshot = "filesystem_snapshot"


class BlockcoinReason(str, enum.Enum):
    referral = "referral"
    ad_view = "ad_view"
    daily_task = "daily_task"
    server_hosting = "server_hosting"
    purchase = "purchase"
    admin_adjustment = "admin_adjustment"
    inference = "inference"


class NodeType(str, enum.Enum):
    SHARED_POOL = "SHARED_POOL"
    DEDICATED_VPS = "DEDICATED_VPS"


class PlanTier(str, enum.Enum):
    SANDBOX = "SANDBOX"
    HOBBY = "HOBBY"
    PRO_VPS = "PRO_VPS"
    ENTERPRISE_VPS = "ENTERPRISE_VPS"


class NodeState(str, enum.Enum):
    online = "online"
    offline = "offline"
    draining = "draining"
    starting = "starting"
    reclaimable = "reclaimable"
    # Aliases
    ONLINE = "online"
    OFFLINE = "offline"
    DRAINING = "draining"
    STARTING = "starting"
    RECLAIMABLE = "reclaimable"


class NodeTier(str, enum.Enum):
    shared = "shared"
    dedicated = "dedicated"


class ServerFlavor(str, enum.Enum):
    BEDROCK = "bedrock"
    JAVA_VANILLA = "java_vanilla"
    PAPER = "paper"
    PURPUR = "purpur"
    FABRIC = "fabric"
    FORGE = "forge"
    NEOFORGE = "neoforge"


class DeploymentState(str, enum.Enum):
    created = "created"
    building = "building"
    running = "running"
    suspended = "suspended"
    stopped = "stopped"
    error = "error"
    crash_loop = "crash_loop"
    quota_exceeded = "quota_exceeded"


DatabaseState = DeploymentState


class HealthStatus(str, enum.Enum):
    unknown = "unknown"
    healthy = "healthy"
    unhealthy = "unhealthy"
    crash_loop = "crash_loop"
    quota_exceeded = "quota_exceeded"


class RevisionTrigger(str, enum.Enum):
    manual = "manual"
    env_change = "env_change"
    rollback = "rollback"
    github_push = "github_push"



class DeploymentKind(str, enum.Enum):
    docker_image = "docker_image"
    dockerfile = "dockerfile"
    nextjs = "nextjs"
    fastapi = "fastapi"
    static_site = "static_site"
    studio_web = "studio_web"
    xania = "xania"

class SourceType(str, enum.Enum):
    github = "github"
    docker_image = "docker_image"
    upload = "upload"

class DatabaseEngine(str, enum.Enum):
    postgresql = "postgresql"
    mysql = "mysql"
    mariadb = "mariadb"
    redis = "redis"

class DomainStatus(str, enum.Enum):
    pending_dns = "pending_dns"
    active = "active"
    failed = "failed"




class Project(Base):
    __tablename__ = "projects"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    owner: Mapped["User"] = relationship(back_populates="projects")
    deployments: Mapped[list["AppDeployment"]] = relationship(back_populates="project")
    databases: Mapped[list["DatabaseInstance"]] = relationship(back_populates="project")

class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    is_admin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True, nullable=False)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    auth_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    nickname: Mapped[str] = mapped_column(String(64), nullable=False)
    referrer_code: Mapped[str] = mapped_column(String(16), unique=True, index=True, nullable=False)
    referred_by_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id"), nullable=True)
    # Wallet is denominated in cents: 100 credits = USD $1.00.
    blockcoin_balance: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    ai_credits_balance: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    password_reset_token_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    password_reset_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    admin_totp_secret: Mapped[str | None] = mapped_column(EncryptedString(255), nullable=True)
    admin_totp_pending_secret: Mapped[str | None] = mapped_column(EncryptedString(255), nullable=True)
    admin_totp_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    plan_tier: Mapped[PlanTier] = mapped_column(
        Enum(PlanTier), nullable=False, default=PlanTier.SANDBOX, server_default=PlanTier.SANDBOX.value
    )
    stripe_customer_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    # Paddle customer id (captured from webhooks) — used to invoice usage overages.
    paddle_customer_id: Mapped[str | None] = mapped_column(String(128), nullable=True)

    # --- OpenRouter per-user provisioned key metadata ---
    openrouter_key_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)
    openrouter_api_key_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    openrouter_limit_usd: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    openrouter_synced_usage_usd: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)

    # --- OAuth fields ---
    google_sub: Mapped[str | None] = mapped_column(String(128), unique=True, index=True, nullable=True)
    auth_provider: Mapped[str] = mapped_column(String(32), nullable=False, default="local")
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    email_verification_otp_hash: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    email_verification_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    refresh_tokens: Mapped[list["RefreshToken"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    access_tokens: Mapped[list["PersonalAccessToken"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    servers: Mapped[list["Server"]] = relationship(back_populates="owner", cascade="all, delete-orphan")
    deployments: Mapped[list["AppDeployment"]] = relationship(back_populates="owner", cascade="all, delete-orphan")
    projects: Mapped[list["Project"]] = relationship(back_populates="owner", cascade="all, delete-orphan")
    nodes: Mapped[list["Node"]] = relationship("Node", back_populates="owner")
    archives: Mapped[list["UserArchive"]] = relationship("UserArchive", back_populates="user", cascade="all, delete-orphan")

    @property
    def plan(self) -> str:
        tier = getattr(self, "plan_tier", PlanTier.SANDBOX)
        return tier.value if hasattr(tier, "value") else str(tier)

    @plan.setter
    def plan(self, value: str | PlanTier) -> None:
        if isinstance(value, PlanTier):
            self.plan_tier = value
        elif isinstance(value, str):
            try:
                self.plan_tier = PlanTier[value.upper()]
            except KeyError:
                self.plan_tier = PlanTier.SANDBOX



class RefreshToken(Base):
    __tablename__ = "refresh_tokens"
    __table_args__ = (
        UniqueConstraint("jti", name="uq_refresh_tokens_jti"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), index=True, nullable=False)
    jti: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    user: Mapped[User] = relationship(back_populates="refresh_tokens")


class PersonalAccessToken(Base):
    """Long-lived scoped credential for CLI/CI (Tiaga) — `bh_pat_...` bearer.

    Only the SHA-256 hash is stored; the raw token is shown exactly once at
    creation. Revocation is immediate (no JWT machinery involved).
    """

    __tablename__ = "personal_access_tokens"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_personal_access_tokens_token_hash"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    token_prefix: Mapped[str] = mapped_column(String(16), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    scopes: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    user: Mapped[User] = relationship(back_populates="access_tokens")


class Server(Base):
    __tablename__ = "servers"
    __table_args__ = (
        UniqueConstraint("node_id", "vm_port", name="uq_servers_node_port"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    node_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("nodes.id"),
        index=True,
        nullable=True,
    )

    node: Mapped["Node"] = relationship(back_populates="servers")
    owner_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), index=True, nullable=False)
    world_name: Mapped[str] = mapped_column(String(128), nullable=False)
    join_code: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    state: Mapped[ServerState] = mapped_column(Enum(ServerState), nullable=False, default=ServerState.created)

    vm_provider: Mapped[VMProvider] = mapped_column(Enum(VMProvider), nullable=False, default=VMProvider.local_bedrock)
    vm_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    vm_ipv4: Mapped[str | None] = mapped_column(String(64), nullable=True)
    vm_port: Mapped[int] = mapped_column(Integer, nullable=False, default=19132)
    proxy_port: Mapped[int | None] = mapped_column(Integer, unique=True, nullable=True)

    mc_config: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    is_public: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    creator_earnings_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    last_activity: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    players_online: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_backup_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    world_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    backup_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    backup_retention_days: Mapped[int] = mapped_column(Integer, nullable=False, default=365)

    owner: Mapped[User] = relationship(back_populates="servers")
    bans: Mapped[list["Ban"]] = relationship(back_populates="server", cascade="all, delete-orphan")
    collaborators: Mapped[list["ServerCollaborator"]] = relationship(back_populates="server", cascade="all, delete-orphan")
    flavor: Mapped[ServerFlavor] = mapped_column(Enum(ServerFlavor), default=ServerFlavor.BEDROCK)
    mc_version: Mapped[str | None] = mapped_column(String(32)) # e.g., "1.21.4"
    java_version: Mapped[int | None] = mapped_column(Integer, nullable=True) # e.g., 21


class ServerCollaborator(Base):
    __tablename__ = "server_collaborators"
    __table_args__ = (
        UniqueConstraint("server_id", "user_id", name="uq_server_collaborators_server_user"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    server_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("servers.id"), index=True, nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), index=True, nullable=False)
    
    # List of string permissions, e.g. ["start_stop", "console", "files", "config"]
    permissions: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    server: Mapped["Server"] = relationship(back_populates="collaborators")
    user: Mapped["User"] = relationship()


class BillingPlan(Base):
    __tablename__ = "plans"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    ram_mb: Mapped[int] = mapped_column(Integer, nullable=False)
    cpu_limit: Mapped[int] = mapped_column(Integer, nullable=False)
    storage_mb: Mapped[int] = mapped_column(Integer, nullable=False)
    player_limit: Mapped[int] = mapped_column(Integer, nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    duration_days: Mapped[int] = mapped_column(Integer, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    provider_price_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    subscriptions: Mapped[list["BillingSubscription"]] = relationship(back_populates="plan")


class BillingSubscription(Base):
    __tablename__ = "subscriptions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), index=True, nullable=False)
    server_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("servers.id"), index=True, nullable=True)
    resource_type: Mapped[str] = mapped_column(
        String(64), nullable=False, default="minecraft_server", server_default="minecraft_server"
    )
    resource_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, index=True, nullable=True)
    provider: Mapped[str] = mapped_column(
        String(64), nullable=False, default="paddle", server_default="paddle"
    )
    # Blockhost PaaS plans (resource_type='platform') reference platform_plans;
    # Erex/Minecraft subscriptions keep plan_id and leave this NULL.
    platform_plan_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("platform_plans.id"), index=True, nullable=True
    )
    plan_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("plans.id"), index=True, nullable=True)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    status: Mapped[BillingSubscriptionStatus] = mapped_column(
        Enum(BillingSubscriptionStatus), index=True, nullable=False, default=BillingSubscriptionStatus.active
    )
    provider_subscription_id: Mapped[str | None] = mapped_column(String(128), unique=True, index=True, nullable=True)
    cancel_at_period_end: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    provider_event_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    grace_period_ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    plan_tier: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # Hard ceiling on overage USD charged per month for platform plans.
    # NULL = plan default (Pro: $50); 0 = explicitly uncapped.
    monthly_spend_cap_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    plan: Mapped[BillingPlan] = relationship(back_populates="subscriptions")
    platform_plan: Mapped["PlatformPlan | None"] = relationship(lazy="select")

    @property
    def current_period_end(self) -> datetime:
        return self.expires_at

    @current_period_end.setter
    def current_period_end(self, value: datetime) -> None:
        self.expires_at = value


class PlatformPlan(Base):
    """Blockhost PaaS pricing tier (Hobby / Pro / Enterprise), Vercel-style."""

    __tablename__ = "platform_plans"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tier: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    tagline: Mapped[str | None] = mapped_column(Text, nullable=True)
    price_monthly: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD", server_default="USD")
    paddle_price_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="1")
    is_custom: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")

    # Marketing copy for the pricing page.
    features: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    # Machine-readable limits & metered-usage pricing; keys documented in
    # services/platform_billing.py DEFAULT_ENTITLEMENTS.
    entitlements: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class UsagePeriod(Base):
    """Aggregated metered usage for one user over one calendar month."""

    __tablename__ = "usage_periods"
    __table_args__ = (
        UniqueConstraint("user_id", "period_start", name="uq_usage_periods_user_period"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), index=True, nullable=False)
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    compute_gb_hr: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False, default=Decimal("0"))
    bandwidth_gb: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False, default=Decimal("0"))
    overage_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0"))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Spend-cap alert tracking (once per period; the cap itself lives on the
    # subscription row).
    spend_warning_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cap_suspended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class UsageEvent(Base):
    """Raw metered usage sample (immutable ledger behind UsagePeriod)."""

    __tablename__ = "usage_events"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), index=True, nullable=False)
    deployment_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app_deployments.id", ondelete="SET NULL"), index=True, nullable=True
    )
    kind: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class BillingTransaction(Base):
    __tablename__ = "transactions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), index=True, nullable=False)
    server_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("servers.id"), index=True, nullable=True)
    resource_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    resource_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, index=True, nullable=True)
    subscription_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("subscriptions.id"), nullable=True)
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    provider_order_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    provider_payment_id: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    status: Mapped[BillingTransactionStatus] = mapped_column(
        Enum(BillingTransactionStatus), index=True, nullable=False, default=BillingTransactionStatus.pending
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Minecraft/Erex transactions reference a plan; platform (PaaS) ones leave this NULL.
    target_plan_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("plans.id"), nullable=True)

    subscription: Mapped["BillingSubscription | None"] = relationship(
        "BillingSubscription",
        foreign_keys=[subscription_id],
        lazy="select",
    )


class BillingAuditLog(Base):
    __tablename__ = "billing_audit_logs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), index=True, nullable=False)
    server_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("servers.id"), index=True, nullable=True)
    resource_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    resource_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, index=True, nullable=True)
    transaction_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("transactions.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    details: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class ProcessedWebhookEvent(Base):
    __tablename__ = "processed_webhook_events"

    event_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    event_type: Mapped[str] = mapped_column(String(128), nullable=False)
    processed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class Ban(Base):
    __tablename__ = "bans"
    __table_args__ = (
        UniqueConstraint("server_id", "xuid", "active", name="uq_bans_server_xuid_active"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    server_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("servers.id"), index=True, nullable=False)
    xuid: Mapped[str] = mapped_column(String(64), nullable=False)
    player_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reason: Mapped[str | None] = mapped_column(String(256), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    banned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    unbanned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id"), nullable=True)
    unbanned_by_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id"), nullable=True)

    server: Mapped["Server"] = relationship(back_populates="bans")


class Backup(Base):
    __tablename__ = "backups"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    server_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("servers.id"), index=True, nullable=False)
    owner_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), index=True, nullable=False)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id"), nullable=True)
    schedule_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("backup_schedules.id"), nullable=True)

    kind: Mapped[BackupKind] = mapped_column(Enum(BackupKind), nullable=False, default=BackupKind.manual)
    status: Mapped[BackupStatus] = mapped_column(Enum(BackupStatus), index=True, nullable=False, default=BackupStatus.pending)
    name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    pinned: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    world_name: Mapped[str] = mapped_column(String(128), nullable=False)
    bedrock_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    mc_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    consistency_method: Mapped[BackupConsistencyMethod | None] = mapped_column(Enum(BackupConsistencyMethod), nullable=True)
    server_was_running: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    storage_backend: Mapped[BackupStorageBackend] = mapped_column(
        Enum(BackupStorageBackend), nullable=False, default=BackupStorageBackend.local
    )
    storage_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    archive_format: Mapped[str] = mapped_column(String(32), nullable=False, default="tar.gz")
    checksum_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    uncompressed_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    included_paths: Mapped[list] = mapped_column(JSON, nullable=False, default=list)

    failure_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    failure_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class BackupJob(Base):
    __tablename__ = "backup_jobs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    backup_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("backups.id"), index=True, nullable=False)
    server_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("servers.id"), index=True, nullable=False)
    requested_by_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id"), nullable=True)

    status: Mapped[BackupStatus] = mapped_column(Enum(BackupStatus), index=True, nullable=False, default=BackupStatus.pending)
    phase: Mapped[str] = mapped_column(String(64), nullable=False, default="pending")
    progress_percent: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    progress_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    total_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)

    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    force_offline: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    worker_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class BackupSchedule(Base):
    __tablename__ = "backup_schedules"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    server_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("servers.id"), index=True, nullable=False)
    owner_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), index=True, nullable=False)

    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    cron_expression: Mapped[str | None] = mapped_column(String(128), nullable=True)
    interval_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="UTC")

    retention_count: Mapped[int] = mapped_column(Integer, nullable=False, default=7)
    retention_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    skip_if_server_offline: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    defer_if_job_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    consecutive_failures: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class RestoreJob(Base):
    __tablename__ = "restore_jobs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    backup_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("backups.id"), index=True, nullable=False)
    server_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("servers.id"), index=True, nullable=False)
    requested_by_user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), nullable=False)

    status: Mapped[RestoreStatus] = mapped_column(Enum(RestoreStatus), index=True, nullable=False, default=RestoreStatus.pending)
    phase: Mapped[str] = mapped_column(String(64), nullable=False, default="pending")
    progress_percent: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    progress_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    total_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)

    restart_after_restore: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    server_was_running: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    rollback_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    rollback_path: Mapped[str | None] = mapped_column(Text, nullable=True)

    worker_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class BlockcoinTransaction(Base):
    __tablename__ = "blockcoin_ledger"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), index=True, nullable=False)
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    reason: Mapped[BlockcoinReason] = mapped_column(Enum(BlockcoinReason), nullable=False)
    server_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("servers.id"), nullable=True)
    meta: Mapped[dict | None] = mapped_column("metadata", JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class ModelPrice(Base):
    """USD price per 1M tokens for credit metering.

    `model_pattern` is matched with fnmatch against the model name reported by
    products (e.g. "gpt-4o", "glm-*"). First exact match wins, then the first
    active wildcard row by creation order.
    """

    __tablename__ = "model_prices"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    model_pattern: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    usd_per_mtok_input: Mapped[Decimal] = mapped_column(Numeric(12, 6), nullable=False)
    usd_per_mtok_output: Mapped[Decimal] = mapped_column(Numeric(12, 6), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class ProcessedSpendKey(Base):
    """Idempotency guard for /internal/credits/spend replays."""

    __tablename__ = "processed_spend_keys"

    key: Mapped[str] = mapped_column(String(160), primary_key=True)
    charged_credits: Mapped[int] = mapped_column(BigInteger, nullable=False)
    balance_after: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class CreditLedgerEntry(Base):
    """Append-only customer wallet entries, denominated in USD cents."""

    __tablename__ = "credit_ledger_entries"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_credit_ledger_idempotency_key"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), index=True, nullable=False)
    amount_credits: Mapped[int] = mapped_column(BigInteger, nullable=False)
    entry_type: Mapped[str] = mapped_column(String(32), nullable=False)
    product: Mapped[str] = mapped_column(String(40), nullable=False, default="platform")
    idempotency_key: Mapped[str | None] = mapped_column(String(160), nullable=True)
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class Node(Base):
    __tablename__ = "nodes"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    ip_address: Mapped[str] = mapped_column(String(64), nullable=False)
    # Assigned by the operator's WireGuard control plane. Private routing is
    # opt-in until every node and ingress endpoint has joined the overlay.
    wireguard_address: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    wireguard_public_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    agent_port: Mapped[int] = mapped_column(Integer, nullable=False, default=9000)

    node_type: Mapped[NodeType] = mapped_column(
        Enum(NodeType), nullable=False, default=NodeType.SHARED_POOL, server_default=NodeType.SHARED_POOL.value
    )
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id"), index=True, nullable=True)
    registration_token_hash: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)

    status: Mapped[NodeState] = mapped_column(Enum(NodeState), nullable=False, default=NodeState.offline)
    status_updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    approved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    agent_token_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Fernet-encrypted per-node token (EncryptedString) so the control plane can
    # authenticate to THIS node's agent without the shared fleet token.
    agent_token_encrypted: Mapped[str | None] = mapped_column(EncryptedString(2048), nullable=True)

    tier: Mapped[NodeTier] = mapped_column(Enum(NodeTier), nullable=False, default=NodeTier.shared)

    provider: Mapped[str | None] = mapped_column(String(64), nullable=True)
    provider_instance_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    # Customer supplied public key used by VPS bootstrap; the matching private
    # key remains with the customer. It is public material but owner-scoped.
    ssh_public_key: Mapped[str | None] = mapped_column(String(2048), nullable=True)

    total_ram_mb: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    allocated_ram_mb: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    used_ram_mb: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cpu_cores: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    cpu_usage_percent: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)

    public_ipv4: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ssh_port: Mapped[int] = mapped_column(Integer, nullable=False, default=22, server_default="22")

    last_heartbeat: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    owner: Mapped[User | None] = relationship("User", foreign_keys=[owner_user_id], back_populates="nodes")
    servers: Mapped[list["Server"]] = relationship(back_populates="node")
    deployments: Mapped[list["AppDeployment"]] = relationship(back_populates="node")


class RuntimeBinary(Base):
    __tablename__ = "runtime_binaries"
    __table_args__ = (
        UniqueConstraint("flavor", "version", name="uq_runtime_binaries_flavor_version"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    game: Mapped[str] = mapped_column(String(64), nullable=False, default="minecraft")
    edition: Mapped[str] = mapped_column(String(64), nullable=False)
    flavor: Mapped[ServerFlavor] = mapped_column(Enum(ServerFlavor), nullable=False)
    version: Mapped[str] = mapped_column(String(64), nullable=False)
    executable_path: Mapped[str] = mapped_column(String(512), nullable=False)
    checksum_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    installed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class AppDeployment(Base):
    __tablename__ = "app_deployments"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), index=True, nullable=False)
    node_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("nodes.id"), index=True, nullable=True)
    project_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("projects.id"), index=True, nullable=True)

    name: Mapped[str] = mapped_column(String(128), nullable=False)
    
    deployment_kind: Mapped[DeploymentKind] = mapped_column(Enum(DeploymentKind), nullable=False, default=DeploymentKind.docker_image)
    source_type: Mapped[SourceType] = mapped_column(Enum(SourceType), nullable=False, default=SourceType.docker_image)
    
    docker_image: Mapped[str] = mapped_column(String(512), nullable=False)
    internal_port: Mapped[int] = mapped_column(Integer, nullable=False)
    host_port: Mapped[int | None] = mapped_column(Integer, nullable=True)
    state: Mapped[DeploymentState] = mapped_column(
        Enum(DeploymentState), nullable=False, default=DeploymentState.created
    )

    env_vars: Mapped[dict] = mapped_column(EncryptedJSON, nullable=False, default=dict)
    volume_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    volume_mount_path: Mapped[str | None] = mapped_column(String(512), nullable=True, default=None)
    container_id: Mapped[str | None] = mapped_column(String(128), nullable=True)

    ram_limit_mb: Mapped[int] = mapped_column(Integer, nullable=False, default=512)
    cpu_limit: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    storage_limit_mb: Mapped[int] = mapped_column(Integer, nullable=False, default=5120)
    last_network_rx: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    last_activity_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    auto_sleep: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")

    deploy_webhook_token: Mapped[str | None] = mapped_column(String(64), nullable=True)
    template_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    github_repo_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    github_branch: Mapped[str] = mapped_column(String(128), nullable=False, default="main")

    build_command: Mapped[str | None] = mapped_column(String(255), nullable=True)
    start_command: Mapped[str | None] = mapped_column(String(255), nullable=True)
    install_command: Mapped[str | None] = mapped_column(String(255), nullable=True)
    output_directory: Mapped[str | None] = mapped_column(String(255), nullable=True)
    runtime_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    health_check_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    startup_timeout_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=120)

    restart_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_healthy_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    health_status: Mapped[HealthStatus] = mapped_column(Enum(HealthStatus), nullable=False, default=HealthStatus.unknown)

    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    owner: Mapped[User] = relationship(back_populates="deployments")
    node: Mapped["Node"] = relationship(back_populates="deployments")
    custom_domains: Mapped[list["CustomDomain"]] = relationship(back_populates="deployment", cascade="all, delete-orphan")
    project: Mapped["Project | None"] = relationship(back_populates="deployments")
    revisions: Mapped[list["DeploymentRevision"]] = relationship(back_populates="deployment", cascade="all, delete-orphan")

    @property
    def node_ip(self) -> str | None:
        if self.node:
            if os.getenv("REQUIRE_PRIVATE_NODE_INGRESS", "false").lower() in {"1", "true", "yes"}:
                return self.node.wireguard_address
            return self.node.wireguard_address or self.node.ip_address
        return None

    @property
    def persistent_storage(self) -> bool:
        return bool(self.volume_mount_path)


class CustomerVpsInstance(Base):
    """Core-owned lifecycle record imported from the legacy VPS service."""
    __tablename__ = "customer_vps_instances"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    legacy_instance_id: Mapped[uuid.UUID] = mapped_column(Uuid, unique=True, index=True, nullable=False)
    owner_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), index=True, nullable=False)
    plan_sku: Mapped[str] = mapped_column(String(40), nullable=False)
    region: Mapped[str] = mapped_column(String(20), nullable=False, default="EU")
    provider_instance_id: Mapped[str | None] = mapped_column(String(40), unique=True, nullable=True, index=True)
    ipv4: Mapped[str | None] = mapped_column(String(45), nullable=True)
    ipv6: Mapped[str | None] = mapped_column(String(120), nullable=True)
    hostname: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    ssh_public_key: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    status: Mapped[str] = mapped_column(String(24), index=True, nullable=False)
    status_detail: Mapped[str | None] = mapped_column(String(200), nullable=True)
    suspend_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    provider_details: Mapped[dict] = mapped_column(EncryptedJSON, nullable=False, default=dict)
    # The legacy value is already encrypted. It is re-encrypted by this field
    # on import, and remains opaque to Core's lifecycle code.
    legacy_bootstrap_secret_ciphertext: Mapped[str | None] = mapped_column(EncryptedString(4096), nullable=True)
    agent_token_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    agent_last_seen: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    agent_metrics: Mapped[dict] = mapped_column(EncryptedJSON, nullable=False, default=dict)
    billing_subscription_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    billing_customer_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class CustomerVpsDeploymentReference(Base):
    """Legacy Compose/image deployments retained for compatibility, not auto-converted."""
    __tablename__ = "customer_vps_deployment_references"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    vps_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("customer_vps_instances.id", ondelete="CASCADE"), index=True, nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    source_ref: Mapped[str | None] = mapped_column(EncryptedString(4096), nullable=True)
    domain: Mapped[str | None] = mapped_column(String(200), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class CustomerVpsEvent(Base):
    __tablename__ = "customer_vps_events"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    vps_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("customer_vps_instances.id", ondelete="CASCADE"), index=True, nullable=False)
    event_type: Mapped[str] = mapped_column(String(60), nullable=False)
    payload: Mapped[dict] = mapped_column(EncryptedJSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

class CustomDomain(Base):
    __tablename__ = "custom_domains"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    deployment_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("app_deployments.id"), index=True, nullable=False)

    domain: Mapped[str] = mapped_column(String(253), unique=True, index=True, nullable=False)
    status: Mapped[DomainStatus] = mapped_column(
        Enum(DomainStatus), nullable=False, default=DomainStatus.pending_dns
    )
    verification_token: Mapped[str] = mapped_column(String(64), nullable=False, default=lambda: uuid.uuid4().hex)
    ssl_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    deployment: Mapped[AppDeployment] = relationship(back_populates="custom_domains")

class DatabaseInstance(Base):
    __tablename__ = "database_instances"
    
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("projects.id"), index=True, nullable=False)
    node_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("nodes.id"), index=True, nullable=True)
    
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    engine: Mapped[DatabaseEngine] = mapped_column(Enum(DatabaseEngine), nullable=False)
    version: Mapped[str] = mapped_column(String(32), nullable=False)
    
    db_name: Mapped[str] = mapped_column(String(64), nullable=False)
    db_username: Mapped[str] = mapped_column(String(64), nullable=False)
    db_password: Mapped[str] = mapped_column(EncryptedString(255), nullable=False)
    
    internal_hostname: Mapped[str] = mapped_column(String(128), nullable=False)
    internal_port: Mapped[int] = mapped_column(Integer, nullable=False)
    
    ram_limit_mb: Mapped[int] = mapped_column(Integer, nullable=False, default=512)
    cpu_limit: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    storage_limit_mb: Mapped[int] = mapped_column(Integer, nullable=False, default=1024)
    volume_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    
    template_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    
    state: Mapped[DeploymentState] = mapped_column(Enum(DeploymentState), nullable=False, default=DeploymentState.created)
    
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    project: Mapped["Project"] = relationship(back_populates="databases")
    node: Mapped["Node"] = relationship()


class DeploymentRevision(Base):
    __tablename__ = "deployment_revisions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    deployment_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("app_deployments.id"), index=True, nullable=False)
    
    image_tag: Mapped[str | None] = mapped_column(String(255), nullable=True)
    commit_sha: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[DeploymentState] = mapped_column(Enum(DeploymentState), nullable=False, default=DeploymentState.created)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    trigger: Mapped[RevisionTrigger] = mapped_column(Enum(RevisionTrigger), nullable=False, default=RevisionTrigger.manual)
    
    build_logs: Mapped[str | None] = mapped_column(Text, nullable=True)
    runtime_logs: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    env_snapshot: Mapped[dict | None] = mapped_column(EncryptedJSON, nullable=True)
    
    deployed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    
    deployment: Mapped["AppDeployment"] = relationship(back_populates="revisions")


class ProviderNodePool(Base):
    __tablename__ = "provider_node_pools"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    provider_name: Mapped[str] = mapped_column(String(64), nullable=False)
    region: Mapped[str] = mapped_column(String(64), nullable=False)
    instance_type: Mapped[str] = mapped_column(String(64), nullable=False)
    image_id: Mapped[str] = mapped_column(String(128), nullable=False)
    ssh_key_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    
    min_nodes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_nodes: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    enabled_products: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class AuditLog(Base):
    """Tamper-evident trail for security-relevant mutations (admin + lifecycle)."""

    __tablename__ = "audit_logs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True, index=True)
    actor_email: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    action: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    resource_type: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    meta: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    ip: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class FailedJob(Base):
    """Dead-letter record for Celery tasks that exhausted their retries."""

    __tablename__ = "failed_jobs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    task: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    task_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    args_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    error: Mapped[str] = mapped_column(Text, nullable=False, default="")
    failed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class UserArchive(Base):
    """Cold storage archive of user apps, persistent volumes, and databases stored on Hetzner Storage Box."""

    __tablename__ = "user_archives"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), index=True, nullable=False)
    archive_name: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_path: Mapped[str] = mapped_column(String(512), nullable=False)
    checksum_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    node_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("nodes.id"), nullable=True)
    manifest_data: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="completed")
    encryption_key: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    user: Mapped["User"] = relationship("User", back_populates="archives")

