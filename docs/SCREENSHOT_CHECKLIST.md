# Screenshot Checklist (Description Section 6.3)

- **Student:** Omama Mubashir | **Roll No:** 24I-3007 | **Section:** A
- **Folder:** `docs/screenshots/`
- **GitHub Repository:** https://github.com/omama-mubashir/idea-validator-24i-3007

All live UI, AgenticOps, Kubernetes (`kind` + Calico), Trivy/`kubeconform`, and GitHub Actions/PR screenshots below were captured from real executions on 2026-12-06 using headless Playwright (`d:/Projects/tools/pw`) and saved terminal evidence (`docs/evidence/`). Only Jenkins pipeline screenshots were not captured because Jenkins container startup was abandoned due to the submission deadline.

| # | Required Screenshot | Status | Artifact File | One-Line Caption |
| :--- | :--- | :--- | :--- | :--- |
| S1a | Protected `main` rules | Captured | `docs/screenshots/gh_branch_protection.png` | GitHub protected `main` branch configuration (`enforce_admins: true`, 17 required checks, solo 0-reviewer rule). |
| S1b | PR with required checks | Captured | `docs/screenshots/gh_pr_required_checks.png` | PR #1 (`feat/k8s-deployment`) merged to protected `main` after passing all 18/18 checks. |
| S2 | Merge-conflict PR | Captured | `docs/screenshots/gh_merge_conflict_pr.png` | PR #4 (`conflict/gh-demo-b`) resolving a deliberate `CONFLICT (add/add)` on `docs/CONFLICT_DEMO.md` cleanly on GitHub. |
| S3a | Green GitHub Actions run | Captured | `docs/screenshots/gh_actions_green.png` | All 17 GitHub Actions jobs (`lint-type-test`, `ui-component-tests`, `manifest-validation`, 14 `docker-build-and-scan`) passing on run `47679767312`. |
| S3b | Failing GitHub Actions run | Captured | `docs/screenshots/gh_actions_failing.png` | Deliberate failing test in PR #5 (`ci/failing-demo`) failing `lint-type-test` on run `47680069936` before fix & re-run to green. |
| S4 | Green and failing Jenkins runs | **NOT RUN** | — *(abandoned before deadline)* | Jenkins `Jenkinsfile` & scripts committed; runtime execution & UI screenshots skipped due to submission time cutoff. |
| S5 | All pods running (`idea-validator`) & `kubectl top` | Captured | `docs/screenshots/k8s_pods_top.png` | All 18 pods (`Running`), 2 completed jobs (`evaluation-job`, `model-import-job`), HPA, 5 NetworkPolicies, and `kubectl top pods` on `kind-idea-val`. |
| S6 | Rollout and rollback | Captured | `docs/screenshots/k8s_rollout_undo.png` | Good `gateway` rollout (`maxUnavailable: 0`), deliberate bad image blocked in `ImagePullBackOff`, and recovery via `kubectl rollout undo`. |
| S7 | NetworkPolicy test | Captured | `docs/screenshots/k8s_network_policy.png` | `scripts/verify_network_policy.sh`: Calico blocks `verdict` egress while permitting `tools` (M5) external HTTPS (`200`). |
| S7b | Kubeconform & Trivy clean scan | Captured | `docs/screenshots/trivy_kubeconform.png` | `kubeconform -strict` (`50/50 valid`) and `trivy image --severity CRITICAL` (`0 CRITICAL` across all 16 images). |
| S8 | UI: Profile screen (U1) | Captured | `docs/screenshots/ui_profile.png` | Student profile form storing skills, hours/week, weeks, compute, and goal (`v2`). |
| S9 | UI: Discover ranked results (U2) | Captured | `docs/screenshots/ui_discover.png` | Ranked Discover proposals grounded in KB gaps with per-idea M11 verdicts. |
| S10a | UI: Approval prompt (U4) | Captured | `docs/screenshots/ui_approval_prompt.png` | U4 interactive budget approval gate pausing Validate before expensive deep search. |
| S10b | UI: Verdict card + live progress (U3, U6) | Captured | `docs/screenshots/ui_verdict_card.png` | Live SSE agent steps, hard gates, six rubric scores with clickable KB evidence citations, and sensitivity card. |
| S11 | UI: Challenge result (U8) | Captured | `docs/screenshots/ui_challenge.png` | Critic-verified Skeptic objection adjusting score (`v2`) with cited KB evidence. |
| S12 | UI: What-If version 2/3 (U7) | Captured | `docs/screenshots/ui_whatif_v2.png` | Applying what-would-make-GO proposal on `Client-Side OpenAPI Spec Line-Error Linter` creating `v2` (`74.7 GO BORDERLINE`). |
| S13 | UI: `INSUFFICIENT_EVIDENCE` view (U10) | Captured | `docs/screenshots/ui_insufficient_evidence.png` | System abstains on `"Cryogenic Quantum Microwave Resonator Calibrator"` with explicit missing-sources explanation. |
| S13b | UI: History & Compare view (U9) | Captured | `docs/screenshots/ui_history_compare.png` | Side-by-side comparison of two validated ideas across all six rubric dimensions. |
| S14a | UI: AgenticOps & Niches tab | Captured | `docs/screenshots/ui_agenticops_niches.png` | Live AgenticOps telemetry and M7 niche/trend breakdown inside the web SPA. |
| S14b | AgenticOps HTML Dashboard | Captured | `docs/screenshots/agentops_dashboard.png` | Standalone M13 AgenticOps dashboard showing per-agent latencies, run count, spend, cache rate, and drift metrics. |
| S15 | Retrieval & Model Evaluation results | Captured | `docs/screenshots/retrieval_and_eval.png` | Hybrid retrieval ablation (`Recall@5=1.0`, `MRR=0.9773`), verdict tuning (`90.0%`), and executed LoRA / baseline outputs. |
