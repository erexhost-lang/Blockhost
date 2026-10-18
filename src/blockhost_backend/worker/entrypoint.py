"""Dedicated background worker entry point (Now powered by Celery)."""

from __future__ import annotations

import logging
import sys
import subprocess

from blockhost_backend.observability import configure_logging
from blockhost_backend.services.background_workers import run_background_workers_forever
from blockhost_backend.services.startup import bootstrap_application_data, bootstrap_database

def main() -> None:
    import os
    configure_logging(os.environ.get("LOG_FORMAT", "text"))
    bootstrap_database()
    bootstrap_application_data()
    
    logger = logging.getLogger("worker")
    
    has_celery = False
    try:
        import celery  # noqa: F401
        has_celery = True
    except ImportError:
        pass

    if has_celery:
        # Worker only — beat runs as its own single-instance service
        # (docker-compose) so scaling workers never duplicates schedules.
        role = os.environ.get("CELERY_ROLE", "worker")
        if role == "beat":
            logger.info("Starting Celery beat scheduler...")
            cmd = [sys.executable, "-m", "celery", "-A", "blockhost_backend.worker.celery_app", "beat", "--loglevel=info"]
        else:
            logger.info("Starting Celery worker...")
            cmd = [
                sys.executable,
                "-m",
                "celery",
                "-A",
                "blockhost_backend.worker.celery_app",
                "worker",
                "-Q",
                "provisioning,billing,maintenance",
                "--loglevel=info",
            ]
        try:
            subprocess.run(cmd, check=True)
        except KeyboardInterrupt:
            logger.info("Worker stopped by user")
        except Exception as e:
            logger.error(f"Worker failed: {e}")
            sys.exit(1)
    else:
        logger.info("Celery not installed; starting native background workers...")
        try:
            run_background_workers_forever()
        except KeyboardInterrupt:
            logger.info("Worker stopped by user")
        except Exception as e:
            logger.error(f"Worker failed: {e}")
            sys.exit(1)

if __name__ == "__main__":
    main()
