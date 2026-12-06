"""Unit tests for M7 Niche & Trend Analyst."""

from __future__ import annotations

from services.analyst.src.analysis import cluster_niches, compute_evidence_features
from shared.schemas import EvidenceItem, IdeaCard


def test_cluster_niches_and_features() -> None:
    cards = [
        IdeaCard(
            id=f"c{i}",
            name=f"DevTool {i}",
            summary="CLI debugging helper",
            problem="Manual log triage is slow and complex",
            niche_tags=["devtools"],
            stage="launched",
            source="hackernews" if i % 2 == 0 else "github",
            url=f"https://example.com/{i}",
            published_at=f"2026-0{(i % 3) + 7}-10",
            text="Manual log triage is slow",
        )
        for i in range(6)
    ]
    res = cluster_niches(cards)
    assert res["total_cards_analyzed"] == 6
    assert res["niches"][0]["id"] == "devtools"
    assert res["niches"][0]["monthly_series"]
    assert res["niches"][0]["gaps"]

    ev = [
        EvidenceItem(evidence_id="c0#c0", card_id="c0", quote="slow log triage", source="hackernews", url="https://example.com/0", niche="devtools"),
        EvidenceItem(evidence_id="c1#c0", card_id="c1", quote="manual cli issue", source="github", url="https://example.com/1", niche="devtools"),
        EvidenceItem(evidence_id="c2#c0", card_id="c2", quote="complex setup", source="devto", url="https://example.com/2", niche="devtools"),
    ]
    feats = compute_evidence_features(ev, res)
    assert feats["n_sources"] == 3
    assert feats["n_platforms"] == 3
    assert feats["complaint_count"] == 3
