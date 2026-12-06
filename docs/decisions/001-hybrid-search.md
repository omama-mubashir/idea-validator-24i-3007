# ADR-001: Use Hybrid Search with Reranking for M6 Knowledge Base

- **Student:** Omama Mubashir (24I-3007, Section A)
- **Title:** Use hybrid search with reranking for the knowledge base
- **Status:** Accepted
- **Context:** Pure dense embeddings missed exact product names and technical acronyms (e.g., `Seqora`, `TriageLab`, `Factur-X`, `trivy`) in student validation queries, while pure keyword search misses paraphrased problem queries.
- **Options:**
  1. Dense vector search only
  2. BM25 keyword search only
  3. Hybrid search (BM25 + 256-d dense vector via Reciprocal Rank Fusion) with exact-title/tag reranking
- **Decision:** Option 3 — Hybrid search with RRF + exact-title/niche reranking (`services/kb/src/hybrid.py`), backed by Qdrant in cluster mode and local numpy/BM25 fallback in CI.
- **Why:** Measured on our 22 hand-written queries over 1,702 real cards (`eval/results/retrieval_ablation.json`), dense-only achieved `MRR=0.9318` (`4.02 ms/query`) whereas hybrid+reranking improved rank-1 precision to `MRR=0.9773` and `Recall@5=1.0000` (`14.78 ms/query`).
- **Cost:** Running Qdrant StatefulSet (`192Mi–512Mi` RAM) plus ~11 ms extra fusion/reranking latency per query.
- **AI use:** Drafted by Antigravity; ablation benchmark (`eval/retrieval/`) and latency/MRR numbers measured and verified on the 1,702-card snapshot by Omama Mubashir.
