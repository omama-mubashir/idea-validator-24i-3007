"""FastAPI routes layer for M2 Profile, Session & Cache."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from shared.schemas import StudentProfile, VerdictResult

from .services import ProfileService


class AuthPayload(BaseModel):
    email: str
    password: str = Field(min_length=4)


class SaveVerdictPayload(BaseModel):
    user_id: str
    idea_id: str | None = None
    title: str
    text: str
    source: str = "own"
    verdict: VerdictResult


class CacheLookupPayload(BaseModel):
    idea_text: str
    profile: StudentProfile
    rubric_version: str = "r1"
    weights_version: str = "w1"


class CacheStorePayload(CacheLookupPayload):
    verdict: VerdictResult


class ApprovalPayload(BaseModel):
    run_id: str
    action: str
    decision: str


class TraceIndexPayload(BaseModel):
    run_id: str
    cost: float
    latency_ms: float
    status: str


def build_router(svc: ProfileService) -> APIRouter:
    router = APIRouter()

    @router.post("/auth/register")
    async def register(payload: AuthPayload) -> dict[str, Any]:
        try:
            return svc.register(payload.email, payload.password)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @router.post("/auth/login")
    async def login(payload: AuthPayload) -> dict[str, Any]:
        try:
            return svc.login(payload.email, payload.password)
        except PermissionError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc

    @router.get("/profiles/{user_id}", response_model=StudentProfile)
    async def get_profile(user_id: str) -> StudentProfile:
        try:
            return svc.get_profile(user_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @router.put("/profiles/{user_id}", response_model=StudentProfile)
    async def put_profile(user_id: str, profile: StudentProfile) -> StudentProfile:
        return svc.update_profile(user_id, profile)

    @router.post("/cache/verdict/lookup")
    async def cache_lookup(payload: CacheLookupPayload) -> dict[str, Any]:
        hit, key = svc.get_cached_verdict(
            payload.idea_text,
            payload.profile,
            payload.rubric_version,
            payload.weights_version,
        )
        return {"cache_hit": hit is not None, "cache_key": key, "verdict": hit}

    @router.post("/cache/verdict/store")
    async def cache_store(payload: CacheStorePayload) -> dict[str, Any]:
        key = svc.set_cached_verdict(
            payload.idea_text,
            payload.profile,
            payload.verdict,
            payload.rubric_version,
            payload.weights_version,
        )
        return {"stored": True, "cache_key": key}

    @router.post("/ideas/verdicts")
    async def save_verdict(payload: SaveVerdictPayload) -> dict[str, Any]:
        return svc.save_idea_verdict(
            user_id=payload.user_id,
            idea_id=payload.idea_id,
            title=payload.title,
            text=payload.text,
            source=payload.source,
            verdict=payload.verdict,
        )

    @router.get("/users/{user_id}/ideas")
    async def list_ideas(user_id: str) -> dict[str, Any]:
        return {"ideas": svc.list_ideas(user_id)}

    @router.get("/ideas/{idea_id}/versions")
    async def get_versions(idea_id: str) -> dict[str, Any]:
        versions = svc.get_idea_versions(idea_id)
        if not versions:
            raise HTTPException(status_code=404, detail="Idea not found")
        return {"idea_id": idea_id, "versions": versions}

    @router.get("/compare")
    async def compare(left: str, right: str) -> dict[str, Any]:
        try:
            return svc.compare_ideas(left, right)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @router.post("/approvals")
    async def record_approval(payload: ApprovalPayload) -> dict[str, str]:
        svc.db.save_approval(payload.run_id, payload.action, payload.decision)
        return {"status": "recorded"}

    @router.post("/traces/index")
    async def upsert_trace(payload: TraceIndexPayload) -> dict[str, str]:
        svc.db.upsert_trace_index(payload.run_id, payload.cost, payload.latency_ms, payload.status)
        return {"status": "indexed"}

    return router
