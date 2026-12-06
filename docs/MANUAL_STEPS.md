# Remaining Manual Steps

- **Student:** Omama Mubashir | **Roll No:** 24I-3007 | **Section:** A
- **Repository:** https://github.com/omama-mubashir/idea-validator-24i-3007

All unit tests, retrieval/behaviour benchmarks, 1,702-card ingestion, verdict tuning, 16-image Docker builds + Trivy scans (`CRITICAL=0`), `kubeconform` (`50/50`), `kind` + Calico K8s deployment, `kubectl top` resource tuning, rollout/rollback, NetworkPolicy verification, Playwright UI & AgenticOps screenshots, and GitHub protected-`main` / Actions CI runs (green + failing + merge-conflict PRs) have been executed and verified.

Only the following items remain unexecuted due to local hardware (no CUDA GPU) and submission time cutoff:

1. **Jenkins Pipeline Execution (Abandoned for Time Cutoff):**
   - `Jenkinsfile`, `scripts/push_images.sh`, `scripts/smoke_test.sh`, and `scripts/check_eval.sh` are implemented and committed; local Jenkins container startup was abandoned before triggering jobs due to the 23:59 submission deadline.
   - To run manually: start `jenkins/jenkins:lts` with Docker socket + `kubectl` + `k8s-kubeconfig` secret file (`kind get kubeconfig --name idea-val --internal`), create Pipeline job pointing to `Jenkinsfile`, run one passing build, one failing smoke check (`post { failure }` undo), and one `RUN_EVAL=true` build.

2. **Full 1.5B GPU QLoRA & 72-Example LLM Inference Comparison + Hosted API:**
   - Local CPU hardware ran `Qwen/Qwen2.5-0.5B-Instruct` LoRA (`r=16, alpha=32, lr=2e-4`), while full 3-epoch `Qwen/Qwen2.5-1.5B-Instruct` QLoRA and 72-example generative evaluation + `gpt-4o-mini` hosted comparison require a free Colab/Kaggle T4 GPU and an `LLM_API_KEY`:
   - Run `jobs/finetune/colab_finetune.ipynb` on Colab T4, upload the adapter/GGUF to a GitHub Release (`gh release create`), set `M10_LOCAL_LLM_URL` / `LLM_API_KEY`, and run `python -m jobs.finetune.evaluate_models`.

3. **GitHub `/settings/branches` Interactive UI Screenshot:**
   - Automated API verification (`docs/evidence/gh_branch_protection.json`) and rendered `docs/screenshots/gh_branch_protection.png` document the exact rules; capturing the authenticated GitHub Settings UI page requires an interactive browser login session.
