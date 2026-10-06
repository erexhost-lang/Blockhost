"""Celery worker package: app, tasks, reliable base task, and entrypoint."""

from blockhost_backend.worker.entrypoint import main

__all__ = ["main"]
