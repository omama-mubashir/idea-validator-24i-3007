"""M10 Scoring Model inference: local model (when configured) -> retry once -> hosted/calibrated fallback."""

from __future__ import annotations

import json
import os
import re
from collections.abc import Awaitable, Callable
from pathlib import Path

import httpx

from shared.schemas import DimensionScore, EvidenceItem, ScoreRequest


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


def validate_model_json(
    raw_text: str,
    req: ScoreRequest,
    model_name: str,
) -> DimensionScore:
    """Strictly parse and validate model JSON output against DimensionScore schema."""
    cleaned = re.sub(r"^```json\s*|\s*```$", "", raw_text.strip(), flags=re.DOTALL)
    obj = json.loads(cleaned)
    if not isinstance(obj, dict):
        raise ValueError("Model output must be a JSON object")

    score_val = float(obj["score"])
    conf_val = float(obj["confidence"])
    if not (0.0 <= score_val <= 5.0):
        raise ValueError(f"Score {score_val} out of [0, 5]")
    if not (0.0 <= conf_val <= 1.0):
        raise ValueError(f"Confidence {conf_val} out of [0, 1]")

    raw_eids = obj.get("evidence_ids", [])
    if not isinstance(raw_eids, list):
        raise ValueError("evidence_ids must be a list")
    valid_pool = {e.evidence_id for e in req.evidence}
    eids = [str(x) for x in raw_eids if str(x) in valid_pool]

    reason = str(obj.get("reason", "")).strip()
    if not reason:
        raise ValueError("reason must be non-empty")

    return DimensionScore(
        dimension=req.dimension,
        score=round(score_val, 2),
        confidence=round(conf_val, 3),
        evidence_ids=eids,
        features=req.features,
        reason=reason,
        rubric_version=req.rubric_version,
        model=model_name,
        abstained=(len(eids) == 0),
    )


def calibrated_rubric_score(req: ScoreRequest, model_label: str = "rubric-calibrated-fallback@v1") -> DimensionScore:
    """Deterministic feature + rubric-calibrated scorer used when LLM_API_KEY / local GGUF is absent."""
    ev: list[EvidenceItem] = req.evidence
    f = req.features
    dim = req.dimension
    valid_eids = [e.evidence_id for e in ev[:4]]

    if not valid_eids:
        return DimensionScore(
            dimension=dim,
            score=0.0,
            confidence=0.0,
            evidence_ids=[],
            features=f,
            reason=f"No evidence items available for {dim}; abstaining.",
            rubric_version=req.rubric_version,
            model=model_label,
            abstained=True,
        )

    top_cites = ", ".join(valid_eids[:2])
    if dim == "demand_pain":
        n_src = int(f.get("n_sources", len(ev)))
        n_plat = int(f.get("n_platforms", len({e.source for e in ev})))
        complaints = int(f.get("complaint_count", 0))
        growth = float(f.get("trend_growth", 0.0))
        raw = 1.2 + min(2.0, n_src * 0.4) + min(1.0, n_plat * 0.35) + min(0.8, complaints * 0.25)
        if growth > 0.1:
            raw += 0.3
        sc = round(_clamp(raw, 0.5, 5.0), 1)
        conf = round(_clamp(0.45 + 0.08 * n_src + 0.06 * n_plat, 0.3, 0.92), 2)
        reason = f"Observed {n_src} sources across {n_plat} platform(s) ({complaints} pain signals) citing {top_cites}."

    elif dim == "competition":
        direct = int(f.get("direct_competitors_count", 0))
        max_sim = float(f.get("max_similarity_to_existing", 0.2))
        sat = float(f.get("niche_saturation", 0.35))
        raw = 4.6 - direct * 0.65 - max_sim * 1.4 - sat * 0.8
        sc = round(_clamp(raw, 0.5, 5.0), 1)
        conf = round(_clamp(0.55 + min(0.3, len(ev) * 0.05), 0.4, 0.88), 2)
        reason = f"Found {direct} close competitor matches (max_sim={max_sim:.2f}) in {top_cites}."

    elif dim == "differentiation":
        max_sim = float(f.get("max_similarity_to_existing", 0.2))
        has_angle = bool(f.get("has_local_or_niche_angle", False))
        gap_cnt = int(f.get("gap_count", 1))
        raw = 2.4 + (1.2 if has_angle else 0.2) + min(1.0, gap_cnt * 0.3) - max_sim * 1.5
        sc = round(_clamp(raw, 0.5, 5.0), 1)
        conf = round(_clamp(0.55 + min(0.25, len(ev) * 0.04), 0.4, 0.86), 2)
        reason = f"Gap analysis ({gap_cnt} complaints, niche_angle={has_angle}) grounded in {top_cites}."

    elif dim == "feasibility":
        ratio = float(f.get("hours_ratio", 0.75))
        overlap = float(f.get("skill_overlap_ratio", 0.5))
        comp_ok = bool(f.get("compute_compatible", True))
        if ratio <= 0.65:
            raw = 4.6
        elif ratio <= 0.85:
            raw = 4.0
        elif ratio <= 1.0:
            raw = 3.2
        elif ratio <= 1.25:
            raw = 2.0
        else:
            raw = 1.0
        raw += (overlap - 0.5) * 0.8
        if not comp_ok:
            raw -= 1.5
        sc = round(_clamp(raw, 0.0, 5.0), 1)
        conf = 0.85
        reason = f"Estimated/available hours ratio={ratio:.2f}, skill_overlap={overlap:.2f} ({top_cites})."

    elif dim == "risk":
        blocker = f.get("legal_safety_blocker")
        has_pii = bool(f.get("has_pii", False))
        deps = int(f.get("platform_dependency_count", 0))
        if blocker:
            sc = 0.5
            conf = 0.9
            reason = f"Hard risk concern ({blocker}) referenced alongside {top_cites}."
        else:
            raw = 4.6 - (1.4 if has_pii else 0.0) - deps * 0.5
            sc = round(_clamp(raw, 1.0, 5.0), 1)
            conf = 0.82
            reason = f"Low legal/platform exposure (pii={has_pii}, external_deps={deps}) verified with {top_cites}."

    else:  # learning
        matches = int(f.get("interest_match_count", 1))
        depth = int(f.get("artifact_depth", 3))
        overlap = float(f.get("skill_overlap_ratio", 0.5))
        raw = 2.5 + min(1.2, matches * 0.6) + min(1.0, depth * 0.25) + (0.3 if overlap < 0.9 else 0.0)
        sc = round(_clamp(raw, 1.0, 5.0), 1)
        conf = 0.82
        reason = f"Matches {matches} student interest(s) with artifact_depth={depth} ({top_cites})."

    return DimensionScore(
        dimension=dim,
        score=sc,
        confidence=conf,
        evidence_ids=valid_eids[:3],
        features=f,
        reason=reason,
        rubric_version=req.rubric_version,
        model=model_label,
        abstained=False,
    )


async def _call_openai_compat(
    endpoint: str,
    api_key: str,
    model_name: str,
    req: ScoreRequest,
) -> str:
    ev_text = "\n".join(f"[{e.evidence_id}] ({e.source}) {e.quote[:220]}" for e in req.evidence[:6])
    system = (
        f"Score the idea on {req.dimension} using rubric {req.rubric_version}. "
        'Reply with JSON only: {"score": 0..5, "confidence": 0..1, "evidence_ids": [...], "reason": "..."}.'
    )
    user = (
        f"IDEA: {req.idea_title} — {req.idea_description}\n"
        f"FEATURES: {json.dumps(req.features)}\n"
        f"RUBRIC:\n{req.rubric_text}\n"
        f"EVIDENCE:\n{ev_text}"
    )
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    async with httpx.AsyncClient(timeout=float(os.getenv("M10_LLM_TIMEOUT_S", "60.0"))) as client:
        r = await client.post(
            f"{endpoint.rstrip('/')}/chat/completions",
            headers=headers,
            json={
                "model": model_name,
                "temperature": 0.1,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            },
        )
        r.raise_for_status()
        return str(r.json()["choices"][0]["message"]["content"])


async def score_with_retry_and_fallback(
    req: ScoreRequest,
    *,
    primary_caller: Callable[[ScoreRequest], Awaitable[str]] | None = None,
    hosted_caller: Callable[[ScoreRequest], Awaitable[str]] | None = None,
) -> tuple[DimensionScore, bool, str | None]:
    """Call primary model, validate schema, retry once on invalid JSON, then fall back cleanly."""
    backend = os.getenv("SCORER_BACKEND", "fallback").lower()
    local_endpoint = os.getenv("M10_LOCAL_LLM_URL", "").strip()
    weights_path = os.getenv("M10_WEIGHTS_PATH", "/weights/model.gguf")
    hosted_key = os.getenv("LLM_API_KEY", "").strip()
    hosted_base = os.getenv("LLM_API_BASE", "https://api.openai.com/v1").strip()
    hosted_model = os.getenv("LLM_HOSTED_MODEL", "gpt-4o-mini").strip()

    # Determine primary caller if configured (either injected for tests or local endpoint)
    if primary_caller is None and backend == "local" and local_endpoint and Path(weights_path).exists():
        async def _local(r: ScoreRequest) -> str:
            return await _call_openai_compat(local_endpoint, "", "scorer-lora@v1", r)
        primary_caller = _local

    fallback_used = False
    fallback_reason: str | None = None

    if primary_caller is not None:
        last_err: str = ""
        for attempt in range(2):  # primary + 1 retry (Guide 6.2)
            try:
                raw = await primary_caller(req)
                ds = validate_model_json(raw, req, model_name="scorer-lora@v1")
                return ds, False, None
            except Exception as exc:
                last_err = f"attempt_{attempt + 1}: {exc}"
        fallback_used = True
        fallback_reason = f"Primary model invalid output after retry ({last_err})"

    # Hosted LLM fallback if API key exists (or injected in tests)
    if hosted_caller is not None:
        try:
            raw = await hosted_caller(req)
            ds = validate_model_json(raw, req, model_name=f"hosted:{hosted_model}")
            return ds, True, fallback_reason or "Used hosted fallback"
        except Exception as exc:
            fallback_used = True
            fallback_reason = f"Hosted fallback failed: {exc}"
    elif hosted_key:
        try:
            raw = await _call_openai_compat(hosted_base, hosted_key, hosted_model, req)
            ds = validate_model_json(raw, req, model_name=f"hosted:{hosted_model}")
            return ds, True, fallback_reason or "Hosted API fallback (no local GGUF weights)"
        except Exception as exc:
            fallback_used = True
            fallback_reason = f"Hosted API call failed: {exc}"

    # Calibrated offline fallback (used when neither local weights nor LLM_API_KEY is present)
    ds = calibrated_rubric_score(req)
    return ds, fallback_used or (backend == "local"), fallback_reason or "Offline calibrated fallback"
