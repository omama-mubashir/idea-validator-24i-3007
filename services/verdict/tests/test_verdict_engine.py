"""Comprehensive unit tests for M11 Deterministic Verdict Engine."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from services.verdict.src.engine import apply_what_if, evaluate_verdict
from services.verdict.src.main import app
from shared.schemas import (
    DimensionName,
    DimensionScore,
    GoalType,
    StudentProfile,
    VerdictInputMetadata,
    VerdictRequest,
)


def _make_profile(goal: GoalType = "portfolio", hours_per_week: float = 10.0, weeks: int = 12, team: int = 1) -> StudentProfile:
    return StudentProfile(
        user_id="u_test",
        skills=["python", "react"],
        hours_per_week=hours_per_week,
        weeks_available=weeks,
        team_size=team,
        compute="laptop",
        goal=goal,
        interests=["devtools"],
    )


def _make_scores(
    vals: dict[DimensionName, float],
    confs: dict[DimensionName, float] | None = None,
    abstained: set[DimensionName] | None = None,
) -> list[DimensionScore]:
    confs = confs or {}
    abstained = abstained or set()
    out: list[DimensionScore] = []
    for dim, sc in vals.items():
        out.append(
            DimensionScore(
                dimension=dim,
                score=sc,
                confidence=confs.get(dim, 0.8),
                evidence_ids=[] if dim in abstained else [f"card_{dim}#c0"],
                features={"n_sources": 4},
                reason=f"Evidence for {dim}",
                rubric_version=f"{dim}@v1",
                model="test-model",
                abstained=(dim in abstained),
            )
        )
    return out


def _base_req(
    vals: dict[DimensionName, float] | None = None,
    goal: GoalType = "portfolio",
    metadata: VerdictInputMetadata | None = None,
    confs: dict[DimensionName, float] | None = None,
    abstained: set[DimensionName] | None = None,
    hours_per_week: float = 10.0,
    weeks: int = 12,
    team: int = 1,
) -> VerdictRequest:
    default_vals: dict[DimensionName, float] = {
        "demand_pain": 3.5,
        "competition": 2.0,
        "differentiation": 3.0,
        "feasibility": 4.0,
        "risk": 3.5,
        "learning": 4.5,
    }
    return VerdictRequest(
        idea_id="idea_worked",
        version=1,
        run_id="run_test_1",
        profile=_make_profile(goal=goal, hours_per_week=hours_per_week, weeks=weeks, team=team),
        scores=_make_scores(vals or default_vals, confs=confs, abstained=abstained),
        metadata=metadata
        or VerdictInputMetadata(n_sources=5, n_platforms=2, estimated_hours=80.0),
        config_override={"thresholds": {"T_go": 70.0, "T_no": 50.0, "floor": 1.5}},
    )


def test_description_worked_example_exact() -> None:
    """Project.pdf Section 5.4 worked example: 70.5 GO BORDERLINE -> Competition 3.0 -> 73.5 STABLE GO."""
    req = _base_req()
    res = evaluate_verdict(req)
    assert res.score == 70.5
    assert res.verdict == "GO"
    assert res.stability == "BORDERLINE"
    assert res.sensitivity["runs"] == 14
    assert res.sensitivity["flipped"] >= 1
    # Lowering feasibility weight by 20% drops score to ~69.9 -> PIVOT
    feas_flips = [
        f for f in res.sensitivity["flips_detail"] if f["perturbation"] == "weight:feasibility:-20%"
    ]
    assert len(feas_flips) == 1
    assert feas_flips[0]["new_score"] == pytest.approx(69.87, abs=0.05)
    assert feas_flips[0]["new_verdict"] == "PIVOT"

    # What-would-make-GO raises competition from 2.0 to 3.0 -> 73.5 STABLE GO
    comp_proposals = [p for p in res.what_would_make_go if p.dimension == "competition"]
    assert comp_proposals
    res_v2 = apply_what_if(req, dimension="competition", new_score=3.0)
    assert res_v2.version == 2
    assert res_v2.score == 73.5
    assert res_v2.verdict == "GO"
    assert res_v2.stability == "STABLE"


def test_same_idea_different_student_profiles() -> None:
    """Description Sec 2: large idea can be GO for 200h team and NO-GO for 20h solo student."""
    high_scores: dict[DimensionName, float] = {
        "demand_pain": 4.5,
        "competition": 4.0,
        "differentiation": 4.0,
        "feasibility": 4.0,
        "risk": 4.0,
        "learning": 4.0,
    }
    team_req = _base_req(
        vals=high_scores,
        goal="startup",
        hours_per_week=20,
        weeks=10,
        team=1,
        metadata=VerdictInputMetadata(n_sources=5, n_platforms=2, estimated_hours=150.0),
    )
    solo_req = _base_req(
        vals=high_scores,
        goal="startup",
        hours_per_week=2,
        weeks=10,
        team=1,
        metadata=VerdictInputMetadata(n_sources=5, n_platforms=2, estimated_hours=150.0),
    )
    assert evaluate_verdict(team_req).verdict == "GO"
    solo_res = evaluate_verdict(solo_req)
    assert solo_res.verdict == "NO-GO"
    assert solo_res.gates["feasibility"] == "fail"
    assert "130h" in solo_res.gate_details["feasibility"]


def test_hard_gate_evidence() -> None:
    req_few_sources = _base_req(metadata=VerdictInputMetadata(n_sources=2, n_platforms=2))
    res1 = evaluate_verdict(req_few_sources)
    assert res1.verdict == "INSUFFICIENT_EVIDENCE"
    assert res1.gates["evidence"] == "fail"

    req_one_platform = _base_req(metadata=VerdictInputMetadata(n_sources=5, n_platforms=1))
    res2 = evaluate_verdict(req_one_platform)
    assert res2.verdict == "INSUFFICIENT_EVIDENCE"
    assert res2.gates["evidence"] == "fail"


def test_hard_gate_risk_and_duplicate() -> None:
    req_risk = _base_req(
        metadata=VerdictInputMetadata(
            n_sources=5, n_platforms=2, legal_safety_blocker="Scrapes private medical records"
        )
    )
    res_risk = evaluate_verdict(req_risk)
    assert res_risk.verdict == "NO-GO"
    assert res_risk.gates["risk"] == "fail"
    assert "medical records" in res_risk.gate_details["risk"]

    # Duplicate gate fails if differentiation < 3.0, passes if differentiation >= 3.0
    req_dup_fail = _base_req(
        vals={
            "demand_pain": 4.0,
            "competition": 4.0,
            "differentiation": 2.5,
            "feasibility": 4.0,
            "risk": 4.0,
            "learning": 4.0,
        },
        metadata=VerdictInputMetadata(
            n_sources=5, n_platforms=2, duplicate_same_user=True, duplicate_product_name="CloneApp"
        ),
    )
    res_dup_fail = evaluate_verdict(req_dup_fail)
    assert res_dup_fail.verdict == "NO-GO"
    assert res_dup_fail.gates["duplicate"] == "fail"
    assert "CloneApp" in res_dup_fail.gate_details["duplicate"]

    req_dup_pass = _base_req(
        vals={
            "demand_pain": 4.0,
            "competition": 4.0,
            "differentiation": 3.0,
            "feasibility": 4.0,
            "risk": 4.0,
            "learning": 4.0,
        },
        metadata=VerdictInputMetadata(
            n_sources=5, n_platforms=2, duplicate_same_user=True, duplicate_product_name="CloneApp"
        ),
    )
    assert evaluate_verdict(req_dup_pass).gates["duplicate"] == "pass"


def test_threshold_edges_and_floor() -> None:
    # Exact T_go = 70.0 -> GO
    req_70 = _base_req(
        vals={
            "demand_pain": 3.5,
            "competition": 3.5,
            "differentiation": 3.5,
            "feasibility": 3.5,
            "risk": 3.5,
            "learning": 3.5,
        }
    )
    assert evaluate_verdict(req_70).score == 70.0
    assert evaluate_verdict(req_70).verdict == "GO"

    # Exact T_no = 50.0 -> PIVOT
    req_50 = _base_req(
        vals={
            "demand_pain": 2.5,
            "competition": 2.5,
            "differentiation": 2.5,
            "feasibility": 2.5,
            "risk": 2.5,
            "learning": 2.5,
        }
    )
    assert evaluate_verdict(req_50).score == 50.0
    assert evaluate_verdict(req_50).verdict == "PIVOT"

    # Below T_no -> NO-GO
    req_48 = _base_req(
        vals={
            "demand_pain": 2.4,
            "competition": 2.4,
            "differentiation": 2.4,
            "feasibility": 2.4,
            "risk": 2.4,
            "learning": 2.4,
        }
    )
    assert evaluate_verdict(req_48).verdict == "NO-GO"

    # Floor breach on first 5 dimensions (< 1.5) forces PIVOT even if score >= 70
    req_floor = _base_req(
        vals={
            "demand_pain": 5.0,
            "competition": 5.0,
            "differentiation": 5.0,
            "feasibility": 5.0,
            "risk": 1.0,  # below 1.5 floor!
            "learning": 5.0,
        }
    )
    res_floor = evaluate_verdict(req_floor)
    assert res_floor.score > 70.0
    assert res_floor.verdict == "PIVOT"
    assert res_floor.weakest_dimension == "risk"

    # 6th dimension (learning) < 1.5 does NOT trigger floor breach
    req_learning_low = _base_req(
        goal="startup",
        vals={
            "demand_pain": 4.0,
            "competition": 4.0,
            "differentiation": 4.0,
            "feasibility": 4.0,
            "risk": 4.0,
            "learning": 1.0,
        },
    )
    assert evaluate_verdict(req_learning_low).verdict == "GO"


def test_confidence_formula_and_abstention() -> None:
    # 0.7 * 0.2 + 0.3 * (3/5) = 0.14 + 0.18 = 0.32 < 0.5 -> INSUFFICIENT_EVIDENCE
    low_confs: dict[DimensionName, float] = {
        "demand_pain": 0.2,
        "competition": 0.2,
        "differentiation": 0.2,
        "feasibility": 0.2,
        "risk": 0.2,
        "learning": 0.2,
    }
    req = _base_req(confs=low_confs, metadata=VerdictInputMetadata(n_sources=3, n_platforms=2))
    res = evaluate_verdict(req)
    assert res.confidence == pytest.approx(0.32, abs=0.001)
    assert res.verdict == "INSUFFICIENT_EVIDENCE"

    # Abstained scorer triggers INSUFFICIENT_EVIDENCE
    req_abs = _base_req(abstained={"demand_pain"})
    assert evaluate_verdict(req_abs).verdict == "INSUFFICIENT_EVIDENCE"


def test_challenge_penalty_and_determinism() -> None:
    req = _base_req(
        metadata=VerdictInputMetadata(
            n_sources=5,
            n_platforms=2,
            estimated_hours=80.0,
            challenge_adjustments={
                "demand_pain": {"score_penalty": 1.5, "confidence_penalty": 0.1}  # capped at 1.0
            },
        )
    )
    res1 = evaluate_verdict(req)
    res2 = evaluate_verdict(req)
    assert res1.model_dump() == res2.model_dump()
    dp = [s for s in res1.scores if s.dimension == "demand_pain"][0]
    assert dp.score == 2.5  # 3.5 - 1.0 (capped)
    assert dp.confidence == 0.7  # 0.8 - 0.1


def test_verdict_fastapi_endpoints() -> None:
    client = TestClient(app)
    assert client.get("/health").status_code == 200
    assert client.get("/ready").status_code == 200
    req = _base_req()
    r = client.post("/verdict", json=req.model_dump())
    assert r.status_code == 200
    assert r.json()["verdict"] == "GO"
    assert r.json()["score"] == 70.5

    r2 = client.post(
        "/whatif",
        json={"verdict_request": req.model_dump(), "dimension": "competition", "new_score": 3.0},
    )
    assert r2.status_code == 200
    assert r2.json()["version"] == 2
    assert r2.json()["stability"] == "STABLE"
