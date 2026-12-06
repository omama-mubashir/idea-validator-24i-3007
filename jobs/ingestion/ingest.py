"""M6i Ingestion job: collects real cards via M4+M5, deduplicates, writes snapshot, indexes M6."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path

import httpx

from services.scouts.src.sources import (
    M5Client,
    scout_devto,
    scout_github,
    scout_hackernews,
    scout_hackernews_firebase_top,
    scout_yc_directory,
)
from services.tools.src.main import app as tools_app
from shared.config_loader import repo_root
from shared.schemas import IdeaCard


async def collect_real_cards(target_count: int = 1600) -> tuple[list[IdeaCard], list[str]]:
    """Collect >= 1,500 real IdeaCards across HN, GitHub, Dev.to, and YC via M5 Tool Layer."""
    transport = httpx.ASGITransport(app=tools_app)
    all_cards: dict[str, IdeaCard] = {}
    url_seen: set[str] = set()
    errors: list[str] = []

    def add_batch(batch: list[IdeaCard]) -> int:
        added = 0
        for c in batch:
            cu = c.url.strip().rstrip("/").lower()
            if c.id in all_cards or cu in url_seen:
                continue
            all_cards[c.id] = c
            url_seen.add(cu)
            added += 1
        return added

    async with httpx.AsyncClient(transport=transport, base_url="http://tools-inproc", timeout=25.0) as client:
        m5 = M5Client(tools_url="http://tools-inproc", client=client)

        # 1. Hacker News Firebase top Show HN
        c_fb, e_fb = await scout_hackernews_firebase_top(m5, limit=40)
        add_batch(c_fb)
        errors.extend(e_fb)
        print(f"[HN Firebase] total={len(all_cards)} errors={len(e_fb)}")

        # 2. Hacker News Algolia queries (~500-600 cards)
        hn_queries = [
            "Show HN",
            "Ask HN",
            "developer tool",
            "open source",
            "startup",
            "CLI",
            "AI agent",
            "database",
            "student",
            "automation",
        ]
        for q in hn_queries:
            if len(all_cards) >= target_count:
                break
            c, e = await scout_hackernews(m5, query=q, pages=2, hits_per_page=50)
            add_batch(c)
            errors.extend(e)
        print(f"[HN Algolia] total={len(all_cards)} errors={len(errors)}")

        # 3. GitHub REST API (~400-500 cards across diverse niches)
        gh_queries = [
            "topic:developer-tools stars:>80",
            "topic:cli stars:>100",
            "topic:ai-agents stars:>50",
            "topic:rag stars:>40",
            "topic:productivity stars:>80",
            "topic:education stars:>40",
            "topic:security stars:>80",
            "topic:sqlite stars:>50",
        ]
        for q in gh_queries:
            if len(all_cards) >= target_count:
                break
            c, e = await scout_github(m5, query=q, pages=1, per_page=60)
            add_batch(c)
            errors.extend(e)
        print(f"[GitHub] total={len(all_cards)} errors={len(errors)}")

        # 4. Dev.to API (~400-500 cards across tags)
        devto_tags = ["showdev", "opensource", "productivity", "ai", "webdev", "devops", "python", "beginners"]
        for tag in devto_tags:
            if len(all_cards) >= target_count:
                break
            c, e = await scout_devto(m5, tag=tag, pages=2, per_page=40)
            add_batch(c)
            errors.extend(e)
        print(f"[Dev.to] total={len(all_cards)} errors={len(errors)}")

        # 5. YC OSS Directory (fills cleanly and adds 4th source if reachable)
        if len(all_cards) < target_count:
            needed = max(350, target_count - len(all_cards) + 100)
            c_yc, e_yc = await scout_yc_directory(m5, limit=needed)
            add_batch(c_yc)
            errors.extend(e_yc)
            print(f"[YC Directory] total={len(all_cards)} errors={len(e_yc)}")

    return list(all_cards.values()), errors


def write_snapshot(cards: list[IdeaCard], out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as fh:
        for c in cards:
            fh.write(json.dumps(c.model_dump(), ensure_ascii=False) + "\n")


async def push_to_kb(cards: list[IdeaCard], kb_url: str) -> None:
    batch_size = 200
    async with httpx.AsyncClient(timeout=30.0) as client:
        for i in range(0, len(cards), batch_size):
            batch = [c.model_dump() for c in cards[i : i + batch_size]]
            r = await client.post(
                f"{kb_url.rstrip('/')}/ingest",
                json={"cards": batch, "source": "ingestion_job"},
            )
            r.raise_for_status()
            print(f"Batch {i // batch_size + 1}: {r.json()}")


def main() -> None:
    parser = argparse.ArgumentParser(description="M6i Ingestion Job")
    parser.add_argument("--collect-live", action="store_true", help="Collect real cards via M4+M5")
    parser.add_argument("--target", type=int, default=1650)
    parser.add_argument(
        "--snapshot",
        default=str(repo_root() / "data" / "snapshots" / "cards_snapshot.jsonl"),
    )
    parser.add_argument("--kb-url", default=os.getenv("KB_URL", ""))
    args = parser.parse_args()

    snap_path = Path(args.snapshot)
    if args.collect_live:
        cards, errs = asyncio.run(collect_real_cards(target_count=args.target))
        write_snapshot(cards, snap_path)
        print(f"Wrote {len(cards)} unique cards to {snap_path} (warnings/errors={len(errs)})")
    else:
        cards = []
        if snap_path.is_file():
            with snap_path.open("r", encoding="utf-8") as fh:
                for line in fh:
                    if line.strip():
                        cards.append(IdeaCard.model_validate_json(line))
        print(f"Loaded {len(cards)} cards from snapshot {snap_path}")

    if args.kb_url and cards:
        asyncio.run(push_to_kb(cards, args.kb_url))


if __name__ == "__main__":
    main()
