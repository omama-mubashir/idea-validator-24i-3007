"""M9 Validation Agents FastAPI service (4 parallel scorers)."""

from __future__ import annotations

import os
import time
from typing import Any

import httpx
from pydantic import BaseModel, Field

from shared.schemas import DimensionScore, EvidenceItem, StudentProfile, VerdictInputMetadata
from shared.service_base import create_service_app
from shared.telemetry import build_trace, emit_trace

from .scorers import run_parallel_scorers


class ValidateScoresRequest(BaseModel):
    idea_title: str
    idea_description: str
    profile: StudentProfile
    evidence: list[EvidenceItem]
    analyst_features: dict[str, Any] = Field(default_factory=dict)
    estimated_hours: float | None = None
    run_id: str | None = None


class ValidateScoresResponse(BaseModel):
    scores: list[DimensionScore]
    metadata: VerdictInputMetadata


async def _readiness() -> tuple[bool, dict[str, Any]]:
    scorer_url = (os.getenv("SCORER_URL") or "http://scorer:8000").rstrip("/")
    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            r = await client.get(f"{scorer_url}/health")
            return r.status_code == 200, {"scorer_status": r.status_code}
    except Exception as exc:
        return True, {"scorer_reachable": False, "note": str(exc)}


app = create_service_app(service_name="validators", readiness_check=_readiness)


@app.post("/validate_scores", response_model=ValidateScoresResponse)
async def validate_scores(req: ValidateScoresRequest) -> ValidateScoresResponse:
    """Execute 4 parallel validation scorers using M10 and enforce evidence citations."""
    t0 = time.perf_counter()
    scores, metadata = await run_parallel_scorers(
        idea_title=req.idea_title,
        idea_description=req.idea_description,
        profile=req.profile,
        evidence=req.evidence,
        analyst_features=req.analyst_features,
        explicit_hours=req.estimated_hours,
        run_id=req.run_id,
    )
    if req.run_id:
        await emit_trace(
            build_trace(
                run_id=req.run_id,
                step_id=40,
                agent="validation_scorers",
                kind="decision",
                tool="run_parallel_scorers",
                inp={"idea": req.idea_title, "evidence_count": len(req.evidence)},
                out={
                    "abstained": [s.dimension for s in scores if s.abstained],
                    "scores": {s.dimension: s.score for s in scores},
                },
                latency_ms=round((time.perf_counter() - t0) * 1000, 2),
            )
        )
    return ValidateScoresResponse(scores=scores, metadata=metadata)
