"""M5 Tool Layer FastAPI service — the single controlled exit to the internet."""

from __future__ import annotations

import os
import time
from typing import Any

import httpx
from fastapi import HTTPException
from prometheus_client import Counter

from shared.schemas import FetchRequest, FetchResponse
from shared.service_base import create_service_app
from shared.telemetry import build_trace, emit_trace

from .rate_limiter import ALLOWED_DOMAINS, ToolGatekeeper
from .sanitizer import sanitize_payload, sanitize_text

USER_AGENT = os.getenv(
    "USER_AGENT", "FAST-CS4032-IdeaValidator/1.0 (24I-3007@nu.edu.pk)"
)
gatekeeper = ToolGatekeeper(user_agent=USER_AGENT)

INJECTIONS_BLOCKED = Counter(
    "m5_injections_stripped_total",
    "Total prompt-injection fragments stripped by M5 sanitizer",
    ["source"],
)
FETCH_REQUESTS = Counter(
    "m5_fetch_requests_total",
    "External fetch requests handled by M5",
    ["source", "status"],
)


async def _readiness() -> tuple[bool, dict[str, Any]]:
    return True, {"allowed_domains": len(ALLOWED_DOMAINS)}


app = create_service_app(service_name="tool-layer", readiness_check=_readiness)


def _auth_headers_for_host(host: str) -> dict[str, str]:
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if host == "api.github.com":
        token = os.getenv("GITHUB_TOKEN", "").strip()
        if token:
            headers["Authorization"] = f"Bearer {token}"
    elif host == "api.producthunt.com":
        token = os.getenv("PRODUCTHUNT_TOKEN", "").strip()
        if token:
            headers["Authorization"] = f"Bearer {token}"
    return headers


@app.post("/fetch", response_model=FetchResponse)
async def fetch_external(req: FetchRequest) -> FetchResponse:
    """Controlled external fetch: allow-list -> cache -> robots.txt -> rate limit -> sanitize."""
    t0 = time.perf_counter()
    allowed, host_or_err = gatekeeper.is_allowed_domain(req.url)
    if not allowed:
        FETCH_REQUESTS.labels(source=req.source, status="blocked_domain").inc()
        raise HTTPException(status_code=403, detail=host_or_err)

    host = host_or_err
    ckey = gatekeeper.cache_key(req.url, req.params)
    if not req.bypass_cache:
        cached = gatekeeper.get_cached(ckey)
        if cached is not None:
            FETCH_REQUESTS.labels(source=req.source, status="cache_hit").inc()
            resp = FetchResponse(**cached, cache_hit=True)
            if req.run_id:
                await emit_trace(
                    build_trace(
                        run_id=req.run_id,
                        step_id=20,
                        agent="tool_layer",
                        kind="tool_call",
                        tool="fetch",
                        inp={"url": req.url, "source": req.source},
                        out={"status": resp.status_code, "cache_hit": True},
                        cache_hit=True,
                        latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                    )
                )
            return resp

    async with httpx.AsyncClient(timeout=15.0, follow_redirects=False) as client:
        robots_ok = await gatekeeper.check_robots(client, req.url, host)
        if not robots_ok:
            FETCH_REQUESTS.labels(source=req.source, status="robots_disallowed").inc()
            raise HTTPException(
                status_code=403, detail=f"Blocked by robots.txt on {host}"
            )

        await gatekeeper.wait_rate_limit(host)
        headers = _auth_headers_for_host(host)
        try:
            ext_resp = await client.get(req.url, params=req.params, headers=headers)
        except httpx.TimeoutException as exc:
            FETCH_REQUESTS.labels(source=req.source, status="timeout").inc()
            raise HTTPException(status_code=504, detail=f"Upstream timeout: {exc}") from exc
        except httpx.HTTPError as exc:
            FETCH_REQUESTS.labels(source=req.source, status="error").inc()
            raise HTTPException(status_code=502, detail=f"Upstream HTTP error: {exc}") from exc

    ctype = ext_resp.headers.get("content-type", "text/plain")
    raw_data: Any
    sanitized_text = ""
    stripped = 0

    if "json" in ctype.lower():
        try:
            parsed_json = ext_resp.json()
            raw_data, stripped = sanitize_payload(parsed_json)
        except Exception:
            sanitized_text, stripped = sanitize_text(ext_resp.text)
            raw_data = {"text": sanitized_text}
    else:
        sanitized_text, stripped = sanitize_text(ext_resp.text)
        raw_data = {"text": sanitized_text}

    if stripped > 0:
        INJECTIONS_BLOCKED.labels(source=req.source).inc(stripped)

    FETCH_REQUESTS.labels(source=req.source, status=str(ext_resp.status_code)).inc()
    response_obj = FetchResponse(
        url=req.url,
        source=req.source,
        status_code=ext_resp.status_code,
        content_type=ctype,
        data=raw_data,
        sanitized_text=sanitized_text,
        injections_stripped=stripped,
        blocked_reasons=["prompt_injection_stripped"] if stripped > 0 else [],
        cache_hit=False,
    )
    if ext_resp.status_code == 200:
        gatekeeper.set_cached(ckey, response_obj.model_dump(exclude={"cache_hit"}))

    if req.run_id:
        await emit_trace(
            build_trace(
                run_id=req.run_id,
                step_id=20,
                agent="tool_layer",
                kind="tool_call",
                tool="fetch",
                inp={"url": req.url, "source": req.source},
                out={
                    "status": ext_resp.status_code,
                    "injections_stripped": stripped,
                },
                latency_ms=round((time.perf_counter() - t0) * 1000, 2),
            )
        )

    return response_obj
