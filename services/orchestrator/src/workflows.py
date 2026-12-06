"""M3 Orchestrator: testable Discover & Validate state machines with budgets, retries, and SSE."""

from __future__ import annotations

import asyncio
import os
import re
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

import httpx

from shared.config_loader import load_verdict_rules
from shared.schemas import (
    CheckRequest,
    ClaimItem,
    DimensionScore,
    EvidenceItem,
    SearchRequest,
    StudentProfile,
    VerdictInputMetadata,
    VerdictRequest,
    VerdictResult,
    WhatIfRequest,
)
from shared.telemetry import build_trace, emit_trace


def _svc_url(env: str, default: str) -> str:
    return (os.getenv(env) or default).rstrip("/")


@dataclass
class RunState:
    run_id: str
    workflow: str  # "validate" | "discover"
    user_id: str
    profile: StudentProfile
    status: str = "running"  # running | awaiting_approval | awaiting_clarification | completed | blocked | failed
    current_agent: str = "orchestrator"
    cost_usd: float = 0.0
    tokens_used: int = 0
    steps_count: int = 0
    pages_fetched: int = 0
    cache_hit: bool = False
    approval_prompt: str | None = None
    clarifying_question: str | None = None
    steps_log: list[str] = field(default_factory=list)
    events: list[dict[str, Any]] = field(default_factory=list)
    context: dict[str, Any] = field(default_factory=dict)
    evidence: list[dict[str, Any]] = field(default_factory=list)
    verdict: dict[str, Any] | None = None
    ranked_ideas: list[dict[str, Any]] = field(default_factory=list)
    error: str | None = None

    def push_event(self, agent: str, message: str, done: bool = False) -> None:
        self.current_agent = agent
        self.steps_count += 1
        self.steps_log.append(f"[{agent}] {message}")
        self.events.append(
            {
                "step": self.steps_count,
                "agent": agent,
                "message": message,
                "cost_usd": round(self.cost_usd, 5),
                "status": self.status,
                "done": done,
            }
        )

    def to_public(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "workflow": self.workflow,
            "status": self.status,
            "current_agent": self.current_agent,
            "cost_usd": round(self.cost_usd, 5),
            "tokens_used": self.tokens_used,
            "steps_count": self.steps_count,
            "cache_hit": self.cache_hit,
            "approval_prompt": self.approval_prompt,
            "clarifying_question": self.clarifying_question,
            "steps_log": self.steps_log,
            "evidence": self.evidence,
            "verdict": self.verdict,
            "ranked_ideas": self.ranked_ideas,
            "error": self.error,
        }


class OrchestratorEngine:
    """Supervisor running Discover (Fig 2) and Validate (Fig 3) workflows."""

    def __init__(self, http_client: httpx.AsyncClient | None = None) -> None:
        self.runs: dict[str, RunState] = {}
        self.idea_contexts: dict[str, dict[str, Any]] = {}
        self._injected_client = http_client

    async def _post(
        self,
        url: str,
        payload: Any,
        retries: int = 1,
        timeout: float = 20.0,
    ) -> dict[str, Any]:
        last_exc: Exception | None = None
        for attempt in range(retries + 1):
            try:
                if self._injected_client is not None:
                    r = await self._injected_client.post(url, json=payload, timeout=timeout)
                else:
                    async with httpx.AsyncClient(timeout=timeout) as client:
                        r = await client.post(url, json=payload)
                r.raise_for_status()
                return dict(r.json())
            except Exception as exc:
                last_exc = exc
                if attempt < retries:
                    await asyncio.sleep(0.15 * (attempt + 1))
        raise RuntimeError(f"POST {url} failed after {retries + 1} attempts: {last_exc}")

    async def _get(self, url: str, params: dict[str, Any] | None = None, timeout: float = 15.0) -> dict[str, Any]:
        if self._injected_client is not None:
            r = await self._injected_client.get(url, params=params, timeout=timeout)
        else:
            async with httpx.AsyncClient(timeout=timeout) as client:
                r = await client.get(url, params=params)
        r.raise_for_status()
        return dict(r.json())

    def _budgets(self) -> dict[str, Any]:
        rules = load_verdict_rules()
        return dict(rules.get("budgets", {}))

    async def start_validate(
        self,
        *,
        user_id: str,
        profile: StudentProfile,
        title: str,
        description: str,
        deep_search: bool = False,
        estimated_hours: float | None = None,
        source: str = "own",
    ) -> dict[str, Any]:
        run_id = f"run_{uuid.uuid4().hex[:8]}"
        state = RunState(
            run_id=run_id,
            workflow="validate",
            user_id=user_id,
            profile=profile,
            context={
                "title": title,
                "description": description,
                "deep_search": deep_search,
                "estimated_hours": estimated_hours,
                "source": source,
                "deep_search_approved": False,
                "clarified": False,
            },
        )
        self.runs[run_id] = state
        await self._execute_validate(state)
        return state.to_public()

    async def _execute_validate(self, state: RunState) -> None:
        t0 = time.perf_counter()
        budgets = self._budgets()
        max_cost = float(budgets.get("max_cost_usd_per_run", 0.10))
        approval_thresh = float(budgets.get("deep_search_approval_usd", 0.05))
        rules = load_verdict_rules()
        rubric_ver = str(rules.get("rubric_bundle_version", "r1"))
        weights_ver = str(rules.get("weights_version", "w1"))

        title = state.context["title"]
        desc = state.context["description"]
        deep_search = bool(state.context["deep_search"])
        est_hours = state.context.get("estimated_hours")

        critic_url = _svc_url("CRITIC_URL", "http://critic:8000")
        profile_url = _svc_url("PROFILE_SERVICE_URL", "http://profile:8000")
        kb_url = _svc_url("KB_URL", "http://kb:8000")
        scouts_url = _svc_url("SCOUTS_URL", "http://scouts:8000")
        analyst_url = _svc_url("ANALYST_URL", "http://analyst:8000")
        validators_url = _svc_url("VALIDATORS_URL", "http://validators:8000")
        verdict_url = _svc_url("VERDICT_URL", "http://verdict:8000")
        ideation_url = _svc_url("IDEATION_URL", "http://ideation:8000")

        # Step 1: Intake + M12 Input Rail
        state.push_event("critic_guardrails", "Checking input rail and budget gate...")
        projected = 0.08 if deep_search and not state.context.get("deep_search_approved") else 0.01
        rail_req = CheckRequest(
            run_id=state.run_id,
            claims=[],
            user_input=f"{title}\n{desc}",
            projected_cost_usd=projected if deep_search and not state.context.get("approval_resolved") else None,
            budget_limit_usd=approval_thresh,
        )
        rail_res = await self._post(f"{critic_url}/check", rail_req.model_dump())
        if not rail_res.get("passed_input_rail", True):
            state.status = "blocked"
            state.error = "Input rejected by M12 prompt-injection guardrail."
            state.push_event("critic_guardrails", state.error, done=True)
            return

        # U4: Budget stop-and-ask before expensive deep search
        if rail_res.get("requires_approval") and not state.context.get("approval_resolved"):
            state.status = "awaiting_approval"
            state.approval_prompt = rail_res.get("approval_reason") or "Deep search exceeds budget limit."
            state.push_event("orchestrator", f"Paused for approval: {state.approval_prompt}")
            return

        # U5: Clarifying question only when hours missing & description very brief (< 45 chars)
        has_hours_in_text = bool(re.search(r"\b\d{2,4}\s*(?:hours?|hrs?|h)\b", desc.lower()))
        if (
            est_hours is None
            and not has_hours_in_text
            and len(desc.strip()) < 45
            and not state.context.get("clarified")
        ):
            state.status = "awaiting_clarification"
            state.clarifying_question = (
                f"Your capacity is {state.profile.total_hours:.0f}h. Roughly how many hours will this MVP take (affects Feasibility Gate)?"
            )
            state.push_event("orchestrator", "Asking clarifying question on effort estimate...")
            return

        # Check M2 Redis cache (keyed by profile_version + rubric_version + weights_version)
        if not deep_search:
            try:
                cache_res = await self._post(
                    f"{profile_url}/cache/verdict/lookup",
                    {
                        "idea_text": f"{title}\n{desc}",
                        "profile": state.profile.model_dump(),
                        "rubric_version": rubric_ver,
                        "weights_version": weights_ver,
                    },
                )
                if cache_res.get("cache_hit") and cache_res.get("verdict"):
                    state.cache_hit = True
                    cached_v = cache_res["verdict"]
                    cached_v["run_id"] = state.run_id
                    state.verdict = cached_v
                    state.status = "completed"
                    state.push_event("profile_cache", f"Cache HIT ({cache_res.get('cache_key')})", done=True)
                    return
            except Exception:
                pass

        # Step 2: Evidence retrieval (M6) + optional live Scout (M4 -> M5)
        state.push_event("kb", f"Searching Knowledge Base for '{title}'...")
        sr = SearchRequest(query=f"{title} {desc[:180]}", top_k=8, run_id=state.run_id)
        kb_res = await self._post(f"{kb_url}/search", sr.model_dump())
        evidence_raw = kb_res.get("items", [])

        if state.context.get("deep_search_approved"):
            state.push_event("scouts", "Running approved live M4->M5 scout across HN/GitHub/Dev.to...")
            try:
                scout_res = await self._post(
                    f"{scouts_url}/scout",
                    {"query": title[:60], "sources": ["hackernews", "github", "devto"], "max_per_source": 10, "run_id": state.run_id},
                    timeout=35.0,
                )
                scout_cards = scout_res.get("cards", [])
                state.pages_fetched += len(scout_cards)
                state.cost_usd += 0.03
                if scout_cards:
                    await self._post(f"{kb_url}/ingest", {"cards": scout_cards, "source": "on_demand_scout"})
                    kb_res = await self._post(f"{kb_url}/search", sr.model_dump())
                    evidence_raw = kb_res.get("items", [])
            except Exception as exc:
                state.push_event("scouts", f"Live scout warning (continuing with KB snapshot): {exc}")

        state.evidence = evidence_raw
        evidence_items = [EvidenceItem.model_validate(e) for e in evidence_raw]

        # Enforce budget cap
        if state.cost_usd > max_cost:
            state.status = "blocked"
            state.error = f"Run exceeded max budget ${max_cost:.2f}"
            state.push_event("agentops_budget", state.error, done=True)
            return

        # Step 4 (features from M7) & Step 3 (4 parallel scorers M9 -> M10)
        state.push_event("analyst", "Computing quantitative evidence & niche features...")
        try:
            analyst_feats = await self._post(
                f"{analyst_url}/features",
                {"evidence": [e.model_dump() for e in evidence_items], "run_id": state.run_id},
            )
        except Exception:
            analyst_feats = {
                "n_sources": len({e.card_id for e in evidence_items}),
                "n_platforms": len({e.source for e in evidence_items}),
            }

        state.push_event("validators", "Running 4 parallel M9 scorers -> M10 Scoring Model...")
        val_res = await self._post(
            f"{validators_url}/validate_scores",
            {
                "idea_title": title,
                "idea_description": desc,
                "profile": state.profile.model_dump(),
                "evidence": [e.model_dump() for e in evidence_items],
                "analyst_features": analyst_feats,
                "estimated_hours": est_hours,
                "run_id": state.run_id,
            },
            timeout=40.0,
        )
        scores = [DimensionScore.model_validate(s) for s in val_res["scores"]]
        meta = VerdictInputMetadata.model_validate(val_res["metadata"])
        state.cost_usd += 0.004
        state.tokens_used += 1400

        # Step 5: M11 Verdict
        state.push_event("verdict_engine", "Evaluating hard gates, weighted score, and sensitivity...")
        verdict_req = VerdictRequest(
            idea_id=state.context.get("idea_id") or f"idea_{uuid.uuid4().hex[:8]}",
            version=1,
            run_id=state.run_id,
            profile=state.profile,
            scores=scores,
            metadata=meta,
        )
        verdict_dict = await self._post(f"{verdict_url}/verdict", verdict_req.model_dump())

        # Step 6: Skeptic + Critic Challenge pass (Fig 3 Step 6)
        state.push_event("skeptic_critic", "Running Skeptic objection & Critic verification...")
        try:
            sk_res = await self._post(
                f"{ideation_url}/skeptic",
                {
                    "idea_title": title,
                    "idea_description": desc,
                    "profile": state.profile.model_dump(),
                    "evidence": [e.model_dump() for e in evidence_items],
                    "estimated_hours": meta.estimated_hours,
                    "run_id": state.run_id,
                },
            )
            objections = sk_res.get("objections", [])
            if objections:
                claims = [
                    ClaimItem(
                        claim_id=o["claim_id"],
                        text=o["text"],
                        evidence_ids=o.get("evidence_ids", []),
                        dimension=o.get("dimension"),
                    )
                    for o in objections
                ]
                chk = await self._post(
                    f"{critic_url}/check",
                    CheckRequest(
                        run_id=state.run_id,
                        claims=claims,
                        evidence_pool=evidence_items,
                    ).model_dump(),
                )
                supported_ids = {r["claim_id"] for r in chk.get("results", []) if r.get("supported")}
                # Keep record of skeptic pass without altering base deterministic score unless user challenges
                state.context["initial_skeptic_supported"] = len(supported_ids)
        except Exception:
            pass

        # Step 8: Persist in M2 + Cache + Telemetry
        try:
            saved = await self._post(
                f"{profile_url}/ideas/verdicts",
                {
                    "user_id": state.user_id,
                    "idea_id": verdict_dict["idea_id"],
                    "title": title,
                    "text": desc,
                    "source": state.context.get("source", "own"),
                    "verdict": verdict_dict,
                },
            )
            verdict_dict = saved["verdict"]
            await self._post(
                f"{profile_url}/cache/verdict/store",
                {
                    "idea_text": f"{title}\n{desc}",
                    "profile": state.profile.model_dump(),
                    "rubric_version": rubric_ver,
                    "weights_version": weights_ver,
                    "verdict": verdict_dict,
                },
            )
            elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
            await self._post(
                f"{profile_url}/traces/index",
                {
                    "run_id": state.run_id,
                    "cost": round(state.cost_usd, 5),
                    "latency_ms": elapsed_ms,
                    "status": "completed",
                },
            )
        except Exception:
            pass

        # Save context for fast re-run on Challenge / What-If (re-run ONLY what changed!)
        self.idea_contexts[verdict_dict["idea_id"]] = {
            "user_id": state.user_id,
            "title": title,
            "description": desc,
            "profile": state.profile,
            "evidence": evidence_items,
            "verdict_request": verdict_req,
            "latest_verdict": VerdictResult.model_validate(verdict_dict),
        }

        state.verdict = verdict_dict
        state.status = "completed"
        state.push_event(
            "orchestrator",
            f"Completed: {verdict_dict['verdict']} ({verdict_dict['stability']}, score={verdict_dict['score']})",
            done=True,
        )
        await emit_trace(
            build_trace(
                run_id=state.run_id,
                step_id=99,
                agent="orchestrator",
                kind="decision",
                tool="validate_complete",
                inp={"title": title},
                out={"verdict": verdict_dict["verdict"], "score": verdict_dict["score"]},
                cost_usd=round(state.cost_usd, 5),
                tokens_in=state.tokens_used,
                latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                cache_hit=state.cache_hit,
            )
        )

    async def approve_run(self, run_id: str, approved: bool) -> dict[str, Any]:
        state = self.runs.get(run_id)
        if not state:
            raise KeyError("Run not found")
        state.context["approval_resolved"] = True
        state.context["deep_search_approved"] = approved
        state.approval_prompt = None
        state.status = "running"
        state.push_event("orchestrator", f"User {'APPROVED' if approved else 'DECLINED'} deep search.")
        try:
            profile_url = _svc_url("PROFILE_SERVICE_URL", "http://profile:8000")
            await self._post(
                f"{profile_url}/approvals",
                {"run_id": run_id, "action": "deep_search", "decision": "approved" if approved else "declined"},
            )
        except Exception:
            pass
        await self._execute_validate(state)
        return state.to_public()

    async def answer_clarification(self, run_id: str, answers: dict[str, Any]) -> dict[str, Any]:
        state = self.runs.get(run_id)
        if not state:
            raise KeyError("Run not found")
        state.context["clarified"] = True
        if answers.get("estimated_hours"):
            state.context["estimated_hours"] = float(answers["estimated_hours"])
        if answers.get("note"):
            state.context["description"] = f"{state.context['description']} ({answers['note']})"
        state.clarifying_question = None
        state.status = "running"
        state.push_event("orchestrator", "Clarification received, resuming validation...")
        await self._execute_validate(state)
        return state.to_public()

    async def challenge_idea(
        self,
        *,
        idea_id: str,
        dimension: str,
        claim_text: str,
        evidence_ids: list[str],
    ) -> dict[str, Any]:
        """U8: Re-run ONLY Skeptic + Critic + Verdict Engine on the challenged dimension."""
        ctx = self.idea_contexts.get(idea_id)
        if not ctx:
            raise KeyError("Idea context not found for challenge")
        critic_url = _svc_url("CRITIC_URL", "http://critic:8000")
        ideation_url = _svc_url("IDEATION_URL", "http://ideation:8000")
        verdict_url = _svc_url("VERDICT_URL", "http://verdict:8000")
        profile_url = _svc_url("PROFILE_SERVICE_URL", "http://profile:8000")

        evidence: list[EvidenceItem] = ctx["evidence"]
        sk_res = await self._post(
            f"{ideation_url}/skeptic",
            {
                "idea_title": ctx["title"],
                "idea_description": ctx["description"],
                "profile": ctx["profile"].model_dump(),
                "evidence": [e.model_dump() for e in evidence],
                "target_dimension": dimension,
            },
        )
        objections = sk_res.get("objections", [])
        if not objections:
            # Also check user's challenged claim directly
            objections = [
                {
                    "claim_id": "user_challenge",
                    "dimension": dimension,
                    "text": claim_text,
                    "evidence_ids": evidence_ids,
                }
            ]
        chk = await self._post(
            f"{critic_url}/check",
            CheckRequest(
                run_id=ctx["verdict_request"].run_id,
                claims=[
                    ClaimItem(
                        claim_id=o["claim_id"],
                        text=o["text"],
                        evidence_ids=o.get("evidence_ids", []),
                        dimension=dimension,  # type: ignore[arg-type]
                    )
                    for o in objections
                ],
                evidence_pool=evidence,
            ).model_dump(),
        )
        accepted = [r for r in chk.get("results", []) if r.get("supported")]
        vreq: VerdictRequest = ctx["verdict_request"]
        if accepted:
            cur_adj = dict(vreq.metadata.challenge_adjustments)
            prev = cur_adj.get(dimension, {"score_penalty": 0.0, "confidence_penalty": 0.0})
            cur_adj[dimension] = {
                "score_penalty": min(1.0, prev.get("score_penalty", 0.0) + 0.5),
                "confidence_penalty": min(0.5, prev.get("confidence_penalty", 0.0) + 0.1),
            }
            new_meta = vreq.metadata.model_copy(update={"challenge_adjustments": cur_adj})
            vreq = vreq.model_copy(update={"version": ctx["latest_verdict"].version + 1, "metadata": new_meta})
        else:
            vreq = vreq.model_copy(update={"version": ctx["latest_verdict"].version + 1})

        new_verdict = await self._post(f"{verdict_url}/verdict", vreq.model_dump())
        try:
            saved = await self._post(
                f"{profile_url}/ideas/verdicts",
                {
                    "user_id": ctx["user_id"],
                    "idea_id": idea_id,
                    "title": ctx["title"],
                    "text": ctx["description"],
                    "source": "own",
                    "verdict": new_verdict,
                },
            )
            new_verdict = saved["verdict"]
        except Exception:
            pass

        ctx["verdict_request"] = vreq
        ctx["latest_verdict"] = VerdictResult.model_validate(new_verdict)
        return {
            "verdict": new_verdict,
            "challenge": {
                "accepted_objections": len(accepted),
                "rejected_objections": len(chk.get("results", [])) - len(accepted),
                "details": chk.get("results", []),
            },
        }

    async def whatif_idea(
        self,
        *,
        idea_id: str,
        dimension: str | None = None,
        new_score: float | None = None,
        apply_best: bool = True,
    ) -> dict[str, Any]:
        """U7: Apply what-if change in M11 and persist version + 1 without re-scouting."""
        ctx = self.idea_contexts.get(idea_id)
        if not ctx:
            raise KeyError("Idea context not found for what-if")
        verdict_url = _svc_url("VERDICT_URL", "http://verdict:8000")
        profile_url = _svc_url("PROFILE_SERVICE_URL", "http://profile:8000")

        vreq: VerdictRequest = ctx["verdict_request"].model_copy(
            update={"version": ctx["latest_verdict"].version}
        )
        wreq = WhatIfRequest(
            verdict_request=vreq,
            dimension=dimension,  # type: ignore[arg-type]
            new_score=new_score,
            apply_best=apply_best,
        )
        new_verdict = await self._post(f"{verdict_url}/whatif", wreq.model_dump())
        try:
            saved = await self._post(
                f"{profile_url}/ideas/verdicts",
                {
                    "user_id": ctx["user_id"],
                    "idea_id": idea_id,
                    "title": ctx["title"],
                    "text": ctx["description"],
                    "source": "own",
                    "verdict": new_verdict,
                },
            )
            new_verdict = saved["verdict"]
        except Exception:
            pass
        # Update stored scores so subsequent actions start from v2
        ctx["verdict_request"] = vreq.model_copy(
            update={
                "version": new_verdict["version"],
                "scores": [DimensionScore.model_validate(s) for s in new_verdict["scores"]],
            }
        )
        ctx["latest_verdict"] = VerdictResult.model_validate(new_verdict)
        return {"verdict": new_verdict}

    async def run_discover(
        self,
        *,
        user_id: str,
        profile: StudentProfile,
        niche_wish: str = "",
        max_ideas: int = 3,
    ) -> dict[str, Any]:
        """Discover workflow (Project.pdf Figure 2, steps 1-8, max 3 debate rounds)."""
        run_id = f"disc_{uuid.uuid4().hex[:8]}"
        state = RunState(run_id=run_id, workflow="discover", user_id=user_id, profile=profile)
        self.runs[run_id] = state

        analyst_url = _svc_url("ANALYST_URL", "http://analyst:8000")
        kb_url = _svc_url("KB_URL", "http://kb:8000")
        ideation_url = _svc_url("IDEATION_URL", "http://ideation:8000")
        critic_url = _svc_url("CRITIC_URL", "http://critic:8000")

        # Step 2: Niches (M7 + M6)
        state.push_event("niche_analyst", f"Selecting fitting niches for '{niche_wish or 'general'}'...")
        niche_res = await self._post(
            f"{analyst_url}/analyze",
            {"interests": profile.interests, "niche_wish": niche_wish, "run_id": run_id},
        )
        niches = niche_res.get("niches", [])
        kb_res = await self._post(
            f"{kb_url}/search",
            SearchRequest(query=niche_wish or " ".join(profile.interests) or "developer tools", top_k=10, run_id=run_id).model_dump(),
        )
        evidence_items = [EvidenceItem.model_validate(e) for e in kb_res.get("items", [])]

        # Steps 3-6: Bounded debate loop (max 3 rounds)
        survivors: list[dict[str, Any]] = []
        for rnd in range(1, 4):
            state.push_event("ideator", f"Debate round {rnd}/3: Ideator proposing candidates...")
            id_res = await self._post(
                f"{ideation_url}/ideate",
                {
                    "profile": profile.model_dump(),
                    "niches": niches,
                    "evidence": [e.model_dump() for e in evidence_items],
                    "niche_wish": niche_wish,
                    "max_ideas": max_ideas,
                    "round_num": rnd,
                    "run_id": run_id,
                },
            )
            candidates = id_res.get("ideas", [])

            state.push_event("gap_analyst", f"Round {rnd}/3: Gap Analyst adding complaint evidence...")
            gap_res = await self._post(
                f"{ideation_url}/gaps",
                {"ideas": candidates, "run_id": run_id},
            )
            candidates = gap_res.get("ideas", [])

            round_survivors: list[dict[str, Any]] = []
            for cand in candidates:
                sk_res = await self._post(
                    f"{ideation_url}/skeptic",
                    {
                        "idea_title": cand["title"],
                        "idea_description": cand["description"],
                        "profile": profile.model_dump(),
                        "evidence": [e.model_dump() for e in evidence_items],
                        "estimated_hours": cand.get("estimated_hours"),
                        "run_id": run_id,
                    },
                )
                objs = sk_res.get("objections", [])
                defeated = False
                if objs:
                    chk = await self._post(
                        f"{critic_url}/check",
                        CheckRequest(
                            run_id=run_id,
                            claims=[
                                ClaimItem(
                                    claim_id=o["claim_id"],
                                    text=o["text"],
                                    evidence_ids=o.get("evidence_ids", []),
                                )
                                for o in objs
                            ],
                            evidence_pool=evidence_items,
                        ).model_dump(),
                    )
                    high_supported = [
                        r for r in chk.get("results", [])
                        if r.get("supported") and any(o["claim_id"] == r["claim_id"] and o.get("severity") == "high" for o in objs)
                    ]
                    if high_supported:
                        defeated = True
                if not defeated:
                    round_survivors.append(cand)
            survivors = round_survivors
            if len(survivors) >= max_ideas:
                break

        # Step 7: Validate survivors
        ranked: list[dict[str, Any]] = []
        for cand in survivors[:max_ideas]:
            val = await self.start_validate(
                user_id=user_id,
                profile=profile,
                title=cand["title"],
                description=cand["description"],
                estimated_hours=cand.get("estimated_hours"),
                source="generated",
            )
            v = val.get("verdict")
            if v:
                ranked.append(
                    {
                        "title": cand["title"],
                        "description": cand["description"],
                        "verdict": v,
                        "reason": f"Score {v['score']} ({v['verdict']}, {v['stability']}); weakest: {v['weakest_dimension']}.",
                        "evidence": val.get("evidence", []),
                    }
                )

        order_rank = {"GO": 3, "PIVOT": 2, "INSUFFICIENT_EVIDENCE": 1, "NO-GO": 0}
        ranked.sort(key=lambda x: (order_rank.get(x["verdict"]["verdict"], 0), x["verdict"]["score"]), reverse=True)
        state.ranked_ideas = ranked
        state.status = "completed"
        state.push_event("orchestrator", f"Discover complete: {len(ranked)} ranked ideas.", done=True)
        return state.to_public()
