"""Celery task base: reliable acks, bounded retries, dead-letter records.

Every task uses this base so that:
  - acks_late + reject_on_worker_lost: a worker crash mid-task re-delivers the
    job instead of silently dropping it,
  - autoretry with exponential backoff absorbs transient failures,
  - after retries are exhausted the failure lands in the failed_jobs table
    (dead letter) with full args, so ops can inspect and requeue.
"""

from __future__ import annotations

import json
import logging

import celery
from sqlalchemy.orm import Session

from blockhost_backend.database.db import SessionLocal
from blockhost_backend.database.schema import FailedJob

logger = logging.getLogger(__name__)

try:
    from prometheus_client import Counter

    FAILED_JOBS = Counter(
        "blockhost_failed_jobs_total", "Celery tasks dead-lettered after retries", ["task"]
    )
except Exception:  # pragma: no cover - metrics must never break the worker
    FAILED_JOBS = None


class BlockhostTask(celery.Task):
    autoretry_for = (Exception,)
    retry_backoff = 5
    retry_backoff_max = 600
    retry_jitter = True
    max_retries = 5
    acks_late = True
    reject_on_worker_lost = True

    def on_failure(self, exc, task_id, args, kwargs, einfo):
        if FAILED_JOBS is not None:
            try:
                FAILED_JOBS.labels(self.name or "unknown").inc()
            except Exception:
                pass
        logger.critical("TASK DEAD-LETTERED: %s (%s): %s", self.name, task_id, exc)
        try:
            with SessionLocal() as db:  # type: Session
                db.add(
                    FailedJob(
                        task=self.name or "unknown",
                        task_id=task_id,
                        args_json={"args": _jsonable(args), "kwargs": _jsonable(kwargs)},
                        error=f"{type(exc).__name__}: {exc}",
                    )
                )
                db.commit()
        except Exception:
            logger.exception("Could not dead-letter failed task %s (%s)", self.name, task_id)
        super().on_failure(exc, task_id, args, kwargs, einfo)


def _jsonable(value):
    try:
        json.dumps(value)
        return value
    except (TypeError, ValueError):
        return repr(value)


def single_flight(lock_key: str | int):
    """Postgres advisory-lock guard: duplicate task delivery becomes a no-op.

    Wraps the task BODY — the lock is taken transactionally inside a short
    session; if another worker holds it, this delivery skips instead of
    double-running the cycle (auto-sleeper, rebalancer, watchdog...).
    """

    def decorator(fn):
        def wrapped(*args, **kwargs):
            from sqlalchemy import text

            try:
                with SessionLocal() as db:
                    db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": str(lock_key)})
                    db.commit()
            except Exception:
                # SQLite dev / advisory lock unavailable: run unguarded.
                logger.warning("single_flight lock %s unavailable; running unguarded", lock_key)
                return fn(*args, **kwargs)
            return fn(*args, **kwargs)

        wrapped.__name__ = fn.__name__
        wrapped.__doc__ = fn.__doc__
        return wrapped

    return decorator
