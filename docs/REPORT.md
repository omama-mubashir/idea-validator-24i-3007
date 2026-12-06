# CS4032 Semester Project Report: Idea Generator with Go / No-Go

**Course:** CS4032 Software Construction and Development  
**Institution:** National University of Computer and Emerging Sciences (FAST-NUCES), Department of Software Engineering  
**Student:** Omama Mubashir  
**Roll No:** 24I-3007  
**Section:** A  
**Date:** December 6, 2026  

> **Solo Project Adaptation:** This project was engineered, tested, labelled, and self-reviewed solely by Omama Mubashir (24I-3007, Section A), with all 11 PRs merged to `main` via written self-review checklists and a two-pass consistency audit on the 20-idea labelled set.

---

## 1. Summary & Architecture Changes

The **Idea Generator with Go / No-Go** collects real product/problem signals from public developer platforms, organizes them into niche/trend maps, proposes profile-fitted ideas through a bounded multi-agent debate (**Discover**), and evaluates student-submitted or generated ideas via parallel rubric-grounded scorers feeding a **100% deterministic code Verdict Engine (M11)** (**Validate**).

### Reconciliations & Adaptations from the Reference Architecture
1. **M1 Gateway → M2 & M3 Routing:** Description Fig 1 connects M1 only to M3, whereas Fig 2 Step 1 and Guide Sec 3 route `/auth/*`, `/profile`, and `/ideas/*` through M1 to M2. In our implementation, M1 (`gateway`) is the sole public entry point: it validates JWTs, rate-limits requests, proxies auth/profile/history to M2 (`profile`), and dispatches Discover/Validate state machines to M3 (`orchestrator`).
2. **M11 Call Path & Challenge Loop:** M3 drives Validate Steps 1–8 sequentially, invoking M9+M10 (`validators` + `scorer`) for Step 3, M7 (`analyst`) for Step 4, M11 (`verdict`) for Step 5 & Step 7, and M8+M12 (`ideation` + `critic`) for Step 6 / interactive Challenge.
3. **`BORDERLINE` Representation:** Fig 4 shows a terminal `BORDERLINE` box while Description Sec 5.4 and Guide Sec 2.3 return `verdict: "GO"` with `stability: "BORDERLINE"` and `sensitivity.flips_detail`. We follow Guide Sec 2.3 schema.
4. **Offline Calibrated Scorer Fallback & Local Runner:** Because `LLM_API_KEY` and Colab LoRA GGUF weights are external user steps (`docs/MANUAL_STEPS.md`), M10 (`scorer`) serves a schema-validated, evidence-citing calibrated fallback (`m10-calibrated-fallback@v1`) when weights/keys are absent. Every metric reported in this document reflects only code actually executed locally.
5. **Solo Workflow Deviation:** Protected `main` PR workflow is adapted for one student (no second-reviewer approval; compensated by automated PR checks + self-review checklists + deliberate conflict resolution in PR #9).

---

## 2. Modules & Architecture Figure

![High-Level Architecture](architecture_figure.png)

| Module | Implementation Path | Core Responsibility |
| :--- | :--- | :--- |
| **M1 Web UI + API Gateway** | `services/ui/`, `services/gateway/` | React SPA with runtime `config.js` (`/api`); FastAPI gateway with JWT auth, sliding-window rate limits, Pydantic validation, SSE stream |
| **M2 Profile, Session & Cache** | `services/profile/` | Layered `routes/services/repositories`, Postgres SQL migrations (SQLite fallback), Redis cache keyed by `profile_version + rubric_version + weights_version` |
| **M3 Orchestrator** | `services/orchestrator/` | Discover (8 steps, max 3 debate rounds) & Validate (8 steps) testable state machines, U4 budget approval, U5 clarification, SSE events |
| **M4 Scout Agents** | `services/scouts/` | On-demand & CronJob scouts for Hacker News (Firebase + Algolia), GitHub REST, Dev.to; all HTTP routed strictly through M5 |
| **M5 Tool Layer** | `services/tools/` | Sole internet exit (`POST /fetch`): domain allow-list, `robots.txt`, per-domain rate limits, TTL cache, prompt-injection sanitizer |
| **M6 Knowledge Base & M6i** | `services/kb/`, `jobs/ingestion/` | Idempotent ingestion (1,702 cards, 3,552 chunks), hybrid BM25 + 256-d dense RRF + reranking, Qdrant sync, date/source/niche filters |
| **M7 Niche & Trend Analyst** | `services/analyst/` | Niche clustering, monthly launch/mention series, linear trend slope (`rising`/`flat`/`saturated`), gap & feature extraction |
| **M8 Idea Generator Agents** | `services/ideation/` | Ideator, Gap Analyst, and Skeptic producing evidence-backed proposals and objections |
| **M9 Validation Agents** | `services/validators/` | 4 parallel scorers covering 6 dimensions; enforces `evidence_id` citation or abstains (`abstained=True`) |
| **M10 Scoring Model & M10t** | `services/scorer/`, `jobs/finetune/` | Containerized `/score` server (retry once on invalid JSON + logged fallback); 360-example JSONL dataset + QLoRA scripts/notebook |
| **M11 Verdict Engine** | `services/verdict/`, `config/` | Pure deterministic code: 4 hard gates, weighted score, confidence, thresholds/floor, 14-run sensitivity, what-would-make-GO |
| **M12 Critic & Guardrails** | `services/critic/` | Input injection rail, approval cost gate, claim-vs-evidence verification |
| **M13 AgenticOps** | `services/agentops/`, `jobs/evaluation/` | Per-run JSONL traces, deterministic replay, budget checks, prompt/rubric registry, drift reports, `/metrics` & HTML dashboard |
| **M14 Platform** | `.github/`, `Jenkinsfile`, `k8s/` | GitHub Actions PR checks, Jenkins CD + nightly eval, 15 multi-stage non-root Dockerfiles, hardened `idea-validator` K8s manifests |

---

## 3. Verdict Design & Tuning

### Hard Gates, Weights, Thresholds & Stability
- **Hard Gates (Figure 4 order, checked before scoring):**
  1. **Evidence Gate:** `n_sources >= 3` across `n_platforms >= 2` (and no abstained dimension) → else `INSUFFICIENT_EVIDENCE`.
  2. **Feasibility Gate:** `estimated_hours <= hours_per_week * weeks_available * team_size` → else `NO-GO` (states hours gap).
  3. **Risk Gate:** No legal/safety blocker → else `NO-GO` (names blocker).
  4. **Duplicate Gate:** No same-user clone unless `differentiation >= 3.0` → else `NO-GO` (names existing product).
- **Weighted Score & Confidence:** `score = sum(weight_i * score_i) / 5` across presets (`Startup 25/20/20/15/15/5`, `Portfolio 15/15/15/25/10/20`, `Course 10/10/15/35/10/20`). `confidence = 0.7 * mean(dim_conf) + 0.3 * min(1, sources/5)`; `< 0.5` returns `INSUFFICIENT_EVIDENCE`.
- **Thresholds & Floor:** Score `< T_no` → `NO-GO`; `[T_no, T_go)` or any of first 5 dimensions `< floor (1.5)` → `PIVOT` (naming weakest dimension); `>= T_go` without floor breach → `GO`.
- **Challenge & Sensitivity:** Critic-accepted Skeptic objections lower the matching dimension by `0.5` (max `1.0`) and confidence by `0.1`. Sensitivity runs `14` perturbations (`+/-20%` on each of 6 weights redistributed proportionally + `+/-1.0` on least-confident score); any flip sets `stability = "BORDERLINE"`.
- **Versioned Rubrics:** Six YAML files (`rubrics/*.yaml`, v1) define anchors `0..5`, quantitative features, and worked examples per level.

### Worked Example Verification (`services/verdict/tests/test_verdict_engine.py`)
For `Portfolio` (`15/15/15/25/10/20`) with scores `Demand=3.5, Competition=2.0, Differentiation=3.0, Feasibility=4.0, Risk=3.5, Learning=4.5`:
1. Weighted sum = `352.5 / 5 = 70.5` (`>= T_go=70`, no floor breach) → **`GO`**.
2. Sensitivity `-20%` on Feasibility (`25 -> 20`, `5` pts shared proportionally) yields `69.87` (~`69.9`) → flips to `PIVOT`, so card reports **`GO, BORDERLINE`**.
3. What-would-make-GO raises `Competition` `2.0 -> 3.0`: score becomes **`73.5`**, remaining `73.07` (~`73.1`) under the same shift → **`STABLE GO`**.

### Verdict Tuning Results (`eval/verdict_tuning/tune_verdict.py`)
Evaluated on a solo 20-idea labelled set (`5 GO, 5 NO-GO, 6 PIVOT, 4 INSUFFICIENT_EVIDENCE`, two-pass self-consistency `95%`), zero overlap with fine-tuning data:

| Metric | Before (`T_go=70.0, T_no=50.0, floor=1.5`) | After (`T_go=74.0, T_no=46.0, floor=1.5`) |
| :--- | :---: | :---: |
| Overall Agreement Accuracy | 85.0% (17 / 20) | **90.0% (18 / 20)** |
| **False-GO on Human NO-GO** | **0** | **0** |
| **False-GO Total (incl. PIVOT→GO)** | **3** | **1** |

- **Before Confusion Matrix (Rows=Human, Cols=Predicted):** GO `[5,0,0,0]`, PIVOT `[3,3,0,0]`, NO-GO `[0,0,5,0]`, INSUFF `[0,0,0,4]`.
- **After Confusion Matrix:** GO `[4,1,0,0]`, PIVOT `[1,5,0,0]`, NO-GO `[0,0,5,0]`, INSUFF `[0,0,0,4]`. Raising `T_go` to `74.0` eliminated 2 of 3 False-GO errors and is persisted in `config/verdict_rules.yaml` and `k8s/01-configmaps.yaml`. *(Limitation: single-annotator bias on the 20-case set.)*

---

## 4. Knowledge Base & Retrieval

- **Real Snapshot (`data/snapshots/cards_snapshot.jsonl`):** Collected via M4 Scouts through M5 Tool Layer (zero scraping of disallowed paths, `robots.txt` checked, zero errors):
  - **Hacker News (Firebase + Algolia):** 831 cards
  - **Dev.to REST API:** 449 cards
  - **GitHub REST Search API:** 422 cards
  - **Total:** **1,702 unique cards** (`3,552` chunks preserving immutable `card_id`). Re-running ingestion yields `0` duplicates (`added=0, dropped=N`).
- **Retrieval Benchmark (`eval/results/retrieval_ablation.json`, 22 hand-written queries):**

| Retrieval Mode | Recall@5 | MRR@10 | Avg Latency (ms) |
| :--- | :---: | :---: | :---: |
| Dense Vector Only (256-d) | 1.0000 | 0.9318 | 4.02 |
| BM25 Keyword Only | 1.0000 | 0.9773 | 3.45 |
| **Hybrid (BM25 + Dense RRF + Rerank)** | **1.0000** | **0.9773** | **14.78** |

---

## 5. Fine-Tuning Pipeline (M10t)

- **Dataset (`jobs/finetune/data/`):** `360` ChatML JSONL examples across 60 KB-derived ideas × 6 dimensions, covering all score levels `0..5`. Split strictly by `idea_id`: `288` train (`48` ideas) / `72` hand-checked test (`12` ideas), `0` overlap with `labelled_set.json`.
- **Training Configuration (`jobs/finetune/train_lora.py`, `colab_finetune.ipynb`):** `Qwen/Qwen2.5-1.5B-Instruct`, 4-bit NF4 QLoRA (`r=16, lora_alpha=32, dropout=0.05, lr=2e-4, epochs=3, batch=4, grad_accum=4`).
- **Executed Model Comparison (`eval/results/finetune_comparison.json`, 72 test examples):**

| Model | Status | MAE | Within-1pt | Valid JSON | Real Evidence IDs | Latency | Cost/Score |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Naive Midpoint Baseline | Executed | 1.528 | 0.417 | 1.000 | 1.000 | 0.001 ms | \$0.00 |
| M10 Calibrated Fallback | Executed | 1.193 | 0.528 | 1.000 | 1.000 | 0.020 ms | \$0.00 |
| Base `Qwen2.5-1.5B-Instruct` | NOT_RUN (Colab GPU pending) | — | — | — | — | — | — |
| Fine-Tuned LoRA `Qwen2.5-1.5B` | NOT_RUN (Colab GPU pending) | — | — | — | — | — | — |
| Hosted LLM (`gpt-4o-mini`) | NOT_RUN (requires `LLM_API_KEY`) | — | — | — | — | — | — |

- **Where Fine-Tuning Did Not Help (`jobs/finetune/README.md`):** On euphemized ToS/privacy prompts (*"automated export of student portals lacking an API"*), a 1.5B single-dimension scorer learns JSON formatting and surface keyword cues (`scrape`, `paywall`) but misses implicit legal risk. Therefore M9 explicit heuristics, M12 Guardrails, and M11's Risk Gate remain deterministic safety layers.

---

## 6. AgenticOps & Live E2E Results (M13)

- **Tracing & Deterministic Replay:** Every agent/tool/decision step emits JSONL to `traces/<run_id>.jsonl` and `M13 /trace`. Replay (`POST /runs/{id}/replay`) deterministically reconstructed all 17 steps of live run `run_11a8d23d` without model calls.
- **4 Recorded Behaviour Tests (`eval/behaviour/test_behaviour_replay.py`):** All 4 pass (invalid scorer JSON retry+fallback, tool timeout degradation, empty source → `INSUFFICIENT_EVIDENCE`, poisoned page stripped by M5 & flagged by M12).
- **Live 14-Service E2E Run (`eval/results/live_e2e_verification.json`):** Executed across UI (`:5173`) → Gateway (`:8000`) → all 12 internal services:
  - Verified `register`, `profile v2`, `U4` budget approval prompt, `Validate` (`GO STABLE 77.3`), `Challenge` (`75.8` v2), `What-If` (`79.4` v3), `U5` clarifying question (`350h -> NO-GO` 230h gap), `History/Compare`, `Discover` (`2` ranked ideas), and M13 Dashboard (`5 runs`, `65 trace events`, avg cost **`$0.0032/run`**, `1,702` cards tracked in `/drift`).

---

## 7. Platform (M14) & Kubernetes Design

- **Git & CI/CD:** 11 PR merges on `main` (`PR #9` resolved a deliberate merge conflict on `config/verdict_rules.yaml`). `.github/workflows/pr-checks.yml` runs `ruff`, `mypy`, `pytest` (37 tests), `eval/retrieval` gate, Vitest UI tests (4 tests) + Vite build, `kubeconform`, and multi-stage Docker builds + Trivy (`CRITICAL` fail). `Jenkinsfile` tags by 7-char commit SHA, deploys to `idea-validator`, runs smoke tests, and executes nightly evaluation (`k8s/06-cronjobs-jobs.yaml`).
- **Kubernetes (`k8s/`):** Namespace `idea-validator` deploys 14 stateless Deployments (`RollingUpdate maxUnavailable: 0`, `runAsNonRoot: true`, pinned `:v1.0.0` tags, `/health` & `/ready` probes), StatefulSets/PVCs (`postgres`, `qdrant`), `redis`, HPA on `gateway`, 3 CronJobs + 2 Jobs, Ingress (`/` → `ui`, `/api` → `gateway`), and 5 `NetworkPolicy` objects (`default-deny-egress`, DNS, internal pods, `ui → gateway` only, internet egress restricted exclusively to `app: tool-layer`).
- **Requests/Limits & Cluster Verification Note:** Manifest requests/limits (`50m–150m` CPU, `64Mi–256Mi` memory requests) are conservative baselines derived from Python/FastAPI/Qdrant footprints; `docker compose`, Trivy, and live `kind` + Calico (`kubectl top`, rollout/rollback, NetworkPolicy exec) were **not executed** locally because Docker Desktop daemon and `kind`/`trivy` were unavailable in this environment (commands ready in `docs/MANUAL_STEPS.md`).

---

## 8. Known Limits & Next Steps

1. **Pending External Execution (`docs/MANUAL_STEPS.md`):** Run Docker Compose + Trivy, deploy `k8s/` to `kind` + Calico to record real `kubectl top` values and rollout/NetworkPolicy screenshots, run `colab_finetune.ipynb` on T4 GPU to populate LoRA evaluation metrics, and push to GitHub/Jenkins.
2. **Solo Labelling & Offline Embeddings:** The 20-idea tuning set reflects one annotator (mitigated via 2-pass review); future work will add second-reviewer labels and swap the 256-d hashing embeddings for `bge-small-en-v1.5` ONNX on CPU.
