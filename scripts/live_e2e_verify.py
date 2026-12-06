"""Live end-to-end verification against running UI (:5173) -> Gateway (:8000) -> all M2-M13 services."""

from __future__ import annotations

import json
import os
import uuid
from pathlib import Path

import httpx


def main() -> None:
    ui_base = os.getenv("UI_BASE_URL", "http://127.0.0.1:5173").rstrip("/")
    agentops_base = os.getenv("AGENTOPS_BASE_URL", "http://127.0.0.1:8113").rstrip("/")
    api = f"{ui_base}/api"
    results: dict = {}

    with httpx.Client(timeout=45.0) as client:
        # 0. Verify UI serves index.html and runtime config.js
        r_idx = client.get(f"{ui_base}/")
        r_cfg = client.get(f"{ui_base}/config.js")
        assert r_idx.status_code == 200
        assert r_cfg.status_code == 200
        assert "API_BASE_URL" in r_cfg.text
        results["ui_served"] = True

        # 1. U1: Sign up, log in, update profile
        email = f"omama_{uuid.uuid4().hex[:6]}@nu.edu.pk"
        r_reg = client.post(f"{api}/auth/register", json={"email": email, "password": "cs4032pass"})
        assert r_reg.status_code == 200, r_reg.text
        token = r_reg.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        prof = client.get(f"{api}/profile", headers=headers).json()
        prof["skills"] = ["python", "react", "sqlite"]
        prof["hours_per_week"] = 12
        prof["weeks_available"] = 10
        prof["goal"] = "portfolio"
        prof["interests"] = ["devtools", "data_engineering"]
        prof_v2 = client.put(f"{api}/profile", json=prof, headers=headers).json()
        assert prof_v2["profile_version"] == 2
        results["U1_profile"] = {"profile_version": prof_v2["profile_version"], "goal": prof_v2["goal"]}

        # 2. U3 + U4 + U6: Validate with deep_search -> approval pause -> decline -> verdict card
        r_val = client.post(
            f"{api}/validate",
            headers=headers,
            json={
                "title": "Local SQLite Schema Diff & Rollback CLI",
                "description": "Offline CLI that compares SQLite migrations, warns on destructive drops, and generates rollback SQL.",
                "deep_search": True,
                "estimated_hours": 65,
            },
        )
        assert r_val.status_code == 200, r_val.text
        run1 = r_val.json()
        assert run1["status"] == "awaiting_approval"
        r_app = client.post(f"{api}/runs/{run1['run_id']}/approve", headers=headers, json={"approved": False})
        assert r_app.status_code == 200, r_app.text
        done1 = r_app.json()
        assert done1["status"] == "completed"
        v1 = done1["verdict"]
        results["U4_approval_and_U6_verdict"] = {
            "run_id": run1["run_id"],
            "idea_id": v1["idea_id"],
            "verdict": v1["verdict"],
            "stability": v1["stability"],
            "score": v1["score"],
            "confidence": v1["confidence"],
        }

        # 3. U8: Challenge claim on v1
        r_chl = client.post(
            f"{api}/ideas/{v1['idea_id']}/challenge",
            headers=headers,
            json={
                "dimension": "competition",
                "claim_text": "Existing tools already cover overlapping SQLite workflow",
                "evidence_ids": [e["evidence_id"] for e in done1["evidence"][:1]],
            },
        )
        assert r_chl.status_code == 200, r_chl.text
        chl_data = r_chl.json()
        results["U8_challenge"] = {
            "new_version": chl_data["verdict"]["version"],
            "new_score": chl_data["verdict"]["score"],
            "challenge": chl_data["challenge"],
        }

        # 4. U7: What-If creating next version
        r_wi = client.post(
            f"{api}/ideas/{v1['idea_id']}/whatif",
            headers=headers,
            json={"dimension": "competition", "new_score": 4.5, "apply_best": False},
        )
        assert r_wi.status_code == 200, r_wi.text
        wi_v = r_wi.json()["verdict"]
        results["U7_whatif"] = {
            "version": wi_v["version"],
            "score": wi_v["score"],
            "verdict": wi_v["verdict"],
            "stability": wi_v["stability"],
        }

        # 5. U5 + U10: Clarifying question + second idea (NO-GO oversized hours)
        r_clar = client.post(
            f"{api}/validate",
            headers=headers,
            json={"title": "Cloud IDE Clone", "description": "Cloud IDE with microVMs"},
        )
        assert r_clar.status_code == 200, r_clar.text
        clar_run = r_clar.json()
        assert clar_run["status"] == "awaiting_clarification"
        r_ans = client.post(
            f"{api}/runs/{clar_run['run_id']}/answer",
            headers=headers,
            json={"answers": {"estimated_hours": 350}},
        )
        assert r_ans.status_code == 200, r_ans.text
        nogo_v = r_ans.json()["verdict"]
        assert nogo_v["verdict"] == "NO-GO"
        results["U5_clarify_nogo"] = {
            "verdict": nogo_v["verdict"],
            "gates": nogo_v["gates"],
            "gate_details": nogo_v["gate_details"],
        }

        # 6. U9: History, versions, and 6-dimension compare
        r_ideas = client.get(f"{api}/ideas", headers=headers).json()
        assert len(r_ideas["ideas"]) >= 2
        r_cmp = client.get(
            f"{api}/compare",
            headers=headers,
            params={"left": v1["idea_id"], "right": nogo_v["idea_id"]},
        ).json()
        assert "left" in r_cmp and "right" in r_cmp
        results["U9_history_compare"] = {"ideas_count": len(r_ideas["ideas"])}

        # 7. U2: Discover ranked ideas
        r_disc = client.post(
            f"{api}/discover",
            headers=headers,
            json={"niche_wish": "devtools", "max_ideas": 2},
        )
        assert r_disc.status_code == 200, r_disc.text
        disc = r_disc.json()
        assert len(disc["ranked_ideas"]) >= 1
        results["U2_discover"] = {
            "ranked_count": len(disc["ranked_ideas"]),
            "top_title": disc["ranked_ideas"][0]["title"],
            "top_verdict": disc["ranked_ideas"][0]["verdict"]["verdict"],
        }

        # 8. M13 AgenticOps dashboard, trace, replay, drift, and registry
        dash = client.get(f"{api}/dashboard", headers=headers).json()
        trace_r = client.get(f"{agentops_base}/runs/{done1['run_id']}/trace")
        replay_r = client.post(f"{agentops_base}/runs/{done1['run_id']}/replay")
        drift_r = client.get(f"{agentops_base}/drift")
        reg_r = client.get(f"{agentops_base}/registry")
        assert trace_r.status_code == 200
        assert replay_r.status_code == 200
        assert drift_r.status_code == 200
        assert reg_r.status_code == 200
        results["M13_agenticops"] = {
            "dashboard": dash,
            "replayed_steps": replay_r.json()["replayed_steps"],
            "drift_total_cards": drift_r.json()["data_freshness"]["total_cards"],
            "registry_count": reg_r.json()["count"],
        }

    out = Path("eval/results/live_e2e_verification.json")
    out.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print("LIVE E2E VERIFICATION PASSED:", json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
