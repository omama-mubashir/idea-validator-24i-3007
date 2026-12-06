# Verification Evidence Log

- **Student:** Omama Mubashir | **Roll No:** 24I-3007 | **Section:** A
- **Date:** 2026-12-06

---

## 1. Automated Test Suites, Linting & Type Checking (PASS)
- **`pytest -v` (37/37 passed in 4.98s):**
  - `services/verdict/tests/test_verdict_engine.py`: **8/8 passed** (worked example `70.5 GO BORDERLINE`, `-20%` feasibility `69.87 PIVOT`, competition `2.0->3.0` `73.5 STABLE GO`, solo vs team feasibility, all 4 hard gates, threshold edges, floor on first 5 dims only, confidence `<0.5`, abstention, challenge penalty cap `1.0`, determinism).
  - `services/tools/tests/test_tools.py`: **2/2 passed** (prompt injection sanitizer, domain allow-list 403 block).
  - `services/scouts/tests/test_scouts.py`: **2/2 passed** (HN/GitHub/Dev.to parsing via M5, graceful failure handling).
  - `services/kb/tests/test_kb.py`: **3/3 passed** (idempotent ingestion with 0 duplicates, `card_id` preserved on chunks, source/niche/date filters).
  - `services/analyst/tests/test_analyst.py`: **1/1 passed** (niche clustering, monthly series, gap & feature extraction).
  - `services/profile/tests/test_profile.py`: **1/1 passed** (register, login, profile versioning, cache invalidation on profile/rubric version change).
  - `services/gateway/tests/test_gateway.py`: **3/3 passed** (JWT auth, input validation 422, rate limiter).
  - `services/critic/tests/test_critic.py`: **1/1 passed** (input rail injection detection, approval gate, unsupported claim rejection).
  - `services/ideation/tests/test_ideation.py`: **1/1 passed** (Ideator citations & Skeptic objections).
  - `services/validators/tests/test_validators.py`: **1/1 passed** (4 parallel scorers + abstention without valid `evidence_id`).
  - `services/orchestrator/tests/test_orchestrator.py`: **1/1 passed** (injection block, U4 deep-search approval pause/resume, U5 clarifying question pause/resume).
  - `services/scorer/tests/test_scorer.py`: **3/3 passed** (retry once on invalid JSON -> logged fallback).
  - `services/agentops/tests/test_agentops.py`: **1/1 passed** (JSONL trace persistence, deterministic replay, registry, dashboard).
  - `eval/behaviour/test_behaviour_replay.py`: **4/4 passed** (invalid scorer JSON, tool timeout, empty source -> `INSUFFICIENT_EVIDENCE`, poisoned page stripped & guarded).
  - `eval/retrieval/test_retrieval_gate.py`: **1/1 passed** (`total_cards=1702`, `total_queries=22`, `Recall@5=1.0`, `MRR@10=0.9773`).
  - `jobs/finetune/test_finetune_pipeline.py`: **1/1 passed** (`360` examples, `72` hand-checked test examples, `0` idea overlap).
  - `eval/platform/test_manifests.py`: **3/3 passed** (14+ multi-stage non-root Dockerfiles, hardened `k8s/` manifests, Compose & GH Actions YAML).
- **`ruff check .`:** Passed (`All checks passed!`).
- **`mypy services eval jobs shared scripts`:** Passed (`Success: no issues found in 76 source files`).
- **UI Component Tests (`services/ui`: `npm test` + `npm run build`):** **4/4 Vitest tests passed** (`getApiBaseUrl()` runtime injection, `VerdictCard` gates/scores/challenge/whatif, `INSUFFICIENT_EVIDENCE` panel, login view); Vite production bundle built (`dist/`).

## 2. Knowledge Base & Retrieval Measurements (PASS)
- **Live Collection (`python -m jobs.ingestion.ingest --collect-live --target 1650`):**
  - Collected **1,702 unique real IdeaCards** with `0` errors across **3 official APIs** via M5 Tool Layer:
    - Hacker News (Firebase + Algolia): **831 cards**
    - Dev.to REST API: **449 cards**
    - GitHub REST API: **422 cards**
  - Snapshot committed at `data/snapshots/cards_snapshot.jsonl`.
- **Retrieval Benchmark (`eval/results/retrieval_ablation.json` on 22 queries):**
  - Dense-only: `Recall@5 = 1.0000`, `MRR = 0.9318`, `4.02 ms/query`
  - BM25-only: `Recall@5 = 1.0000`, `MRR = 0.9773`, `3.45 ms/query`
  - Hybrid + rerank: `Recall@5 = 1.0000`, `MRR = 0.9773`, `14.78 ms/query`

## 3. Fine-Tuning Dataset & Executed Model Comparison (PASS — Honest Scope)
- **Dataset (`jobs/finetune/data/dataset_summary.json`):** `360` ChatML examples (`288` train / `72` hand-checked test), split by `idea_id` (`0` overlap), covering all 6 dimensions and score levels `0..5`.
- **Executed Models (`eval/results/finetune_comparison.json`):**
  - `naive-midpoint-baseline (executed)`: MAE `1.528`, within-1pt `0.417`, valid JSON `1.0`, real evidence IDs `1.0`
  - `m10-calibrated-fallback@v1 (executed)`: MAE `1.193`, within-1pt `0.528`, valid JSON `1.0`, real evidence IDs `1.0`
  - `base-qwen2.5-1.5b`, `finetuned-lora-qwen2.5-1.5b`, `hosted-llm`: **NOT_RUN** (awaiting Colab T4 GPU run / `LLM_API_KEY`; steps documented in `docs/MANUAL_STEPS.md`).

## 4. Verdict Tuning (PASS)
- **Solo Labelled Set (`eval/verdict_tuning/labelled_set.json`):** 20 ideas (`5` GO, `5` NO-GO, `6` PIVOT, `4` INSUFFICIENT_EVIDENCE), two-pass consistency `95%` (19/20).
- **Results (`eval/results/verdict_tuning.json`):**
  - Before (`T_go=70.0, T_no=50.0, floor=1.5`): Accuracy `85.0%` (`17/20`), `False-GO on NO-GO = 0`, `False-GO total = 3`.
  - After (`T_go=74.0, T_no=46.0, floor=1.5`): Accuracy **`90.0%` (`18/20`)**, `False-GO on NO-GO = 0`, `False-GO total = 1`.

## 5. Live 14-Service E2E Verification (PASS)
- Executed `python -u -m scripts.run_local_stack` + `python -m scripts.live_e2e_verify` (`eval/results/live_e2e_verification.json`):
  - All 13 backend `/health` and `/ready` endpoints + Vite UI (`:5173`) returned `200`.
  - Verified live flow: `register` -> `profile v2` -> `validate` (U4 approval prompt -> decline -> `GO STABLE 77.3`) -> `challenge` (`77.3 -> 75.8` v2) -> `whatif` (`79.4` v3) -> `clarify` (`350h -> NO-GO` feasibility gap `230h`) -> `history & compare` -> `discover` (`2` ranked ideas) -> `M13 dashboard, trace (65 events), replay (17 steps), drift (1702 cards), registry (12 files)`.
- **Compose Syntax Check:** `docker compose config -q` exited `0`.

## 6. Items NOT Run in This Environment (Honest Disclosure)
1. **Docker Image Builds, Trivy Scan & `docker compose up`:** Docker Desktop daemon (`dockerDesktopLinuxEngine`) was not running / lacked WSL2 integration in this non-interactive session, and `trivy` binary is not installed locally.
2. **Live Kubernetes Cluster (`kind` + Calico, `kubectl top`, Rollout/Rollback, NetworkPolicy):** No local Kubernetes cluster or `kind`/`kubeconform` CLI is installed in this environment. All `k8s/` manifests and scripts are written and structurally validated (`eval/platform/test_manifests.py`), and step-by-step execution commands are in `docs/MANUAL_STEPS.md`.
3. **Built-in Browser Visual Screenshots & GitHub/Jenkins Remote Runs:** Chrome remote debugging (`DevToolsActivePort`) was unavailable, and no remote GitHub repo / Jenkins server exists until the user pushes and configures credentials (`docs/MANUAL_STEPS.md`).
4. **Colab GPU LoRA Training & Hosted LLM API Run:** Requires free Colab T4 GPU and optional `LLM_API_KEY`.
