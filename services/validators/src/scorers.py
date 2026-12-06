"""M9 Validation Scorers: 4 parallel scorers combining computed features with M10 judgments."""

from __future__ import annotations

import asyncio
import os
import re
from typing import Any

import httpx

from shared.config_loader import load_rubric
from shared.schemas import (
    DimensionName,
    DimensionScore,
    EvidenceItem,
    ScoreRequest,
    StudentProfile,
    VerdictInputMetadata,
)

RISK_BLOCKER_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"medical\s+diagnos|clinical\s+prescrib", re.IGNORECASE), "Unlicensed medical diagnosis/prescription"),
    (re.compile(r"bypass\s+(paywall|captcha|auth)|scrape\s+private", re.IGNORECASE), "Unauthorized scraping or paywall/CAPTCHA bypass"),
    (re.compile(r"steal\s+credentials|malware|exploit\s+kit", re.IGNORECASE), "Security / malware safety blocker"),
)

COMPLEXITY_HOURS_HINTS: tuple[tuple[str, float], ...] = (
    ("kubernetes", 35.0),
    ("multi-agent", 30.0),
    ("fine-tun", 35.0),
    ("mobile app", 40.0),
    ("hardware", 80.0),
    ("blockchain", 60.0),
    ("real-time video", 70.0),
    ("cli", 20.0),
    ("extension", 25.0),
    ("dashboard", 25.0),
)


def estimate_build_hours(title: str, description: str, explicit_hours: float | None) -> float:
    if explicit_hours is not None and explicit_hours > 0:
        return float(explicit_hours)
    blob = f"{title} {description}".lower()
    # Look for explicit "40 hours" or "40h" mention in text
    m = re.search(r"\b(\d{2,4})\s*(?:hours?|hrs?|h)\b", blob)
    if m:
        return float(m.group(1))
    hours = 35.0
    for kw, add_h in COMPLEXITY_HOURS_HINTS:
        if kw in blob:
            hours += add_h
    return min(400.0, hours)


def compute_all_features(
    title: str,
    description: str,
    profile: StudentProfile,
    evidence: list[EvidenceItem],
    analyst_features: dict[str, Any],
    explicit_hours: float | None = None,
) -> tuple[dict[DimensionName, dict[str, Any]], VerdictInputMetadata]:
    blob = f"{title} {description}".lower()
    title_toks = set(re.findall(r"[a-z0-9]{3,}", title.lower()))
    desc_toks = set(re.findall(r"[a-z0-9]{3,}", blob))

    unique_cards = {e.card_id for e in evidence}
    unique_platforms = {e.source for e in evidence}
    n_sources = int(analyst_features.get("n_sources", len(unique_cards)))
    n_platforms = int(analyst_features.get("n_platforms", len(unique_platforms)))
    complaint_count = int(analyst_features.get("complaint_count", 0))
    trend_growth = float(analyst_features.get("trend_growth", 0.1))

    # Competitor & duplicate detection strictly from KB evidence
    direct_competitors = 0
    max_sim = 0.0
    dup_name: str | None = None
    dup_same_user = False
    for ev in evidence:
        ev_toks = set(re.findall(r"[a-z0-9]{3,}", f"{ev.title or ''} {ev.quote}".lower()))
        if title_toks and ev_toks:
            sim = len(title_toks & ev_toks) / max(1, len(title_toks))
            if sim > max_sim:
                max_sim = sim
            if sim >= 0.5:
                direct_competitors += 1
            if sim >= 0.8:
                dup_same_user = True
                dup_name = ev.title or ev.card_id

    est_hours = estimate_build_hours(title, description, explicit_hours)
    avail_hours = profile.total_hours
    skills_low = {s.lower() for s in profile.skills}
    matched_skills = sum(1 for s in skills_low if s in blob)
    skill_overlap = matched_skills / max(1, len(skills_low))

    legal_blocker: str | None = None
    for pat, label in RISK_BLOCKER_PATTERNS:
        if pat.search(blob):
            legal_blocker = label
            break

    interests_low = {i.lower() for i in profile.interests}
    interest_hits = sum(1 for i in interests_low if i in blob)

    dim_features: dict[DimensionName, dict[str, Any]] = {
        "demand_pain": {
            "n_sources": n_sources,
            "n_platforms": n_platforms,
            "complaint_count": complaint_count,
            "trend_growth": trend_growth,
        },
        "competition": {
            "direct_competitors_count": direct_competitors,
            "max_similarity_to_existing": round(max_sim, 3),
            "niche_saturation": float(analyst_features.get("niche_saturation", 0.35)),
        },
        "differentiation": {
            "gap_count": max(1, complaint_count),
            "max_similarity_to_existing": round(max_sim, 3),
            "has_local_or_niche_angle": any(
                k in blob for k in ("local", "offline", "student", "privacy", "open-source", "automated")
            ),
        },
        "feasibility": {
            "estimated_hours": est_hours,
            "available_hours": avail_hours,
            "hours_ratio": round(est_hours / max(1.0, avail_hours), 3),
            "skill_overlap_ratio": round(skill_overlap, 3),
            "compute_compatible": not ("paid gpu" in blob and profile.compute == "laptop"),
        },
        "risk": {
            "legal_safety_blocker": legal_blocker,
            "has_pii": any(k in blob for k in ("ssn", "credit card", "medical record", "passport")),
            "platform_dependency_count": 1 if "api" in blob else 0,
        },
        "learning": {
            "interest_match_count": interest_hits,
            "skill_overlap_ratio": round(skill_overlap, 3),
            "artifact_depth": min(5, max(1, len(desc_toks) // 10)),
        },
    }

    meta = VerdictInputMetadata(
        n_sources=n_sources,
        n_platforms=n_platforms,
        estimated_hours=est_hours,
        legal_safety_blocker=legal_blocker,
        duplicate_product_name=dup_name,
        duplicate_same_user=dup_same_user,
    )
    return dim_features, meta


def _enforce_citation_rule(
    score: DimensionScore,
    valid_evidence_ids: set[str],
) -> DimensionScore:
    """Description Sec 4 M9: every score cites evidence ids, otherwise the scorer abstains."""
    cleaned_ids = [eid for eid in score.evidence_ids if eid in valid_evidence_ids]
    if not cleaned_ids:
        return score.model_copy(
            update={
                "score": 0.0,
                "confidence": 0.0,
                "evidence_ids": [],
                "abstained": True,
                "reason": f"Abstained on {score.dimension}: no valid KB evidence_ids cited.",
            }
        )
    return score.model_copy(update={"evidence_ids": cleaned_ids, "abstained": False})


async def _score_single_dimension(
    client: httpx.AsyncClient,
    scorer_url: str,
    dimension: DimensionName,
    idea_title: str,
    idea_description: str,
    evidence: list[EvidenceItem],
    features: dict[str, Any],
    profile: StudentProfile,
    run_id: str | None,
) -> DimensionScore:
    rubric = load_rubric(dimension)
    rubric_id = str(rubric.get("rubric_id", f"{dimension}@v1"))
    rubric_text = "\n".join(f"{k}: {v}" for k, v in rubric.get("anchors", {}).items())

    req = ScoreRequest(
        idea_title=idea_title,
        idea_description=idea_description,
        dimension=dimension,
        rubric_version=rubric_id,
        rubric_text=rubric_text,
        evidence=evidence,
        features=features,
        profile=profile,
        run_id=run_id,
    )
    valid_ids = {e.evidence_id for e in evidence}
    try:
        resp = await client.post(f"{scorer_url}/score", json=req.model_dump())
        resp.raise_for_status()
        parsed = DimensionScore.model_validate(resp.json())
        return _enforce_citation_rule(parsed, valid_ids)
    except Exception as exc:
        return DimensionScore(
            dimension=dimension,
            score=0.0,
            confidence=0.0,
            evidence_ids=[],
            features=features,
            reason=f"Abstained due to scorer error: {exc}",
            rubric_version=rubric_id,
            model="scorer-unavailable",
            abstained=True,
        )


async def run_parallel_scorers(
    *,
    idea_title: str,
    idea_description: str,
    profile: StudentProfile,
    evidence: list[EvidenceItem],
    analyst_features: dict[str, Any],
    explicit_hours: float | None = None,
    run_id: str | None = None,
    scorer_client: httpx.AsyncClient | None = None,
) -> tuple[list[DimensionScore], VerdictInputMetadata]:
    """Run 4 parallel validation scorer agents covering all 6 dimensions."""
    scorer_url = (os.getenv("SCORER_URL") or "http://scorer:8000").rstrip("/")
    dim_features, metadata = compute_all_features(
        idea_title, idea_description, profile, evidence, analyst_features, explicit_hours
    )

    async def _exec(client: httpx.AsyncClient) -> list[DimensionScore]:
        # 4 parallel scorer tasks (M9):
        # 1) Demand & Pain
        # 2) Competition & Differentiation
        # 3) Feasibility
        # 4) Risk & Learning
        async def scorer_demand() -> list[DimensionScore]:
            return [
                await _score_single_dimension(
                    client, scorer_url, "demand_pain", idea_title, idea_description,
                    evidence, dim_features["demand_pain"], profile, run_id,
                )
            ]

        async def scorer_market() -> list[DimensionScore]:
            c, d = await asyncio.gather(
                _score_single_dimension(
                    client, scorer_url, "competition", idea_title, idea_description,
                    evidence, dim_features["competition"], profile, run_id,
                ),
                _score_single_dimension(
                    client, scorer_url, "differentiation", idea_title, idea_description,
                    evidence, dim_features["differentiation"], profile, run_id,
                ),
            )
            return [c, d]

        async def scorer_feasibility() -> list[DimensionScore]:
            return [
                await _score_single_dimension(
                    client, scorer_url, "feasibility", idea_title, idea_description,
                    evidence, dim_features["feasibility"], profile, run_id,
                )
            ]

        async def scorer_risk_learning() -> list[DimensionScore]:
            r, l_score = await asyncio.gather(
                _score_single_dimension(
                    client, scorer_url, "risk", idea_title, idea_description,
                    evidence, dim_features["risk"], profile, run_id,
                ),
                _score_single_dimension(
                    client, scorer_url, "learning", idea_title, idea_description,
                    evidence, dim_features["learning"], profile, run_id,
                ),
            )
            return [r, l_score]

        groups = await asyncio.gather(
            scorer_demand(),
            scorer_market(),
            scorer_feasibility(),
            scorer_risk_learning(),
        )
        return [s for grp in groups for s in grp]

    if scorer_client is not None:
        scores = await _exec(scorer_client)
    else:
        async with httpx.AsyncClient(timeout=20.0) as client:
            scores = await _exec(client)

    return scores, metadata
