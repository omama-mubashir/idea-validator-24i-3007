# Manual Steps (Actions Requiring Your Accounts / Local Cluster / GPU)

- **Student:** Omama Mubashir | **Roll No:** 24I-3007 | **Section:** A

1. **Create GitHub Repository & Push Branches**
   - Create a GitHub repo (e.g., `cs4032-idea-validator`) and push `main` + feature branches:
     ```bash
     git remote add origin https://github.com/<your-username>/cs4032-idea-validator.git
     git push -u origin main --all
     ```
   - Enable **Branch protection on `main`**: Require pull request before merging, require status checks (`lint-type-test`, `ui-component-tests`, `manifest-validation`, `docker-build-and-scan`), disable direct pushes. *(Solo project: do NOT require a second approving reviewer.)*
   - Open and merge one test PR + one deliberate merge-conflict PR on GitHub to capture the GitHub PR / Actions screenshots.

2. **Start Docker Desktop & Build/Scan Images**
   - Launch Docker Desktop interactively on Windows (ensure WSL2 backend is enabled).
   - Verify Compose + Trivy scan:
     ```bash
     cp .env.example .env
     docker compose up -d --build
     trivy image --severity CRITICAL idea-validator/gateway:v1.0.0
     ```

3. **Run Local Kubernetes with NetworkPolicy (`kind` + Calico)**
   - Install `kind` and `trivy` (`winget install Kubernetes.kind AquaSecurity.Trivy`), create cluster with default CNI disabled, install Calico, load images, and deploy:
     ```bash
     kind create cluster --name idea-val --config - <<EOF
     kind: Cluster
     apiVersion: kind.x-k8s.io/v1alpha4
     networking:
       disableDefaultCNI: true
     EOF
     kubectl apply -f https://raw.githubusercontent.com/projectcalico/calico/v3.28.2/manifests/calico.yaml
     # Load built images into kind:
     for svc in gateway ui profile orchestrator tools scouts kb analyst ideation validators scorer verdict critic agentops; do
       kind load docker-image idea-validator/$svc:v1.0.0 --name idea-val
     done
     kubectl apply -f k8s/
     kubectl get pods -n idea-validator
     ```
   - Measure real CPU/memory and update `k8s/04-deployments.yaml` if needed:
     ```bash
     kubectl top pods -n idea-validator
     ```
   - Demonstrate **rollout, bad-image failure, and rollback**:
     ```bash
     kubectl set image deployment/gateway gateway=idea-validator/gateway:bad-tag -n idea-validator
     kubectl rollout status deployment/gateway -n idea-validator --timeout=45s || true
     kubectl rollout undo deployment/gateway -n idea-validator
     ```
   - Test **NetworkPolicy** (non-M5 blocked, M5 allowed):
     ```bash
     bash scripts/verify_network_policy.sh idea-validator
     ```

4. **Run Fine-Tuning on Free GPU (Google Colab / Kaggle)**
   - Open `jobs/finetune/colab_finetune.ipynb` in Google Colab (T4 GPU runtime).
   - Upload `jobs/finetune/data/train.jsonl` and `jobs/finetune/data/test.jsonl`, run all cells (`Qwen/Qwen2.5-1.5B-Instruct`, LoRA `r=16`, `lr=2e-4`, `epochs=3`).
   - Upload the resulting quantized `.gguf` weights to a **GitHub Release** (never commit weights to git).
   - Optionally point `M10_LOCAL_LLM_URL` to local llama.cpp/Ollama and `LLM_API_KEY` (if you have one) and run `python -m jobs.finetune.evaluate_models` to fill in the fine-tuned & hosted columns in `eval/results/finetune_comparison.json`.

5. **Configure Jenkins Pipeline**
   - Run Jenkins with Docker socket + cluster `kubeconfig` added as Jenkins secret file credential ID `k8s-kubeconfig`.
   - Point Jenkins Pipeline job to your GitHub repo `Jenkinsfile` (SCM polling `H/2 * * * *` + nightly timer `H 2 * * *`).
   - Run one green build and trigger one failing check/build to capture screenshots.

6. **Capture UI Screenshots in Chrome**
   - Run `python -u -m scripts.run_local_stack` (or `docker compose up`), open `http://127.0.0.1:5173` in Chrome, and capture the UI items listed in `docs/SCREENSHOT_CHECKLIST.md`.
