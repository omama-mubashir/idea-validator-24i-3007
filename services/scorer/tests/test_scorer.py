"""Unit tests for M10 Scoring Model (schema validation, retry once, logged fallback)."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from services.scorer.src.inference import score_with_retry_and_fallback
from services.scorer.src.main import app
from shared.schemas import EvidenceItem, ScoreRequest


def _sample_req() -> ScoreRequest:
    return ScoreRequest(
        idea_title="Local SQLite Diff CLI",
        idea_description="Offline schema diff CLI",
        dimension="demand_pain",
        rubric_version="demand_pain@v1",
        rubric_text="5: strong recurring pain",
        evidence=[
            EvidenceItem(
                evidence_id="c1#c0",
                card_id="c1",
                quote="SQLite schema migrations break manually",
                source="hackernews",
                url="https://hn.com/1",
            )
        ],
        features={"n_sources": 4, "n_platforms": 2, "complaint_count": 3, "trend_growth": 0.25},
    )


@pytest.mark.anyio
async def test_retry_once_then_fallback_on_invalid_json() -> None:
    req = _sample_req()
    calls = 0

    async def bad_local(_: ScoreRequest) -> str:
        nonlocal calls
        calls += 1
        return "NOT VALID JSON {broken"

    ds, used_fb, reason = await score_with_retry_and_fallback(req, primary_caller=bad_local)
    assert calls == 2  # initial + 1 retry
    assert used_fb is True
    assert reason and "invalid" in reason.lower()
    assert ds.evidence_ids == ["c1#c0"]


@pytest.mark.anyio
async def test_retry_succeeds_on_second_attempt() -> None:
    req = _sample_req()
    calls = 0

    async def flaky_local(_: ScoreRequest) -> str:
        nonlocal calls
        calls += 1
        if calls == 1:
            return "bad json"
        return json.dumps(
            {
                "score": 4.0,
                "confidence": 0.85,
                "evidence_ids": ["c1#c0"],
                "reason": "Strong recurring complaints across 2 platforms.",
            }
        )

    ds, used_fb, _ = await score_with_retry_and_fallback(req, primary_caller=flaky_local)
    assert calls == 2
    assert used_fb is False
    assert ds.score == 4.0
    assert ds.model == "scorer-lora@v1"


def test_scorer_fastapi_endpoints() -> None:
    client = TestClient(app)
    assert client.get("/health").status_code == 200
    assert client.get("/ready").status_code == 200
    r = client.post("/score", json=_sample_req().model_dump())
    assert r.status_code == 200
    assert 0.0 <= r.json()["score"] <= 5.0
    assert r.json()["evidence_ids"] == ["c1#c0"]
