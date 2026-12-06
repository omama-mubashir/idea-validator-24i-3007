"""Unit tests for M2 Profile, Session & Cache (auth, layered routes, versioned cache keys)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from services.profile.src.main import app, cache_repo
from shared.schemas import DimensionScore, StudentProfile, VerdictResult


def test_register_login_profile_and_cache_invalidation() -> None:
    client = TestClient(app)
    assert client.get("/health").status_code == 200
    assert client.get("/ready").status_code == 200

    r_reg = client.post("/auth/register", json={"email": "omama@nu.edu.pk", "password": "secret123"})
    assert r_reg.status_code == 200
    uid = r_reg.json()["user"]["id"]

    r_login = client.post("/auth/login", json={"email": "omama@nu.edu.pk", "password": "secret123"})
    assert r_login.status_code == 200
    assert "access_token" in r_login.json()

    prof = StudentProfile(
        user_id=uid,
        skills=["python", "docker"],
        hours_per_week=15,
        weeks_available=10,
        team_size=1,
        compute="laptop",
        goal="portfolio",
        interests=["devtools"],
    )
    r_put = client.put(f"/profiles/{uid}", json=prof.model_dump())
    assert r_put.status_code == 200
    p_v2 = StudentProfile(**r_put.json())
    assert p_v2.profile_version == 2

    dummy_verdict = VerdictResult(
        idea_id="idea_1",
        version=1,
        run_id="run_1",
        verdict="GO",
        stability="STABLE",
        score=75.0,
        confidence=0.82,
        gates={"evidence": "pass", "feasibility": "pass", "risk": "pass", "duplicate": "pass"},
        weights={"demand_pain": 15, "competition": 15, "differentiation": 15, "feasibility": 25, "risk": 10, "learning": 20},
        thresholds={"T_go": 70, "T_no": 50, "floor": 1.5},
        scores=[
            DimensionScore(
                dimension="demand_pain",
                score=4.0,
                confidence=0.8,
                evidence_ids=["c1#c0"],
                reason="ok",
                rubric_version="demand_pain@v1",
                model="test",
            )
        ],
        weakest_dimension="risk",
        versions={"engine": "m11@v1", "rubrics": "r1", "profile_weights": "w1"},
    )
    client.post(
        "/cache/verdict/store",
        json={"idea_text": "Local CLI", "profile": p_v2.model_dump(), "verdict": dummy_verdict.model_dump()},
    )
    hit = client.post(
        "/cache/verdict/lookup",
        json={"idea_text": "Local CLI", "profile": p_v2.model_dump()},
    ).json()
    assert hit["cache_hit"] is True

    # Changing profile version or rubric version invalidates cache key!
    p_v3 = p_v2.model_copy(update={"profile_version": 3})
    miss_prof = client.post(
        "/cache/verdict/lookup",
        json={"idea_text": "Local CLI", "profile": p_v3.model_dump()},
    ).json()
    assert miss_prof["cache_hit"] is False

    miss_rubric = client.post(
        "/cache/verdict/lookup",
        json={"idea_text": "Local CLI", "profile": p_v2.model_dump(), "rubric_version": "r2"},
    ).json()
    assert miss_rubric["cache_hit"] is False
    assert cache_repo.build_verdict_key("Local CLI", p_v2, "r1", "w1") != cache_repo.build_verdict_key("Local CLI", p_v2, "r2", "w1")
