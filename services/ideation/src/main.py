"""M8 Idea Generator Agents FastAPI service (Ideator, Gap Analyst, Skeptic)."""

from __future__ import annotations

import os
import time
from typing import Any

import httpx
from pydantic import BaseModel, Field

from shared.schemas import EvidenceItem, SearchRequest, StudentProfile
from shared.service_base import create_service_app
from shared.telemetry import build_trace, emit_trace

from .agents import build_skeptic_objections, propose_ideas


class IdeateRequest(BaseModel):
    profile: StudentProfile
    niches: list[dict[str, Any]] = Field(default_factory=list)
    evidence: list[EvidenceItem] = Field(default_factory=list)
    niche_wish: str = ""
    max_ideas: int = 3
    round_num: int = 1
    run_id: str | None = None


class GapAnalyzeRequest(BaseModel):
    ideas: list[dict[str, Any]]
    run_id: str | None = None


class SkepticRequest(BaseModel):
    idea_title: str
    idea_description: str
    profile: StudentProfile
    evidence: list[EvidenceItem] = Field(default_factory=list)
    estimated_hours: float | None = None
    target_dimension: str | None = None
    run_id: str | None = None


async def _readiness() -> tuple[bool, dict[str, Any]]:
    return True, {"agents": ["ideator", "gap_analyst", "skeptic"]}


app = create_service_app(service_name="ideation", readiness_check=_readiness)


@app.post("/ideate")
async def ideate(req: IdeateRequest) -> dict[str, Any]:
    t0 = time.perf_counter()
    ideas, meta = await propose_ideas(
        profile=req.profile,
        niches=req.niches,
        evidence=req.evidence,
        niche_wish=req.niche_wish,
        max_ideas=req.max_ideas,
        round_num=req.round_num,
    )
    if req.run_id:
        await emit_trace(
            build_trace(
                run_id=req.run_id,
                step_id=30 + req.round_num,
                agent="ideator",
                kind="llm_call",
                tool="propose_ideas",
                inp={"niche_wish": req.niche_wish, "round": req.round_num},
                out={"proposed": len(ideas)},
                tokens_in=meta["tokens_in"],
                tokens_out=meta["tokens_out"],
                cost_usd=meta["cost_usd"],
                model=meta["model"],
                latency_ms=round((time.perf_counter() - t0) * 1000, 2),
            )
        )
    return {"ideas": ideas, "meta": meta}


@app.post("/gaps")
async def analyze_gaps(req: GapAnalyzeRequest) -> dict[str, Any]:
    """Gap Analyst: enrich candidate ideas with complaint/missing-feature evidence from M6."""
    t0 = time.perf_counter()
    kb_url = (os.getenv("KB_URL") or "http://kb:8000").rstrip("/")
    enriched: list[dict[str, Any]] = []
    async with httpx.AsyncClient(timeout=10.0) as client:
        for idea in req.ideas:
            ev_ids = list(idea.get("evidence_ids", []))
            gaps = list(idea.get("gaps", []))
            try:
                sr = SearchRequest(query=f"{idea.get('title', '')} problem complaint missing", top_k=4)
                r = await client.post(f"{kb_url}/search", json=sr.model_dump())
                if r.status_code == 200:
                    for item in r.json().get("items", []):
                        if item["evidence_id"] not in ev_ids:
                            ev_ids.append(item["evidence_id"])
                        gaps.append(item["quote"][:140])
            except Exception:
                pass
            enriched.append({**idea, "evidence_ids": ev_ids[:6], "gaps": gaps[:4]})

    if req.run_id:
        await emit_trace(
            build_trace(
                run_id=req.run_id,
                step_id=35,
                agent="gap_analyst",
                kind="tool_call",
                tool="analyze_gaps",
                inp={"ideas": len(req.ideas)},
                out={"enriched": len(enriched)},
                latency_ms=round((time.perf_counter() - t0) * 1000, 2),
            )
        )
    return {"ideas": enriched}


@app.post("/skeptic")
async def skeptic_review(req: SkepticRequest) -> dict[str, Any]:
    """Skeptic: produce evidence-backed objections against an idea."""
    t0 = time.perf_counter()
    objections = build_skeptic_objections(
        idea_title=req.idea_title,
        idea_description=req.idea_description,
        evidence=req.evidence,
        profile=req.profile,
        estimated_hours=req.estimated_hours,
        target_dimension=req.target_dimension,
    )
    if req.run_id:
        await emit_trace(
            build_trace(
                run_id=req.run_id,
                step_id=38,
                agent="skeptic",
                kind="llm_call",
                tool="build_skeptic_objections",
                inp={"idea": req.idea_title, "target_dimension": req.target_dimension},
                out={"objections": len(objections)},
                latency_ms=round((time.perf_counter() - t0) * 1000, 2),
            )
        )
    return {"objections": objections}
