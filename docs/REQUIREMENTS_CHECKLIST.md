# CS4032 Semester Project — Requirements Checklist

- **Student:** Omama Mubashir | **Roll No:** 24I-3007 | **Section:** A
- **Project:** Idea Generator with Go / No-Go
- **GitHub Repository:** https://github.com/omama-mubashir/idea-validator-24i-3007
- **Status Legend:** `[x]` implemented & verified | `[~]` partial execution (honest scope noted) | `[!]` not run (time/hardware constraint; see `docs/MANUAL_STEPS.md`)

---

## 1. User Capabilities (U1–U10, Project.pdf Sec 2)

- [x] **U1:** Sign up, log in and save a profile (stored, editable, changes later recommendations) — `services/gateway/`, `services/profile/`, `services/ui/`
- [x] **U2:** Ask for ideas in a niche or in general (Discover) → ranked list with verdict & short reason — `services/orchestrator/`, `services/ideation/`, `services/ui/`
- [x] **U3:** Watch the agents work live (running agent, tool calls, spend via SSE) — `services/gateway/`, `services/orchestrator/`, `services/ui/`
- [x] **U4:** Approve or decline an expensive deep search (states cost and waits before exceeding budget) — `services/orchestrator/`, `services/critic/`, `services/ui/`
- [x] **U5:** Submit own idea (Validate) and answer clarifying questions (only questions that change result) — `services/orchestrator/`, `services/ui/`
- [x] **U6:** Read a verdict card (verdict, gates, 6 scores with evidence links, weights, confidence, stability) — `services/verdict/`, `services/ui/`
- [x] **U7:** Ask "what would make this GO?" → concrete changes proposed & one applied → version 2 computed — `services/verdict/`, `services/orchestrator/`, `services/ui/`
- [x] **U8:** Press "Challenge" on a claim → critic re-checks against evidence and defends or removes — `services/critic/`, `services/ideation/`, `services/verdict/`, `services/ui/`
- [x] **U9:** Compare ideas and see history (past ideas & versions listed; two ideas compared on 6 dimensions) — `services/profile/`, `services/gateway/`, `services/ui/`
- [x] **U10:** See why a verdict is INSUFFICIENT EVIDENCE (card says what was missing, does not guess) — `services/verdict/`, `services/ui/`

---

## 2. Modules (M1–M14, Project.pdf Sec 4)

- [x] **M1 Web UI & API Gateway:** Single entrance, runtime API address (`config.js`), auth, rate limits, input validation, SSE, Vitest component tests (4/4), Dockerized Nginx (`uid=101`) — `services/gateway/`, `services/ui/`
- [x] **M2 Profile, Session & Cache:** Postgres migrations, Redis cache keyed with profile + rubric version, visible cache hits, layered backend (`routes/services/repositories`) — `services/profile/`
- [x] **M3 Orchestrator:** Discover & Validate testable state machines, parallel scorers, retries/timeouts, budget stop-and-ask, re-run only what changed, every decision traced — `services/orchestrator/`
- [x] **M4 Scout agents:** Scheduled (`CronJob`) & on-demand, 3 real sources (Hacker News, GitHub, Dev.to), per-source rate limits, failure handling, internet only via M5 — `services/scouts/`
- [x] **M5 Tool Layer:** Single internet exit, domain allow-list, rate limits, `robots.txt`, cache, prompt-injection sanitiser, `POST /fetch`, K8s NetworkPolicy enforced & tested — `services/tools/`, `k8s/07-networkpolicy.yaml`
- [x] **M6 Knowledge Base (RAG):** Hybrid search (BM25 + dense vector) + reranking, filters (date, source, niche), `card_id`s & `evidence_id`s, freshness & coverage tracking, retrieval measured on 22 queries (`Recall@5=1.0`, `MRR=0.9773`) — `services/kb/`, `eval/retrieval/`
- [x] **M6i Ingestion jobs:** Turn fetched pages into idea cards (dedupe by URL/id, chunk, embed, index), repeatable without duplicates, 1,702 real cards from 3 sources — `jobs/ingestion/`, `data/snapshots/cards_snapshot.jsonl`
- [x] **M7 Niche & Trend Analyst:** Clusters cards into named niches, monthly time series, rising/flat/saturated classification, list of gaps feeding M8 & M9 — `services/analyst/`
- [x] **M8 Idea Generator agents:** Ideator, Gap Analyst, Skeptic debate loop (max 3 rounds), cites gap evidence, ideas defeated with evidence dropped — `services/ideation/`
- [x] **M9 Validation agents:** 4 parallel scorers covering 6 dimensions, own rubric/tools/schema, computed features + model judgment, abstains without evidence ids — `services/validators/`
- [x] **M10 Scoring Model:** Containerized model server (`POST /score`, `/health`, `/ready`), schema validation, retry once then logged fallback — `services/scorer/`
- [~] **M10t Fine-tuning pipeline:** 360 JSONL examples (72 hand-checked, split by idea, 0 leakage); executed real CPU LoRA fine-tuning on `Qwen/Qwen2.5-0.5B-Instruct` (`r=16`, 288 train examples, `jobs/finetune/train_lora.py`); GPU 1.5B Colab QLoRA & 72-example generative inference / `LLM_API_KEY` comparison not run due to no GPU / time cutoff — `jobs/finetune/`
- [x] **M11 Verdict Engine:** Deterministic Python (no LLM), rules in `config/verdict_rules.yaml` & ConfigMap, 8 unit tests passing — `services/verdict/`, `config/`
- [x] **M12 Critic & Guardrails:** Claim check against evidence (`POST /check`), injection defence, input rail, approval gate above budget — `services/critic/`
- [x] **M13 AgenticOps:** Tracing per step (`POST /trace`, `GET /runs/{id}/trace`, JSONL per run), replay command, budgets, prompt/rubric registry, eval harness (`evaluation-job` Complete in K8s), drift report, dashboard + `/metrics`, 4 behaviour-replay tests — `services/agentops/`, `jobs/evaluation/`, `eval/behaviour/`
- [~] **M14 Platform:** 16 Docker images built & scanned (`CRITICAL=0` via Trivy); Compose E2E healthy (17/17 containers); `kubeconform` `50/50 valid`; `kind` + Calico cluster deployed with `kubectl top` tuned limits, rollout/undo, and NetworkPolicy verified; GitHub protected `main` + real Actions (green, failing, merge-conflict PRs); Jenkins `Jenkinsfile` & scripts committed, live Jenkins run abandoned for submission time cutoff — `.github/`, `Jenkinsfile`, `scripts/`, `k8s/`

---

## 3. Verdict Rules, Gates, Formulas & Worked Example (Project.pdf Sec 5)

- [x] **Six dimensions (0–5 + confidence 0–1 + evidence_ids):** `demand_pain`, `competition`, `differentiation`, `feasibility`, `risk`, `learning` — `rubrics/`, `shared/schemas.py`
- [x] **Versioned Rubrics:** One YAML per dimension with anchors 0–5 and worked examples per level — `rubrics/`
- [x] **Hard Gates (Evidence, Feasibility, Risk, Duplicate) in Fig 4 order** — `services/verdict/src/engine.py`
- [x] **Goal Weight Presets & Thresholds (`T_go=74.0`, `T_no=46.0`, `floor=1.5` tuned in ConfigMap)** — `config/verdict_rules.yaml`, `k8s/01-configmaps.yaml`
- [x] **Confidence formula, Challenge rule, 14-run Sensitivity check, What-would-make-GO** — `services/verdict/src/engine.py`
- [x] **Worked Example Unit Test (Portfolio 70.5 GO BORDERLINE -> 69.87 PIVOT -> 73.5 STABLE GO)** — `services/verdict/tests/test_verdict_engine.py`
- [x] **Verdict Tuning (20-idea solo labelled set, before/after confusion matrices, False-GO reduced 3->1)** — `eval/verdict_tuning/`, `eval/results/verdict_tuning.json`

---

## 4. Deliverables & Documentation (Project.pdf Sec 6 & Guide Sec 11)

- [x] `README.md` with step-by-step startup commands & student identity
- [x] `docs/ARCHITECTURE_NOTES.md` (transcribed figures & reconciliation)
- [x] `docs/REQUIREMENTS_CHECKLIST.md` (this file)
- [x] `docs/REPORT.md` + `docs/REPORT.pdf` (concise report with embedded screenshots & verified tables)
- [x] `docs/decisions/` (3 ADRs matching Guide 11.1 template)
- [x] `docs/AI_USAGE_LOG.md` & `docs/CONTRIBUTION_TABLE.md` (solo adaptation matching git history)
- [x] `docs/SCREENSHOT_CHECKLIST.md` (captions + captured filenames; Jenkins marked NOT RUN)
- [x] `docs/MANUAL_STEPS.md` & `docs/VERIFICATION.md`
