"""Retrieval quality gate test run in CI on every PR (Guide Section 8.1)."""

from __future__ import annotations

from eval.retrieval.evaluate_retrieval import evaluate_queries


def test_retrieval_quality_gate() -> None:
    res = evaluate_queries()
    assert res["total_cards"] >= 1500, f"Expected >=1500 cards, got {res['total_cards']}"
    assert res["total_queries"] >= 20, f"Expected >=20 queries, got {res['total_queries']}"
    assert res["recall_at_5"] >= 0.75, f"Recall@5 dropped below baseline 0.75: {res['recall_at_5']}"
    assert res["mrr_at_10"] >= 0.65, f"MRR@10 dropped below baseline 0.65: {res['mrr_at_10']}"
