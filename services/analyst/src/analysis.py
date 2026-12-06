"""M7 Niche & Trend Analyst: clusters cards into niches, computes monthly time series & gaps."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Any

import numpy as np

from shared.schemas import EvidenceItem, IdeaCard

PAIN_INDICATORS = (
    "slow",
    "manual",
    "broken",
    "hard",
    "complex",
    "expensive",
    "missing",
    "lack",
    "struggle",
    "pain",
    "issue",
    "problem",
    "difficult",
    "tired",
    "wish",
    "need",
)


def cluster_niches(cards: list[IdeaCard]) -> dict[str, Any]:
    """Cluster cards into named niches, compute monthly time series, trend slope, and gaps."""
    by_niche: dict[str, list[IdeaCard]] = defaultdict(list)
    for card in cards:
        tags = card.niche_tags or ["general_software"]
        for tag in tags[:2]:
            by_niche[tag].append(card)

    niches_out: list[dict[str, Any]] = []
    for niche_name, n_cards in sorted(by_niche.items(), key=lambda x: len(x[1]), reverse=True):
        if len(n_cards) < 2 and len(by_niche) > 8:
            continue
        monthly_counts: Counter[str] = Counter()
        monthly_launches: Counter[str] = Counter()
        sources: Counter[str] = Counter()
        gap_candidates: list[dict[str, Any]] = []

        for c in n_cards:
            ym = (c.published_at or "2026-01")[:7]
            if re.match(r"^\d{4}-\d{2}$", ym):
                monthly_counts[ym] += 1
                if c.stage in {"launched", "seed"}:
                    monthly_launches[ym] += 1
            sources[c.source] += 1
            lower_txt = f"{c.problem} {c.summary}".lower()
            if any(p in lower_txt for p in PAIN_INDICATORS):
                gap_candidates.append(
                    {
                        "card_id": c.id,
                        "evidence_id": f"{c.id}#c0",
                        "gap_summary": (c.problem or c.summary)[:180],
                        "source": c.source,
                        "url": c.url,
                    }
                )

        sorted_months = sorted(monthly_counts.keys())[-12:]
        series = [
            {
                "month": m,
                "mentions": monthly_counts[m],
                "launches": monthly_launches[m],
            }
            for m in sorted_months
        ]

        # Compute linear trend slope across monthly counts
        if len(series) >= 3:
            ys = np.array([s["mentions"] for s in series], dtype=np.float64)
            xs = np.arange(len(ys), dtype=np.float64)
            slope = float(np.polyfit(xs, ys, 1)[0])
            mean_y = max(1.0, float(np.mean(ys)))
            rel_slope = slope / mean_y
        else:
            rel_slope = 0.05

        if rel_slope > 0.08:
            status = "rising"
        elif rel_slope < -0.08 or len(n_cards) > 450:
            status = "saturated" if len(n_cards) > 450 else "flat"
        else:
            status = "flat"

        niches_out.append(
            {
                "id": niche_name,
                "name": niche_name.replace("_", " ").title(),
                "size": len(n_cards),
                "trend_slope": round(rel_slope, 4),
                "status": status,
                "sources": dict(sources),
                "monthly_series": series,
                "gaps": gap_candidates[:8],
            }
        )

    return {"niches": niches_out[:20], "total_cards_analyzed": len(cards)}


def compute_evidence_features(
    evidence: list[EvidenceItem],
    niche_data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute quantitative features from retrieved KB evidence for M9 Scorers & M11."""
    unique_cards = {e.card_id for e in evidence}
    unique_platforms = {e.source for e in evidence}
    complaint_count = sum(
        1 for e in evidence if any(p in e.quote.lower() for p in PAIN_INDICATORS)
    )
    niche_counts: Counter[str] = Counter(e.niche for e in evidence if e.niche)
    top_niche = niche_counts.most_common(1)[0][0] if niche_counts else None

    trend_growth = 0.12
    niche_saturation = 0.35
    if niche_data and top_niche:
        for n in niche_data.get("niches", []):
            if n["id"] == top_niche:
                trend_growth = float(n.get("trend_slope", 0.12))
                niche_saturation = min(1.0, float(n.get("size", 50)) / 500.0)
                break

    return {
        "n_sources": len(unique_cards),
        "n_platforms": len(unique_platforms),
        "platforms": sorted(unique_platforms),
        "complaint_count": complaint_count,
        "trend_growth": round(trend_growth, 4),
        "niche_saturation": round(niche_saturation, 4),
        "top_niche": top_niche,
    }
