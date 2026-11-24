"""Production environment validation."""

from __future__ import annotations

import os

from blockhost_backend.config.config_manager import Settings

_FORBIDDEN_SECRETS = frozenset(
    {
        "change-me",
        "change-me-in-dev",
        "change-me-in-prod",
        "change-me-billing-secret",
        "dev-secret",
        "dev-jwt-secret-key-change-in-production",
        "dev-agent-token-change-in-production",
    }
)


def _is_insecure_secret(val: str | None) -> bool:
    if not val:
        return True
    s = val.strip().lower()
    if s in _FORBIDDEN_SECRETS:
        return True
    if "change-in-production" in s or "change-me" in s:
        return True
    return False


def validate_production_settings(settings: Settings) -> None:
    if not settings.production_mode:
        return

    errors: list[str] = []

    if settings.dev_expose_email_otp:
        errors.append("DEV_EXPOSE_EMAIL_OTP must be false in production")
    if settings.dev_expose_password_reset_token:
        errors.append("DEV_EXPOSE_PASSWORD_RESET_TOKEN must be false in production")

    if settings.database_url.startswith("sqlite"):
        errors.append("DATABASE_URL must be PostgreSQL when PRODUCTION_MODE=true")

    if _is_insecure_secret(settings.jwt_secret_key) or len(settings.jwt_secret_key) < 32:
        errors.append("JWT_SECRET_KEY must be set to a strong secret (32+ characters) without default placeholders")

    if not settings.jwt_private_key:
        errors.append(
            "JWT_PRIVATE_KEY must be set (RS256 ecosystem signing). Generate with: "
            "openssl genrsa -out jwt_private.pem 2048 && openssl rsa -in jwt_private.pem "
            "-pubout -out jwt_public.pem"
        )

    if _is_insecure_secret(settings.worker_agent_token) or len(settings.worker_agent_token) < 32:
        errors.append("WORKER_AGENT_TOKEN must be set to a strong secret (32+ characters) without default placeholders")

    if _is_insecure_secret(settings.internal_api_token) or len(settings.internal_api_token) < 32:
        errors.append("INTERNAL_API_TOKEN must be set to a strong secret (32+ characters) "
                      "for the ecosystem internal APIs (credits spend, server wake) without default placeholders")
    elif settings.internal_api_token == settings.worker_agent_token:
        import logging
        logging.getLogger(__name__).warning(
            "INTERNAL_API_TOKEN equals WORKER_AGENT_TOKEN; use separate credentials so "
            "nodes and ecosystem products cannot impersonate each other."
        )

    if not os.environ.get("DB_ENCRYPTION_KEY"):
        errors.append("DB_ENCRYPTION_KEY must be set to a stable Fernet key in production")

    if not settings.smtp_host or not (settings.smtp_from_email or settings.smtp_user):
        errors.append("SMTP_HOST and SMTP_FROM_EMAIL/SMTP_USER must be set for email verification")

    # Billing is Paddle-only. Validate Paddle credentials in production.
    if not settings.paddle_api_key or settings.paddle_api_key.startswith("change-me"):
        errors.append("PADDLE_API_KEY must be set for live billing")
    if not settings.paddle_webhook_secret or settings.paddle_webhook_secret.startswith("change-me"):
        errors.append("PADDLE_WEBHOOK_SECRET must be set for live billing")

    if settings.cors_origins.strip() == "*":
        errors.append("CORS_ORIGINS must list explicit origins in production (not '*')")

    if settings.allow_auto_node_registration:
        errors.append("ALLOW_AUTO_NODE_REGISTRATION must be false in production")

    if not settings.minecraft_public_host or settings.minecraft_public_host in ("", "localhost", "127.0.0.1"):
        errors.append("MINECRAFT_PUBLIC_HOST must be set to your public domain or IP in production")

    # S3 is required for cross-node migrate/rebalance. Warn loudly; migrate paths fail-fast.
    if not settings.s3_backup_bucket_name or not settings.aws_access_key_id or not settings.aws_secret_access_key:
        import logging
        logging.getLogger(__name__).warning(
            "S3 migration storage is incomplete "
            "(S3_BACKUP_BUCKET_NAME / AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY). "
            "Node migrate/rebalance will fail until configured. "
            "Also set a bucket lifecycle rule to expire prefix migrations/ after 14–30 days."
        )

    if settings.rate_limit_auth_per_minute > 10:
        import logging
        logging.getLogger(__name__).warning(
            "RATE_LIMIT_AUTH_PER_MINUTE is %d — consider setting to 5-10 for production brute-force protection.",
            settings.rate_limit_auth_per_minute,
        )

    if errors:
        raise RuntimeError(
            "Production configuration invalid:\n" + "\n".join(f"  - {e}" for e in errors)
        )
