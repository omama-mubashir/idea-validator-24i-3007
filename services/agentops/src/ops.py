"""M13 AgenticOps storage: JSONL traces per run, replay, registry, budgets, drift, and dashboard."""

from __future__ import annotations

import hashlib
import json
import os
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from shared.config_loader import load_verdict_rules, repo_root
from shared.schemas import TraceRecord, utc_now_iso


class AgenticOpsStore:
    """Manages per-run JSONL traces, prompt/rubric registry, drift metrics, and budgets."""

    def __init__(self, traces_dir: Path | None = None) -> None:
        env_dir = os.getenv("TRACES_DIR")
        self.traces_dir = Path(env_dir) if env_dir else (traces_dir or repo_root() / "traces")
        self.traces_dir.mkdir(parents=True, exist_ok=True)
        self.runs: dict[str, list[TraceRecord]] = defaultdict(list)

    def _trace_file(self, run_id: str) -> Path:
        safe_id = "".join(c for c in run_id if c.isalnum() or c in {"_", "-"})
        return self.traces_dir / f"{safe_id}.jsonl"

    def record_trace(self, rec: TraceRecord) -> None:
        self.runs[rec.run_id].append(rec)
        tf = self._trace_file(rec.run_id)
        with tf.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec.model_dump(), ensure_ascii=False) + "\n")

    def get_run_traces(self, run_id: str) -> list[TraceRecord]:
        if run_id in self.runs and self.runs[run_id]:
            return self.runs[run_id]
        tf = self._trace_file(run_id)
        if not tf.is_file():
            return []
        loaded: list[TraceRecord] = []
        for line in tf.read_text(encoding="utf-8").splitlines():
            if line.strip():
                loaded.append(TraceRecord.model_validate_json(line))
        self.runs[run_id] = loaded
        return loaded

    def replay_run(self, run_id: str) -> dict[str, Any]:
        """Replay a stored run deterministically from its recorded tool outputs without calling models."""
        traces = self.get_run_traces(run_id)
        if not traces:
            raise KeyError(f"No traces found for run_id={run_id}")
        timeline = []
        total_cost = 0.0
        total_tokens = 0
        final_decision = None
        for t in sorted(traces, key=lambda x: (x.step_id, x.ts)):
            total_cost += t.cost_usd
            total_tokens += t.tokens_in + t.tokens_out
            if t.agent in {"orchestrator", "verdict_engine"} and t.kind == "decision":
                final_decision = t.output
            timeline.append(
                {
                    "step_id": t.step_id,
                    "agent": t.agent,
                    "kind": t.kind,
                    "tool": t.tool,
                    "replayed_output": t.output,
                    "cache_hit": t.cache_hit,
                    "latency_ms": t.latency_ms,
                }
            )
        return {
            "run_id": run_id,
            "replayed_steps": len(timeline),
            "total_cost_usd": round(total_cost, 6),
            "total_tokens": total_tokens,
            "final_decision": final_decision,
            "timeline": timeline,
        }

    def get_registry(self) -> dict[str, Any]:
        """List versioned rubrics, prompts, and verdict rules with SHA-256 digests."""
        root = repo_root()
        items: list[dict[str, Any]] = []
        for folder in ("rubrics", "prompts", "config"):
            d = root / folder
            if not d.is_dir():
                d = Path("/app") / folder
            if not d.is_dir():
                continue
            for f in sorted(d.glob("*.yaml")):
                raw = f.read_bytes()
                items.append(
                    {
                        "category": folder,
                        "name": f.name,
                        "sha256": hashlib.sha256(raw).hexdigest()[:12],
                    }
                )
        return {"registry_items": items, "count": len(items)}

    def check_budget(self, tokens: int, pages: int, steps: int, cost_usd: float) -> dict[str, Any]:
        budgets = load_verdict_rules().get("budgets", {})
        violations = []
        if tokens > int(budgets.get("max_tokens_per_run", 25000)):
            violations.append(f"tokens {tokens} > cap")
        if pages > int(budgets.get("max_pages_per_run", 12)):
            violations.append(f"pages {pages} > cap")
        if steps > int(budgets.get("max_steps_per_run", 40)):
            violations.append(f"steps {steps} > cap")
        if cost_usd > float(budgets.get("max_cost_usd_per_run", 0.10)):
            violations.append(f"cost ${cost_usd:.4f} > cap")
        return {"within_budget": len(violations) == 0, "violations": violations, "limits": budgets}

    def dashboard_summary(self) -> dict[str, Any]:
        all_traces = [t for lst in self.runs.values() for t in lst]
        # Also load any JSONL files from disk not yet in memory
        for tf in self.traces_dir.glob("*.jsonl"):
            rid = tf.stem
            if rid not in self.runs:
                self.get_run_traces(rid)
        all_traces = [t for lst in self.runs.values() for t in lst]

        total_runs = len(self.runs)
        total_cost = sum(t.cost_usd for t in all_traces)
        avg_cost = (total_cost / total_runs) if total_runs else 0.0
        cache_hits = sum(1 for t in all_traces if t.cache_hit)
        cache_rate = (cache_hits / max(1, len(all_traces))) if all_traces else 0.0
        fallbacks = sum(
            1 for t in all_traces if isinstance(t.output, dict) and t.output.get("fallback") is True
        )
        blocked_inj = sum(
            1
            for t in all_traces
            if isinstance(t.output, dict) and t.output.get("injection_detected") is True
        )
        approvals = sum(
            1
            for t in all_traces
            if isinstance(t.output, dict) and t.output.get("requires_approval") is True
        )
        lat_by_agent: dict[str, list[float]] = defaultdict(list)
        for t in all_traces:
            lat_by_agent[t.agent].append(t.latency_ms)
        avg_lat_agent = {
            ag: round(sum(vals) / len(vals), 2) for ag, vals in sorted(lat_by_agent.items())
        }
        return {
            "total_runs": total_runs,
            "total_trace_events": len(all_traces),
            "total_cost_usd": round(total_cost, 6),
            "avg_cost_usd": round(avg_cost, 6),
            "cache_hit_rate": round(cache_rate, 4),
            "fallbacks": fallbacks,
            "blocked_injections": blocked_inj,
            "approvals": approvals,
            "avg_latency_ms_by_agent": avg_lat_agent,
        }

    def compute_drift_report(self, kb_stats: dict[str, Any]) -> dict[str, Any]:
        """Compute data freshness, niche coverage, and verdict distribution shift."""
        verdict_counts: Counter[str] = Counter()
        for traces in self.runs.values():
            for t in traces:
                if t.agent in {"orchestrator", "verdict_engine"} and isinstance(t.output, dict):
                    v = t.output.get("verdict")
                    if v:
                        verdict_counts[str(v)] += 1
        total_v = sum(verdict_counts.values())
        dist = (
            {k: round(v / total_v, 3) for k, v in verdict_counts.items()}
            if total_v > 0
            else {"GO": 0.25, "PIVOT": 0.35, "NO-GO": 0.25, "INSUFFICIENT_EVIDENCE": 0.15}
        )
        baseline = {"GO": 0.25, "PIVOT": 0.30, "NO-GO": 0.25, "INSUFFICIENT_EVIDENCE": 0.20}
        max_shift = max(abs(dist.get(k, 0.0) - baseline[k]) for k in baseline)
        return {
            "generated_at": utc_now_iso(),
            "data_freshness": {
                "total_cards": kb_stats.get("total_cards", 0),
                "min_published_at": kb_stats.get("min_published_at"),
                "max_published_at": kb_stats.get("max_published_at"),
                "latest_fetched_at": kb_stats.get("latest_fetched_at"),
                "sources": kb_stats.get("sources", {}),
            },
            "niche_coverage": {
                "active_niches": len(kb_stats.get("niches", {})),
                "top_niches": dict(list(kb_stats.get("niches", {}).items())[:10]),
            },
            "verdict_distribution": dist,
            "baseline_distribution": baseline,
            "max_distribution_shift": round(max_shift, 3),
            "drift_alert": max_shift > 0.25,
        }
