"""Retrieval quality evaluation & PR gate for M6 Knowledge Base (Recall@5, MRR@5)."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from services.kb.src.hybrid import KnowledgeBaseStore
from shared.config_loader import repo_root
from shared.schemas import SearchRequest


def evaluate_queries(
    snapshot_path: Path | None = None,
    queries_path: Path | None = None,
) -> dict[str, Any]:
    root = repo_root()
    snap = snapshot_path or (root / "data" / "snapshots" / "cards_snapshot.jsonl")
    qpath = queries_path or (root / "eval" / "retrieval" / "queries.json")

    kb = KnowledgeBaseStore()
    ingest_info = kb.load_snapshot(snap)
    queries = json.loads(qpath.read_text(encoding="utf-8"))

    hits_at_5 = 0
    hits_at_10 = 0
    rr_sum = 0.0
    latencies: list[float] = []
    per_query: list[dict[str, Any]] = []

    for q in queries:
        req = SearchRequest(
            query=q["query"],
            top_k=10,
            source=q.get("source"),
            niche=q.get("niche"),
            date_from=q.get("date_from"),
            date_to=q.get("date_to"),
        )
        t0 = time.perf_counter()
        items, cands, _ = kb.search(req)
        lat = round((time.perf_counter() - t0) * 1000, 2)
        latencies.append(lat)

        expected_ids = set(q.get("expected_card_ids", []))
        expected_kw = [k.lower() for k in q.get("expected_keywords", [])]

        found_rank: int | None = None
        for rank, item in enumerate(items, start=1):
            matched_id = item.card_id in expected_ids
            text_blob = f"{item.title or ''} {item.quote}".lower()
            matched_kw = bool(expected_kw) and any(kw in text_blob for kw in expected_kw)
            if matched_id or matched_kw:
                found_rank = rank
                break

        if found_rank is not None:
            if found_rank <= 5:
                hits_at_5 += 1
            if found_rank <= 10:
                hits_at_10 += 1
            rr_sum += 1.0 / found_rank

        per_query.append(
            {
                "id": q["id"],
                "query": q["query"],
                "found_rank": found_rank,
                "hit_at_5": found_rank is not None and found_rank <= 5,
                "latency_ms": lat,
                "top_hit": items[0].title if items else None,
            }
        )

    n = max(1, len(queries))
    summary = {
        "total_cards": ingest_info.get("total_cards", len(kb.cards)),
        "total_queries": len(queries),
        "recall_at_5": round(hits_at_5 / n, 4),
        "recall_at_10": round(hits_at_10 / n, 4),
        "mrr_at_10": round(rr_sum / n, 4),
        "avg_latency_ms": round(sum(latencies) / n, 2),
        "per_query": per_query,
    }
    return summary


if __name__ == "__main__":
    res = evaluate_queries()
    out = repo_root() / "eval" / "results" / "retrieval_eval.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(
        f"Cards={res['total_cards']} Queries={res['total_queries']} "
        f"Recall@5={res['recall_at_5']} Recall@10={res['recall_at_10']} MRR={res['mrr_at_10']}"
    )
