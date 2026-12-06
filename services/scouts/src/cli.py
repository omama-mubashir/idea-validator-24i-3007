"""CLI entrypoint for Kubernetes CronJob scouts (Guide Section 9.2)."""

from __future__ import annotations

import argparse
import asyncio
import os

import httpx

from .sources import M5Client, scout_devto, scout_github, scout_hackernews, scout_yc_directory


async def _run(source: str, query: str, limit: int, ingest_url: str | None) -> None:
    m5 = M5Client()
    if source == "hn":
        cards, errs = await scout_hackernews(m5, query=query, pages=1, hits_per_page=limit)
    elif source == "github":
        cards, errs = await scout_github(m5, query=query, pages=1, per_page=limit)
    elif source == "devto":
        cards, errs = await scout_devto(m5, pages=1, per_page=limit)
    elif source == "yc":
        cards, errs = await scout_yc_directory(m5, limit=limit)
    else:
        raise ValueError(f"Unsupported source: {source}")

    print(f"Scouted {len(cards)} cards from {source} (errors={len(errs)})")
    if ingest_url and cards:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                f"{ingest_url.rstrip('/')}/ingest",
                json={"cards": [c.model_dump() for c in cards], "source": source},
            )
            resp.raise_for_status()
            print("Ingested into KB:", resp.json())


def main() -> None:
    parser = argparse.ArgumentParser(description="Run M4 Scout CronJob")
    parser.add_argument("--source", choices=["hn", "github", "devto", "yc"], required=True)
    parser.add_argument("--query", default="Show HN")
    parser.add_argument("--limit", type=int, default=50)
    parser.add_argument("--ingest-url", default=os.getenv("KB_URL", "http://kb:8000"))
    args = parser.parse_args()
    asyncio.run(_run(args.source, args.query, args.limit, args.ingest_url))


if __name__ == "__main__":
    main()
