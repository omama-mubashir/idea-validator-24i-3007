"""M11 Deterministic Verdict Engine (Project.pdf Section 5, no LLM calls)."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from shared.config_loader import load_verdict_rules
from shared.schemas import (
    DimensionName,
    DimensionScore,
    SensitivityRun,
    StabilityType,
    VerdictRequest,
    VerdictResult,
    VerdictType,
    WhatIfProposal,
)

ALL_DIMENSIONS: tuple[DimensionName, ...] = (
    "demand_pain",
    "competition",
    "differentiation",
    "feasibility",
    "risk",
    "learning",
)

DIMENSION_ACTION_HINTS: dict[DimensionName, str] = {
    "demand_pain": "Validate pain with 3+ independent user interviews or issue threads",
    "competition": "Narrow target segment to an underserved niche with fewer incumbents",
    "differentiation": "Add a clear workflow or local-first capability incumbents lack",
    "feasibility": "Cut non-core features to fit within your available student hours",
    "risk": "Remove PII storage or third-party ToS dependencies",
    "learning": "Adopt a core architecture skill aligned with your portfolio goals",
}


def _merge_rules(base: dict[str, Any], override: dict[str, Any] | None) -> dict[str, Any]:
    merged = deepcopy(base)
    if not override:
        return merged
    for key, val in override.items():
        if isinstance(val, dict) and isinstance(merged.get(key), dict):
            merged[key].update(val)
        else:
            merged[key] = val
    return merged


def _apply_challenges(
    scores: list[DimensionScore],
    adjustments: dict[str, dict[str, float]],
    challenge_cfg: dict[str, Any],
) -> list[DimensionScore]:
    max_pen = float(challenge_cfg.get("max_score_penalty", 1.0))
    adjusted: list[DimensionScore] = []
    for item in scores:
        adj = adjustments.get(item.dimension)
        if not adj:
            adjusted.append(item.model_copy())
            continue
        raw_score_pen = float(adj.get("score_penalty", 0.0))
        score_pen = min(max_pen, max(0.0, raw_score_pen))
        conf_pen = max(0.0, float(adj.get("confidence_penalty", 0.0)))
        new_score = max(0.0, min(5.0, round(item.score - score_pen, 4)))
        new_conf = max(0.0, min(1.0, round(item.confidence - conf_pen, 4)))
        adjusted.append(
            item.model_copy(
                update={
                    "score": new_score,
                    "confidence": new_conf,
                    "reason": f"{item.reason} [Challenge penalty: -{score_pen:.1f} score, -{conf_pen:.1f} conf]".strip(),
                }
            )
        )
    return adjusted


def _compute_weighted_score(score_map: dict[str, float], weights: dict[str, float]) -> float:
    weighted_sum = sum(float(weights[d]) * float(score_map[d]) for d in ALL_DIMENSIONS)
    return weighted_sum / 5.0


def _classify_score_verdict(
    weighted_score: float,
    score_map: dict[str, float],
    thresholds: dict[str, Any],
    floor_dims: list[str],
) -> VerdictType:
    t_go = float(thresholds["T_go"])
    t_no = float(thresholds["T_no"])
    floor = float(thresholds["floor"])
    floor_breach = any(score_map[d] < floor for d in floor_dims)
    if weighted_score >= t_go and not floor_breach:
        return "GO"
    if weighted_score >= t_no:
        return "PIVOT"
    return "NO-GO"


def _perturb_weights(
    weights: dict[str, float],
    target_dim: str,
    pct_delta: float,
) -> dict[str, float]:
    new_weights = dict(weights)
    w_target = float(weights[target_dim])
    w_new_target = w_target * (1.0 + pct_delta)
    diff = w_new_target - w_target
    others = [d for d in ALL_DIMENSIONS if d != target_dim]
    other_sum = sum(float(weights[d]) for d in others)
    new_weights[target_dim] = w_new_target
    if other_sum > 0:
        for d in others:
            new_weights[d] = float(weights[d]) - diff * (float(weights[d]) / other_sum)
    return new_weights


def _run_sensitivity(
    base_verdict: VerdictType,
    score_map: dict[str, float],
    adjusted_scores: list[DimensionScore],
    weights: dict[str, float],
    thresholds: dict[str, Any],
    floor_dims: list[str],
    sens_cfg: dict[str, Any],
) -> tuple[StabilityType, dict[str, Any]]:
    pct = float(sens_cfg.get("weight_delta_pct", 0.20))
    score_delta = float(sens_cfg.get("score_delta", 1.0))

    runs: list[SensitivityRun] = []

    # 12 weight perturbation runs (+/- 20% for each of the 6 dimensions)
    for dim in ALL_DIMENSIONS:
        for sign, label in ((+pct, "+20%"), (-pct, "-20%")):
            w_mod = _perturb_weights(weights, dim, sign)
            sc = _compute_weighted_score(score_map, w_mod)
            v = _classify_score_verdict(sc, score_map, thresholds, floor_dims)
            runs.append(
                SensitivityRun(
                    perturbation=f"weight:{dim}:{label}",
                    new_score=round(sc, 2),
                    new_verdict=v,
                    flipped=(v != base_verdict),
                )
            )

    # 2 score perturbation runs (+/- 1.0 on least confident dimension)
    least_conf = min(adjusted_scores, key=lambda s: (s.confidence, s.dimension))
    lc_dim = least_conf.dimension
    for delta, label in ((+score_delta, "+1.0"), (-score_delta, "-1.0")):
        s_mod = dict(score_map)
        s_mod[lc_dim] = max(0.0, min(5.0, score_map[lc_dim] + delta))
        sc = _compute_weighted_score(s_mod, weights)
        v = _classify_score_verdict(sc, s_mod, thresholds, floor_dims)
        runs.append(
            SensitivityRun(
                perturbation=f"least_confident_score:{lc_dim}:{label}",
                new_score=round(sc, 2),
                new_verdict=v,
                flipped=(v != base_verdict),
            )
        )

    flips = [r for r in runs if r.flipped]
    stability: StabilityType = "BORDERLINE" if flips else "STABLE"
    summary = {
        "runs": len(runs),
        "flipped": len(flips),
        "least_confident_dimension": lc_dim,
        "flips_detail": [r.model_dump() for r in flips],
    }
    return stability, summary


def _find_what_would_make_go(
    verdict: VerdictType,
    stability: StabilityType,
    gates: dict[str, str],
    score_map: dict[str, float],
    adjusted_scores: list[DimensionScore],
    weights: dict[str, float],
    thresholds: dict[str, Any],
    floor_dims: list[str],
    sens_cfg: dict[str, Any],
    req: VerdictRequest,
) -> list[WhatIfProposal]:
    if verdict == "GO" and stability == "STABLE":
        return []

    proposals: list[WhatIfProposal] = []

    if gates.get("evidence") == "fail":
        proposals.append(
            WhatIfProposal(
                change="Gather at least 3 independent evidence cards across 2+ platforms",
                dimension="demand_pain",
                target_score=None,
                new_score=round(_compute_weighted_score(score_map, weights), 2),
                new_verdict="INSUFFICIENT_EVIDENCE",
                new_stability="BORDERLINE",
                delta=0.0,
            )
        )
        return proposals

    if gates.get("feasibility") == "fail" and req.metadata.estimated_hours is not None:
        gap = req.metadata.estimated_hours - req.profile.total_hours
        proposals.append(
            WhatIfProposal(
                change=f"Reduce scope by ~{gap:.0f}h so build fits within {req.profile.total_hours:.0f}h",
                dimension="feasibility",
                target_score=3.0,
                new_score=round(_compute_weighted_score(score_map, weights), 2),
                new_verdict="PIVOT",
                new_stability="BORDERLINE",
                delta=0.0,
            )
        )
        return proposals

    if gates.get("risk") == "fail":
        proposals.append(
            WhatIfProposal(
                change=f"Eliminate blocker ({req.metadata.legal_safety_blocker}) before building",
                dimension="risk",
                target_score=3.0,
                new_score=round(_compute_weighted_score(score_map, weights), 2),
                new_verdict="NO-GO",
                new_stability="STABLE",
                delta=0.0,
            )
        )
        return proposals

    if gates.get("duplicate") == "fail":
        new_map = dict(score_map)
        new_map["differentiation"] = max(3.0, score_map["differentiation"])
        sc = _compute_weighted_score(new_map, weights)
        v = _classify_score_verdict(sc, new_map, thresholds, floor_dims)
        proposals.append(
            WhatIfProposal(
                change="Raise differentiation to >= 3.0 with a clear segment/workflow wedge",
                dimension="differentiation",
                target_score=3.0,
                new_score=round(sc, 2),
                new_verdict=v,
                new_stability="STABLE",
                delta=round(3.0 - score_map["differentiation"], 2),
            )
        )
        return proposals

    # Try single-dimension improvements in 0.5 increments to find smallest change -> STABLE GO (or GO)
    candidates: list[tuple[int, float, WhatIfProposal]] = []
    for dim in ALL_DIMENSIONS:
        cur = score_map[dim]
        step = 0.5
        cand_val = min(5.0, round((int(cur * 2) + 1) * step, 2))
        while cand_val <= 5.0 + 1e-9:
            trial = dict(score_map)
            trial[dim] = cand_val
            sc = _compute_weighted_score(trial, weights)
            v = _classify_score_verdict(sc, trial, thresholds, floor_dims)
            if v == "GO":
                trial_scores = [
                    s.model_copy(update={"score": cand_val}) if s.dimension == dim else s
                    for s in adjusted_scores
                ]
                stab, _ = _run_sensitivity(
                    v, trial, trial_scores, weights, thresholds, floor_dims, sens_cfg
                )
                delta = round(cand_val - cur, 2)
                # Prefer STABLE GO over BORDERLINE GO, then smallest delta, then highest weight
                priority = 0 if stab == "STABLE" else 1
                if stab == "STABLE" or verdict != "GO":
                    candidates.append(
                        (
                            priority,
                            delta,
                            WhatIfProposal(
                                change=f"Raise {dim} from {cur:.1f} to {cand_val:.1f} ({DIMENSION_ACTION_HINTS[dim]})",
                                dimension=dim,
                                target_score=cand_val,
                                new_score=round(sc, 2),
                                new_verdict="GO",
                                new_stability=stab,
                                delta=delta,
                            ),
                        )
                    )
                    if stab == "STABLE":
                        break
            cand_val = round(cand_val + step, 2)

    candidates.sort(key=lambda item: (item[0], item[1], -float(weights[item[2].dimension or "demand_pain"])))
    return [c[2] for c in candidates[:3]]


def evaluate_verdict(req: VerdictRequest, rules_override: dict[str, Any] | None = None) -> VerdictResult:
    """Pure deterministic M11 decision flow (Project.pdf Figure 4 + Section 5)."""
    base_rules = load_verdict_rules()
    rules = _merge_rules(base_rules, req.config_override)
    rules = _merge_rules(rules, rules_override)

    thresholds = rules["thresholds"]
    gates_cfg = rules["gates"]
    conf_cfg = rules["confidence"]
    challenge_cfg = rules["challenge"]
    sens_cfg = rules["sensitivity"]
    floor_dims: list[str] = list(rules.get("floor_dimensions", ALL_DIMENSIONS[:5]))

    goal_weights: dict[str, float] = {
        k: float(v) for k, v in rules["weights"][req.profile.goal].items()
    }

    adjusted_scores = _apply_challenges(
        req.scores, req.metadata.challenge_adjustments, challenge_cfg
    )

    score_by_dim = {s.dimension: s for s in adjusted_scores}
    missing_dims = [d for d in ALL_DIMENSIONS if d not in score_by_dim]
    abstained_dims = [s.dimension for s in adjusted_scores if s.abstained]

    score_map: dict[str, float] = {
        d: float(score_by_dim[d].score) if d in score_by_dim else 0.0 for d in ALL_DIMENSIONS
    }

    n_sources = req.metadata.n_sources
    n_platforms = req.metadata.n_platforms
    if n_sources == 0 and adjusted_scores:
        unique_ev = {eid for s in adjusted_scores for eid in s.evidence_ids}
        n_sources = len(unique_ev)

    mean_conf = (
        sum(s.confidence for s in adjusted_scores) / len(adjusted_scores)
        if adjusted_scores
        else 0.0
    )
    overall_conf = round(
        float(conf_cfg["weight_mean_dim"]) * mean_conf
        + float(conf_cfg["weight_sources"])
        * min(1.0, float(n_sources) / float(conf_cfg["sources_cap"])),
        4,
    )
    weighted_score = round(_compute_weighted_score(score_map, goal_weights), 2)
    weakest_dim = min(ALL_DIMENSIONS, key=lambda d: (score_map[d], -goal_weights[d]))

    gates: dict[str, str] = {
        "evidence": "pass",
        "feasibility": "pass",
        "risk": "pass",
        "duplicate": "pass",
    }
    gate_details: dict[str, str] = {}
    insufficient_reasons: list[str] = []

    # Gate 1: Evidence
    if missing_dims or abstained_dims:
        gates["evidence"] = "fail"
        reason = f"Missing/abstained dimensions: {', '.join(missing_dims + abstained_dims)}"
        gate_details["evidence"] = reason
        insufficient_reasons.append(reason)
    elif n_sources < int(gates_cfg["min_sources"]) or n_platforms < int(
        gates_cfg["min_platforms"]
    ):
        gates["evidence"] = "fail"
        reason = (
            f"Need >= {gates_cfg['min_sources']} independent sources on >= "
            f"{gates_cfg['min_platforms']} platforms (found {n_sources} sources on {n_platforms} platforms)."
        )
        gate_details["evidence"] = reason
        insufficient_reasons.append(reason)

    # Gate 2: Feasibility (hours fit)
    est_hours = req.metadata.estimated_hours
    max_hours = req.profile.total_hours * float(gates_cfg["feasibility_margin_factor"])
    if est_hours is not None and est_hours > max_hours:
        gates["feasibility"] = "fail"
        gap = est_hours - max_hours
        gate_details["feasibility"] = (
            f"Estimated {est_hours:.0f}h exceeds student capacity {max_hours:.0f}h (gap: {gap:.0f}h)."
        )

    # Gate 3: Risk (legal or safety blocker)
    if req.metadata.legal_safety_blocker:
        gates["risk"] = "fail"
        gate_details["risk"] = f"Blocker: {req.metadata.legal_safety_blocker}"

    # Gate 4: Duplicate (same-user clone unless differentiation >= 3)
    if req.metadata.duplicate_same_user and score_map["differentiation"] < float(
        gates_cfg["duplicate_diff_override"]
    ):
        gates["duplicate"] = "fail"
        prod = req.metadata.duplicate_product_name or "existing product"
        gate_details["duplicate"] = (
            f"Clone of '{prod}' for same target user (differentiation {score_map['differentiation']:.1f} < 3.0)."
        )

    versions = {
        "engine": str(rules.get("version", "m11@v1")),
        "rubrics": str(rules.get("rubric_bundle_version", "r1")),
        "profile_weights": str(rules.get("weights_version", "w1")),
    }

    # Check gates in exact Figure 4 order
    verdict: VerdictType
    stability: StabilityType = "STABLE"
    sensitivity_info: dict[str, Any] = {"runs": 0, "flipped": 0, "flips_detail": []}

    if gates["evidence"] == "fail":
        verdict = "INSUFFICIENT_EVIDENCE"
        stability = "BORDERLINE"
    elif gates["feasibility"] == "fail" or gates["risk"] == "fail" or gates["duplicate"] == "fail":
        verdict = "NO-GO"
        stability = "STABLE"
    elif overall_conf < float(conf_cfg["min_confidence"]):
        verdict = "INSUFFICIENT_EVIDENCE"
        stability = "BORDERLINE"
        insufficient_reasons.append(
            f"Overall confidence {overall_conf:.2f} < {float(conf_cfg['min_confidence']):.2f}."
        )
    else:
        verdict = _classify_score_verdict(weighted_score, score_map, thresholds, floor_dims)
        stability, sensitivity_info = _run_sensitivity(
            verdict,
            score_map,
            adjusted_scores,
            goal_weights,
            thresholds,
            floor_dims,
            sens_cfg,
        )

    what_if = _find_what_would_make_go(
        verdict,
        stability,
        gates,
        score_map,
        adjusted_scores,
        goal_weights,
        thresholds,
        floor_dims,
        sens_cfg,
        req,
    )

    return VerdictResult(
        idea_id=req.idea_id,
        version=req.version,
        run_id=req.run_id,
        verdict=verdict,
        stability=stability,
        score=weighted_score,
        confidence=round(overall_conf, 4),
        gates=gates,
        gate_details=gate_details,
        weights=goal_weights,
        thresholds={k: float(v) for k, v in thresholds.items()},
        scores=adjusted_scores,
        weakest_dimension=weakest_dim,
        what_would_make_go=what_if,
        sensitivity=sensitivity_info,
        versions=versions,
        insufficient_reasons=insufficient_reasons,
    )


def apply_what_if(
    verdict_req: VerdictRequest,
    dimension: DimensionName | None = None,
    new_score: float | None = None,
    apply_best: bool = True,
) -> VerdictResult:
    """Apply a specific change (or best what-would-make-GO change) to produce version + 1."""
    current = evaluate_verdict(verdict_req)
    target_dim = dimension
    target_val = new_score

    if (target_dim is None or target_val is None) and apply_best and current.what_would_make_go:
        best = current.what_would_make_go[0]
        target_dim = best.dimension
        target_val = best.target_score

    updated_scores = []
    for s in verdict_req.scores:
        if target_dim is not None and target_val is not None and s.dimension == target_dim:
            updated_scores.append(
                s.model_copy(
                    update={
                        "score": max(0.0, min(5.0, float(target_val))),
                        "reason": f"{s.reason} [What-if applied: {target_dim}={target_val}]".strip(),
                    }
                )
            )
        else:
            updated_scores.append(s.model_copy())

    next_req = verdict_req.model_copy(
        update={"version": verdict_req.version + 1, "scores": updated_scores}
    )
    return evaluate_verdict(next_req)
