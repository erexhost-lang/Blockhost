"""Lightweight observability: Prometheus metrics, JSON logging, request IDs.

Used by both the API (main.py) and the agent (agent.py) and the worker
(worker.py). Zero infrastructure: prometheus-client for /metrics, a JSON
logging formatter plus a request-id contextvar for log correlation. No OTEL
or tracing yet — this is the baseline.
"""

from __future__ import annotations

import json
import logging
import time
import uuid
from contextvars import ContextVar

from prometheus_client import (
    CONTENT_TYPE_LATEST,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

REQUEST_ID_CTX: ContextVar[str] = ContextVar("request_id", default="")

HTTP_REQUESTS = Counter(
    "blockhost_http_requests_total",
    "HTTP requests processed",
    ["method", "path", "status"],
)
HTTP_LATENCY = Histogram(
    "blockhost_http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "path"],
)
AGENT_MANAGED_CONTAINERS = Gauge(
    "blockhost_agent_managed_containers",
    "Deployment containers managed by this agent node",
)
AGENT_MANAGED_SERVERS = Gauge(
    "blockhost_agent_managed_servers",
    "Minecraft server directories managed by this agent node",
)

UNMATCHED_PATH = "unmatched"


def metrics_response() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


class RequestIDMiddleware(BaseHTTPMiddleware):
    """Attach a short request id: response header + log-record contextvar."""

    async def dispatch(self, request: Request, call_next):
        request_id = uuid.uuid4().hex[:12]
        token = REQUEST_ID_CTX.set(request_id)
        try:
            response = await call_next(request)
        finally:
            REQUEST_ID_CTX.reset(token)
        response.headers["X-Request-ID"] = request_id
        return response


class MetricsMiddleware(BaseHTTPMiddleware):
    """Count requests and observe latency, labelled by route template."""

    async def dispatch(self, request: Request, call_next):
        method = request.method
        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            HTTP_REQUESTS.labels(method=method, path=UNMATCHED_PATH, status="500").inc()
            raise
        route = request.scope.get("route")
        path = getattr(route, "path", UNMATCHED_PATH)
        status = str(response.status_code)
        HTTP_REQUESTS.labels(method=method, path=path, status=status).inc()
        HTTP_LATENCY.labels(method=method, path=path).observe(time.perf_counter() - start)
        return response


class RequestIDLogFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = REQUEST_ID_CTX.get()
        return True


class JsonLogFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        request_id = getattr(record, "request_id", "")
        if request_id:
            payload["request_id"] = request_id
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def configure_logging(log_format: str = "text") -> None:
    """Replace root logging config. log_format: "text" | "json"."""
    root = logging.getLogger()
    for handler in root.handlers[:]:
        root.removeHandler(handler)
    handler = logging.StreamHandler()
    handler.addFilter(RequestIDLogFilter())
    if log_format == "json":
        handler.setFormatter(JsonLogFormatter())
    else:
        handler.setFormatter(
            logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
        )
    root.addHandler(handler)
