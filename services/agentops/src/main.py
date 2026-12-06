"""M13 AgenticOps FastAPI service (tracing, replay, registry, drift, dashboard, /metrics)."""

from __future__ import annotations

import os
from typing import Any

import httpx
from fastapi import HTTPException
from fastapi.responses import HTMLResponse
from prometheus_client import Counter, Gauge
from pydantic import BaseModel

from shared.schemas import TraceRecord
from shared.service_base import create_service_app

from .ops import AgenticOpsStore

ops_store = AgenticOpsStore()

TRACE_EVENTS = Counter("agentops_trace_events_total", "Trace events ingested", ["agent", "kind"])
COST_TOTAL = Counter("agentops_cost_usd_total", "Total model cost USD tracked by M13")
RUNS_TRACKED = Gauge("agentops_runs_tracked", "Unique runs tracked by M13")


class BudgetCheckPayload(BaseModel):
    tokens: int = 0
    pages: int = 0
    steps: int = 0
    cost_usd: float = 0.0


async def _readiness() -> tuple[bool, dict[str, Any]]:
    return True, {"traces_dir": str(ops_store.traces_dir), "runs": len(ops_store.runs)}


app = create_service_app(service_name="agentops", readiness_check=_readiness)


@app.post("/trace")
async def ingest_trace(rec: TraceRecord) -> dict[str, str]:
    ops_store.record_trace(rec)
    TRACE_EVENTS.labels(agent=rec.agent, kind=rec.kind).inc()
    if rec.cost_usd > 0:
        COST_TOTAL.inc(rec.cost_usd)
    RUNS_TRACKED.set(len(ops_store.runs))
    return {"status": "recorded", "run_id": rec.run_id}


@app.get("/runs/{run_id}/trace")
async def get_run_trace(run_id: str) -> dict[str, Any]:
    traces = ops_store.get_run_traces(run_id)
    if not traces:
        raise HTTPException(status_code=404, detail="Trace not found")
    return {"run_id": run_id, "steps": [t.model_dump() for t in traces]}


@app.post("/runs/{run_id}/replay")
async def replay_run(run_id: str) -> dict[str, Any]:
    try:
        return ops_store.replay_run(run_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/registry")
async def get_registry() -> dict[str, Any]:
    return ops_store.get_registry()


@app.post("/budgets/check")
async def check_budget(payload: BudgetCheckPayload) -> dict[str, Any]:
    return ops_store.check_budget(payload.tokens, payload.pages, payload.steps, payload.cost_usd)


@app.get("/dashboard")
async def dashboard_json() -> dict[str, Any]:
    return ops_store.dashboard_summary()


@app.get("/drift")
async def drift_report() -> dict[str, Any]:
    kb_url = (os.getenv("KB_URL") or "http://kb:8000").rstrip("/")
    kb_stats: dict[str, Any] = {}
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            r = await client.get(f"{kb_url}/stats")
            if r.status_code == 200:
                kb_stats = r.json()
    except Exception:
        pass
    return ops_store.compute_drift_report(kb_stats)


@app.get("/dashboard/html", response_class=HTMLResponse)
async def dashboard_html() -> str:
    d = ops_store.dashboard_summary()
    rows = "".join(
        f"<tr><td>{ag}</td><td>{lat} ms</td></tr>"
        for ag, lat in d["avg_latency_ms_by_agent"].items()
    )
    return f"""<!doctype html>
<html><head><title>M13 AgenticOps Dashboard</title>
<style>body{{font-family:system-ui;background:#0b1220;color:#e6edf7;padding:24px}}
.grid{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:16px 0}}
.card{{background:#131c2e;border:1px solid #263450;border-radius:10px;padding:14px}}
table{{width:100%;border-collapse:collapse}}th,td{{padding:8px;border-bottom:1px solid #263450;text-align:left}}</style>
</head><body>
<h1>M13 AgenticOps Telemetry Dashboard</h1>
<div class="grid">
  <div class="card"><div>Total Runs</div><h2>{d['total_runs']}</h2></div>
  <div class="card"><div>Avg Cost / Run</div><h2>${d['avg_cost_usd']:.4f}</h2></div>
  <div class="card"><div>Cache Hit Rate</div><h2>{d['cache_hit_rate']*100:.1f}%</h2></div>
  <div class="card"><div>Fallbacks</div><h2>{d['fallbacks']}</h2></div>
  <div class="card"><div>Blocked Injections</div><h2>{d['blocked_injections']}</h2></div>
  <div class="card"><div>Approvals Triggered</div><h2>{d['approvals']}</h2></div>
</div>
<h3>Average Latency by Agent</h3>
<table><thead><tr><th>Agent</th><th>Avg Latency</th></tr></thead><tbody>{rows or '<tr><td colspan=2>No traces yet</td></tr>'}</tbody></table>
</body></html>"""
