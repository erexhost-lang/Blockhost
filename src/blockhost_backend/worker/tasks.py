import logging
from celery import shared_task

from blockhost_backend.worker.base import BlockhostTask, single_flight

from blockhost_backend.orchestrator.backup import dispatch_due_backup_schedules
from blockhost_backend.orchestrator.database_backup_scheduler import dispatch_daily_database_backups
from blockhost_backend.services.auto_sleeper import _auto_sleeper_cycle
from blockhost_backend.database.db import SessionLocal
from blockhost_backend.services.node_capacity import mark_stale_nodes_offline

logger = logging.getLogger(__name__)

@shared_task(name="blockhost_backend.worker.tasks.run_node_watchdog", base=BlockhostTask)
@single_flight("node-watchdog")
def run_node_watchdog():
    logger.info("Running node watchdog task")
    try:
        with SessionLocal() as db:
            stale = mark_stale_nodes_offline(db)
            db.commit()
            if stale:
                logger.info("Marked %d stale node(s) offline: %s", len(stale), stale)
    except Exception as e:
        logger.exception(f"Node watchdog task failed: {e}")

@shared_task(name="blockhost_backend.worker.tasks.run_backup_scheduler", base=BlockhostTask)
@single_flight("backup-scheduler")
def run_backup_scheduler():
    logger.info("Running backup scheduler task")
    try:
        dispatch_due_backup_schedules()
    except Exception as e:
        logger.exception(f"Backup scheduler task failed: {e}")

@shared_task(name="blockhost_backend.worker.tasks.run_auto_sleeper", base=BlockhostTask)
@single_flight("auto-sleeper")
def run_auto_sleeper():
    logger.info("Running auto sleeper task")
    try:
        _auto_sleeper_cycle()
    except Exception as e:
        logger.exception(f"Auto sleeper task failed: {e}")

@shared_task(name="blockhost_backend.worker.tasks.run_node_rebalancer", base=BlockhostTask)
@single_flight("node-rebalancer")
def run_node_rebalancer():
    logger.info("Running node rebalancer task")
    try:
        from blockhost_backend.services.node_rebalancer import _rebalance_cycle
        _rebalance_cycle()
    except ImportError:
        pass
    except Exception as e:
        logger.exception(f"Node rebalancer task failed: {e}")

@shared_task(name="blockhost_backend.worker.tasks.run_disk_health_monitor", base=BlockhostTask)
@single_flight("disk-health")
def run_disk_health_monitor():
    logger.info("Running disk health monitor task")
    try:
        from blockhost_backend.services.system_health import get_disk_usage

        usage = get_disk_usage("/")
        used = float(usage.get("used_percent", 0))
        if used > 90:
            logger.critical("CRITICAL: VPS disk usage %.2f%%", used)
        elif used > 80:
            logger.warning("WARNING: VPS disk usage %.2f%%", used)
    except Exception as e:
        logger.exception(f"Disk health monitor task failed: {e}")

@shared_task(name="blockhost_backend.worker.tasks.run_database_backup_scheduler", base=BlockhostTask)
@single_flight("database-backup-scheduler")
def run_database_backup_scheduler():
    logger.info("Running database backup scheduler task")
    try:
        dispatch_daily_database_backups()
    except Exception as e:
        logger.exception(f"Database backup scheduler task failed: {e}")

@shared_task(name="blockhost_backend.worker.tasks.run_subscription_expiration", base=BlockhostTask)
@single_flight("subscription-expiration")
def run_subscription_expiration():
    logger.info("Running subscription expiration task")
    try:
        from blockhost_backend.database.db import SessionLocal
        from blockhost_backend.services.billing import process_subscription_expirations
        from blockhost_backend.services.platform_billing import close_overdue_usage_periods

        with SessionLocal() as db:
            expired = process_subscription_expirations(db)
            if expired:
                logger.info("Processed %d expired subscription(s)", expired)
            stats = close_overdue_usage_periods(db)
            db.commit()
            if stats:
                logger.info("Closed overdue usage periods: %s", stats)
    except Exception as e:
        logger.exception(f"Subscription expiration task failed: {e}")


# --- dispatched lifecycle tasks (moved off FastAPI BackgroundTasks) ----------


@shared_task(name="blockhost_backend.worker.tasks.provision_resource", base=BlockhostTask)
def provision_resource(resource_type: str, resource_id: str) -> None:
    import uuid as _uuid
    from blockhost_backend.services.provisioning import provision_resource as _provision

    logger.info("Provisioning %s %s (queued)", resource_type, resource_id)
    try:
        parsed_id = _uuid.UUID(str(resource_id))
    except (ValueError, TypeError):
        parsed_id = resource_id
    _provision(resource_type, parsed_id)


@shared_task(name="blockhost_backend.worker.tasks.suspend_resource", base=BlockhostTask)
def suspend_resource(resource_type: str, resource_id: str) -> None:
    import uuid as _uuid
    from blockhost_backend.services.provisioning import suspend_resource as _suspend

    logger.info("Suspending %s %s (queued)", resource_type, resource_id)
    try:
        parsed_id = _uuid.UUID(str(resource_id))
    except (ValueError, TypeError):
        parsed_id = resource_id
    _suspend(resource_type, parsed_id)


@shared_task(name="blockhost_backend.worker.tasks.send_verification_email", base=BlockhostTask)
def send_verification_email(to_email: str, nickname: str, otp: str) -> None:
    from blockhost_backend.services.email import send_verification_email as _send

    _send(to_email=to_email, nickname=nickname, otp=otp)


@shared_task(name="blockhost_backend.worker.tasks.send_password_reset_email", base=BlockhostTask)
def send_password_reset_email(to_email: str, nickname: str, token: str) -> None:
    from blockhost_backend.services.email import send_password_reset_email as _send

    _send(to_email=to_email, nickname=nickname, token=token)


# --- TTL hygiene --------------------------------------------------------------


@shared_task(name="blockhost_backend.worker.tasks.purge_expired_processed_keys", base=BlockhostTask)
@single_flight("purge-processed-keys")
def purge_expired_processed_keys() -> dict:
    """Delete spent idempotency keys and old webhook events (bounded tables)."""
    import uuid as _uuid
    from datetime import datetime, timedelta, timezone

    from sqlalchemy import delete

    from blockhost_backend.database.db import SessionLocal
    from blockhost_backend.database.schema import ProcessedSpendKey, ProcessedWebhookEvent

    now = datetime.now(timezone.utc)
    deleted = {"processed_spend_keys": 0, "processed_webhook_events": 0}
    with SessionLocal() as db:
        cutoff = now - timedelta(days=7)
        res = db.execute(delete(ProcessedSpendKey).where(ProcessedSpendKey.created_at < cutoff))
        deleted["processed_spend_keys"] = res.rowcount or 0
        cutoff = now - timedelta(days=30)
        res = db.execute(
            delete(ProcessedWebhookEvent).where(ProcessedWebhookEvent.processed_at < cutoff)
        )
        deleted["processed_webhook_events"] = res.rowcount or 0
        db.commit()
    logger.info("Purged expired keys: %s", deleted)
    return deleted


@shared_task(name="blockhost_backend.worker.tasks.provision_java_server", base=BlockhostTask)
def provision_java_server(server_id: str, jar_url: str, jar_path: str, server_dir: str, vm_port: int) -> None:
    from blockhost_backend.api.servers import _provision_java_server as _provision

    logger.info("Provisioning java server %s (queued)", server_id)
    _provision_java_server = _provision
    _provision_java_server(server_id, jar_url, jar_path, server_dir, vm_port)
