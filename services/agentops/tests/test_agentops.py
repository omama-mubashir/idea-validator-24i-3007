"""Unit tests for M13 AgenticOps (JSONL trace, replay, budgets, registry, drift, dashboard)."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from services.agentops.src.main import app, ops_store
from services.agentops.src.ops import AgenticOpsStore


def test_trace_replay_registry_and_dashboard(tmp_path: Path) -> None:
    ops_store.traces_dir = tmp_path
    ops_store.runs.clear()
    client = TestClient(app)

    assert client.get("/health").status_code == 200
    assert client.get("/ready").status_code == 200

    t1 = {
        "run_id": "run_rep1",
        "step_id": 1,
        "agent": "kb",
        "kind": "tool_call",
        "tool": "search_kb",
        "input": {"query": "sqlite"},
        "output": {"hits": 4},
        "latency_ms": 12.5,
        "cache_hit": False,
        "ts": "2026-12-06T10:00:00Z",
    }
    t2 = {
        "run_id": "run_rep1",
        "step_id": 2,
        "agent": "verdict_engine",
        "kind": "decision",
        "tool": "evaluate_verdict",
        "output": {"verdict": "GO", "score": 74.0},
        "cost_usd": 0.002,
        "latency_ms": 1.2,
        "cache_hit": True,
        "ts": "2026-12-06T10:00:01Z",
    }
    assert client.post("/trace", json=t1).status_code == 200
    assert client.post("/trace", json=t2).status_code == 200
    assert (tmp_path / "run_rep1.jsonl").is_file()

    rep = client.post("/runs/run_rep1/replay").json()
    assert rep["replayed_steps"] == 2
    assert rep["final_decision"]["verdict"] == "GO"

    reg = client.get("/registry").json()
    assert reg["count"] >= 6

    dash = client.get("/dashboard").json()
    assert dash["total_runs"] == 1
    assert dash["cache_hit_rate"] == 0.5

    # Verify fresh store can reload from JSONL on disk
    fresh = AgenticOpsStore(traces_dir=tmp_path)
    assert len(fresh.get_run_traces("run_rep1")) == 2
