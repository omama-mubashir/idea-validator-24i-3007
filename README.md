# Idea Generator with Go / No-Go (CS4032 Semester Project)

- **Student:** Omama Mubashir | **Roll No:** 24I-3007 | **Section:** A
- **Course:** CS4032 Software Construction and Development, FAST-NUCES (Department of Software Engineering)
- **License:** MIT ([LICENSE](LICENSE))

An interactive multi-agent system (M1–M14) that collects real startup/product ideas from public APIs (Hacker News, GitHub, Dev.to), organizes them into niche/trend maps, proposes scoped ideas (Discover), and evaluates ideas via four parallel rubric-grounded scorers (M9+M10) feeding a **pure deterministic Verdict Engine (M11)** (`GO`, `PIVOT`, `NO-GO`, `INSUFFICIENT_EVIDENCE`).

---

## Quick Start (Short Command List)

### 1. Run all unit, verdict, retrieval, behaviour, and manifest tests
```bash
pip install -r requirements-dev.txt
pytest -v
ruff check . && mypy services eval jobs shared
cd services/ui && npm ci && npm test && npm run build
```

### 2. Start locally (without Docker daemon)
```bash
python -u -m scripts.run_local_stack
# Open http://127.0.0.1:5173 in your browser
# Optional live E2E smoke test:
python -m scripts.live_e2e_verify
```

### 3. Start with Docker Compose (full Postgres + Redis + Qdrant + M1–M13 containers)
```bash
cp .env.example .env
docker compose up -d --build
# Open http://localhost:8080 (API proxied at /api -> gateway:8000)
```

### 4. Deploy to Kubernetes (`idea-validator` namespace, enforcing NetworkPolicy)
```bash
kubectl apply -f k8s/
kubectl get pods -n idea-validator
./scripts/verify_network_policy.sh idea-validator
```

---

## Repository Layout (Guide Section 4.1)
- `services/` — 14 containerized microservices (`ui`, `gateway`, `profile`, `orchestrator`, `scouts`, `tools`, `kb`, `analyst`, `ideation`, `validators`, `scorer`, `verdict`, `critic`, `agentops`)
- `jobs/` — `ingestion/` (M6i), `finetune/` (M10t), `evaluation/` (M13 nightly/K8s job)
- `shared/` — Canonical Pydantic v2 schemas & exported JSON Schemas (`shared/json_schemas/`)
- `rubrics/` & `prompts/` & `config/` — Versioned YAML rubrics (0–5 anchors + examples), prompts, and verdict rules
- `data/snapshots/` — Committed snapshot of **1,702 real IdeaCards** (Hacker News, GitHub, Dev.to)
- `eval/` — Retrieval benchmark (`22` queries), verdict tuning (`20` labelled ideas), 4 behaviour replay tests, manifest checks
- `k8s/`, `.github/workflows/`, `Jenkinsfile`, `scripts/` — M14 platform delivery
- `docs/` — Architecture notes, requirements checklist, report (`REPORT.md` / `REPORT.pdf`), ADRs, logs, verification
