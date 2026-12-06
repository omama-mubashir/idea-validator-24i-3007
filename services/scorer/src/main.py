"""M10 Scoring Model FastAPI service (POST /score, /health, /ready, /metrics)."""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

from prometheus_client import Counter

from shared.schemas import DimensionScore, ScoreRequest
from shared.service_base import create_service_app
from shared.telemetry import build_trace, emit_trace

from .inference import score_with_retry_and_fallback

FALLBACK_COUNTER = Counter(
    "m10_fallbacks_total",
    "Total M10 scoring requests that fell back to hosted/offline scorer",
    ["dimension"],
)


async def _readiness() -> tuple[bool, dict[str, Any]]:
    weights_path = os.getenv("M10_WEIGHTS_PATH", "/weights/model.gguf")
    has_weights = Path(weights_path).is_file()
    has_key = bool(os.getenv("LLM_API_KEY", "").strip())
    mode = "local_lora" if has_weights else ("hosted_fallback" if has_key else "offline_calibrated_fallback")
    return True, {"mode": mode, "weights_present": has_weights}


app = create_service_app(service_name="scorer", readiness_check=_readiness)


@app.post("/score", response_model=DimensionScore)
async def score_dimension(req: ScoreRequest) -> DimensionScore:
    """Score a single dimension under its versioned rubric with retry + logged fallback."""
    t0 = time.perf_counter()
    result, used_fallback, fb_reason = await score_with_retry_and_fallback(req)
    if used_fallback:
        FALLBACK_COUNTER.labels(dimension=req.dimension).inc()

    if req.run_id:
        await emit_trace(
            build_trace(
                run_id=req.run_id,
                step_id=32,
                agent=f"{req.dimension}_scorer",
                kind="llm_call",
                tool="m10_score",
                inp={"dimension": req.dimension, "rubric": req.rubric_version},
                out={
                    "score": result.score,
                    "confidence": result.confidence,
                    "fallback": used_fallback,
                    "fallback_reason": fb_reason,
                },
                model=result.model,
                latency_ms=round((time.perf_counter() - t0) * 1000, 2),
            )
        )
    return result
