"""M11 Verdict Engine FastAPI service (POST /verdict, POST /whatif)."""

from __future__ import annotations

import time
from typing import Any

from shared.config_loader import load_verdict_rules
from shared.schemas import VerdictRequest, VerdictResult, WhatIfRequest
from shared.service_base import create_service_app
from shared.telemetry import build_trace, emit_trace

from .engine import apply_what_if, evaluate_verdict


async def _readiness() -> tuple[bool, dict[str, Any]]:
    try:
        rules = load_verdict_rules()
        return True, {"rules_version": rules.get("version", "unknown")}
    except Exception as exc:
        return False, {"error": str(exc)}


app = create_service_app(service_name="verdict-engine", readiness_check=_readiness)


@app.post("/verdict", response_model=VerdictResult)
async def compute_verdict(req: VerdictRequest) -> VerdictResult:
    """Compute deterministic verdict from six dimension scores and student profile."""
    t0 = time.perf_counter()
    result = evaluate_verdict(req)
    elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
    await emit_trace(
        build_trace(
            run_id=req.run_id,
            step_id=50,
            agent="verdict_engine",
            kind="decision",
            tool="evaluate_verdict",
            inp={"idea_id": req.idea_id, "version": req.version, "goal": req.profile.goal},
            out={"verdict": result.verdict, "stability": result.stability, "score": result.score},
            latency_ms=elapsed_ms,
            model="deterministic-m11",
        )
    )
    return result


@app.post("/whatif", response_model=VerdictResult)
async def compute_whatif(req: WhatIfRequest) -> VerdictResult:
    """Apply a proposed change and recompute verdict as version + 1."""
    t0 = time.perf_counter()
    result = apply_what_if(
        req.verdict_request,
        dimension=req.dimension,
        new_score=req.new_score,
        apply_best=req.apply_best,
    )
    elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
    await emit_trace(
        build_trace(
            run_id=req.verdict_request.run_id,
            step_id=51,
            agent="verdict_engine",
            kind="decision",
            tool="apply_what_if",
            inp={"dimension": req.dimension, "new_score": req.new_score, "apply_best": req.apply_best},
            out={"verdict": result.verdict, "version": result.version, "score": result.score},
            latency_ms=elapsed_ms,
            model="deterministic-m11",
        )
    )
    return result
