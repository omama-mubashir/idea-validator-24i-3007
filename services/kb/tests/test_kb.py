"""Unit tests for M6 Knowledge Base (dedupe, chunking with card_id, hybrid search & filters)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from services.kb.src.hybrid import KnowledgeBaseStore
from services.kb.src.main import app, store
from shared.schemas import IdeaCard, SearchRequest


def _sample_cards() -> list[IdeaCard]:
    return [
        IdeaCard(
            id="card_001",
            name="SqliteDiffCLI",
            summary="Local CLI for zero-downtime SQLite schema migrations",
            problem="Developers complain manual sqlite migrations break production bots",
            customer="indie developers",
            niche_tags=["devtools", "data_engineering"],
            stage="launched",
            source="hackernews",
            url="https://example.com/sqlitediff",
            published_at="2026-09-10",
            text="SqliteDiffCLI solves SQLite schema drift and migration rollbacks for local-first apps.",
        ),
        IdeaCard(
            id="card_002",
            name="CampusNoteSync",
            summary="Offline markdown study flashcards with spaced repetition",
            problem="Students struggle with slow cloud flashcard apps on campus wifi",
            customer="university students",
            niche_tags=["edtech", "productivity"],
            stage="idea",
            source="devto",
            url="https://dev.to/example/campusnotesync",
            published_at="2026-08-01",
            text="CampusNoteSync helps university students review lecture notes offline.",
        ),
        IdeaCard(
            id="card_003",
            name="K8sNetAudit",
            summary="Check Kubernetes NetworkPolicy rules before applying",
            problem="Teams accidentally expose pods because default-deny policies are tricky",
            customer="devops engineers",
            niche_tags=["devtools", "cybersecurity"],
            stage="launched",
            source="github",
            url="https://github.com/example/k8snetaudit",
            published_at="2026-10-15",
            text="K8sNetAudit simulates Kubernetes NetworkPolicy egress rules offline.",
        ),
    ]


def test_ingest_is_idempotent_and_preserves_card_id() -> None:
    kb = KnowledgeBaseStore()
    cards = _sample_cards()
    r1 = kb.ingest_cards(cards, source_label="test")
    assert r1["run"]["added"] == 3
    assert r1["run"]["dropped"] == 0

    # Re-ingest exact same cards + duplicate URL with different ID -> 0 added
    dup = cards[0].model_copy(update={"id": "card_999"})
    r2 = kb.ingest_cards(cards + [dup], source_label="test_rerun")
    assert r2["run"]["added"] == 0
    assert r2["run"]["dropped"] == 4
    assert len(kb.cards) == 3

    items, _, _ = kb.search(SearchRequest(query="SqliteDiffCLI", top_k=5))
    assert items
    assert items[0].card_id == "card_001"
    assert items[0].evidence_id.startswith("card_001#c")


def test_search_filters_by_source_niche_and_date() -> None:
    kb = KnowledgeBaseStore()
    kb.ingest_cards(_sample_cards())
    items, _, _ = kb.search(
        SearchRequest(query="kubernetes", source="github", niche="cybersecurity", date_from="2026-10-01")
    )
    assert len(items) == 1
    assert items[0].card_id == "card_003"


def test_kb_fastapi_endpoints() -> None:
    store.cards.clear()
    store.url_index.clear()
    store.chunks.clear()
    store.chunk_ids.clear()
    client = TestClient(app)
    r_ing = client.post(
        "/ingest",
        json={"cards": [c.model_dump() for c in _sample_cards()], "source": "test"},
    )
    assert r_ing.status_code == 200
    assert r_ing.json()["added"] == 3

    r_search = client.post("/search", json={"query": "flashcard students", "top_k": 3})
    assert r_search.status_code == 200
    assert r_search.json()["items"][0]["card_id"] == "card_002"
    assert client.get("/stats").json()["total_cards"] == 3
