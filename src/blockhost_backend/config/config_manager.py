from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Repo root: .../blockhost (parent of src/)
_PROJECT_ROOT = Path(__file__).resolve().parents[3]


def resolve_data_path(path: str) -> Path:
    """Resolve storage paths relative to the repo root, not process cwd."""
    candidate = Path(path)
    if candidate.is_absolute():
        return candidate
    return (_PROJECT_ROOT / candidate).resolve()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file="src/.env", env_file_encoding="utf-8", extra="ignore")

    # Default to SQLite for local dev (kids-friendly). Set DATABASE_URL to use Postgres.
    database_url: str = "sqlite+pysqlite:///./database/blockhost.db"
    redis_url: str = "redis://localhost:6379/0"

    jwt_secret_key: str = "change-me"
    jwt_algorithm: str = "HS256"
    # RS256 ecosystem signing: when jwt_private_key is set, Blockhost signs with
    # RS256 and publishes the public half at /api/.well-known/jwks.json; Studio
    # and the CLI verify via JWKS instead of sharing the HS256 secret.
    jwt_private_key: str = ""  # PEM RSA private key
    jwt_public_key: str = ""   # PEM RSA public key (derived from private when empty)
    jwt_key_id: str = "blockhost-1"
    jwt_access_token_expire_seconds: int = 60 * 60 * 24
    jwt_refresh_token_expire_seconds: int = 60 * 60 * 24 * 30

    # "text" (human, default) or "json" (production log shipping)
    log_format: str = "text"

    minecraft_public_host: str = ""
    # Minecraft API routes and workers stay present in code but are not served
    # unless an operator deliberately enables the product again.
    minecraft_enabled: bool = False
    minecraft_port: int = 19132
    public_api_url: str = ""
    public_web_url: str = "https://blockhost.io"
    public_app_base_domain: str = ""
    public_ingress_domain: str = ""
    public_ingress_ipv4: str = ""

    # Local Bedrock runtime (direct process spawning).
    # These paths are resolved relative to the backend working directory.
    bedrock_versions_dir: str = "versions"
    bedrock_servers_dir: str = "servers"
    bedrock_logs_dir: str = "logs"
    bedrock_versions_manifest: str = "runtime_binaries/bedrock/manifest.json"
    bedrock_port_range_start: int = 19132
    bedrock_port_range_end: int = 19232
    java_port_range_start: int = 25565
    java_port_range_end: int = 25665
    backup_storage_dir: str = "backups"
    backup_temp_dir: str = "backups/tmp"
    # Uploaded PaaS app source bundles (.tar.gz), one file per deployment id.
    source_uploads_dir: str = "data/source_uploads"
    backup_retention_count: int = 7
    backup_save_hold_seconds: float = 2.0
    backup_worker_threads: int = max(2, min((os.cpu_count() or 4) // 2, 4))
    backup_scheduler_enabled: bool = True
    backup_scheduler_poll_seconds: int = 60
    subscription_expiration_enabled: bool = True
    subscription_expiration_poll_seconds: int = 60
    subscription_grace_period_days: int = 3
    billing_provider: str = "test"
    # (billing_signature_secret removed — Paddle webhooks use
    # paddle_webhook_secret; this field was never referenced.)
    disk_warning_threshold_percent: float = 80.0
    disk_critical_threshold_percent: float = 90.0
    disk_health_monitor_enabled: bool = True
    disk_health_check_interval_seconds: int = 10 * 60
    free_world_limit_gb: float = 2.0
    premium_world_limit_gb: float = 10.0
    # Optional explicit executable name inside a version/server folder.
    # If empty, BlockHost will try common Bedrock server binary names.
    bedrock_executable_name: str = ""
    bedrock_runtime_driver: str = "systemd"

    # Postgres connection pool (per process; use pgbouncer in front at scale).
    db_pool_size: int = 10
    db_max_overflow: int = 5
    db_pool_recycle_seconds: int = 1800

    worker_agent_url: str = "http://localhost:9000"
    # Shared control-plane token for agents. No default: an empty value makes
    # shared-token node auth fail closed until WORKER_AGENT_TOKEN is set
    # explicitly (a committed default was effectively a public credential).
    worker_agent_token: str = ""
    # Transport for control -> agent calls. Set agent_scheme=https once agents
    # run with AGENT_TLS_CERT/AGENT_TLS_KEY; agent_tls_ca is the private CA
    # bundle used to verify agent certificates ("" = system trust store).
    agent_scheme: str = "http"
    agent_tls_ca: str = ""
    # Dedicated credential for the /api/internal/* ecosystem APIs (credits spend,
    # server wake). Separate from worker_agent_token so a compromised node or a
    # product service cannot impersonate the other. When empty, the legacy
    # worker_agent_token is accepted (transitional).
    internal_api_token: str = ""
    # Billing gates (Paddle). Keep true in production; set false only for local
    # development without seeded subscriptions (a MAX_APPS/DATABASES_PER_USER cap
    # still applies). Deployments additionally allow 1 free-tier app per user.
    require_billing_for_apps: bool = True
    require_billing_for_databases: bool = True
    max_apps_per_user: int = 10
    max_databases_per_user: int = 10

    # Runtime Binaries Registry
    runtime_binaries_dir: str = "runtime_binaries"

    # Add these fields to your Settings class
    software_cache_dir: str = "software_cache"
    java_home_path: str | None = None  # e.g., "/usr/lib/jvm/java-21-openjdk-amd64" (for local non-agent runs)

    # Console streaming configuration
    console_queue_max_size: int = 1000  # Max buffered log lines per websocket connection
    console_stream_cleanup_enabled: bool = True  # Stop log stream when no listeners remain (but keep running if player tracking active)

    google_client_id: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from_email: str = ""
    smtp_use_tls: bool = True
    email_verification_otp_expire_seconds: int = 60 * 60 * 24
    # Billing — Paddle only (Razorpay/Stripe removed)
    paddle_env: str = "sandbox"
    paddle_webhook_secret: str = ""
    paddle_api_key: str = ""
    # Product used to invoice monthly usage overages to the card on file.
    # Create a "Usage Overage" product in Paddle and paste its pro_ id here;
    # empty disables overage invoicing (periods stay open and retry).
    paddle_usage_product_id: str = ""
    # Prepaid credit packs: JSON env var CREDITS_PACK_PRICE_IDS mapping pack
    # name -> Paddle one-time price id (pri_...), e.g.
    # '{"starter": "pri_01...", "growth": "pri_01...", "scale": "pri_01..."}'.
    # Packs without a configured price id are not purchasable (503 on checkout).
    credit_pack_price_ids: dict[str, str] = {}

    # OpenRouter API Key Management & Provisioning
    openrouter_management_key: str = ""
    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"


    # AWS S3 – world backup storage for durability & cross-node migration
    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""
    aws_region: str = "ap-southeast-2"
    s3_backup_bucket_name: str = ""
    aws_agent_sg_id: str = ""  # Security Group ID for Egress firewall

    # Optional VPS provider credentials for managed node pools.
    hetzner_api_key: str = ""
    contabo_client_id: str = ""
    contabo_client_secret: str = ""
    contabo_api_user: str = ""
    contabo_api_password: str = ""

    # ResellerClub domain registrar. Keep credentials server-side; sandbox is
    # the default so enabling keys alone cannot place production orders.
    resellerclub_api_key: str = ""
    resellerclub_user_id: str = ""
    resellerclub_environment: str = "sandbox"

    # Game Proxy – stable player-facing addresses across node migrations
    proxy_enabled: bool = False
    proxy_host: str = ""                # e.g., "play.blockhost.app" or the proxy VM's public IP
    proxy_port_range_start: int = 30000
    proxy_port_range_end: int = 39999
    proxy_db_refresh_seconds: int = 10  # how often the proxy re-reads routing from DB

    # Spend / capacity guards
    max_servers_per_user: int = 5
    migration_cooldown_seconds: int = 300
    max_migrations_per_hour: int = 10

    # When true: require Postgres, strong secrets, Alembic-only schema (no create_all).
    production_mode: bool = False
    dev_expose_email_otp: bool = False
    dev_expose_password_reset_token: bool = False

    # Comma-separated origins, or "*" for dev only.
    cors_origins: str = "*"
    cors_allow_credentials: bool = False

    # Rate limits (requests per window per IP)
    # Relaxed for local development so repeated auth/sign-up attempts do not fail with 429s.
    rate_limit_auth_per_minute: int = 120
    rate_limit_upload_per_minute: int = 120
    # General API throttle for expensive authenticated endpoints (per user/IP).
    rate_limit_api_per_minute: int = 600
    # Admin routes: tighter ceiling.
    rate_limit_admin_per_minute: int = 120
    # Unauthenticated wake-proxy endpoint: strict per-IP ceiling so a bored
    # visitor (or bot) cannot keep suspended deployments churning on nodes.
    rate_limit_wake_per_minute: int = 10
    # Minimum cooldown between deployments for the same app (in seconds)
    rate_limit_deploy_cooldown_seconds: int = 120

    # Peers allowed to set X-Forwarded-For (the Caddy edge). XFF from any
    # other peer is ignored for rate-limit keying.
    trusted_proxy_ips: str = "127.0.0.1,::1"

    # When false (default), nodes must be pre-registered by an admin before
    # agents can connect. Auto-registration plus any weak shared token lets an
    # attacker approve their own node and intercept customer deployments.
    allow_auto_node_registration: bool = False

    # None = auto (workers in API only when not production_mode).
    # Set false in production multi-worker deployments; run blockhost-worker separately.
    background_workers_in_api: bool | None = None

@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


def get_cors_origins(settings: Settings | None = None) -> list[str]:
    settings = settings or get_settings()
    raw = settings.cors_origins.strip()
    if raw == "*":
        return ["*"]
    return [origin.strip() for origin in raw.split(",") if origin.strip()]
