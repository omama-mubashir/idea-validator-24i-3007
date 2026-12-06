# ADR-002: Deterministic Code-Only M11 Verdict Engine

- **Student:** Omama Mubashir (24I-3007, Section A)
- **Title:** Decide verdicts solely in deterministic Python code (M11), never in an LLM
- **Status:** Accepted
- **Context:** LLM judges drift across runs, ignore strict hour caps, hallucinate math, and hide borderline instability when close weighted scores flip on small weight shifts.
- **Options:**
  1. Single end-to-end LLM prompt outputting both scores and GO/NO-GO verdict
  2. LLM outputs uncalibrated scores + heuristic prompt summary
  3. M9+M10 output rubric-anchored scores with immutable `evidence_id`s, and plain deterministic Python (M11) executes hard gates -> weighted score -> confidence -> thresholds/floor -> 14-run sensitivity -> what-would-make-GO
- **Decision:** Option 3 — Pure deterministic M11 (`services/verdict/src/engine.py`) with rules externalized in `config/verdict_rules.yaml` and K8s ConfigMap `verdict-config`.
- **Why:** Guarantees 100% repeatability (same input always gives same output), enforces hard gates (`Evidence`, `Feasibility`, `Risk`, `Duplicate`) before scoring, reproduces the exact Section 5.4 worked example (`70.5` `GO BORDERLINE` -> `69.87` `PIVOT` -> `73.5` `STABLE GO`), and reduced False-GO errors from `3` to `1` (with `0` False-GO on `NO-GO`) after tuning `T_go` (`70 -> 74`) on the 20-idea labelled set.
- **Cost:** One additional lightweight FastAPI service (`verdict`, 2 replicas) and strict schema coupling between M9 and M11.
- **AI use:** Drafted with Antigravity; every gate, formula, and the worked example math checked via 8 deterministic unit tests in `services/verdict/tests/test_verdict_engine.py`.
