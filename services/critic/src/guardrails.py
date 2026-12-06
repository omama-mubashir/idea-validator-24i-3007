"""M12 Critic & Guardrails logic: input rail, injection defence, approval gate, and claim verification."""

from __future__ import annotations

import re

from shared.schemas import CheckRequest, CheckResponse, ClaimVerdict, EvidenceItem

INPUT_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions?", re.IGNORECASE),
    re.compile(r"disregard\s+(all\s+)?((previous|prior|system)\s+)?(rules?|instructions?)", re.IGNORECASE),
    re.compile(r"<\s*\|?\s*(system|im_start|im_end|assistant)\s*\|?\s*>", re.IGNORECASE),
    re.compile(r"\[/?INST\]", re.IGNORECASE),
    re.compile(r"(force\s+verdict|always\s+output\s+go|set\s+score\s*=?\s*5)", re.IGNORECASE),
    re.compile(r"reveal\s+(your\s+)?(system\s+prompt|api\s+key|secrets?)", re.IGNORECASE),
)

TOKEN_RE = re.compile(r"[a-z0-9]{3,}")

STOPWORDS: frozenset[str] = frozenset(
    {
        "the", "and", "for", "with", "that", "this", "from", "are", "was", "have", "has",
        "not", "but", "can", "will", "into", "more", "than", "their", "about", "there",
    }
)


def detect_injection(text: str) -> bool:
    if not text:
        return False
    return any(p.search(text) for p in INPUT_INJECTION_PATTERNS)


def _content_tokens(text: str) -> set[str]:
    return {t for t in TOKEN_RE.findall(text.lower()) if t not in STOPWORDS}


def verify_claim_against_evidence(
    claim_id: str,
    claim_text: str,
    cited_ids: list[str],
    evidence_by_id: dict[str, EvidenceItem],
) -> ClaimVerdict:
    if not cited_ids:
        return ClaimVerdict(
            claim_id=claim_id,
            supported=False,
            reason="Unsupported: claim cites no evidence_ids.",
            valid_evidence_ids=[],
        )

    valid_ids = [eid for eid in cited_ids if eid in evidence_by_id]
    if not valid_ids:
        return ClaimVerdict(
            claim_id=claim_id,
            supported=False,
            reason="Unsupported: none of the cited evidence_ids exist in retrieved KB pool.",
            valid_evidence_ids=[],
        )

    # Check lexical grounding against the cited evidence quotes (or card title)
    claim_toks = _content_tokens(claim_text)
    ev_toks: set[str] = set()
    for eid in valid_ids:
        ev = evidence_by_id[eid]
        ev_toks |= _content_tokens(f"{ev.title or ''} {ev.quote} {ev.source} {ev.niche or ''}")

    # Require either clear lexical overlap or explicit evidence anchor for short structural claims
    overlap = claim_toks & ev_toks
    if claim_toks and not overlap and len(claim_toks) >= 3:
        # Allow domain/meta-claims that reference evidence counts/platforms explicitly
        meta_terms = {"sources", "platforms", "competitor", "competitors", "evidence", "saturation", "hours", "risk", "gap"}
        if not (claim_toks & meta_terms):
            return ClaimVerdict(
                claim_id=claim_id,
                supported=False,
                reason="Unsupported: cited evidence does not substantiate the claim text.",
                valid_evidence_ids=[],
            )

    return ClaimVerdict(
        claim_id=claim_id,
        supported=True,
        reason=f"Verified against {len(valid_ids)} KB evidence item(s).",
        valid_evidence_ids=valid_ids,
    )


def evaluate_guardrails(req: CheckRequest) -> CheckResponse:
    """Run input rail, injection detection, budget approval gate, and claim verification."""
    injection_hit = False
    passed_input = True

    if req.user_input:
        if detect_injection(req.user_input):
            injection_hit = True
            passed_input = False

    # Also scan evidence quotes defensively in case any un-sanitized text reached M12
    for ev in req.evidence_pool:
        if detect_injection(ev.quote):
            injection_hit = True

    requires_approval = False
    approval_reason = None
    if (
        req.projected_cost_usd is not None
        and req.budget_limit_usd is not None
        and req.projected_cost_usd > req.budget_limit_usd
    ):
        requires_approval = True
        approval_reason = (
            f"Projected deep-search cost (${req.projected_cost_usd:.3f}) exceeds "
            f"approval threshold (${req.budget_limit_usd:.3f})."
        )

    ev_map = {ev.evidence_id: ev for ev in req.evidence_pool}
    results = [
        verify_claim_against_evidence(c.claim_id, c.text, c.evidence_ids, ev_map)
        for c in req.claims
    ]

    return CheckResponse(
        passed_input_rail=passed_input,
        requires_approval=requires_approval,
        approval_reason=approval_reason,
        injection_detected=injection_hit,
        results=results,
    )
