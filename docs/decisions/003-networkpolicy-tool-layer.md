# ADR-003: Single-Exit M5 Tool Layer Enforced by Kubernetes NetworkPolicy

- **Student:** Omama Mubashir (24I-3007, Section A)
- **Title:** Route all external HTTP calls through M5 Tool Layer and enforce egress via Kubernetes NetworkPolicy
- **Status:** Accepted
- **Context:** Untrusted web pages and APIs can contain prompt injections aimed at scoring agents, and unguarded scouts could leak data, violate `robots.txt`, or hammer APIs without rate limits.
- **Options:**
  1. Let M4 Scouts and M9 Validators call external URLs directly
  2. Shared Python HTTP utility without cluster network enforcement
  3. Dedicated M5 `tool-layer` container (`POST /fetch`) enforcing domain allow-list, `robots.txt`, per-domain rate limits, TTL cache, and prompt-injection sanitization, backed by default-deny egress `NetworkPolicy` allowing external TCP 80/443 ONLY from `app: tool-layer`
- **Decision:** Option 3 — M5 Tool Layer (`services/tools/`) + `k8s/07-networkpolicy.yaml`.
- **Why:** Even if a scout or agent pod is compromised or misconfigured, the CNI `NetworkPolicy` blocks direct internet egress (`ui` reaches `gateway` only; only `tool-layer` reaches the internet), while M5 strips injection directives (`[REDACTED_UNTRUSTED_INSTRUCTION]`) before any text enters M6/M9.
- **Cost:** Requires a CNI plugin that enforces `NetworkPolicy` (e.g., Calico or Cilium) and one extra internal HTTP hop on live scout fetches.
- **AI use:** Drafted with Antigravity; sanitizer and domain allow-list tested in `services/tools/tests/test_tools.py` and `eval/behaviour/test_behaviour_replay.py`; K8s cluster enforcement script prepared in `scripts/verify_network_policy.sh`.
