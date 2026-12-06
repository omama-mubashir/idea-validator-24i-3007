"""Unit tests for M8 Idea Generator agents (Ideator, Gap Analyst, Skeptic)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from services.ideation.src.main import app
from shared.schemas import EvidenceItem, StudentProfile


def test_ideator_and_skeptic_endpoints() -> None:
    client = TestClient(app)
    assert client.get("/health").status_code == 200
    profile = StudentProfile(user_id="u1", skills=["python"], hours_per_week=10, weeks_available=10, goal="portfolio")
    ev = [
        EvidenceItem(
            evidence_id="card_1#c0",
            card_id="card_1",
            title="SqliteDiffCLI",
            quote="Manual SQLite schema diffs break deployments",
            source="hackernews",
            url="https://news.ycombinator.com/item?id=1",
            niche="devtools",
        )
    ]
    r_id = client.post(
        "/ideate",
        json={
            "profile": profile.model_dump(),
            "niches": [{"id": "devtools", "name": "Devtools", "gaps": [{"gap_summary": "Manual SQLite schema diffs"}]}],
            "evidence": [e.model_dump() for e in ev],
            "niche_wish": "devtools",
            "max_ideas": 2,
        },
    )
    assert r_id.status_code == 200
    ideas = r_id.json()["ideas"]
    assert len(ideas) == 2
    assert all(i["evidence_ids"] for i in ideas)

    r_sk = client.post(
        "/skeptic",
        json={
            "idea_title": "SqliteDiffCLI Clone",
            "idea_description": "CLI for SQLite schema diffs",
            "profile": profile.model_dump(),
            "evidence": [e.model_dump() for e in ev],
            "estimated_hours": 150.0,
        },
    )
    assert r_sk.status_code == 200
    objs = r_sk.json()["objections"]
    assert len(objs) >= 2
