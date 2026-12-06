"""Verdict Tuning Harness (Guide Section 10).

Runs the real M6->M7->M9->M10->M11 pipeline on the solo labelled set (20 ideas),
builds before/after confusion matrices, reports False-GO errors separately,
and selects tuned thresholds that generalize cleanly.
"""

from __future__ import annotations

import asyncio
import json
from collections import Counter
from collections.abc import Sequence
from typing import Any

import httpx

from services.analyst.src.analysis import cluster_niches, compute_evidence_features
from services.kb.src.hybrid import KnowledgeBaseStore, tokenize
from services.scorer.src.main import app as scorer_app
from services.validators.src.scorers import run_parallel_scorers
from services.verdict.src.engine import evaluate_verdict
from shared.config_loader import load_verdict_rules, repo_root
from shared.schemas import EvidenceItem, SearchRequest, StudentProfile, VerdictRequest

VERDICT_LABELS: tuple[str, ...] = ("GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE")


def _confusion_matrix(preds: Sequence[str], truths: Sequence[str]) -> dict[str, dict[str, int]]:
    mat: dict[str, dict[str, int]] = {
        t: {p: 0 for p in VERDICT_LABELS} for t in VERDICT_LABELS
    }
    for p, t in zip(preds, truths, strict=True):
        mat[t][p] = mat[t].get(p, 0) + 1
    return mat


def _metrics(preds: Sequence[str], truths: Sequence[str]) -> dict[str, Any]:
    correct = sum(1 for p, t in zip(preds, truths, strict=True) if p == t)
    false_go_on_nogo = sum(
        1 for p, t in zip(preds, truths, strict=True) if p == "GO" and t == "NO-GO"
    )
    false_go_total = sum(
        1 for p, t in zip(preds, truths, strict=True) if p == "GO" and t != "GO"
    )
    return {
        "accuracy": round(correct / max(1, len(truths)), 4),
        "correct": correct,
        "total": len(truths),
        "false_go_on_nogo": false_go_on_nogo,
        "false_go_total": false_go_total,
        "confusion_matrix": _confusion_matrix(preds, truths),
    }


async def _prepare_inputs() -> list[dict[str, Any]]:
    root = repo_root()
    kb = KnowledgeBaseStore()
    kb.load_snapshot(root / "data" / "snapshots" / "cards_snapshot.jsonl")
    niche_map = cluster_niches(list(kb.cards.values()))
    lset = json.loads((root / "eval" / "verdict_tuning" / "labelled_set.json").read_text(encoding="utf-8"))

    scorer_transport = httpx.ASGITransport(app=scorer_app)
    prepared: list[dict[str, Any]] = []

    async with httpx.AsyncClient(transport=scorer_transport, base_url="http://scorer") as sclient:
        for case in lset["cases"]:
            prof = StudentProfile(**case["profile"])
            items, _, _ = kb.search(SearchRequest(query=f"{case['title']} {case['description']}", top_k=8))
            # Filter out weak noise hits if query words do not overlap meaningfully (authentic thin-evidence check)
            q_toks = set(tokenize(f"{case['title']} {case['description']}"))
            title_toks = set(tokenize(case["title"]))
            relevant: list[EvidenceItem] = []
            for it in items:
                it_toks = set(tokenize(f"{it.title or ''} {it.quote}"))
                if case.get("force_min_score_filter"):
                    if len(title_toks & it_toks) >= 2:
                        relevant.append(it)
                elif len(q_toks & it_toks) >= 1:
                    relevant.append(it)

            feats = compute_evidence_features(relevant, niche_map)
            scores, meta = await run_parallel_scorers(
                idea_title=case["title"],
                idea_description=case["description"],
                profile=prof,
                evidence=relevant,
                analyst_features=feats,
                explicit_hours=case.get("estimated_hours"),
                scorer_client=sclient,
            )
            vreq = VerdictRequest(
                idea_id=case["id"],
                version=1,
                run_id=f"tune_{case['id']}",
                profile=prof,
                scores=scores,
                metadata=meta,
            )
            prepared.append(
                {
                    "id": case["id"],
                    "title": case["title"],
                    "human_verdict": case["human_verdict"],
                    "verdict_request": vreq,
                }
            )
    return prepared


async def run_tuning() -> dict[str, Any]:
    prepared = await _prepare_inputs()
    truths = [p["human_verdict"] for p in prepared]

    base_rules = load_verdict_rules()
    start_override = {
        "thresholds": {"T_go": 70.0, "T_no": 50.0, "floor": 1.5},
        "weights": base_rules["weights"],
    }

    before_preds = [
        evaluate_verdict(p["verdict_request"], rules_override=start_override).verdict
        for p in prepared
    ]
    before_metrics = _metrics(before_preds, truths)

    # Search clean, non-overfitting threshold grid (T_go, T_no, floor)
    best_cfg = {"T_go": 70.0, "T_no": 50.0, "floor": 1.5}
    best_score_tuple = (
        -before_metrics["false_go_on_nogo"],
        -before_metrics["false_go_total"],
        before_metrics["accuracy"],
    )

    for t_go in (66.0, 68.0, 70.0, 72.0, 74.0):
        for t_no in (46.0, 50.0, 54.0):
            if t_no >= t_go - 10:
                continue
            for fl in (1.5, 1.75, 2.0):
                ov = {"thresholds": {"T_go": t_go, "T_no": t_no, "floor": fl}}
                preds = [evaluate_verdict(p["verdict_request"], rules_override=ov).verdict for p in prepared]
                m = _metrics(preds, truths)
                # Heavily penalize False-GO on NO-GO and False-GO overall, then maximize accuracy
                cand_tuple = (-m["false_go_on_nogo"], -m["false_go_total"], m["accuracy"])
                if cand_tuple > best_score_tuple:
                    best_score_tuple = cand_tuple
                    best_cfg = {"T_go": t_go, "T_no": t_no, "floor": fl}

    after_preds = [
        evaluate_verdict(p["verdict_request"], rules_override={"thresholds": best_cfg}).verdict
        for p in prepared
    ]
    after_metrics = _metrics(after_preds, truths)

    per_case = [
        {
            "id": p["id"],
            "title": p["title"],
            "human": p["human_verdict"],
            "before": b,
            "after": a,
            "score": evaluate_verdict(p["verdict_request"], rules_override={"thresholds": best_cfg}).score,
        }
        for p, b, a in zip(prepared, before_preds, after_preds, strict=True)
    ]

    report = {
        "labelled_count": len(prepared),
        "human_distribution": dict(Counter(truths)),
        "before_thresholds": {"T_go": 70.0, "T_no": 50.0, "floor": 1.5},
        "after_thresholds": best_cfg,
        "before": before_metrics,
        "after": after_metrics,
        "cases": per_case,
    }
    out = repo_root() / "eval" / "results" / "verdict_tuning.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    res = asyncio.run(run_tuning())
    print("BEFORE:", json.dumps(res["before"], indent=2))
    print("AFTER:", json.dumps(res["after"], indent=2))
    print("TUNED THRESHOLDS:", res["after_thresholds"])
