"""M6 Knowledge Base (RAG) FastAPI service."""

from __future__ import annotations

import os
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from shared.config_loader import repo_root
from shared.schemas import IdeaCard, SearchRequest, SearchResponse
from shared.service_base import create_service_app
from shared.telemetry import build_trace, emit_trace

from .hybrid import KnowledgeBaseStore

store = KnowledgeBaseStore()


class IngestRequest(BaseModel):
    cards: list[IdeaCard]
    source: str = "api"


def _default_snapshot_path() -> Path:
    custom = os.getenv("KB_SNAPSHOT_PATH")
    if custom:
        return Path(custom)
    for base in (repo_root(), Path("/app"), Path.cwd()):
        cand = base / "data" / "snapshots" / "cards_snapshot.jsonl"
        if cand.is_file():
            return cand
    return repo_root() / "data" / "snapshots" / "cards_snapshot.jsonl"


@asynccontextmanager
async def _lifespan(_: Any):
    snap = _default_snapshot_path()
    if snap.is_file() and not store.cards:
        store.load_snapshot(snap)
    yield


async def _readiness() -> tuple[bool, dict[str, Any]]:
    return True, {"total_cards": len(store.cards), "total_chunks": len(store.chunks)}


app = create_service_app(service_name="kb", readiness_check=_readiness)
app.router.lifespan_context = _lifespan


@app.post("/search", response_model=SearchResponse)
async def search_kb(req: SearchRequest) -> SearchResponse:
    """Hybrid search with reranking and date/source/niche filters."""
    if not store.cards:
        snap = _default_snapshot_path()
        if snap.is_file():
            store.load_snapshot(snap)

    t0 = time.perf_counter()
    items, total_cands, latency_ms = store.search(req)
    if req.run_id:
        await emit_trace(
            build_trace(
                run_id=req.run_id,
                step_id=22,
                agent="kb",
                kind="tool_call",
                tool="search_kb",
                inp={"query": req.query, "source": req.source, "niche": req.niche},
                out={"hits": len(items), "candidates": total_cands},
                latency_ms=round((time.perf_counter() - t0) * 1000, 2),
            )
        )
    return SearchResponse(
        query=req.query,
        items=items,
        total_candidates=total_cands,
        latency_ms=latency_ms,
        cache_hit=False,
    )


@app.post("/ingest")
async def ingest_cards(req: IngestRequest) -> dict[str, Any]:
    """Deduplicate, chunk, embed, and index IdeaCards into M6 (and Qdrant if configured)."""
    res = store.ingest_cards(req.cards, source_label=req.source)
    await store.sync_qdrant(res["new_chunks"])
    return dict(res["run"])


@app.get("/cards")
async def list_cards(limit: int = 100, source: str | None = None, niche: str | None = None) -> dict[str, Any]:
    """Return stored cards for M7 Niche & Trend Analyst and debugging."""
    if not store.cards:
        snap = _default_snapshot_path()
        if snap.is_file():
            store.load_snapshot(snap)
    out = []
    for c in store.cards.values():
        if source and c.source.lower() != source.lower():
            continue
        if niche and not any(niche.lower() in t.lower() for t in c.niche_tags):
            continue
        out.append(c.model_dump())
        if len(out) >= limit:
            break
    return {"cards": out, "total": len(store.cards)}


@app.get("/stats")
async def kb_stats() -> dict[str, Any]:
    """Freshness and coverage stats for M6 and M13 drift monitoring."""
    if not store.cards:
        snap = _default_snapshot_path()
        if snap.is_file():
            store.load_snapshot(snap)
    return store.stats()
