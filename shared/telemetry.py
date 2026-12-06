"""Best-effort async/sync telemetry emitter for M13 AgenticOps."""

from __future__ import annotations

import json
import logging
import os
from typing import Any

import httpx

from shared.schemas import TraceRecord

logger = logging.getLogger("telemetry")


def emit_trace_stdout(record: TraceRecord) -> None:
    """Emit structured JSON line trace to stdout (Guide Figure 3 Observability)."""
    print(json.dumps(record.model_dump(), ensure_ascii=False), flush=True)


async def emit_trace(record: TraceRecord) -> None:
    """Send trace to M13 AgenticOps and stdout without crashing the caller on telemetry failure."""
    emit_trace_stdout(record)
    agentops_url = os.getenv("AGENTOPS_URL", "").rstrip("/")
    if not agentops_url:
        return
    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            await client.post(f"{agentops_url}/trace", json=record.model_dump())
    except Exception as exc:  # pragma: no cover - best effort telemetry
        logger.debug("Telemetry emit failed for run=%s: %s", record.run_id, exc)


def emit_trace_sync(record: TraceRecord) -> None:
    """Synchronous variant for scripts and non-async handlers."""
    emit_trace_stdout(record)
    agentops_url = os.getenv("AGENTOPS_URL", "").rstrip("/")
    if not agentops_url:
        return
    try:
        with httpx.Client(timeout=2.0) as client:
            client.post(f"{agentops_url}/trace", json=record.model_dump())
    except Exception as exc:  # pragma: no cover
        logger.debug("Telemetry emit failed for run=%s: %s", record.run_id, exc)


def build_trace(
    *,
    run_id: str,
    step_id: int,
    agent: str,
    kind: str,
    tool: str | None = None,
    parent_step: int | None = None,
    inp: Any = None,
    out: Any = None,
    tokens_in: int = 0,
    tokens_out: int = 0,
    cost_usd: float = 0.0,
    latency_ms: float = 0.0,
    retries: int = 0,
    model: str | None = None,
    cache_hit: bool = False,
    error: str | None = None,
) -> TraceRecord:
    """Helper factory for creating TraceRecord objects."""
    return TraceRecord(
        run_id=run_id,
        step_id=step_id,
        parent_step=parent_step,
        agent=agent,
        kind=kind,  # type: ignore[arg-type]
        tool=tool,
        input=inp,
        output=out,
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        cost_usd=cost_usd,
        latency_ms=latency_ms,
        retries=retries,
        model=model,
        cache_hit=cache_hit,
        error=error,
    )
