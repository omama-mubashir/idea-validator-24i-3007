"""Unit tests for M9 Validation Scorers (parallel execution + abstention without evidence)."""

from __future__ import annotations

import json

import httpx
import pytest

from services.validators.src.scorers import run_parallel_scorers
from shared.schemas import EvidenceItem, StudentProfile


@pytest.mark.anyio
async def test_parallel_scorers_and_abstention_rule() -> None:
    profile = StudentProfile(user_id="u1", skills=["python", "sqlite"], hours_per_week=10, weeks_available=10)
    ev = [
        EvidenceItem(evidence_id="c1#c0", card_id="c1", title="SQLite", quote="Manual SQLite diff pain", source="hackernews", url="https://hn.com/1"),
        EvidenceItem(evidence_id="c2#c0", card_id="c2", title="Schema", quote="Broken schema migrations", source="github", url="https://gh.com/2"),
        EvidenceItem(evidence_id="c3#c0", card_id="c3", title="Diff", quote="Need local diff tool", source="devto", url="https://dev.to/3"),
    ]

    async def mock_scorer(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode())
        dim = body["dimension"]
        # Simulate one scorer returning empty evidence_ids -> M9 MUST abstain!
        eids = [] if dim == "risk" else ["c1#c0"]
        return httpx.Response(
            200,
            json={
                "dimension": dim,
                "score": 4.0,
                "confidence": 0.8,
                "evidence_ids": eids,
                "features": body["features"],
                "reason": "Scored from rubric",
                "rubric_version": body["rubric_version"],
                "model": "mock-m10",
            },
        )

    transport = httpx.MockTransport(mock_scorer)
    async with httpx.AsyncClient(transport=transport) as client:
        scores, meta = await run_parallel_scorers(
            idea_title="Local SQLite Diff CLI",
            idea_description="Offline SQLite schema diff CLI built in Python",
            profile=profile,
            evidence=ev,
            analyst_features={"n_sources": 3, "n_platforms": 3, "complaint_count": 3},
            scorer_client=client,
        )

    assert len(scores) == 6
    by_dim = {s.dimension: s for s in scores}
    assert by_dim["demand_pain"].abstained is False
    assert by_dim["risk"].abstained is True
    assert by_dim["risk"].score == 0.0
    assert meta.n_sources == 3
    assert meta.n_platforms == 3
