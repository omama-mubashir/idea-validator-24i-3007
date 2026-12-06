# Screenshot Checklist (Description Section 6.3)

- **Student:** Omama Mubashir | **Roll No:** 24I-3007 | **Section:** A
- **Folder:** `docs/screenshots/`

> Note: Automated Chrome DevTools capture could not run in this environment because Chrome remote debugging (`DevToolsActivePort`) and live Docker/K8s/GitHub/Jenkins sessions were unavailable. All backend/UI logic was verified via `scripts/live_e2e_verify.py` and `vitest`, and exact capture commands/URLs are listed below.

| # | Required Screenshot | Status | Capture URL / Command | One-Line Caption |
| :--- | :--- | :--- | :--- | :--- |
| S1 | Protected `main` & PR with required checks | TODO (Manual) | GitHub Repo → Settings → Branches & PR tab | Protected `main` branch enforcing GitHub Actions PR checks (solo self-review workflow). |
| S2 | Merge-conflict PR | TODO (Manual) | GitHub PR / `git show af33ca2` | Deliberate merge conflict on `config/verdict_rules.yaml` resolved cleanly in PR #9. |
| S3 | Green and failing GitHub Actions runs | TODO (Manual) | GitHub Repo → Actions tab | PR checks workflow showing a failed check run and a passing all-green run. |
| S4 | Green and failing Jenkins runs | TODO (Manual) | Jenkins UI → Pipeline stages | Jenkins CI/CD pipeline showing stage failure stop and green deploy + nightly eval. |
| S5 | All pods running (`idea-validator`) | TODO (Manual) | `kubectl get pods -n idea-validator` | All M1–M13 microservices, Postgres, Redis, and Qdrant running Ready in `idea-validator`. |
| S6 | Rollout and rollback | TODO (Manual) | `kubectl set image` + `kubectl rollout undo deployment/gateway -n idea-validator` | Bad image rollout blocked by `maxUnavailable: 0` and restored via `kubectl rollout undo`. |
| S7 | NetworkPolicy test | TODO (Manual) | `bash scripts/verify_network_policy.sh idea-validator` | Default-deny egress blocking `verdict` pod while allowing external fetch from `tools` (M5). |
| S8 | UI: Profile screen (U1) | TODO (Manual) | `http://127.0.0.1:5173` → Profile tab | Student profile form storing skills, hours/week, weeks, compute, and goal (`v2`). |
| S9 | UI: Discover ranked results (U2) | TODO (Manual) | `http://127.0.0.1:5173` → Discover tab (`devtools`) | Ranked Discover proposals grounded in KB gaps with per-idea M11 verdicts. |
| S10 | UI: Verdict card + live progress (U3, U6) | TODO (Manual) | `http://127.0.0.1:5173` → Validate tab | Live SSE agent steps, hard gates, six rubric scores with citations, and sensitivity card. |
| S11 | UI: Challenge result (U8) | TODO (Manual) | Click `Challenge` on Verdict Card | Critic-verified Skeptic objection adjusting score (`77.3 -> 75.8`) in version 2. |
| S12 | UI: What-If version 2/3 (U7) | TODO (Manual) | Click `Apply & Create v2/v3` | Applying what-would-make-GO change and computing new version in M11. |
| S13 | UI: `INSUFFICIENT_EVIDENCE` view (U10) | TODO (Manual) | Validate `"Cryogenic Quantum Microwave Resonator Calibrator"` | System abstains with explicit missing-sources explanation rather than guessing. |
| S14 | Trace, AgenticOps dashboard & Drift report | TODO (Manual) | `http://127.0.0.1:8113/dashboard/html` & `/drift` & `traces/*.jsonl` | M13 AgenticOps dashboard showing per-agent latencies, cost/run, cache rate, and KB drift. |
| S15 | Retrieval result & Fine-tuning comparison | TODO (CLI/JSON) | `python -m eval.retrieval.evaluate_retrieval` & `python -m jobs.finetune.evaluate_models` | Hybrid retrieval (`Recall@5=1.0`, `MRR=0.9773`) and M10t model comparison outputs. |
