"""M12 Critic & Guardrails FastAPI service (POST /check)."""

from __future__ import annotations

import time
from typing import Any

from prometheus_client import Counter

from shared.schemas import CheckRequest, CheckResponse
from shared.service_base import create_service_app
from shared.telemetry import build_trace, emit_trace

from .guardrails import evaluate_guardrails

BLOCKED_INJECTIONS = Counter(
    "m12_blocked_injections_total",
    "Total prompt injections detected by M12 guardrails",
)
UNSUPPORTED_CLAIMS = Counter(
    "m12_unsupported_claims_total",
    "Claims rejected by M12 Critic for missing/invalid evidence",
)


async def _readiness() -> tuple[bool, dict[str, Any]]:
    return True, {"guardrails": "active"}


app = create_service_app(service_name="critic", readiness_check=_readiness)


@app.post("/check", response_model=CheckResponse)
async def check_claims(req: CheckRequest) -> CheckResponse:
    """Validate input rail, budget approval gate, and claim evidence citations."""
    t0 = time.perf_counter()
    res = evaluate_guardrails(req)
    if res.injection_detected:
        BLOCKED_INJECTIONS.inc()
    rejected = sum(1 for r in res.results if not r.supported)
    if rejected > 0:
        UNSUPPORTED_CLAIMS.inc(rejected)

    await emit_trace(
        build_trace(
            run_id=req.run_id,
            step_id=60,
            agent="critic_guardrails",
            kind="decision",
            tool="check_claims",
            inp={"claims": len(req.claims), "has_user_input": bool(req.user_input)},
            out={
                "passed_input_rail": res.passed_input_rail,
                "injection_detected": res.injection_detected,
                "requires_approval": res.requires_approval,
                "supported_claims": sum(1 for r in res.results if r.supported),
                "rejected_claims": rejected,
            },
            latency_ms=round((time.perf_counter() - t0) * 1000, 2),
        )
    )
    return res
