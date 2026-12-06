"""Reusable FastAPI app factory with /health, /ready, and /metrics (Prometheus)."""

from __future__ import annotations

import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import FastAPI, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

logger = logging.getLogger("service_base")

REQUEST_COUNT = Counter(
    "service_http_requests_total",
    "Total HTTP requests handled by this service",
    ["service", "method", "path", "status"],
)
REQUEST_LATENCY = Histogram(
    "service_http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["service", "path"],
)


def create_service_app(
    *,
    service_name: str,
    version: str = "1.0.0",
    readiness_check: Callable[[], Awaitable[tuple[bool, dict[str, Any]]]] | None = None,
) -> FastAPI:
    """Build a FastAPI service with standard /health, /ready, and /metrics endpoints."""
    app = FastAPI(title=f"IdeaValidator - {service_name}", version=version)

    @app.middleware("http")
    async def _metrics_middleware(request: Request, call_next: Callable[..., Any]) -> Response:
        start = time.perf_counter()
        response: Response = await call_next(request)
        elapsed = time.perf_counter() - start
        path = request.url.path
        REQUEST_COUNT.labels(
            service=service_name,
            method=request.method,
            path=path,
            status=str(response.status_code),
        ).inc()
        REQUEST_LATENCY.labels(service=service_name, path=path).observe(elapsed)
        return response

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": service_name, "version": version}

    @app.get("/ready")
    async def ready(response: Response) -> dict[str, Any]:
        if readiness_check is None:
            return {"status": "ready", "service": service_name, "checks": {}}
        ok, details = await readiness_check()
        if not ok:
            response.status_code = 503
            return {"status": "not_ready", "service": service_name, "checks": details}
        return {"status": "ready", "service": service_name, "checks": details}

    @app.get("/metrics")
    async def metrics() -> Response:
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return app
