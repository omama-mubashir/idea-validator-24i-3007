"""M8 Ideator, Gap Analyst, and Skeptic logic grounded strictly in M6 evidence."""

from __future__ import annotations

import json
import os
import re
from typing import Any

import httpx

from shared.schemas import EvidenceItem, StudentProfile


async def _call_hosted_llm(system: str, user_msg: str) -> tuple[str | None, int, int, float]:
    api_key = os.getenv("LLM_API_KEY", "").strip()
    if not api_key:
        return None, 0, 0, 0.0
    base = os.getenv("LLM_API_BASE", "https://api.openai.com/v1").rstrip("/")
    model = os.getenv("LLM_HOSTED_MODEL", "gpt-4o-mini")
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            r = await client.post(
                f"{base}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": model,
                    "temperature": 0.2,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": user_msg},
                    ],
                },
            )
            r.raise_for_status()
            data = r.json()
            txt = data["choices"][0]["message"]["content"]
            usage = data.get("usage", {})
            tin = int(usage.get("prompt_tokens", 300))
            tout = int(usage.get("completion_tokens", 180))
            cost = (tin * 0.00015 + tout * 0.0006) / 1000.0
            return txt, tin, tout, round(cost, 6)
    except Exception:
        return None, 0, 0, 0.0


async def propose_ideas(
    profile: StudentProfile,
    niches: list[dict[str, Any]],
    evidence: list[EvidenceItem],
    niche_wish: str = "",
    max_ideas: int = 3,
    round_num: int = 1,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Ideator: propose ideas citing gap evidence and sized to student hours & skills."""
    # Try hosted LLM if API key configured, otherwise deterministic evidence-grounded generator
    llm_raw, tin, tout, cost = await _call_hosted_llm(
        "Propose scoped software project ideas in JSON array [{title, description, niche, estimated_hours, evidence_ids}]. Cite ONLY provided evidence_ids.",
        json.dumps(
            {
                "profile": profile.model_dump(),
                "niche_wish": niche_wish,
                "niches": [n.get("id") for n in niches[:3]],
                "evidence": [{"id": e.evidence_id, "quote": e.quote[:160], "source": e.source} for e in evidence[:10]],
                "round": round_num,
            }
        ),
    )
    if llm_raw:
        try:
            cleaned = re.sub(r"^```json\s*|\s*```$", "", llm_raw.strip(), flags=re.DOTALL)
            parsed = json.loads(cleaned)
            valid_eids = {e.evidence_id for e in evidence}
            if isinstance(parsed, list) and parsed:
                out = []
                for idx, item in enumerate(parsed[:max_ideas]):
                    eids = [eid for eid in item.get("evidence_ids", []) if eid in valid_eids]
                    if not eids and evidence:
                        eids = [evidence[idx % len(evidence)].evidence_id]
                    out.append(
                        {
                            "idea_key": f"disc_{round_num}_{idx+1}",
                            "title": str(item.get("title", "Scoped Gap Tool"))[:120],
                            "description": str(item.get("description", ""))[:600],
                            "niche": str(item.get("niche", niche_wish or "devtools")),
                            "estimated_hours": float(item.get("estimated_hours", min(profile.total_hours * 0.75, 90))),
                            "evidence_ids": eids,
                            "gaps": [],
                        }
                    )
                return out, {"tokens_in": tin, "tokens_out": tout, "cost_usd": cost, "model": "hosted-llm"}
        except Exception:
            pass

    # Deterministic evidence-grounded Ideator (offline / fallback)
    skills_str = ", ".join(profile.skills[:3]) or "Python, React"
    target_hours = max(24.0, round(profile.total_hours * 0.72, 0))
    proposals: list[dict[str, Any]] = []

    # Group evidence by niche or chunk
    chosen_niches: list[dict[str, Any]] = (
        niches[:max_ideas]
        if niches
        else [{"id": niche_wish or "devtools", "name": niche_wish or "Devtools", "gaps": []}]
    )
    for idx in range(max_ideas):
        niche_obj = chosen_niches[idx % len(chosen_niches)]
        n_id = str(niche_obj.get("id", niche_wish or "devtools"))
        raw_gaps = niche_obj.get("gaps")
        n_gaps: list[dict[str, Any]] = list(raw_gaps) if isinstance(raw_gaps, list) else []
        niche_ev = [e for e in evidence if e.niche == n_id] or evidence
        ev_slice = niche_ev[idx : idx + 3] or evidence[:2]
        eids = [e.evidence_id for e in ev_slice]
        gap_hint = (
            str(n_gaps[0].get("gap_summary", ""))
            if n_gaps and isinstance(n_gaps[0], dict)
            else (ev_slice[0].quote[:110] if ev_slice else f"workflow gap in {n_id}")
        )
        focus_noun = (niche_wish or n_id).replace("_", " ").title()
        suffix = ["Offline Guard", "Diff & Audit CLI", "Local Workspace"][idx % 3]
        if round_num > 1:
            suffix = ["Niche Copilot", "Focused Validator", "Lightweight Checker"][idx % 3]
        title = f"{focus_noun} {suffix} (for {profile.goal})"
        desc = (
            f"Scoped {profile.goal} build ({target_hours:.0f}h using {skills_str}) addressing '{gap_hint[:100]}'. "
            f"Local-first workflow with privacy-safe defaults and automated checks."
        )
        proposals.append(
            {
                "idea_key": f"disc_{round_num}_{idx+1}",
                "title": title[:120],
                "description": desc,
                "niche": n_id,
                "estimated_hours": target_hours,
                "evidence_ids": eids,
                "gaps": [gap_hint[:160]],
            }
        )
    return proposals, {"tokens_in": 0, "tokens_out": 0, "cost_usd": 0.0, "model": "ideator-grounded-v1"}


def build_skeptic_objections(
    idea_title: str,
    idea_description: str,
    evidence: list[EvidenceItem],
    profile: StudentProfile,
    estimated_hours: float | None = None,
    target_dimension: str | None = None,
) -> list[dict[str, Any]]:
    """Skeptic: produce evidence-backed objections (competition overlap, pain weakness, or hours)."""
    objections: list[dict[str, Any]] = []
    title_words = {w for w in re.findall(r"[a-z0-9]{4,}", idea_title.lower())}

    # Look for existing similar tools in KB evidence
    competitor_ev = []
    for ev in evidence:
        ev_words = set(re.findall(r"[a-z0-9]{4,}", f"{ev.title or ''} {ev.quote}".lower()))
        if len(title_words & ev_words) >= 1:
            competitor_ev.append(ev)

    if (target_dimension in (None, "competition", "differentiation")) and competitor_ev:
        top = competitor_ev[0]
        objections.append(
            {
                "claim_id": "skeptic_comp_1",
                "dimension": target_dimension if target_dimension in {"competition", "differentiation"} else "competition",
                "text": f"Existing tool '{top.title or top.card_id}' already addresses overlapping workflow in {top.source}.",
                "evidence_ids": [top.evidence_id],
                "severity": "medium",
            }
        )

    if target_dimension in (None, "demand_pain") and len(evidence) < 4:
        eids = [e.evidence_id for e in evidence[:2]]
        if eids:
            objections.append(
                {
                    "claim_id": "skeptic_demand_1",
                    "dimension": "demand_pain",
                    "text": f"Demand evidence is concentrated in only {len(evidence)} retrieved cards; broader urgency needs verification.",
                    "evidence_ids": eids,
                    "severity": "medium",
                }
            )

    if estimated_hours is not None and estimated_hours > profile.total_hours:
        eids = [e.evidence_id for e in evidence[:1]]
        objections.append(
            {
                "claim_id": "skeptic_feas_1",
                "dimension": "feasibility",
                "text": f"Estimated build effort ({estimated_hours:.0f}h) exceeds student capacity ({profile.total_hours:.0f}h).",
                "evidence_ids": eids,
                "severity": "high",
            }
        )

    return objections
