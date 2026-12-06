"""M4 Scout Agents FastAPI service (on-demand scouting via M5)."""

from __future__ import annotations

import os
import time
from typing import Any

import httpx
from pydantic import BaseModel, Field

from shared.schemas import IdeaCard
from shared.service_base import create_service_app
from shared.telemetry import build_trace, emit_trace

from .sources import (
    M5Client,
    scout_devto,
    scout_github,
    scout_hackernews,
    scout_yc_directory,
)


class ScoutRequest(BaseModel):
    query: str = "developer tools"
    sources: list[str] = Field(default_factory=lambda: ["hackernews", "github", "devto"])
    max_per_source: int = Field(default=20, ge=1, le=100)
    run_id: str | None = None


class ScoutResponse(BaseModel):
    query: str
    cards: list[IdeaCard]
    errors: list[str] = Field(default_factory=list)
    counts_by_source: dict[str, int] = Field(default_factory=dict)


async def _readiness() -> tuple[bool, dict[str, Any]]:
    tools_url = os.getenv("TOOLS_URL", "http://tools:8000").rstrip("/")
    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            r = await client.get(f"{tools_url}/health")
            return r.status_code == 200, {"tools_status": r.status_code}
    except Exception as exc:
        return True, {"tools_reachable": False, "note": str(exc)}


app = create_service_app(service_name="scouts", readiness_check=_readiness)


@app.post("/scout", response_model=ScoutResponse)
async def run_scout(req: ScoutRequest) -> ScoutResponse:
    """On-demand multi-source scouting strictly through M5 Tool Layer."""
    t0 = time.perf_counter()
    m5 = M5Client()
    all_cards: list[IdeaCard] = []
    all_errors: list[str] = []
    counts: dict[str, int] = {}

    for src in req.sources:
        if src == "hackernews":
            c, e = await scout_hackernews(
                m5, query=req.query, pages=1, hits_per_page=req.max_per_source, run_id=req.run_id
            )
        elif src == "github":
            c, e = await scout_github(
                m5, query=req.query, pages=1, per_page=req.max_per_source, run_id=req.run_id
            )
        elif src == "devto":
            c, e = await scout_devto(
                m5, pages=1, per_page=req.max_per_source, run_id=req.run_id
            )
        elif src == "yc":
            c, e = await scout_yc_directory(m5, limit=req.max_per_source, run_id=req.run_id)
        else:
            c, e = [], [f"Unknown source '{src}'"]

        all_cards.extend(c)
        all_errors.extend(e)
        counts[src] = len(c)

    if req.run_id:
        await emit_trace(
            build_trace(
                run_id=req.run_id,
                step_id=21,
                agent="scouts",
                kind="tool_call",
                tool="scout",
                inp={"query": req.query, "sources": req.sources},
                out={"cards": len(all_cards), "errors": len(all_errors)},
                latency_ms=round((time.perf_counter() - t0) * 1000, 2),
            )
        )

    return ScoutResponse(
        query=req.query,
        cards=all_cards,
        errors=all_errors,
        counts_by_source=counts,
    )
