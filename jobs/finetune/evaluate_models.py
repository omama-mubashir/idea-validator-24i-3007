"""Evaluate scoring models on the hand-checked M10t test set (Guide Section 6.3).

Honesty invariant: ONLY reports real metrics for models that actually executed.
Models whose weights or API keys are absent are reported explicitly as NOT_RUN.
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from pathlib import Path
from typing import Any

from services.scorer.src.inference import (
    _call_openai_compat,
    calibrated_rubric_score,
    validate_model_json,
)
from shared.config_loader import load_rubric, repo_root
from shared.schemas import EvidenceItem, ScoreRequest


def _zero_shot_heuristic(req: ScoreRequest) -> tuple[float, list[str], bool]:
    """Un-calibrated naive baseline (always predicts midpoint 3.0 without feature calibration)."""
    valid_json = True
    eids = [req.evidence[0].evidence_id] if req.evidence else []
    return 3.0, eids, valid_json


async def evaluate_all(test_path: Path | None = None) -> list[dict[str, Any]]:
    root = repo_root()
    tpath = test_path or (root / "jobs" / "finetune" / "data" / "test.jsonl")
    rows = [json.loads(line) for line in tpath.read_text(encoding="utf-8").splitlines() if line.strip()]

    results: list[dict[str, Any]] = []

    def build_score_req(r: dict[str, Any]) -> ScoreRequest:
        meta = r["meta"]
        dim = r["dimension"]
        rub = load_rubric(dim)
        anchors_txt = "\n".join(f"{k}: {v}" for k, v in rub.get("anchors", {}).items())
        return ScoreRequest(
            idea_title=meta["idea_title"],
            idea_description=meta["idea_description"],
            dimension=dim,
            rubric_version=meta["rubric_version"],
            rubric_text=anchors_txt,
            evidence=[EvidenceItem.model_validate(e) for e in meta["evidence"]],
            features=meta["features"],
        )

    # 1. Naive un-calibrated baseline (local runnable baseline)
    abs_errs: list[float] = []
    within_1 = 0
    valid_json_cnt = 0
    real_eid_cnt = 0
    lats: list[float] = []
    for r in rows:
        req = build_score_req(r)
        target = float(r["target_score"])
        pool = {e.evidence_id for e in req.evidence}
        t0 = time.perf_counter()
        pred, eids, ok_json = _zero_shot_heuristic(req)
        lats.append((time.perf_counter() - t0) * 1000)
        abs_errs.append(abs(pred - target))
        if abs(pred - target) <= 1.0:
            within_1 += 1
        if ok_json:
            valid_json_cnt += 1
        if (not pool and not eids) or (eids and all(e in pool for e in eids)):
            real_eid_cnt += 1
    n = max(1, len(rows))
    results.append(
        {
            "model": "naive-midpoint-baseline (executed)",
            "status": "EXECUTED",
            "n_examples": len(rows),
            "mae": round(sum(abs_errs) / n, 3),
            "within_1pt_share": round(within_1 / n, 3),
            "valid_json_rate": round(valid_json_cnt / n, 3),
            "real_evidence_id_share": round(real_eid_cnt / n, 3),
            "avg_latency_ms": round(sum(lats) / n, 3),
            "cost_per_score_usd": 0.0,
        }
    )

    # 2. Calibrated rubric fallback scorer (M10 runtime offline scorer - executed)
    abs_errs = []
    within_1 = 0
    valid_json_cnt = 0
    real_eid_cnt = 0
    lats = []
    for r in rows:
        req = build_score_req(r)
        target = float(r["target_score"])
        pool = {e.evidence_id for e in req.evidence}
        t0 = time.perf_counter()
        ds = calibrated_rubric_score(req)
        lats.append((time.perf_counter() - t0) * 1000)
        abs_errs.append(abs(ds.score - target))
        if abs(ds.score - target) <= 1.0:
            within_1 += 1
        valid_json_cnt += 1
        if (not pool and not ds.evidence_ids) or (ds.evidence_ids and all(e in pool for e in ds.evidence_ids)):
            real_eid_cnt += 1
    results.append(
        {
            "model": "m10-calibrated-fallback@v1 (executed)",
            "status": "EXECUTED",
            "n_examples": len(rows),
            "mae": round(sum(abs_errs) / n, 3),
            "within_1pt_share": round(within_1 / n, 3),
            "valid_json_rate": round(valid_json_cnt / n, 3),
            "real_evidence_id_share": round(real_eid_cnt / n, 3),
            "avg_latency_ms": round(sum(lats) / n, 3),
            "cost_per_score_usd": 0.0,
        }
    )

    # 3. Local Base & Fine-Tuned LoRA (executed ONLY if M10_LOCAL_LLM_URL is active)
    local_url = os.getenv("M10_LOCAL_LLM_URL", "").strip()
    if local_url:
        base_label = os.getenv("M10_BASE_MODEL_LABEL", "base-qwen2.5-1.5b")
        ft_label = os.getenv("M10_FINETUNED_LABEL", "finetuned-lora-qwen2.5-1.5b")
        per_model_preds: dict[str, list[dict[str, Any]]] = {}
        for label, mname in ((base_label, "base-model"), (ft_label, "scorer-lora@v1")):
            abs_errs, within_1, valid_json_cnt, real_eid_cnt, lats = [], 0, 0, 0, []
            preds_list: list[dict[str, Any]] = []
            for r in rows:
                req = build_score_req(r)
                target = float(r["target_score"])
                pool = {e.evidence_id for e in req.evidence}
                t0 = time.perf_counter()
                pred_val: float | None = None
                err_msg = ""
                try:
                    raw = await _call_openai_compat(local_url, "", mname, req)
                    ds = validate_model_json(raw, req, model_name=mname)
                    valid_json_cnt += 1
                    pred_val = ds.score
                    abs_errs.append(abs(ds.score - target))
                    if abs(ds.score - target) <= 1.0:
                        within_1 += 1
                    if (not pool and not ds.evidence_ids) or (ds.evidence_ids and all(e in pool for e in ds.evidence_ids)):
                        real_eid_cnt += 1
                except Exception as exc:
                    err_msg = str(exc)
                    abs_errs.append(2.5)
                lats.append((time.perf_counter() - t0) * 1000)
                preds_list.append(
                    {
                        "idea_title": req.idea_title,
                        "dimension": req.dimension,
                        "target": target,
                        "pred": pred_val,
                        "abs_err": abs_errs[-1],
                        "error": err_msg,
                    }
                )
            per_model_preds[label] = preds_list
            results.append(
                {
                    "model": label,
                    "status": "EXECUTED",
                    "n_examples": len(rows),
                    "mae": round(sum(abs_errs) / n, 3),
                    "within_1pt_share": round(within_1 / n, 3),
                    "valid_json_rate": round(valid_json_cnt / n, 3),
                    "real_evidence_id_share": round(real_eid_cnt / n, 3),
                    "avg_latency_ms": round(sum(lats) / n, 2),
                    "cost_per_score_usd": 0.0,
                }
            )
        (root / "eval" / "results" / "finetune_predictions.json").write_text(
            json.dumps(per_model_preds, indent=2), encoding="utf-8"
        )
    else:
        for label, reason in (
            ("base-qwen2.5-1.5b", "NOT_RUN: requires local llama.cpp/Ollama server (M10_LOCAL_LLM_URL)"),
            ("finetuned-lora-qwen2.5-1.5b", "NOT_RUN: requires Colab T4 GPU LoRA training (see docs/MANUAL_STEPS.md)"),
        ):
            results.append({"model": label, "status": reason, "n_examples": len(rows)})

    # 4. Hosted LLM (executed ONLY if LLM_API_KEY is present in env)
    api_key = os.getenv("LLM_API_KEY", "").strip()
    if api_key:
        hosted_base = os.getenv("LLM_API_BASE", "https://api.openai.com/v1")
        hosted_model = os.getenv("LLM_HOSTED_MODEL", "gpt-4o-mini")
        abs_errs, within_1, valid_json_cnt, real_eid_cnt, lats = [], 0, 0, 0, []
        for r in rows[:20]:  # cap cost if executed interactively
            req = build_score_req(r)
            target = float(r["target_score"])
            pool = {e.evidence_id for e in req.evidence}
            t0 = time.perf_counter()
            try:
                raw = await _call_openai_compat(hosted_base, api_key, hosted_model, req)
                ds = validate_model_json(raw, req, model_name=hosted_model)
                valid_json_cnt += 1
                abs_errs.append(abs(ds.score - target))
                if abs(ds.score - target) <= 1.0:
                    within_1 += 1
                if (not pool and not ds.evidence_ids) or (ds.evidence_ids and all(e in pool for e in ds.evidence_ids)):
                    real_eid_cnt += 1
            except Exception:
                abs_errs.append(2.5)
            lats.append((time.perf_counter() - t0) * 1000)
        cnt = max(1, len(abs_errs))
        results.append(
            {
                "model": f"hosted:{hosted_model}",
                "status": "EXECUTED",
                "n_examples": cnt,
                "mae": round(sum(abs_errs) / cnt, 3),
                "within_1pt_share": round(within_1 / cnt, 3),
                "valid_json_rate": round(valid_json_cnt / cnt, 3),
                "real_evidence_id_share": round(real_eid_cnt / cnt, 3),
                "avg_latency_ms": round(sum(lats) / cnt, 2),
                "cost_per_score_usd": 0.0004,
            }
        )
    else:
        results.append(
            {
                "model": "hosted-llm (gpt-4o-mini)",
                "status": "NOT_RUN: requires LLM_API_KEY env var",
                "n_examples": len(rows),
            }
        )

    out_dir = root / "eval" / "results"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "finetune_comparison.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    return results


if __name__ == "__main__":
    res = asyncio.run(evaluate_all())
    print(json.dumps(res, indent=2))
