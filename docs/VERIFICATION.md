# Verification Evidence Log

- **Student:** Omama Mubashir | **Roll No:** 24I-3007 | **Section:** A
- **Date:** 2026-12-06
- **GitHub Repository:** https://github.com/omama-mubashir/idea-validator-24i-3007

---

## 1. Automated Test Suites, Linting & Type Checking (PASS)
- **`pytest -v` (37/37 passed locally & verified in GitHub Actions `lint-type-test`):**
  - `services/verdict/tests/test_verdict_engine.py`: **8/8 passed** (Sec 5.4 worked example `70.5 GO BORDERLINE`, `-20%` feasibility `69.87 PIVOT`, competition `2.0->3.0` `73.5 STABLE GO`, solo vs team, 4 hard gates, floor, confidence `<0.5`, challenge penalty cap `1.0`).
  - `services/tools`, `scouts`, `kb`, `analyst`, `profile`, `gateway`, `critic`, `ideation`, `validators`, `orchestrator`, `scorer`, `agentops`: all passed.
  - `eval/behaviour/test_behaviour_replay.py`: **4/4 passed**.
  - `eval/retrieval/test_retrieval_gate.py`: **1/1 passed** (`total_cards=1702`, `total_queries=22`, `Recall@5=1.0`, `MRR@10=0.9773`).
  - `jobs/finetune/test_finetune_pipeline.py`: **1/1 passed** (`360` examples, `72` test, `0` idea overlap).
  - `eval/platform/test_manifests.py`: **3/3 passed**.
- **`ruff check .` & `mypy services eval jobs shared`:** Passed (after `PR #2` Redis typing fix in `services/profile/src/repositories.py`).
- **UI Component Tests (`services/ui`: `npm test` + `npm run build`):** **4/4 Vitest tests passed**; Vite production bundle built.

## 2. Knowledge Base & Verdict Tuning (PASS)
- **Live Collection (`data/snapshots/cards_snapshot.jsonl`):** **1,702 unique real IdeaCards** (`0` errors): Hacker News **831**, Dev.to **449**, GitHub **422** (`3,552` chunks).
- **Retrieval Benchmark (`eval/results/retrieval_ablation.json`):** Dense `Recall@5=1.0, MRR=0.9318`; BM25 `Recall@5=1.0, MRR=0.9773`; Hybrid + rerank `Recall@5=1.0, MRR=0.9773` (`14.78 ms/query`).
- **Verdict Tuning (`eval/results/verdict_tuning.json`):** 20-idea solo set (`95%` 2-pass agreement): Accuracy **`85.0% -> 90.0%`** (`17/20 -> 18/20`), False-GO on human NO-GO **`0`**, total False-GO **`3 -> 1`** (`T_go=74.0, T_no=46.0, floor=1.5`).

## 3. Docker, Trivy, Compose & Kubeconform (PASS — `docs/evidence/`)
- **Environment Relocation:** Switched Docker Desktop to WSL2 storage on `D:\wsl\docker` (`6.2 GB` RAM) and moved caches (`D:\caches\pip`, `npm`, `hf`, `tmp`, `trivy-cache`) off `C:` (`3.3+ GB` free on `C:`, `100+ GB` free on `D:`).
- **Trivy CRITICAL Scan (`docs/evidence/trivy/summary.txt`):** **0 CRITICAL CVEs across all 16 images** (`ui`, `gateway`, `profile`, `orchestrator`, `tools`, `scouts`, `kb`, `analyst`, `ideation`, `validators`, `scorer`, `verdict`, `critic`, `agentops`, `ingestion`, `evaluation`) after upgrading `nginxinc/nginx-unprivileged:1.29-alpine` (`apk upgrade`) in `services/ui/Dockerfile` (`PR #13` local) and `pyjwt==2.14.0`, plus `chown -R app:app /app/eval` in `jobs/evaluation/Dockerfile`.
- **Docker Compose E2E (`docs/evidence/compose_ps.txt`, `compose_e2e.txt`):** All 17 containers ran `Up (healthy)`; `scripts/live_e2e_verify.py` passed.
- **`kubeconform -strict -summary k8s/` (`docs/evidence/kubeconform.txt`):** `Summary: 50 resources found in 9 files - Valid: 50, Invalid: 0, Errors: 0, Skipped: 0`.

## 4. Kubernetes (`kind` `idea-val` + Calico `v3.28.2` + `metrics-server`) (PASS)
- **Deployment (`docs/evidence/k8s_pods.txt`, `k8s_resources.txt`):** All 18 pods `Running` (incl. 2 `verdict` replicas, `postgres-0`, `qdrant-0`, `redis`), `evaluation-job` & `model-import-job` `Complete` (`Eval accuracy=0.9, false_go_on_nogo=0`), `gateway-hpa` active (`cpu: 28%/70%`).
- **Measured Resource Tuning (`docs/evidence/k8s_top_pods.txt`):** Measured `kubectl top pods -n idea-validator` (e.g., `kb 117Mi/3m`, `orchestrator 51Mi/5m`, `analyst 56Mi/2m`, `gateway 52Mi/7m`, `profile 53Mi/4m`, `ui 11Mi/1m`) and updated `requests`/`limits` in `k8s/03-statefulsets.yaml` and `k8s/04-deployments.yaml` (`PR #1`).
- **Rollout & Rollback (`docs/evidence/k8s_rollout_undo.txt`):** Good rolling update (`maxUnavailable: 0`) on `gateway`, deliberate bad-image rollout halted in `ImagePullBackOff` while healthy pod remained `1/1 Running`, and recovery via `kubectl rollout undo deploy/gateway`.
- **NetworkPolicy (`docs/evidence/k8s_network_policy.txt`):** `bash scripts/verify_network_policy.sh idea-validator` confirmed non-M5 (`verdict`) blocked (`<urlopen error timed out>`) and M5 (`tools`) allowed (`status: 200`).
- **Live K8s E2E & UI Captures (`docs/evidence/k8s_e2e.txt`):** Passed full E2E (`U1–U10`, `M13` `5` runs, `65` trace events, avg `$0.0032/run`, `17`-step replay) via `kubectl port-forward`; captured 10 live Playwright UI & AgenticOps PNGs in `docs/screenshots/`.

## 5. GitHub Repository, Protected `main` & GitHub Actions (PASS)
- **Repository:** `https://github.com/omama-mubashir/idea-validator-24i-3007` (public, all branches & tags pushed).
- **Protected `main` (`docs/evidence/gh_branch_protection.json`):** `enforce_admins: true`, `required_approving_review_count: 0` (solo adaptation), `strict: true`, 17 required status checks.
- **Pull Requests & Real Runner Evidence:**
  - **PR #1 (`feat/k8s-deployment`):** 18/18 checks GREEN (`47679767312`) → Merged (`c1ecfd6`).
  - **PR #2 (`fix/ci-and-mypy`):** Fixed `repositories.py` mypy + runner `kubeconform`/`trivy` (`47679548320`) → Merged (`4d2e10c`).
  - **PR #3 & PR #4 (`conflict/gh-demo-a` & `conflict/gh-demo-b`):** Real GitHub `CONFLICT (add/add)` on `docs/CONFLICT_DEMO.md` resolved & passed CI (`47680660988`) → Merged (`da9814d`).
  - **PR #5 (`ci/failing-demo`):** Deliberate failing test went **RED** (`47680069936`, `lint-type-test` failed) → fixed → **GREEN** (`47680680401`) → Closed.
  - **PR #6 (`feat/jenkins-ci`):** Passed 18/18 checks (`47683293724`) → Merged (`648431e`).

## 6. Items Partial or NOT Run (Honest Disclosure — Time & Hardware Cutoffs)
1. **Fine-Tuning (`M10t`) Generative Comparison (`eval/results/finetune_comparison.json`):**
   - `naive-midpoint-baseline` (MAE `1.528`, within-1pt `0.417`) and `m10-calibrated-fallback@v1` (MAE `1.193`, within-1pt `0.528`) **executed** on all 72 test rows.
   - Local CPU LoRA on `Qwen/Qwen2.5-0.5B-Instruct` (`r=16, lr=2e-4, bs=1, accum=4, max_seq_len=640`) completed **288/288 training steps** (`Initial eval_loss(n=16)=1.7201` → final batch loss `0.1151` at `elapsed=3532.4s`, `docs/evidence/finetune_train.log`), then was halted during post-epoch evaluation due to the 23:59 submission deadline (**PARTIAL**).
   - 72-example generative inference (`base` vs `LoRA`), Colab T4 1.5B GPU QLoRA + GitHub Release weight upload, and `hosted-llm (gpt-4o-mini)` remain **`NOT_RUN`** (no CUDA GPU / no `LLM_API_KEY` / submission deadline).
2. **Jenkins Pipeline Execution:** **NOT RUN** — `Jenkinsfile` and helper scripts are committed, local Jenkins image (`idea-validator-jenkins:local`) was built, and startup was abandoned prior to running jobs due to the 23:59 submission cutoff.
3. **Interactive GitHub Branch-Settings UI Screenshot:** Protected-main rules were verified and captured via `gh api` (`docs/screenshots/gh_branch_protection.png`); interactive `/settings/branches` web UI requires an authenticated browser login (`docs/MANUAL_STEPS.md`).
