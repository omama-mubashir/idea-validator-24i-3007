"""M7 Niche & Trend Analyst FastAPI service."""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

import httpx
from pydantic import BaseModel, Field

from shared.config_loader import repo_root
from shared.schemas import EvidenceItem, IdeaCard
from shared.service_base import create_service_app
from shared.telemetry import build_trace, emit_trace

from .analysis import cluster_niches, compute_evidence_features


class AnalyzeRequest(BaseModel):
    interests: list[str] = Field(default_factory=list)
    niche_wish: str | None = None
    run_id: str | None = None


class FeaturesRequest(BaseModel):
    evidence: list[EvidenceItem]
    run_id: str | None = None


_cached_niche_map: dict[str, Any] | None = None


async def _load_cards() -> list[IdeaCard]:
    kb_url = (os.getenv("KB_URL") or "http://kb:8000").rstrip("/")
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            r = await client.get(f"{kb_url}/cards", params={"limit": 2500})
            if r.status_code == 200:
                return [IdeaCard.model_validate(c) for c in r.json().get("cards", [])]
    except Exception:
        pass

    # Fallback to committed snapshot
    for base in (repo_root(), Path("/app"), Path.cwd()):
        snap = base / "data" / "snapshots" / "cards_snapshot.jsonl"
        if snap.is_file():
            cards = []
            with snap.open("r", encoding="utf-8") as fh:
                for line in fh:
                    if line.strip():
                        cards.append(IdeaCard.model_validate_json(line))
            return cards
    return []


async def _readiness() -> tuple[bool, dict[str, Any]]:
    return True, {"cached_niches": len(_cached_niche_map.get("niches", [])) if _cached_niche_map else 0}


app = create_service_app(service_name="analyst", readiness_check=_readiness)


@app.get("/niches")
async def get_niches(refresh: bool = False) -> dict[str, Any]:
    global _cached_niche_map
    if _cached_niche_map is None or refresh:
        cards = await _load_cards()
        _cached_niche_map = cluster_niches(cards)
    return _cached_niche_map


@app.post("/analyze")
async def analyze_for_student(req: AnalyzeRequest) -> dict[str, Any]:
    """Select fitting rising/flat niches and gaps for M8 Ideation & Discover."""
    t0 = time.perf_counter()
    niche_map = await get_niches()
    niches = niche_map.get("niches", [])
    wish_low = (req.niche_wish or "").lower().strip()
    interests_low = {i.lower() for i in req.interests}

    scored: list[tuple[float, dict[str, Any]]] = []
    for n in niches:
        score = 0.0
        n_id = n["id"].lower()
        n_name = n["name"].lower()
        if wish_low and (wish_low in n_id or wish_low in n_name or any(w in n_name for w in wish_low.split())):
            score += 5.0
        if any(i in n_id or i in n_name for i in interests_low):
            score += 3.0
        if n["status"] == "rising":
            score += 2.0
        elif n["status"] == "flat":
            score += 1.0
        score += min(2.0, len(n.get("gaps", [])) * 0.25)
        scored.append((score, n))

    scored.sort(key=lambda x: x[0], reverse=True)
    selected = [s[1] for s in scored[:5]]
    if req.run_id:
        await emit_trace(
            build_trace(
                run_id=req.run_id,
                step_id=12,
                agent="niche_analyst",
                kind="tool_call",
                tool="analyze_niches",
                inp={"niche_wish": req.niche_wish, "interests": req.interests},
                out={"selected_niches": [s["id"] for s in selected]},
                latency_ms=round((time.perf_counter() - t0) * 1000, 2),
            )
        )
    return {"niches": selected, "total_cards_analyzed": niche_map.get("total_cards_analyzed", 0)}


@app.post("/features")
async def extract_features(req: FeaturesRequest) -> dict[str, Any]:
    """Compute quantitative features from evidence items for Validate Step 4."""
    niche_map = await get_niches()
    return compute_evidence_features(req.evidence, niche_map)
