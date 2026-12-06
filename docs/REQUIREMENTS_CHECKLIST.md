# CS4032 Semester Project — Requirements Checklist

- **Student:** Omama Mubashir | **Roll No:** 24I-3007 | **Section:** A
- **Project:** Idea Generator with Go / No-Go
- **Status Legend:** `[x]` implemented & verified | `[ ]` pending | `[!]` manual step (see `docs/MANUAL_STEPS.md`)

---

## 1. User Capabilities (U1–U10, Project.pdf Sec 2)

- [ ] **U1:** Sign up, log in and save a profile (stored, editable, changes later recommendations) — `services/gateway/`, `services/profile/`, `services/ui/`
- [ ] **U2:** Ask for ideas in a niche or in general (Discover) → ranked list with verdict & short reason — `services/orchestrator/`, `services/ideation/`, `services/ui/`
- [ ] **U3:** Watch the agents work live (running agent, tool calls, spend via SSE) — `services/gateway/`, `services/orchestrator/`, `services/ui/`
- [ ] **U4:** Approve or decline an expensive deep search (states cost and waits before exceeding budget) — `services/orchestrator/`, `services/critic/`, `services/ui/`
- [ ] **U5:** Submit own idea (Validate) and answer clarifying questions (only questions that change result) — `services/orchestrator/`, `services/ui/`
- [ ] **U6:** Read a verdict card (verdict, gates, 6 scores with evidence links, weights, confidence, stability) — `services/verdict/`, `services/ui/`
- [ ] **U7:** Ask "what would make this GO?" → concrete changes proposed & one applied → version 2 computed — `services/verdict/`, `services/orchestrator/`, `services/ui/`
- [ ] **U8:** Press "Challenge" on a claim → critic re-checks against evidence and defends or removes — `services/critic/`, `services/ideation/`, `services/verdict/`, `services/ui/`
- [ ] **U9:** Compare ideas and see history (past ideas & versions listed; two ideas compared on 6 dimensions) — `services/profile/`, `services/gateway/`, `services/ui/`
- [ ] **U10:** See why a verdict is INSUFFICIENT EVIDENCE (card says what was missing, does not guess) — `services/verdict/`, `services/ui/`

---

## 2. Modules (M1–M14, Project.pdf Sec 4)

- [ ] **M1 Web UI & API Gateway:** Single entrance, runtime API address (no hardcoded localhost), auth, rate limits, input validation, SSE, component tests — `services/gateway/`, `services/ui/`
- [ ] **M2 Profile, Session & Cache:** Postgres (users, profiles, ideas, versions, verdicts, dimension_scores, approvals, traces_index, conversations), migrations, Redis cache keyed with profile + rubric version, visible cache hits, layered backend (routes/services/repositories) — `services/profile/`
- [ ] **M3 Orchestrator:** Discover & Validate testable state machines, parallel scorers, retries/timeouts, budget stop-and-ask, re-run only what changed, every decision traced — `services/orchestrator/`
- [ ] **M4 Scout agents:** Scheduled (CronJob) & on-demand, >=3 real sources (Hacker News Firebase, GitHub REST, Dev.to API), per-source rate limits, failure handling, internet only via M5 — `services/scouts/`
- [ ] **M5 Tool Layer:** Single internet exit, connectors, domain allow-list, rate limits, `robots.txt`, cache, prompt-injection sanitiser, `POST /fetch`, K8s NetworkPolicy — `services/tools/`
- [ ] **M6 Knowledge Base (RAG):** Hybrid search (BM25/keyword + dense vector) + reranking, filters (date, source, niche), card_ids & evidence_ids, freshness & coverage tracking, retrieval measured on >=20 hand-written queries (`eval/retrieval/`) — `services/kb/`
- [ ] **M6i Ingestion jobs:** Turn fetched pages into idea cards (dedupe by URL/id, chunk, embed, index), repeatable without duplicates, >=1,500 cards from >=3 sources, committed snapshot — `jobs/ingestion/`
- [ ] **M7 Niche & Trend Analyst:** Clusters cards into named niches, monthly time series (`niche_stats`), rising/flat/saturated classification, list of gaps feeding M8 & M9 — `services/analyst/`
- [ ] **M8 Idea Generator agents:** Ideator, Gap Analyst, Skeptic debate loop (max 3 rounds), cites gap evidence, ideas defeated with evidence dropped — `services/ideation/`
- [ ] **M9 Validation agents:** 4 parallel scorers (Demand & Pain, Competition & Differentiation, Feasibility, Risk — covering all 6 dimensions), own rubric/tools/schema, computed features + model judgment, abstains without evidence ids — `services/validators/`
- [ ] **M10 Scoring Model:** Containerized model server (`POST /score`, `/health`, `/ready`), schema validation, retry once then logged hosted fallback — `services/scorer/`
- [ ] **M10t Fine-tuning pipeline:** >=300 JSONL examples (>=60 hand-checked, split by idea, no labelled-set leakage), LoRA/QLoRA scripts + Colab/Kaggle notebook, base vs fine-tuned vs hosted comparison script + table, 1 "did not help" case — `jobs/finetune/`
- [ ] **M11 Verdict Engine:** Deterministic Python (no LLM), rules in ConfigMap/YAML, unit tests for every gate, threshold edge, sensitivity, what-if, worked example — `services/verdict/`, `config/`
- [ ] **M12 Critic & Guardrails:** Claim check against evidence (`POST /check`), injection defence (fetched text is data), input rail, approval gate above budget — `services/critic/`
- [ ] **M13 AgenticOps:** Tracing per step (`POST /trace`, `GET /runs/{id}/trace`, JSONL per run), replay command, budgets, prompt/rubric registry, eval harness (confusion matrix + behaviour checks), drift report, dashboard + `/metrics`, 4 behaviour-replay tests — `services/agentops/`, `jobs/evaluation/`, `eval/`
- [ ] **M14 Platform:** GitHub protected main + PRs + deliberate merge conflict PR, `.github/workflows/pr-checks.yml`, `Jenkinsfile`, `scripts/`, >=6 multi-stage non-root Dockerfiles tagged by SHA, `k8s/` manifests in `idea-validator` namespace — `.github/`, `Jenkinsfile`, `scripts/`, `k8s/`

---

## 3. Verdict Rules, Gates, Formulas & Worked Example (Project.pdf Sec 5)

- [ ] **Six dimensions (0–5 + confidence 0–1 + evidence_ids):** `demand_pain`, `competition`, `differentiation`, `feasibility`, `risk`, `learning` — `rubrics/`, `shared/schemas.py`
- [ ] **Versioned Rubrics:** One YAML per dimension with anchors 0–5 and worked examples per level — `rubrics/`
- [ ] **Hard Gate 1 (Evidence):** >=3 independent sources on >=2 platforms → else `INSUFFICIENT_EVIDENCE` — `services/verdict/`
- [ ] **Hard Gate 2 (Feasibility):** Estimated build effort fits student's available hours → else `NO-GO` (hours gap stated) — `services/verdict/`
- [ ] **Hard Gate 3 (Risk):** No legal or safety blocker → else `NO-GO` (blocker named) — `services/verdict/`
- [ ] **Hard Gate 4 (Duplicate):** No existing product with same core features for same user unless `differentiation >= 3` → else `NO-GO` (product named) — `services/verdict/`
- [ ] **Goal Weight Presets (sum=100):** Startup `25/20/20/15/15/5`, Portfolio `15/15/15/25/10/20`, Course project `10/10/15/35/10/20` — `config/verdict_rules.yaml`
- [ ] **Thresholds:** Starting `T_go=70`, `T_no=50`, `floor=1.5` (first 5 dimensions checked for floor); tuned values in ConfigMap — `config/verdict_rules.yaml`, `k8s/configmaps.yaml`
- [ ] **Confidence formula:** `0.7 * mean_dim_conf + 0.3 * min(1, sources / 5)`; `< 0.5` → `INSUFFICIENT_EVIDENCE` — `services/verdict/`
- [ ] **Challenge rule:** Evidence-backed objection lowers matching score by `0.5` (max `1.0`) and confidence by `0.1`; unsupported discarded — `services/verdict/`, `services/critic/`
- [ ] **Sensitivity check:** Weights `+/- 20%` (difference shared proportionally among others), least confident score `+/- 1`; any flip → `stability = BORDERLINE` — `services/verdict/`
- [ ] **What-would-make-GO:** Smallest change that changes verdict; applying creates version 2 — `services/verdict/`
- [ ] **Worked Example Test:** Portfolio `3.5/2.0/3.0/4.0/3.5/4.5` → `70.5` `GO`, `-20%` feasibility weight → `69.9` `PIVOT` (`BORDERLINE`); Competition `2.0→3.0` → `73.5` `STABLE` `GO` — `services/verdict/tests/`
- [ ] **Verdict Tuning (Guide Sec 10):** Solo labelled set (labelled by Omama Mubashir + second-pass consistency check), before/after confusion matrices, false-GO reported separately, tuned values in ConfigMap — `eval/verdict_tuning/`

---

## 4. Deliverables & Documentation (Project.pdf Sec 6 & Guide Sec 11)

- [ ] `README.md` with step-by-step startup commands & student identity (Omama Mubashir, 24I-3007, Section A)
- [ ] `docs/ARCHITECTURE_NOTES.md` (transcribed figures & reconciliation)
- [ ] `docs/REQUIREMENTS_CHECKLIST.md` (this file, kept updated)
- [ ] `docs/REPORT.md` + exported `docs/REPORT.pdf` (<=10 pages excluding screenshots, all required sections + title page)
- [ ] `docs/decisions/` (>=3 decision records using Guide 11.1 template)
- [ ] `docs/AI_USAGE_LOG.md` (running honest log of Antigravity & changes)
- [ ] `docs/CONTRIBUTION_TABLE.md` (solo adaptation matching git history)
- [ ] `docs/SCREENSHOT_CHECKLIST.md` + `docs/screenshots/` (automated browser/CLI captures + manual TODOs)
- [ ] `docs/MANUAL_STEPS.md` (GitHub remote/branch protection, Colab GPU training, Jenkins creds, API keys)
- [ ] `docs/VERIFICATION.md` (real command/test evidence for all completion criteria)
