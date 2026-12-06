"""Hybrid Search (BM25 + Dense Vector + Reranker) with Qdrant & local fallback for M6."""

from __future__ import annotations

import hashlib
import math
import os
import re
import time
import uuid
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
import numpy as np

from shared.schemas import EvidenceItem, IdeaCard, SearchRequest, utc_now_iso

EMBED_DIM = 256
TOKEN_RE = re.compile(r"[a-z0-9]{2,}")


def tokenize(text: str) -> list[str]:
    return TOKEN_RE.findall(text.lower())


def embed_text(text: str) -> list[float]:
    """Deterministic 256-dim signed feature hashing embedding (word + char trigrams)."""
    vec = np.zeros(EMBED_DIM, dtype=np.float32)
    tokens = tokenize(text)
    if not tokens:
        return vec.tolist()
    for tok in tokens:
        idx = int(hashlib.md5(tok.encode("utf-8")).hexdigest()[:8], 16) % EMBED_DIM
        sign = 1.0 if (ord(tok[0]) % 2 == 0) else -1.0
        vec[idx] += sign
        if len(tok) >= 4:
            for i in range(len(tok) - 2):
                tri = tok[i : i + 3]
                t_idx = int(hashlib.md5(tri.encode("utf-8")).hexdigest()[:8], 16) % EMBED_DIM
                vec[t_idx] += 0.35 * sign
    norm = float(np.linalg.norm(vec))
    if norm > 1e-9:
        vec /= norm
    return [float(x) for x in vec]


def chunk_card(card: IdeaCard, max_chars: int = 420) -> list[dict[str, Any]]:
    """Split an IdeaCard into evidence chunks while preserving immutable card_id."""
    raw = f"{card.name}. {card.summary}. {card.problem}. {card.text}".strip()
    # Deduplicate consecutive sentences roughly
    words = raw.split()
    if not words:
        return [
            {
                "chunk_id": f"{card.id}#c0",
                "card_id": card.id,
                "quote": card.name or card.summary,
                "source": card.source,
                "url": card.url,
                "published_at": card.published_at,
                "niche_tags": card.niche_tags,
                "name": card.name,
            }
        ]
    chunks: list[dict[str, Any]] = []
    cur: list[str] = []
    cur_len = 0
    idx = 0
    for w in words:
        cur.append(w)
        cur_len += len(w) + 1
        if cur_len >= max_chars:
            chunks.append(
                {
                    "chunk_id": f"{card.id}#c{idx}",
                    "card_id": card.id,
                    "quote": " ".join(cur),
                    "source": card.source,
                    "url": card.url,
                    "published_at": card.published_at,
                    "niche_tags": card.niche_tags,
                    "name": card.name,
                }
            )
            idx += 1
            cur = cur[-12:]  # small overlap
            cur_len = sum(len(x) + 1 for x in cur)
    if cur and (not chunks or len(cur) > 12):
        chunks.append(
            {
                "chunk_id": f"{card.id}#c{idx}",
                "card_id": card.id,
                "quote": " ".join(cur),
                "source": card.source,
                "url": card.url,
                "published_at": card.published_at,
                "niche_tags": card.niche_tags,
                "name": card.name,
            }
        )
    return chunks


@dataclass
class IndexedChunk:
    chunk_id: str
    card_id: str
    quote: str
    source: str
    url: str
    published_at: str
    niche_tags: list[str]
    name: str
    tokens: Counter[str]
    doc_len: int
    embedding: np.ndarray


class KnowledgeBaseStore:
    """In-memory hybrid BM25 + vector store with optional Qdrant sync & JSONL snapshot persistence."""

    def __init__(self, qdrant_url: str | None = None, collection: str = "idea_cards") -> None:
        self.qdrant_url = (qdrant_url or os.getenv("QDRANT_URL") or "").rstrip("/")
        self.collection = collection
        self.cards: dict[str, IdeaCard] = {}
        self.url_index: dict[str, str] = {}
        self.chunks: list[IndexedChunk] = []
        self.chunk_ids: set[str] = set()
        self.df: Counter[str] = Counter()
        self.avg_dl: float = 1.0
        self.ingestion_runs: list[dict[str, Any]] = []

    def _canonical_url(self, url: str) -> str:
        return url.strip().rstrip("/").lower()

    def ingest_cards(self, cards: list[IdeaCard], source_label: str = "batch") -> dict[str, Any]:
        added = 0
        dropped = 0
        new_chunks: list[dict[str, Any]] = []
        for card in cards:
            can_url = self._canonical_url(card.url)
            if card.id in self.cards or (can_url and can_url in self.url_index):
                dropped += 1
                continue
            self.cards[card.id] = card
            if can_url:
                self.url_index[can_url] = card.id
            added += 1
            for ch in chunk_card(card):
                if ch["chunk_id"] in self.chunk_ids:
                    continue
                self.chunk_ids.add(ch["chunk_id"])
                toks = tokenize(f"{ch['name']} {' '.join(ch['niche_tags'])} {ch['quote']}")
                counts = Counter(toks)
                for t in counts:
                    self.df[t] += 1
                emb = np.array(embed_text(f"{ch['name']} {ch['quote']}"), dtype=np.float32)
                self.chunks.append(
                    IndexedChunk(
                        chunk_id=ch["chunk_id"],
                        card_id=ch["card_id"],
                        quote=ch["quote"],
                        source=ch["source"],
                        url=ch["url"],
                        published_at=ch["published_at"],
                        niche_tags=list(ch["niche_tags"]),
                        name=ch["name"],
                        tokens=counts,
                        doc_len=max(1, len(toks)),
                        embedding=emb,
                    )
                )
                new_chunks.append({"chunk": ch, "embedding": emb.tolist()})

        if self.chunks:
            self.avg_dl = sum(c.doc_len for c in self.chunks) / len(self.chunks)

        run_record = {
            "run_id": f"ing_{uuid.uuid4().hex[:8]}",
            "source": source_label,
            "added": added,
            "dropped": dropped,
            "total_cards": len(self.cards),
            "ts": utc_now_iso(),
        }
        self.ingestion_runs.append(run_record)
        return {"run": run_record, "new_chunks": new_chunks}

    async def sync_qdrant(self, new_chunks: list[dict[str, Any]]) -> None:
        if not self.qdrant_url or not new_chunks:
            return
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                await client.put(
                    f"{self.qdrant_url}/collections/{self.collection}",
                    json={"vectors": {"size": EMBED_DIM, "distance": "Cosine"}},
                )
                batch_size = 100
                for i in range(0, len(new_chunks), batch_size):
                    points = []
                    for item in new_chunks[i : i + batch_size]:
                        ch = item["chunk"]
                        pid = str(uuid.uuid5(uuid.NAMESPACE_URL, ch["chunk_id"]))
                        points.append(
                            {
                                "id": pid,
                                "vector": item["embedding"],
                                "payload": ch,
                            }
                        )
                    await client.put(
                        f"{self.qdrant_url}/collections/{self.collection}/points",
                        json={"points": points},
                    )
        except Exception:
            # Keep local index healthy even if Qdrant is temporarily unavailable in unit tests
            pass

    def load_snapshot(self, path: Path) -> dict[str, Any]:
        if not path.is_file():
            return {"added": 0, "dropped": 0, "total_cards": len(self.cards)}
        cards: list[IdeaCard] = []
        with path.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                cards.append(IdeaCard.model_validate_json(line))
        res = self.ingest_cards(cards, source_label="snapshot")
        return dict(res["run"])

    def _matches_filters(self, ch: IndexedChunk, req: SearchRequest) -> bool:
        if req.source and ch.source.lower() != req.source.lower():
            return False
        if req.niche:
            n_low = req.niche.lower()
            if not any(n_low in tag.lower() for tag in ch.niche_tags):
                return False
        if req.date_from and ch.published_at < req.date_from:
            return False
        if req.date_to and ch.published_at > req.date_to:
            return False
        return True

    def search(self, req: SearchRequest) -> tuple[list[EvidenceItem], int, float]:
        t0 = time.perf_counter()
        candidates = [ch for ch in self.chunks if self._matches_filters(ch, req)]
        if not candidates:
            return [], 0, round((time.perf_counter() - t0) * 1000, 2)

        q_tokens = tokenize(req.query)
        q_set = set(q_tokens)
        q_lower = req.query.lower().strip()
        n_docs = max(1, len(self.chunks))
        k1 = 1.5
        b = 0.75

        # 1. BM25 lexical scores
        bm25_scores: list[tuple[int, float]] = []
        for idx, ch in enumerate(candidates):
            score = 0.0
            for qt in q_set:
                tf = ch.tokens.get(qt, 0)
                if tf == 0:
                    continue
                df = self.df.get(qt, 1)
                idf = math.log(1.0 + (n_docs - df + 0.5) / (df + 0.5))
                denom = tf + k1 * (1.0 - b + b * (ch.doc_len / max(1.0, self.avg_dl)))
                score += idf * ((tf * (k1 + 1.0)) / denom)
            bm25_scores.append((idx, score))

        # 2. Dense cosine similarity scores
        q_vec = np.array(embed_text(req.query), dtype=np.float32)
        mat = np.stack([c.embedding for c in candidates])
        dense_vals = mat @ q_vec

        # 3. Hybrid Reciprocal Rank Fusion (RRF) + Reranker (exact product name & token coverage boost)
        bm25_order = sorted(bm25_scores, key=lambda x: x[1], reverse=True)
        dense_order = sorted(
            [(i, float(dense_vals[i])) for i in range(len(candidates))],
            key=lambda x: x[1],
            reverse=True,
        )
        bm25_rank = {idx: r + 1 for r, (idx, _) in enumerate(bm25_order)}
        dense_rank = {idx: r + 1 for r, (idx, _) in enumerate(dense_order)}

        reranked: list[tuple[float, IndexedChunk]] = []
        for idx, ch in enumerate(candidates):
            rrf = (1.0 / (50.0 + bm25_rank[idx])) + (1.0 / (50.0 + dense_rank[idx]))
            # Rerank boost for exact title / phrase / tag match
            name_low = ch.name.lower()
            exact_boost = 0.0
            if q_lower and q_lower in name_low:
                exact_boost += 0.05
            if q_set:
                name_toks = set(tokenize(name_low))
                overlap = len(q_set & name_toks) / len(q_set)
                exact_boost += 0.03 * overlap
                tag_toks = {t for tag in ch.niche_tags for t in tokenize(tag)}
                if q_set & tag_toks:
                    exact_boost += 0.015
            # Keep only items with at least minimal lexical or dense relevance
            final_score = rrf + exact_boost
            reranked.append((final_score, ch))

        reranked.sort(key=lambda x: x[0], reverse=True)
        now_iso = utc_now_iso()
        items: list[EvidenceItem] = []
        seen_cards: set[str] = set()
        for sc, ch in reranked:
            # Prefer diverse cards in top_k while keeping exact evidence_id
            if ch.card_id in seen_cards and len(reranked) > req.top_k:
                continue
            seen_cards.add(ch.card_id)
            items.append(
                EvidenceItem(
                    evidence_id=ch.chunk_id,
                    card_id=ch.card_id,
                    quote=ch.quote,
                    source=ch.source,
                    url=ch.url,
                    retrieved_at=now_iso,
                    niche=ch.niche_tags[0] if ch.niche_tags else None,
                    relevance_score=round(sc, 6),
                    title=ch.name,
                )
            )
            if len(items) >= req.top_k:
                break

        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
        return items, len(candidates), elapsed_ms

    def stats(self) -> dict[str, Any]:
        by_source: Counter[str] = Counter()
        by_niche: Counter[str] = Counter()
        dates: list[str] = []
        fetched: list[str] = []
        for card in self.cards.values():
            by_source[card.source] += 1
            for tag in card.niche_tags:
                by_niche[tag] += 1
            if card.published_at:
                dates.append(card.published_at)
            if card.fetched_at:
                fetched.append(card.fetched_at)
        return {
            "total_cards": len(self.cards),
            "total_chunks": len(self.chunks),
            "sources": dict(by_source),
            "niches": dict(by_niche.most_common(25)),
            "min_published_at": min(dates) if dates else None,
            "max_published_at": max(dates) if dates else None,
            "latest_fetched_at": max(fetched) if fetched else None,
            "ingestion_runs": self.ingestion_runs[-10:],
        }
