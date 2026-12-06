# CS4032 Semester Project Report: Idea Generator with Go / No-Go

**Course:** CS4032 Software Construction and Development  
**Institution:** National University of Computer and Emerging Sciences (FAST-NUCES), Department of Software Engineering  
**Student:** Omama Mubashir | **Roll No:** 24I-3007 | **Section:** A  
**GitHub Repository:** https://github.com/omama-mubashir/idea-validator-24i-3007  
**Date:** December 6, 2026  

> **Solo Project Adaptation:** This project was engineered, deployed, tested, labelled, and self-reviewed solely by Omama Mubashir (24I-3007, Section A), with 13 local PRs (`#1`–`#13`, incl. local conflict PR `#9`) and 7 GitHub PRs on protected `main` (using automated CI checks + written self-review checklists in place of a second reviewer, and a two-pass consistency audit on the 20-idea labelled set).

---

## 1. Summary & Architecture Reconciliations

The **Idea Generator with Go / No-Go** collects real product/problem signals from Hacker News, GitHub, and Dev.to, organizes them into niche/trend maps (M7), proposes profile-fitted ideas through a bounded multi-agent debate (**Discover**, M8+M12), and evaluates ideas via parallel rubric-anchored scorers (M9+M10) feeding a **100% deterministic code Verdict Engine (M11)** (**Validate**).

### Reconciliations vs. Specification Figures
1. **M1 Gateway → M2 & M3 Routing:** Description Fig 1 connects M1 only to M3, whereas Fig 2 Step 1 and Guide Sec 3 route `/auth/*`, `/profile`, and `/ideas/*` through M1 to M2. M1 (`gateway`) acts as the sole public entry point for JWT auth, rate limits, M2 proxies, and M3 orchestration.
2. **M11 Call Path & Challenge Loop:** M3 drives Discover/Validate sequentially, invoking M9+M10 for Step 3, M7 for Step 4, M11 for Steps 5 & 7, and M8+M12 for Step 6 / Challenge.
3. **`BORDERLINE` Representation:** Fig 4 shows a terminal `BORDERLINE` box while Description Sec 5.4 and Guide Sec 2.3 emit `verdict: "GO"` with `stability: "BORDERLINE"` and `sensitivity.flips_detail`. We follow Guide Sec 2.3 JSON.
4. **Offline Calibrated Scorer & CPU LoRA Scope:** Without a CUDA GPU or `LLM_API_KEY`, M10 runs a schema-validated, evidence-citing calibrated fallback (`m10-calibrated-fallback@v1`). All metrics below report only real executed runs; unrun GPU/hosted/Jenkins items are marked `NOT_RUN`.

---

## 2. Modules (M1–M14) & System Architecture

![High-Level Architecture](architecture_figure.png)

| Module | Implementation Path | Core Responsibility |
| :--- | :--- | :--- |
| **M1 Web UI + Gateway** | `services/ui/`, `services/gateway/` | React SPA with runtime `config.js` (`/api`); FastAPI JWT auth, sliding-window rate limits, Pydantic validation, SSE stream |
| **M2 Profile, Session & Cache** | `services/profile/` | Layered `routes/services/repositories`, Postgres SQL migrations (SQLite fallback), Redis cache keyed by `profile + rubric + weights` versions |
| **M3 Orchestrator** | `services/orchestrator/` | Discover (max 3 debate rounds) & Validate state machines, U4 budget approval, U5 clarification, SSE progress events |
| **M4 Scouts & M5 Tools** | `services/scouts/`, `services/tools/` | HN, GitHub, Dev.to scouts; M5 sole internet exit (`POST /fetch`): allow-list, `robots.txt`, rate limits, cache, prompt-injection sanitizer |
| **M6 KB & M6i Ingestion** | `services/kb/`, `jobs/ingestion/` | Idempotent ingestion (1,702 cards, 3,552 chunks), hybrid BM25 + 256-d dense RRF + rerank, Qdrant sync, date/source/niche filters |
| **M7 Niche & Trend Analyst** | `services/analyst/` | Niche clustering, monthly time series, trend slope (`rising`/`flat`/`saturated`), gap & feature extraction |
| **M8 Ideation & M9 Validators** | `services/ideation/`, `services/validators/` | Ideator, Gap Analyst, Skeptic; 4 parallel scorers enforcing `evidence_id` citation or abstaining (`abstained=True`) |
| **M10 Scorer & M10t Fine-Tune** | `services/scorer/`, `jobs/finetune/` | Containerized `/score` server (retry once + fallback); 360-example JSONL dataset + LoRA scripts (`train_lora.py`, `colab_finetune.ipynb`) |
| **M11 Verdict & M12 Critic** | `services/verdict/`, `services/critic/` | Deterministic M11 gates/weighted score/sensitivity; M12 input injection rail, approval gate & claim-vs-evidence verification |
| **M13 AgenticOps & M14 Platform** | `services/agentops/`, `.github/`, `k8s/` | JSONL traces, deterministic replay, drift, `/metrics` + dashboard; GitHub Actions, Jenkinsfile, 16 Dockerfiles, K8s `NetworkPolicy` |

---

## 3. Verdict Design, Worked Example & Tuning

- **Hard Gates (Figure 4 order):** (1) Evidence `>=3` sources across `>=2` platforms & 0 abstentions → `INSUFFICIENT_EVIDENCE`; (2) Feasibility `estimated_hours <= capacity` → `NO-GO`; (3) Risk blocker → `NO-GO`; (4) Duplicate clone unless `differentiation >= 3.0` → `NO-GO`.
- **Weighted Score, Confidence & Stability:** `score = sum(w_i * s_i) / 5` (`Startup 25/20/20/15/15/5`, `Portfolio 15/15/15/25/10/20`, `Course 10/10/15/35/10/20`). `confidence = 0.7 * mean(dim_conf) + 0.3 * min(1, sources/5)` (`<0.5 -> INSUFFICIENT_EVIDENCE`). Sensitivity runs 14 perturbations (`+/-20%` weight shifts + `+/-1.0` on least-confident dimension).
- **Worked Example (Sec 5.4, `pytest` verified):** `Portfolio` scores `3.5/2.0/3.0/4.0/3.5/4.5` → `70.5 GO`, flipping to `69.87 (~69.9) PIVOT` under `-20%` Feasibility (`BORDERLINE`); What-If (`Competition 2.0->3.0`) yields `73.5 STABLE GO` (`73.07` under shift).
- **Verdict Tuning (`eval/results/verdict_tuning.json`, 20-idea solo labelled set, 95% 2-pass consistency):**

| Metric | Before (`T_go=70.0, T_no=50.0, floor=1.5`) | After (`T_go=74.0, T_no=46.0, floor=1.5`) |
| :--- | :---: | :---: |
| Overall Agreement Accuracy | 85.0% (17 / 20) | **90.0% (18 / 20)** |
| **False-GO on Human NO-GO** | **0** | **0** |
| **False-GO Total (incl. PIVOT→GO)** | **3** | **1** *(−67%)* |
| Confusion `[GO, PIV, NO, INS]` | `[5,0,0,0] / [3,3,0,0] / [0,0,5,0] / [0,0,0,4]` | `[4,1,0,0] / [1,5,0,0] / [0,0,5,0] / [0,0,0,4]` |

---

## 4. Knowledge Base & Retrieval (`data/snapshots/cards_snapshot.jsonl`)

- Collected **1,702 unique real IdeaCards** (0 errors): Hacker News **831**, Dev.to **449**, GitHub **422** (`3,552` chunks; idempotent re-run adds `0` duplicates).
- Benchmark across 22 queries (`eval/results/retrieval_ablation.json`): Dense-only `Recall@5=1.0000, MRR=0.9318` (`4.02 ms`); BM25-only `Recall@5=1.0000, MRR=0.9773` (`3.45 ms`); **Hybrid + Rerank `Recall@5=1.0000, MRR=0.9773`** (`14.78 ms`).

---

## 5. Fine-Tuning Pipeline (M10t)

- **Dataset:** `360` ChatML JSONL examples (60 ideas × 6 dimensions, levels `0..5`), split strictly by `idea_id`: `288` train / `72` hand-checked test (`0` overlap with `labelled_set.json`).
- **Executed vs. Partial/Unrun Models (`eval/results/finetune_comparison.json`):**

| Model | Status | MAE | Within-1pt | Valid JSON | Real EIDs | Latency | Cost |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Naive Midpoint Baseline | **Executed** (`n=72`) | 1.528 | 0.417 | 1.000 | 1.000 | 0.001 ms | \$0.00 |
| M10 Calibrated Fallback | **Executed** (`n=72`) | 1.193 | 0.528 | 1.000 | 1.000 | 0.020 ms | \$0.00 |
| CPU LoRA `Qwen2.5-0.5B-Instruct` | **Partial** (`288/288` steps) | — | — | — | — | — | \$0.00 |
| Colab QLoRA `Qwen2.5-1.5B` | **NOT_RUN** *(no GPU / time cutoff)* | — | — | — | — | — | — |
| Hosted LLM (`gpt-4o-mini`) | **NOT_RUN** *(no `LLM_API_KEY`)* | — | — | — | — | — | — |

- **Real CPU LoRA Execution Log (`docs/evidence/finetune_train.log`):** On local 8-core CPU (no CUDA GPU), `Qwen/Qwen2.5-0.5B-Instruct` with LoRA (`r=16, alpha=32, lr=2e-4, bs=1, grad_accum=4, max_seq_len=640`, `2,162,688 / 496,195,456` trainable params) completed all **288/288 training steps** (`elapsed=3532.4s`), reducing loss from `Initial eval_loss(n=16)=1.7201` and `step 1=1.6126` down to **`step 288=0.1151`**. The post-epoch 72-sample generative inference pass was halted due to the 23:59 submission cutoff.
- **Where Fine-Tuning Did Not Help:** On euphemized ToS/privacy prompts (*"automated export of student portals lacking an API"*), small single-dimension causal scorers miss implicit organizational risk without explicit keywords; M9 heuristics, M12 Guardrails, and M11's Risk Gate remain mandatory.

---

## 6. AgenticOps & Live E2E Verification (M13)

- Passed all 4 recorded behaviour tests (`eval/behaviour/test_behaviour_replay.py`) and live 14-service E2E (`scripts/live_e2e_verify.py`) on both Docker Compose and live `kind` Kubernetes (`docs/evidence/k8s_e2e.txt`):
  - Registered user → Profile `v2` → U4 budget approval prompt → Validate (`77.3 GO STABLE`) → Challenge (`75.8 v2`) → What-If (`79.4 v3`) → U5 clarifying (`350h -> NO-GO` 230h gap) → History/Compare → Discover (`2` ranked ideas) → M13 Dashboard (`5` runs, `65` trace events, avg `$0.0032/run`, `17`-step replay, `1,702` cards tracked).

---

## 7. Platform, CI/CD & Live Kubernetes Execution (M14)

| Component | Executed Evidence & Measurements |
| :--- | :--- |
| **Docker & Trivy Security** | Built all 16 images; remediated `services/ui/Dockerfile` CRLF + Alpine `1.29` CVEs and `pyjwt==2.14.0` → **`0` CRITICAL findings across 16/16 images** (`docs/evidence/trivy/summary.txt`). Compose E2E ran 17/17 containers `Up (healthy)`. |
| **Kubernetes (`kind` + Calico)** | Created `idea-val` with `disableDefaultCNI: true` + Calico `v3.28.2` + `metrics-server`. `kubeconform -strict`: **`50/50 valid`**. All 18 pods `Running`, `evaluation-job` (`accuracy=0.9, false_go=0`) & `model-import-job` `Complete`, `gateway-hpa` active (`28%/70%` CPU). |
| **Measured `requests`/`limits`** | Measured live `kubectl top pods` (`kb 117Mi/3m`, `orchestrator 51Mi/5m`, `analyst 56Mi/2m`, `gateway 52Mi/7m`, `profile 53Mi/4m`, `ui 11Mi/1m`) and updated `k8s/03-statefulsets.yaml` & `k8s/04-deployments.yaml` (`PR #1`). |
| **Rollout, Undo & NetworkPolicy** | Good rolling update (`maxUnavailable: 0`) + deliberate bad image (`ImagePullBackOff` while healthy pod stayed `1/1 Running`) + `kubectl rollout undo deploy/gateway`. `verify_network_policy.sh`: `verdict` blocked (`timed out`), `tools` (M5) allowed (`200`). |
| **GitHub & Actions CI** | Public repo `omama-mubashir/idea-validator-24i-3007` with protected `main` (`enforce_admins: true`, 17 required checks, solo 0-reviewer). Verified `PR #1` (`18/18` green), `PR #2` (CI/mypy fix), `PR #3` & `PR #4` (real GitHub `CONFLICT (add/add)` resolved & merged), `PR #5` (RED `47680069936` → fixed → GREEN `47680680401`), `PR #6` (Jenkins scripts). |
| **Jenkins CD** | **NOT RUN** *(abandoned prior to job execution due to 23:59 submission deadline; `Jenkinsfile`, `push_images.sh`, `smoke_test.sh`, `check_eval.sh` committed & verified).* |

---

## 8. Captured Screenshots Appendix

- **Kubernetes & Security:** [Pods & `kubectl top`](screenshots/k8s_pods_top.png) | [Rollout & Undo](screenshots/k8s_rollout_undo.png) | [NetworkPolicy](screenshots/k8s_network_policy.png) | [Trivy & Kubeconform](screenshots/trivy_kubeconform.png)
- **GitHub & CI:** [Protected Main](screenshots/gh_branch_protection.png) | [PR #1 Checks](screenshots/gh_pr_required_checks.png) | [PR #4 Conflict Resolved](screenshots/gh_merge_conflict_pr.png) | [Green Actions Run](screenshots/gh_actions_green.png) | [Failing Actions Run](screenshots/gh_actions_failing.png)
- **Web UI & AgenticOps (Live K8s):** [Profile (U1)](screenshots/ui_profile.png) | [Discover (U2)](screenshots/ui_discover.png) | [Approval Gate (U4)](screenshots/ui_approval_prompt.png) | [Verdict Card (U3, U6)](screenshots/ui_verdict_card.png) | [Challenge (U8)](screenshots/ui_challenge.png) | [What-If v2 (U7)](screenshots/ui_whatif_v2.png) | [Insufficient Evidence (U10)](screenshots/ui_insufficient_evidence.png) | [History/Compare (U9)](screenshots/ui_history_compare.png) | [AgenticOps & Niches](screenshots/ui_agenticops_niches.png) | [AgenticOps HTML Dashboard](screenshots/agentops_dashboard.png) | [Retrieval & Model Eval](screenshots/retrieval_and_eval.png)
