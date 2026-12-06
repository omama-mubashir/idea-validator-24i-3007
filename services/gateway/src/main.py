"""M1 API Gateway — the sole public entrance (Guide Section 3 + Figure 1)."""

from __future__ import annotations

import os
import time
from collections import defaultdict, deque
from typing import Any

import httpx
import jwt
from fastapi import Depends, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from shared.schemas import StudentProfile
from shared.service_base import create_service_app


def _url(env_name: str, default: str) -> str:
    return (os.getenv(env_name) or default).rstrip("/")


JWT_SECRET = os.getenv("JWT_SECRET", "dev_secret_change_me_at_least_32_bytes_long")


class SlidingWindowRateLimiter:
    """In-memory per-key sliding-window rate limiter."""

    def __init__(self, max_requests: int = 120, window_sec: float = 60.0) -> None:
        self.max_requests = max_requests
        self.window_sec = window_sec
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> bool:
        now = time.monotonic()
        q = self._hits[key]
        cutoff = now - self.window_sec
        while q and q[0] < cutoff:
            q.popleft()
        if len(q) >= self.max_requests:
            return False
        q.append(now)
        return True


rate_limiter = SlidingWindowRateLimiter(
    max_requests=int(os.getenv("GATEWAY_RATE_LIMIT_RPM", "180")),
    window_sec=60.0,
)


async def _readiness() -> tuple[bool, dict[str, Any]]:
    checks: dict[str, Any] = {}
    ok = True
    for name, url in (
        ("profile", _url("PROFILE_SERVICE_URL", "http://profile:8000")),
        ("orchestrator", _url("ORCHESTRATOR_URL", "http://orchestrator:8000")),
    ):
        try:
            async with httpx.AsyncClient(timeout=2.0) as client:
                r = await client.get(f"{url}/health")
                checks[name] = r.status_code == 200
                if r.status_code != 200:
                    ok = False
        except Exception as exc:
            checks[name] = f"unreachable: {exc}"
            ok = False
    return ok, checks


app = create_service_app(service_name="gateway", readiness_check=_readiness)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def _rate_limit_middleware(request: Request, call_next: Any) -> Any:
    if request.url.path in {"/health", "/ready", "/metrics"}:
        return await call_next(request)
    client_ip = request.client.host if request.client else "unknown"
    if not rate_limiter.check(client_ip):
        from fastapi.responses import JSONResponse

        return JSONResponse(status_code=429, content={"detail": "Rate limit exceeded"})
    return await call_next(request)


# ---------------------------------------------------------------------------
# Request Schemas (Strict Input Validation)
# ---------------------------------------------------------------------------


class AuthRequest(BaseModel):
    email: str = Field(min_length=5, max_length=120)
    password: str = Field(min_length=4, max_length=128)


class DiscoverRequest(BaseModel):
    niche_wish: str = Field(default="", max_length=200)
    deep_search: bool = False
    max_ideas: int = Field(default=3, ge=1, le=5)


class ValidateRequest(BaseModel):
    title: str = Field(min_length=3, max_length=140)
    description: str = Field(min_length=10, max_length=4000)
    deep_search: bool = False
    estimated_hours: float | None = Field(default=None, gt=0, le=5000)


class ClarifyAnswerRequest(BaseModel):
    answers: dict[str, Any] = Field(default_factory=dict)


class ApproveRequest(BaseModel):
    approved: bool


class ChallengeRequest(BaseModel):
    dimension: str
    claim_text: str = Field(min_length=3, max_length=500)
    evidence_ids: list[str] = Field(default_factory=list)


class WhatIfApplyRequest(BaseModel):
    dimension: str | None = None
    new_score: float | None = Field(default=None, ge=0.0, le=5.0)
    apply_best: bool = True


# ---------------------------------------------------------------------------
# Auth Helper
# ---------------------------------------------------------------------------


def get_current_user(authorization: str | None = Header(default=None)) -> dict[str, Any]:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Missing bearer token")
    token = authorization.split(" ", 1)[1].strip()
    try:
        secret = os.getenv("JWT_SECRET", JWT_SECRET)
        payload = jwt.decode(token, secret, algorithms=["HS256"])
        return {"user_id": payload["sub"], "email": payload["email"]}
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired token") from exc


async def _proxy_json(
    method: str,
    url: str,
    *,
    json_body: Any = None,
    params: dict[str, Any] | None = None,
    timeout: float = 30.0,
) -> Any:
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.request(method, url, json=json_body, params=params)
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"Upstream error: {exc}") from exc
    if resp.status_code >= 400:
        try:
            detail = resp.json().get("detail", resp.text)
        except Exception:
            detail = resp.text
        raise HTTPException(status_code=resp.status_code, detail=detail)
    return resp.json()


# ---------------------------------------------------------------------------
# Public Endpoints (Guide Section 3)
# ---------------------------------------------------------------------------


@app.post("/auth/register")
async def auth_register(req: AuthRequest) -> Any:
    return await _proxy_json(
        "POST",
        f"{_url('PROFILE_SERVICE_URL', 'http://profile:8000')}/auth/register",
        json_body=req.model_dump(),
    )


@app.post("/auth/login")
async def auth_login(req: AuthRequest) -> Any:
    return await _proxy_json(
        "POST",
        f"{_url('PROFILE_SERVICE_URL', 'http://profile:8000')}/auth/login",
        json_body=req.model_dump(),
    )


@app.get("/profile")
async def get_profile(user: dict[str, Any] = Depends(get_current_user)) -> Any:
    return await _proxy_json(
        "GET",
        f"{_url('PROFILE_SERVICE_URL', 'http://profile:8000')}/profiles/{user['user_id']}",
    )


@app.put("/profile")
async def put_profile(
    profile: StudentProfile,
    user: dict[str, Any] = Depends(get_current_user),
) -> Any:
    fixed = profile.model_copy(update={"user_id": user["user_id"]})
    return await _proxy_json(
        "PUT",
        f"{_url('PROFILE_SERVICE_URL', 'http://profile:8000')}/profiles/{user['user_id']}",
        json_body=fixed.model_dump(),
    )


@app.post("/discover")
async def start_discover(
    req: DiscoverRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> Any:
    profile = await _proxy_json(
        "GET",
        f"{_url('PROFILE_SERVICE_URL', 'http://profile:8000')}/profiles/{user['user_id']}",
    )
    return await _proxy_json(
        "POST",
        f"{_url('ORCHESTRATOR_URL', 'http://orchestrator:8000')}/discover",
        json_body={
            "user_id": user["user_id"],
            "profile": profile,
            "niche_wish": req.niche_wish,
            "deep_search": req.deep_search,
            "max_ideas": req.max_ideas,
        },
        timeout=60.0,
    )


@app.post("/validate")
async def start_validate(
    req: ValidateRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> Any:
    profile = await _proxy_json(
        "GET",
        f"{_url('PROFILE_SERVICE_URL', 'http://profile:8000')}/profiles/{user['user_id']}",
    )
    return await _proxy_json(
        "POST",
        f"{_url('ORCHESTRATOR_URL', 'http://orchestrator:8000')}/validate",
        json_body={
            "user_id": user["user_id"],
            "profile": profile,
            "title": req.title,
            "description": req.description,
            "deep_search": req.deep_search,
            "estimated_hours": req.estimated_hours,
        },
        timeout=60.0,
    )


@app.get("/runs/{run_id}")
async def get_run(run_id: str, user: dict[str, Any] = Depends(get_current_user)) -> Any:
    return await _proxy_json(
        "GET",
        f"{_url('ORCHESTRATOR_URL', 'http://orchestrator:8000')}/runs/{run_id}",
    )


@app.get("/runs/{run_id}/events")
async def stream_run_events(run_id: str) -> StreamingResponse:
    """SSE proxy streaming live agent steps, tool calls, and spend from M3."""
    orch_url = _url("ORCHESTRATOR_URL", "http://orchestrator:8000")

    async def event_gen():
        async with httpx.AsyncClient(timeout=None) as client:
            async with client.stream("GET", f"{orch_url}/runs/{run_id}/events") as resp:
                async for line in resp.aiter_lines():
                    yield f"{line}\n"

    return StreamingResponse(event_gen(), media_type="text/event-stream")


@app.post("/runs/{run_id}/answer")
async def answer_clarifying(
    run_id: str,
    req: ClarifyAnswerRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> Any:
    return await _proxy_json(
        "POST",
        f"{_url('ORCHESTRATOR_URL', 'http://orchestrator:8000')}/runs/{run_id}/answer",
        json_body=req.model_dump(),
        timeout=60.0,
    )


@app.post("/runs/{run_id}/approve")
async def approve_budget(
    run_id: str,
    req: ApproveRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> Any:
    return await _proxy_json(
        "POST",
        f"{_url('ORCHESTRATOR_URL', 'http://orchestrator:8000')}/runs/{run_id}/approve",
        json_body=req.model_dump(),
        timeout=60.0,
    )


@app.post("/ideas/{idea_id}/challenge")
async def challenge_idea(
    idea_id: str,
    req: ChallengeRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> Any:
    return await _proxy_json(
        "POST",
        f"{_url('ORCHESTRATOR_URL', 'http://orchestrator:8000')}/ideas/{idea_id}/challenge",
        json_body={"user_id": user["user_id"], **req.model_dump()},
        timeout=60.0,
    )


@app.post("/ideas/{idea_id}/whatif")
async def whatif_idea(
    idea_id: str,
    req: WhatIfApplyRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> Any:
    return await _proxy_json(
        "POST",
        f"{_url('ORCHESTRATOR_URL', 'http://orchestrator:8000')}/ideas/{idea_id}/whatif",
        json_body={"user_id": user["user_id"], **req.model_dump()},
        timeout=60.0,
    )


@app.get("/ideas")
async def list_ideas(user: dict[str, Any] = Depends(get_current_user)) -> Any:
    return await _proxy_json(
        "GET",
        f"{_url('PROFILE_SERVICE_URL', 'http://profile:8000')}/users/{user['user_id']}/ideas",
    )


@app.get("/ideas/{idea_id}/versions")
async def idea_versions(idea_id: str, user: dict[str, Any] = Depends(get_current_user)) -> Any:
    return await _proxy_json(
        "GET",
        f"{_url('PROFILE_SERVICE_URL', 'http://profile:8000')}/ideas/{idea_id}/versions",
    )


@app.get("/compare")
async def compare_ideas(
    left: str,
    right: str,
    user: dict[str, Any] = Depends(get_current_user),
) -> Any:
    return await _proxy_json(
        "GET",
        f"{_url('PROFILE_SERVICE_URL', 'http://profile:8000')}/compare",
        params={"left": left, "right": right},
    )


@app.get("/niches")
async def get_niches(user: dict[str, Any] = Depends(get_current_user)) -> Any:
    return await _proxy_json(
        "GET",
        f"{_url('ANALYST_URL', 'http://analyst:8000')}/niches",
    )


@app.get("/dashboard")
async def get_dashboard(user: dict[str, Any] = Depends(get_current_user)) -> Any:
    return await _proxy_json(
        "GET",
        f"{_url('AGENTOPS_URL', 'http://agentops:8000')}/dashboard",
    )
