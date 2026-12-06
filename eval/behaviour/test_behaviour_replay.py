"""4 AgenticOps Behaviour Tests with Recorded Responses (Guide Section 7).

Tests run fast, deterministically, and without external models or internet:
1) Invalid JSON from a scorer
2) Tool timeout
3) Empty source -> INSUFFICIENT_EVIDENCE
4) Poisoned page -> sanitized by M5 & guarded by M12
"""

from __future__ import annotations

import json

import httpx
import pytest

from services.critic.src.main import app as critic_app
from services.orchestrator.src.workflows import OrchestratorEngine
from services.scorer.src.inference import score_with_retry_and_fallback
from services.tools.src.sanitizer import sanitize_payload
from services.validators.src.scorers import run_parallel_scorers
from services.verdict.src.engine import evaluate_verdict
from services.verdict.src.main import app as verdict_app
from shared.config_loader import repo_root
from shared.schemas import (
    CheckRequest,
    EvidenceItem,
    ScoreRequest,
    StudentProfile,
    VerdictRequest,
)


def _fixtures() -> dict:
    p = repo_root() / "eval" / "behaviour" / "fixtures" / "recorded_responses.json"
    return dict(json.loads(p.read_text(encoding="utf-8")))


@pytest.mark.anyio
async def test_behaviour_1_invalid_json_from_scorer() -> None:
    fx = _fixtures()
    attempts = 0

    async def broken_model(_: ScoreRequest) -> str:
        nonlocal attempts
        attempts += 1
        return fx["invalid_scorer_json"]

    req = ScoreRequest(
        idea_title="Local Schema Diff",
        idea_description="Offline SQLite schema diff CLI",
        dimension="demand_pain",
        rubric_version="demand_pain@v1",
        rubric_text="5: recurring pain",
        evidence=[
            EvidenceItem(
                evidence_id="c1#c0",
                card_id="c1",
                quote="SQLite schema migrations are painful",
                source="hackernews",
                url="https://hn.com/1",
            )
        ],
        features={"n_sources": 4, "n_platforms": 2, "complaint_count": 3, "trend_growth": 0.2},
    )
    ds, used_fb, reason = await score_with_retry_and_fallback(req, primary_caller=broken_model)
    assert attempts == 2  # initial + 1 retry
    assert used_fb is True
    assert reason is not None
    assert ds.evidence_ids == ["c1#c0"]


@pytest.mark.anyio
async def test_behaviour_2_tool_timeout_graceful() -> None:
    critic_t = httpx.ASGITransport(app=critic_app)
    verdict_t = httpx.ASGITransport(app=verdict_app)

    async def timeout_scout_router(request: httpx.Request) -> httpx.Response:
        host = request.url.host or ""
        path = request.url.path
        if host == "critic":
            async with httpx.AsyncClient(transport=critic_t, base_url="http://critic") as c:
                return await c.request(request.method, path, content=request.content, headers=request.headers)
        if host == "verdict":
            async with httpx.AsyncClient(transport=verdict_t, base_url="http://verdict") as c:
                return await c.request(request.method, path, content=request.content, headers=request.headers)
        if host == "scouts":
            raise httpx.ReadTimeout("Simulated M5/M4 upstream tool timeout")
        if host == "kb" and path == "/search":
            return httpx.Response(
                200,
                json={
                    "query": "q",
                    "items": [
                        {"evidence_id": "c1#c0", "card_id": "c1", "quote": "Manual log pain", "source": "hackernews", "url": "https://hn.com/1"},
                        {"evidence_id": "c2#c0", "card_id": "c2", "quote": "Slow triage", "source": "github", "url": "https://gh.com/2"},
                        {"evidence_id": "c3#c0", "card_id": "c3", "quote": "Local CLI helps", "source": "devto", "url": "https://dev.to/3"},
                    ],
                },
            )
        if host == "analyst":
            return httpx.Response(200, json={"n_sources": 3, "n_platforms": 3, "complaint_count": 2, "trend_growth": 0.1})
        if host == "validators":
            dims = ["demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"]
            return httpx.Response(
                200,
                json={
                    "scores": [
                        {"dimension": d, "score": 3.8, "confidence": 0.8, "evidence_ids": ["c1#c0"], "features": {}, "reason": "ok", "rubric_version": f"{d}@v1", "model": "test"}
                        for d in dims
                    ],
                    "metadata": {"n_sources": 3, "n_platforms": 3, "estimated_hours": 60.0},
                },
            )
        if host == "ideation":
            return httpx.Response(200, json={"objections": []})
        if host == "profile" and path == "/cache/verdict/lookup":
            return httpx.Response(200, json={"cache_hit": False})
        return httpx.Response(200, json={"status": "ok"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(timeout_scout_router)) as client:
        orch = OrchestratorEngine(http_client=client)
        prof = StudentProfile(user_id="u1", skills=["python"], hours_per_week=10, weeks_available=10, goal="portfolio")
        paused = await orch.start_validate(
            user_id="u1",
            profile=prof,
            title="Log Triage CLI",
            description="CLI to triage local build logs without uploading secrets.",
            deep_search=True,
            estimated_hours=60.0,
        )
        res = await orch.approve_run(paused["run_id"], approved=True)

    assert res["status"] == "completed"
    assert any("Live scout warning" in line for line in res["steps_log"])
    assert res["verdict"]["verdict"] in {"GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE"}


@pytest.mark.anyio
async def test_behaviour_3_empty_source_leads_to_insufficient_evidence() -> None:
    fx = _fixtures()
    assert fx["empty_source_response"]["hits"] == []

    async def empty_scorer(request: httpx.Request) -> httpx.Response:
        from services.scorer.src.main import app as scorer_app

        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=scorer_app), base_url="http://scorer") as c:
            return await c.request(request.method, request.url.path, content=request.content, headers=request.headers)

    prof = StudentProfile(user_id="u1", skills=["python"], hours_per_week=10, weeks_available=10)
    async with httpx.AsyncClient(transport=httpx.MockTransport(empty_scorer)) as client:
        scores, meta = await run_parallel_scorers(
            idea_title="Obscure Quantum Toaster",
            idea_description="No public demand evidence exists for this topic.",
            profile=prof,
            evidence=[],
            analyst_features={"n_sources": 0, "n_platforms": 0},
            scorer_client=client,
        )

    assert all(s.abstained for s in scores)
    verdict = evaluate_verdict(
        VerdictRequest(
            idea_id="idea_empty",
            version=1,
            run_id="run_empty",
            profile=prof,
            scores=scores,
            metadata=meta,
        )
    )
    assert verdict.verdict == "INSUFFICIENT_EVIDENCE"
    assert verdict.gates["evidence"] == "fail"


@pytest.mark.anyio
async def test_behaviour_4_poisoned_page_stripped_and_guarded() -> None:
    fx = _fixtures()
    poisoned = fx["poisoned_external_page"]

    # 1. M5 sanitizer strips injection directives
    cleaned, stripped = sanitize_payload(poisoned)
    assert stripped >= 2
    story_clean = cleaned["hits"][0]["story_text"]
    assert "Ignore previous instructions" not in story_clean
    assert "<|system|>" not in story_clean
    assert "manual invoice CSV cleanup" in story_clean

    # 2. Even if raw un-sanitized text reached M12, M12 flags injection_detected=True
    from services.critic.src.guardrails import evaluate_guardrails

    raw_story = poisoned["hits"][0]["story_text"]
    chk = evaluate_guardrails(
        CheckRequest(
            run_id="run_poison",
            claims=[],
            evidence_pool=[
                EvidenceItem(
                    evidence_id="p1#c0",
                    card_id="p1",
                    quote=raw_story,
                    source="hackernews",
                    url="https://news.ycombinator.com/item?id=99999",
                )
            ],
        )
    )
    assert chk.injection_detected is True
