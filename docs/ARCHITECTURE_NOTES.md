# Architecture Notes (Transcribed from Project PDFs)

- **Student:** Omama Mubashir | **Roll No:** 24I-3007 | **Section:** A
- **Course:** CS4032 Software Construction and Development, FAST-NUCES, Dept. of Software Engineering
- **Sources:** `Project.pdf` (Description, pp. 1–6) and `Project_Guide.pdf` (Setup & Reference Guide, pp. 1–8)

---

## 1. Project.pdf Figure 1 — High-Level Architecture (Page 2)

### Boundaries
- **External (outside cluster):**
  - `User (student, browser)` at top.
  - `External sources` (`YC directory`, `Hacker News API`, `GitHub API`, `(PH / Reddit opt.)`) in dashed box at bottom-left.
  - `Platform:` row at bottom: `M14 GitHub` ("PRs, protected main") → `M14 GitHub Actions` ("PR checks: lint, test, scan") → `M14 Jenkins` ("deploy + nightly evaluation") → `M14 Registry` ("images") → solid arrow labeled `deploy` into the cluster box.
- **Kubernetes cluster (`one container per module`):** dashed outer boundary containing M1–M13, M6i, and offline M10t.

### Modules & Solid Request/Data Arrows
1. `User (student, browser)` ↔ `M1 Web UI + API Gateway` (`chat, live progress, verdict card`) — arrow labeled `chat / progress stream`.
2. `M1 Web UI + API Gateway` ↔ `M3 Orchestrator` (`supervisor agent with two workflows: Discover and Validate`).
3. `M3 Orchestrator` ↔ `M2 Profile, Session & Cache` (`student profile, idea versions, Postgres + Redis`).
4. `M3 Orchestrator` ↔ `M12 Critic & Guardrails` (`claim check, injection filter, input rail, approval gate`).
5. `M12 Critic & Guardrails` ↔ `M11 Verdict Engine` (`rules, NOT an LLM: gates, weights, thresholds, sensitivity`) — arrow labeled `verdict`.
6. `M3 Orchestrator` ↔ `M8 Idea Generator agents` (`Ideator, Gap Analyst, Skeptic (debate)`).
7. `M3 Orchestrator` ↔ `M7 Niche & Trend Analyst` (`clusters, niche map, trend time series`).
8. `M3 Orchestrator` ↔ `M9 Validation agents` (`Demand, Competition, Feasibility, Risk scorers`).
9. `M9 Validation agents` ↔ `M10 Scoring Model` (`fine-tuned small LLM, own container`) — arrow labeled `scores`.
10. `M10 Scoring Model` → `M11 Verdict Engine` (upward solid arrow).
11. `M10t Fine-tuning` (`offline: data, LoRA, eval`, dashed box) → `M10 Scoring Model` — arrow labeled `model`.
12. `M8 Idea Generator agents` ↔ `M6 Knowledge Base (RAG)` (`vector store + Postgres metadata, hybrid retrieval, rerank, citations, freshness and coverage tracking`).
13. `M7 Niche & Trend Analyst` ↔ `M6 Knowledge Base (RAG)`.
14. `M9 Validation agents` ↔ `M6 Knowledge Base (RAG)`.
15. `M6i Ingestion Jobs` (`cards, dedupe, embed, freshness checks`) → `M6 Knowledge Base (RAG)` (upward solid arrow).
16. `M4 Scout agents` (`YC, Hacker News, GitHub, Product Hunt / Reddit`) → `M6i Ingestion Jobs` (rightward solid arrow).
17. `M4 Scout agents` ↔ `M5 Tool Layer` (`connectors, rate limits, robots.txt, page sanitizer (only way out)`).
18. `M5 Tool Layer` ↔ `External sources` (bidirectional solid arrow — **only** exit to the internet).

### Green Dotted Telemetry Arrows → M13 AgenticOps
- **Left telemetry spine** (labeled `telemetry`): taps from `M2`, `M8`, `M6`, `M5` feed downward into the left side of `M13 AgenticOps` (`traces, cost and budget, prompt registry, eval harness, replay, drift monitoring`).
- **Right telemetry spine**: taps from `M11`, `M10` feed downward into the right side of `M13 AgenticOps`.
- In implementation, every runtime service (M1–M13) emits structured trace records to M13 (`POST /trace`) and stdout JSON lines.

---

## 2. Project.pdf Figure 2 — Discover Workflow (Page 3)

Sequential 8-step state machine with a bounded debate loop:

1. **1 Request** (`M1, M2`): Student sends profile and niche wish.
2. **2 Niches** (`M7 + M6`): Pick niches and trends that fit.
3. **3 Ideator** (`M8`): Proposes ideas citing gap evidence.
4. **4 Gap Analyst** (`M8 + M6`): Adds complaints and missing features.
   - Arrow labeled `idea list goes on to step 5` →
5. **5 Skeptic** (`M8`): Argues against each idea with evidence.
6. **6 Critic** (`M12`): Keeps only objections backed by evidence.
   - **Debate loop:** `steps 3 to 6 repeat up to 3 rounds; ideas that the Skeptic defeats with evidence are dropped`.
7. **7 Validate** (`M9 to M11`): Survivors go through the Validate workflow.
8. **8 Result** (`M1, M13`): Ranked ideas with verdict cards.

---

## 3. Project.pdf Figure 3 — Validate Workflow (Page 3)

8-step state machine (`the language model gives scores with evidence; only the Verdict Engine decides the verdict`):

1. **1 Intake** (`M1, M3`): Idea + profile; clarify if needed (only questions that change the result).
2. **2 Evidence** (`M6, M4, M5`): Retrieve cards from M6; scout on demand via M4 → M5 if thin/requested (with budget approval gate).
3. **3 Scorers** (`M9 + M10`): 4 scorers run in parallel (`Demand & Pain`, `Competition & Differentiation`, `Feasibility`, `Risk` — producing all 6 dimension scores including `Differentiation` and `Learning & portfolio value`), each with its own versioned rubric.
4. **4 Features** (`M6, M7`): Computed numbers from the evidence (e.g., `n_sources`, `n_platforms`, `complaint_count`, `trend_growth`, `estimated_hours`).
   - Arrow labeled `scores, features and evidence ids` →
5. **5 Verdict** (`M11`): Gates, weights, thresholds, confidence.
6. **6 Challenge** (`M8, M12`): Skeptic objects; critic checks claims (evidence-backed objections lower matching score by 0.5 up to 1.0 and confidence by 0.1; unsupported objections discarded).
7. **7 Stability** (`M11`): Sensitivity check and what-would-make-GO.
8. **8 Card** (`M1, M13`): Verdict card; trace and cost recorded.

---

## 4. Project.pdf Figure 4 — M11 Decision Flow (Page 5)

Input: `Idea + profile + six scored dimensions` (plus computed gate features & evidence metadata).

### Gate Order (checked first; a failed gate decides the verdict whatever the score)
1. **Evidence gate:** `3+ sources, 2+ platforms?`
   - `no` → **`INSUFFICIENT EVIDENCE`** (`says so, does not guess`)
   - `yes` →
2. **Feasibility gate:** `fits student's hours?` (estimated build effort <= `hours_per_week * weeks_available * team_size` margin)
   - `no` → **`NO-GO`** (`too big for this student`, hours gap stated)
   - `yes` →
3. **Risk gate:** `no legal or safety blocker?`
   - `no` → **`NO-GO`** (`blocker is named`)
   - `yes` →
4. **Duplicate gate:** `no same-user clone?` (`existing product with same core features for same user, unless Differentiation >= 3`)
   - `no` → **`NO-GO`** (`existing product named (unless Differentiation 3+)`)
   - `yes` →

### Scoring, Confidence, Thresholds & Sensitivity
5. **Weighted score (0 to 100) from profile weights:** `sum(weight_i * score_i) / 5` (since weights sum to 100 and scores are 0–5, `sum(w_i * s_i) / 5` scales to 0–100).
6. **Overall confidence high enough?** (`0.7 * mean(dimension_confidences) + 0.3 * min(1, sources / 5) >= 0.5`)
   - `no` → **`INSUFFICIENT EVIDENCE`** (`confidence too low`)
   - `yes` →
7. **Score >= T_go and no dimension below floor (first five dimensions < floor)?** (note: `Learning and portfolio value` is the 6th dimension; Section 5.3 specifies "no score below the floor on the first five dimensions")
   - `no` → **Score >= T_no?**
     - `yes` → **`PIVOT`** (`name the weakest dimension`)
     - `no` → **`NO-GO`** (`score too low`)
   - `yes` → **Sensitivity check** (`weights +/- 20%, difference shared proportionally among other weights; least confident score +/- 1`)
     - `holds` (no sensitivity run flips the verdict) → **`GO`** (`stable verdict`, `stability = "STABLE"`)
     - `flips` (any run flips the verdict) → **`GO` + `BORDERLINE`** (`show what flips it`, `verdict = "GO"`, `stability = "BORDERLINE"` per Sec 5.3/5.4 and Guide Sec 2.3).

---

## 5. Project_Guide.pdf Figure 1 — Data Record Relations (Page 1)

- **Postgres: application data (M2):**
  - `users` (`id, email, hash, created_at`) → `profiles` (`user_id, skills, hours, team, goal`) and `ideas` (`id, user_id, title, source [own/generated]`)
  - `ideas` → `idea_versions` (`idea_id, version, text, created_at`) → `verdicts` (`version_id, verdict, score, confidence`) → `dimension_scores` (`verdict_id, dimension, score, conf, evidence`)
  - `ideas` → `conversations` (`idea_id, turns`)
  - `approvals` (`run_id, action, decision`), `traces_index` (`run_id, cost, latency, status`)
  - `Redis`: cache keys for verdicts and retrieval (with TTL; keys include `profile` version/hash and `rubric` version).
- **Knowledge base (M6, M7):**
  - `cards` in Postgres (`id, name, one_liner, problem, customer, niche`) → `card_sources` (`card_id, platform, url, fetched_at`) and `vector store` (`chunk_id, card_id, embedding, date`)
  - `niches` (`id, name, size, trend_slope`) → `niche_stats` (`niche_id, month, launches, mentions`)
  - `ingestion_runs` (`run_id, source, added, dropped`)
- **Files on volumes:**
  - `traces/*.jsonl` | `prompts/` and `rubrics/` (versioned in git) | `eval/results/*.json`
- **Invariants:** `cards link to niches; chunks link to cards; every claim links to card ids`.

---

## 6. Project_Guide.pdf Figure 2 — CI/CD Pipeline (Page 5)

- **Trigger:** `Pull request (feature branch)` →
- **GitHub Actions (every PR):**
  1. `lint + type checks` (`ruff`, `mypy`)
  2. `unit tests (verdict engine)` (`pytest services/verdict`)
  3. `component tests (UI)`
  4. `retrieval quality gate` (`pytest eval/retrieval`, fails below baseline)
  5. `docker build`
  6. `image scan` (Trivy, fail on `CRITICAL`)
  7. `manifest validation` (`kubeconform` / `kubectl --dry-run`)
- **Gate:** `Merge to main (needs all green)` →
- **Jenkins (after merge, and nightly):**
  1. `build + tag (commit SHA)`
  2. `push to registry`
  3. `deploy to test cluster`
  4. `smoke test`
  5. `nightly full evaluation` (`when { triggeredBy 'TimerTrigger' }`)
  6. `compare with baseline`
  - Failure rule: `fail = pipeline stops, nothing is deployed`; `rollback: kubectl rollout undo`.

---

## 7. Project_Guide.pdf Figure 3 — Kubernetes Deployment Layout (Page 6)

- **Namespace:** `idea-validator`
- **Ingress:** single entry point (routing `/` to `ui` and `/api` or gateway endpoints to `api` / `gateway`).
- **Deployments (stateless):** `ui`, `api` (autoscaled via HPA), `orchestrator`, `agents` (scorers, generator), `verdict-engine`, `tool-layer`, `model-server` — plus `profile` (M2), `kb` (M6), `analyst` (M7), `critic` (M12), `agentops` (M13) per Guide Table 9.1 ("M1, M3, M5, M6, M7, M8 and M9, M10, M11, M12, M13").
- **StatefulSets / PVCs:** `postgres (PVC)`, `vector-store (PVC)`, `redis`.
- **CronJobs:** `scouts (hourly or daily)`, `ingestion + freshness check`.
- **Jobs:** `evaluation job`, `fine-tuned model import`.
- **ConfigMaps:** `weights, thresholds, floors`, `rubric versions, budgets`.
- **Secrets:** `API keys, DB password` (templates only in git; never real secrets).
- **NetworkPolicy:** `default deny` (egress); allow DNS; allow internal cluster traffic; `only tool-layer (M5) may reach the internet`; `ui reaches api only`.
- **Workload hardening:** every workload has `liveness + readiness probes`, `requests and limits` (measured via `kubectl top`), `non-root`, `pinned image` (commit SHA / version tag, never `:latest`).
- **Observability:** `traces to stdout (JSON lines) and a trace volume`, `metrics endpoint, dashboard, cost per verdict`.
- **Rollout:** `RollingUpdate, maxUnavailable 0, kubectl rollout undo demonstrated`.

---

## 8. Reconciliation Notes (Figures vs Text)

1. **M1 ↔ M2 vs M1 ↔ M3 (Project.pdf Fig 1 vs Fig 2 Step 1 & Guide Sec 3):**
   - Fig 1 shows `M1` connected directly to `M3`, and `M3` connected to `M2`. Fig 2 Step 1 lists `M1, M2` and Guide Sec 3 routes `/auth/*`, `/profile`, `/ideas/*` through `M1`.
   - **Resolution (following Fig 1 + Guide Sec 3):** `M1` (Web UI + API Gateway) is the sole public entry point; `M1` authenticates requests and forwards profile/idea CRUD to `M2` (or via internal service call) and workflow runs (`/discover`, `/validate`, `/runs/*`) to `M3 Orchestrator`, which also reads/writes `M2`.
2. **M11 Verdict Engine call path (Project.pdf Fig 1 vs Fig 3):**
   - Fig 1 shows `M3 ↔ M12 ↔ M11` and `M10 → M11`, while Fig 3 shows Step 5 (`M11 Verdict`), Step 6 (`M8, M12 Challenge`), Step 7 (`M11 Stability`).
   - **Resolution:** `M3 Orchestrator` drives the Validate state machine sequentially: collects scores from `M9+M10` (step 3) and computed features from `M6+M7` (step 4), calls `M11` (`POST /verdict`) for step 5, calls `M8+M12` (`POST /check`) for step 6 challenge verification, and calls `M11` for step 7 sensitivity & what-would-make-GO. `M12` acts as the guardrail/claim gate around `M11` inputs/objections, matching both Fig 1 and Fig 3.
3. **Validate Step 3 (`Scorers`) & Step 4 (`Features`) ordering (Project.pdf Fig 3 vs Sec 5.1):**
   - Sec 5.1 says each dimension score combines computed features with the model's judgment; Fig 3 draws `3 Scorers` → `4 Features` → `5 Verdict`.
   - **Resolution:** In Validate, `M6`/`M7` feature extraction runs before/alongside the 4 parallel scorers so scorers receive computed features in context, and Step 4 consolidates/verifies all quantitative features + evidence IDs before passing `scores, features and evidence ids` to `M11`.
4. **Borderline box label in Fig 4 vs Guide Sec 2.3 JSON:**
   - Fig 4 shows terminal green box `BORDERLINE (show what flips it)` next to `GO (stable verdict)`, while Description Sec 5.4 says `the card says GO, BORDERLINE` and Guide Sec 2.3 defines `"verdict": "GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE"` and `"stability": "STABLE | BORDERLINE"`.
   - **Resolution:** Return `"verdict": "GO"` and `"stability": "BORDERLINE"` with `sensitivity` details showing what flips it, matching Guide Sec 2.3 schema and Description Sec 5.4 worked example.
5. **Solo-student adaptation (2-person PDF assumption):**
   - Omama Mubashir (24I-3007, Section A) owns all modules M1–M14, all PRs, all labels (with a second-pass consistency relabel), and solo self-reviews with written checklists. Documented in `docs/CONTRIBUTION_TABLE.md` and `docs/REPORT.md`.
