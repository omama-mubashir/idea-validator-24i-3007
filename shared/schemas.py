"""Canonical Pydantic v2 schemas for all Idea Validator modules (Guide Section 2)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field

DimensionName = Literal[
    "demand_pain",
    "competition",
    "differentiation",
    "feasibility",
    "risk",
    "learning",
]

GoalType = Literal["startup", "portfolio", "course_project"]
ComputeType = Literal["laptop", "free_gpu", "paid"]
VerdictType = Literal["GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE"]
StabilityType = Literal["STABLE", "BORDERLINE"]


def utc_now_iso() -> str:
    """Return an ISO-8601 UTC timestamp string."""
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# Section 2.1: Idea Card & Student Profile
# ---------------------------------------------------------------------------


class IdeaCard(BaseModel):
    """Canonical idea card stored in M6 Knowledge Base."""

    id: str
    name: str
    summary: str
    problem: str = ""
    customer: str = ""
    niche_tags: list[str] = Field(default_factory=list)
    stage: str = "unknown"
    funding_usd: float | None = None
    source: str
    url: str
    published_at: str
    fetched_at: str = Field(default_factory=utc_now_iso)
    text: str


class StudentProfile(BaseModel):
    """Student profile stored in M2 and used in discovery & feasibility."""

    user_id: str
    skills: list[str] = Field(default_factory=list)
    hours_per_week: float = Field(gt=0, default=10.0)
    weeks_available: int = Field(gt=0, default=12)
    team_size: int = Field(ge=1, default=1)
    compute: ComputeType = "laptop"
    goal: GoalType = "portfolio"
    interests: list[str] = Field(default_factory=list)
    profile_version: int = 1

    @property
    def total_hours(self) -> float:
        """Total available person-hours for the project."""
        return float(self.hours_per_week) * float(self.weeks_available) * float(self.team_size)


# ---------------------------------------------------------------------------
# Section 2.2: Evidence Item & Dimension Score
# ---------------------------------------------------------------------------


class EvidenceItem(BaseModel):
    """Evidence snippet retrieved from M6 with immutable card citation."""

    evidence_id: str
    card_id: str
    quote: str
    source: str
    url: str
    retrieved_at: str = Field(default_factory=utc_now_iso)
    niche: str | None = None
    relevance_score: float | None = None
    title: str | None = None


class DimensionScore(BaseModel):
    """Score for one of the six evaluation dimensions (0..5)."""

    dimension: DimensionName
    score: float = Field(ge=0.0, le=5.0)
    confidence: float = Field(ge=0.0, le=1.0)
    evidence_ids: list[str] = Field(default_factory=list)
    features: dict[str, Any] = Field(default_factory=dict)
    reason: str
    rubric_version: str
    model: str
    abstained: bool = False


# ---------------------------------------------------------------------------
# Section 2.3: Verdict & Trace Record
# ---------------------------------------------------------------------------


class WhatIfProposal(BaseModel):
    """Proposed single change that flips a non-GO or borderline verdict."""

    change: str
    dimension: DimensionName | None = None
    target_score: float | None = None
    new_score: float
    new_verdict: VerdictType
    new_stability: StabilityType = "STABLE"
    delta: float = 0.0


class SensitivityRun(BaseModel):
    """Details of one perturbation run in sensitivity analysis."""

    perturbation: str
    new_score: float
    new_verdict: VerdictType
    flipped: bool


class VerdictInputMetadata(BaseModel):
    """Quantitative and gate metadata passed alongside the six dimension scores to M11."""

    n_sources: int = 0
    n_platforms: int = 0
    estimated_hours: float | None = None
    legal_safety_blocker: str | None = None
    duplicate_product_name: str | None = None
    duplicate_same_user: bool = False
    challenge_adjustments: dict[str, dict[str, float]] = Field(default_factory=dict)


class VerdictRequest(BaseModel):
    """Input payload for M11 POST /verdict."""

    idea_id: str
    version: int = 1
    run_id: str
    profile: StudentProfile
    scores: list[DimensionScore]
    metadata: VerdictInputMetadata = Field(default_factory=VerdictInputMetadata)
    config_override: dict[str, Any] | None = None


class WhatIfRequest(BaseModel):
    """Input payload for M11 POST /whatif."""

    verdict_request: VerdictRequest
    dimension: DimensionName | None = None
    new_score: float | None = None
    apply_best: bool = True


class VerdictResult(BaseModel):
    """Deterministic verdict output from M11."""

    idea_id: str
    version: int
    run_id: str
    verdict: VerdictType
    stability: StabilityType
    score: float
    confidence: float
    gates: dict[str, str]
    gate_details: dict[str, str] = Field(default_factory=dict)
    weights: dict[str, float]
    thresholds: dict[str, float]
    scores: list[DimensionScore]
    weakest_dimension: str
    what_would_make_go: list[WhatIfProposal] = Field(default_factory=list)
    sensitivity: dict[str, Any] = Field(default_factory=dict)
    versions: dict[str, str]
    insufficient_reasons: list[str] = Field(default_factory=list)


class TraceRecord(BaseModel):
    """Telemetry trace event sent to M13 AgenticOps."""

    run_id: str
    step_id: int
    parent_step: int | None = None
    agent: str
    kind: Literal["tool_call", "llm_call", "decision"]
    tool: str | None = None
    input: Any = None
    output: Any = None
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float = 0.0
    latency_ms: float = 0.0
    retries: int = 0
    model: str | None = None
    cache_hit: bool = False
    error: str | None = None
    ts: str = Field(default_factory=utc_now_iso)


# ---------------------------------------------------------------------------
# Internal API Contracts (Guide Section 3)
# ---------------------------------------------------------------------------


class FetchRequest(BaseModel):
    """M5 POST /fetch request from M4 Scouts."""

    url: str
    source: str
    params: dict[str, Any] = Field(default_factory=dict)
    run_id: str | None = None
    bypass_cache: bool = False


class FetchResponse(BaseModel):
    """M5 POST /fetch sanitized response."""

    url: str
    source: str
    status_code: int
    content_type: str
    data: Any
    sanitized_text: str = ""
    injections_stripped: int = 0
    blocked_reasons: list[str] = Field(default_factory=list)
    cache_hit: bool = False
    fetched_at: str = Field(default_factory=utc_now_iso)


class SearchRequest(BaseModel):
    """M6 POST /search hybrid retrieval request."""

    query: str
    top_k: int = Field(default=10, ge=1, le=100)
    source: str | None = None
    niche: str | None = None
    date_from: str | None = None
    date_to: str | None = None
    run_id: str | None = None


class SearchResponse(BaseModel):
    """M6 POST /search ranked evidence items."""

    query: str
    items: list[EvidenceItem]
    total_candidates: int = 0
    latency_ms: float = 0.0
    cache_hit: bool = False


class ScoreRequest(BaseModel):
    """M10 POST /score request."""

    idea_title: str
    idea_description: str
    dimension: DimensionName
    rubric_version: str
    rubric_text: str
    evidence: list[EvidenceItem]
    features: dict[str, Any] = Field(default_factory=dict)
    profile: StudentProfile | None = None
    run_id: str | None = None


class ClaimItem(BaseModel):
    """Single claim checked by M12 Critic."""

    claim_id: str
    text: str
    evidence_ids: list[str] = Field(default_factory=list)
    dimension: DimensionName | None = None


class CheckRequest(BaseModel):
    """M12 POST /check request."""

    run_id: str
    claims: list[ClaimItem]
    evidence_pool: list[EvidenceItem] = Field(default_factory=list)
    user_input: str | None = None
    projected_cost_usd: float | None = None
    budget_limit_usd: float | None = None


class ClaimVerdict(BaseModel):
    """Result for one claim checked by M12."""

    claim_id: str
    supported: bool
    reason: str
    valid_evidence_ids: list[str] = Field(default_factory=list)


class CheckResponse(BaseModel):
    """M12 POST /check response."""

    passed_input_rail: bool = True
    requires_approval: bool = False
    approval_reason: str | None = None
    injection_detected: bool = False
    results: list[ClaimVerdict] = Field(default_factory=list)
