"""M3 Orchestrator FastAPI service."""

from __future__ import annotations

import asyncio
import json
import os
from typing import Any

import httpx
from fastapi import HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from shared.schemas import StudentProfile
from shared.service_base import create_service_app

from .workflows import OrchestratorEngine

engine = OrchestratorEngine()


class DiscoverPayload(BaseModel):
    user_id: str
    profile: StudentProfile
    niche_wish: str = ""
    deep_search: bool = False
    max_ideas: int = Field(default=3, ge=1, le=5)


class ValidatePayload(BaseModel):
    user_id: str
    profile: StudentProfile
    title: str
    description: str
    deep_search: bool = False
    estimated_hours: float | None = None


class AnswerPayload(BaseModel):
    answers: dict[str, Any] = Field(default_factory=dict)


class ApprovePayload(BaseModel):
    approved: bool


class ChallengePayload(BaseModel):
    user_id: str | None = None
    dimension: str
    claim_text: str
    evidence_ids: list[str] = Field(default_factory=list)


class WhatIfPayload(BaseModel):
    user_id: str | None = None
    dimension: str | None = None
    new_score: float | None = None
    apply_best: bool = True


async def _readiness() -> tuple[bool, dict[str, Any]]:
    verdict_url = (os.getenv("VERDICT_URL") or "http://verdict:8000").rstrip("/")
    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            r = await client.get(f"{verdict_url}/health")
            return r.status_code == 200, {"verdict_status": r.status_code}
    except Exception as exc:
        return True, {"verdict_reachable": False, "note": str(exc)}


app = create_service_app(service_name="orchestrator", readiness_check=_readiness)


@app.post("/validate")
async def start_validate(req: ValidatePayload) -> dict[str, Any]:
    return await engine.start_validate(
        user_id=req.user_id,
        profile=req.profile,
        title=req.title,
        description=req.description,
        deep_search=req.deep_search,
        estimated_hours=req.estimated_hours,
    )


@app.post("/discover")
async def start_discover(req: DiscoverPayload) -> dict[str, Any]:
    return await engine.run_discover(
        user_id=req.user_id,
        profile=req.profile,
        niche_wish=req.niche_wish,
        max_ideas=req.max_ideas,
    )


@app.get("/runs/{run_id}")
async def get_run(run_id: str) -> dict[str, Any]:
    state = engine.runs.get(run_id)
    if not state:
        raise HTTPException(status_code=404, detail="Run not found")
    return state.to_public()


@app.get("/runs/{run_id}/events")
async def stream_events(run_id: str) -> StreamingResponse:
    state = engine.runs.get(run_id)
    if not state:
        raise HTTPException(status_code=404, detail="Run not found")

    async def gen():
        sent = 0
        for _ in range(60):
            while sent < len(state.events):
                ev = state.events[sent]
                payload = {**ev, "run": state.to_public() if ev.get("done") else None}
                yield f"data: {json.dumps(payload)}\n\n"
                sent += 1
                if ev.get("done"):
                    return
            if state.status in {"completed", "blocked", "failed", "awaiting_approval", "awaiting_clarification"}:
                yield f"data: {json.dumps({'done': True, 'run': state.to_public()})}\n\n"
                return
            await asyncio.sleep(0.25)

    return StreamingResponse(gen(), media_type="text/event-stream")


@app.post("/runs/{run_id}/approve")
async def approve_run(run_id: str, req: ApprovePayload) -> dict[str, Any]:
    try:
        return await engine.approve_run(run_id, req.approved)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/runs/{run_id}/answer")
async def answer_run(run_id: str, req: AnswerPayload) -> dict[str, Any]:
    try:
        return await engine.answer_clarification(run_id, req.answers)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/ideas/{idea_id}/challenge")
async def challenge(idea_id: str, req: ChallengePayload) -> dict[str, Any]:
    try:
        return await engine.challenge_idea(
            idea_id=idea_id,
            dimension=req.dimension,
            claim_text=req.claim_text,
            evidence_ids=req.evidence_ids,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/ideas/{idea_id}/whatif")
async def whatif(idea_id: str, req: WhatIfPayload) -> dict[str, Any]:
    try:
        return await engine.whatif_idea(
            idea_id=idea_id,
            dimension=req.dimension,
            new_score=req.new_score,
            apply_best=req.apply_best,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
