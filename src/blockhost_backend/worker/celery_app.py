from celery import Celery
from celery.schedules import crontab
from blockhost_backend.config.config_manager import get_settings

settings = get_settings()

celery_app = Celery(
    "blockhost_worker",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["blockhost_backend.worker.tasks"]
)

# Queue routing: provisioning latency matters, maintenance can wait behind it.
celery_app.conf.task_routes = {
    "blockhost_backend.worker.tasks.provision_resource": {"queue": "provisioning"},
    "blockhost_backend.worker.tasks.suspend_resource": {"queue": "billing"},
    "blockhost_backend.worker.tasks.send_verification_email": {"queue": "billing"},
    "blockhost_backend.worker.tasks.send_password_reset_email": {"queue": "billing"},
    "blockhost_backend.worker.tasks.purge_expired_processed_keys": {"queue": "maintenance"},
    "blockhost_backend.worker.tasks.*": {"queue": "maintenance"},
}

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=3600,
    task_default_queue="maintenance",
    # Reliability: a killed worker re-delivers; prefetch=1 keeps long jobs from
    # starving the queue. The BlockhostTask base adds retries + dead-lettering.
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
)

from blockhost_backend.worker.base import BlockhostTask  # noqa: E402

celery_app.Task = BlockhostTask

# Celery Beat Schedule
celery_app.conf.beat_schedule = {
    "node-watchdog-every-minute": {
        "task": "blockhost_backend.worker.tasks.run_node_watchdog",
        "schedule": 60.0,
    },
    "backup-scheduler-every-minute": {
        "task": "blockhost_backend.worker.tasks.run_backup_scheduler",
        "schedule": 60.0,
    },
    "auto-sleeper-every-5-minutes": {
        "task": "blockhost_backend.worker.tasks.run_auto_sleeper",
        "schedule": 300.0,
    },
    "node-rebalancer-every-15-minutes": {
        "task": "blockhost_backend.worker.tasks.run_node_rebalancer",
        "schedule": 900.0,
    },
    "disk-health-every-hour": {
        "task": "blockhost_backend.worker.tasks.run_disk_health_monitor",
        "schedule": 3600.0,
    },
    "database-backup-every-hour": {
        "task": "blockhost_backend.worker.tasks.run_database_backup_scheduler",
        "schedule": 3600.0,
    },
    "expire-subscriptions-daily": {
        "task": "blockhost_backend.worker.tasks.run_subscription_expiration",
        "schedule": crontab(hour=0, minute=0),
    },
    "purge-processed-keys-daily": {
        "task": "blockhost_backend.worker.tasks.purge_expired_processed_keys",
        "schedule": crontab(hour=3, minute=17),
    },
}
