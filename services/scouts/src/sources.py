"""M4 Scout connectors — ALL external network calls go strictly through M5 Tool Layer."""

from __future__ import annotations

import hashlib
import os
import re
from datetime import datetime, timezone
from typing import Any

import httpx

from shared.schemas import FetchRequest, IdeaCard, utc_now_iso

NICHE_KEYWORDS: dict[str, tuple[str, ...]] = {
    "devtools": ("cli", "sdk", "api", "debug", "git", "linter", "docker", "kubernetes", "ci/cd", "ide", "terminal", "compiler", "testing"),
    "ai_agents": ("llm", "agent", "rag", "embedding", "fine-tune", "mcp", "prompt", "ai", "copilot", "model"),
    "productivity": ("notes", "calendar", "task", "workflow", "automation", "bookmark", "markdown", "notion", "focus"),
    "data_engineering": ("sql", "postgres", "sqlite", "etl", "pipeline", "analytics", "duckdb", "vector", "parquet"),
    "edtech": ("student", "study", "flashcard", "course", "learning", "quiz", "university", "tutor", "campus"),
    "fintech": ("invoice", "billing", "expense", "accounting", "tax", "payment", "budget", "stripe"),
    "cybersecurity": ("security", "auth", "secret", "vulnerability", "scanner", "privacy", "encryption", "compliance"),
    "ecommerce": ("shopify", "store", "checkout", "inventory", "merchant", "pricing", "catalog"),
    "healthtech": ("health", "fitness", "clinic", "patient", "sleep", "nutrition"),
}


def infer_niche_tags(text: str, extra_tags: list[str] | None = None) -> list[str]:
    lowered = text.lower()
    tags: list[str] = []
    for niche, kws in NICHE_KEYWORDS.items():
        if any(kw in lowered for kw in kws):
            tags.append(niche)
    if extra_tags:
        for t in extra_tags:
            clean = re.sub(r"[^a-z0-9_-]+", "_", t.lower()).strip("_")
            if clean and clean not in tags and len(tags) < 5:
                tags.append(clean)
    return tags or ["general_software"]


def make_card_id(source: str, canonical_url: str) -> str:
    digest = hashlib.sha256(f"{source}:{canonical_url}".encode("utf-8")).hexdigest()[:10]
    return f"card_{digest}"


def _clean_text(text: str) -> str:
    no_html = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", no_html).strip()


class M5Client:
    """HTTP adapter for calling M5 Tool Layer (or custom AsyncClient in tests)."""

    def __init__(self, tools_url: str | None = None, client: httpx.AsyncClient | None = None) -> None:
        base = tools_url or os.getenv("TOOLS_URL") or "http://tools:8000"
        self.tools_url = base.rstrip("/")
        self._injected_client = client

    async def fetch(
        self,
        url: str,
        source: str,
        params: dict[str, Any] | None = None,
        run_id: str | None = None,
    ) -> dict[str, Any]:
        req = FetchRequest(url=url, source=source, params=params or {}, run_id=run_id)
        if self._injected_client is not None:
            resp = await self._injected_client.post(
                f"{self.tools_url}/fetch", json=req.model_dump()
            )
            resp.raise_for_status()
            return dict(resp.json())

        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(f"{self.tools_url}/fetch", json=req.model_dump())
            resp.raise_for_status()
            return dict(resp.json())


async def scout_hackernews(
    m5: M5Client,
    query: str = "Show HN",
    pages: int = 1,
    hits_per_page: int = 50,
    run_id: str | None = None,
) -> tuple[list[IdeaCard], list[str]]:
    """Fetch Show HN / Ask HN / pain threads from official HN Algolia & Firebase APIs via M5."""
    cards: list[IdeaCard] = []
    errors: list[str] = []

    for page in range(pages):
        try:
            payload = await m5.fetch(
                "https://hn.algolia.com/api/v1/search_by_date",
                source="hackernews",
                params={
                    "query": query,
                    "tags": "story",
                    "hitsPerPage": hits_per_page,
                    "page": page,
                },
                run_id=run_id,
            )
            if payload.get("status_code") != 200:
                errors.append(f"hn page={page} status={payload.get('status_code')}")
                continue
            hits = payload.get("data", {}).get("hits", [])
            for h in hits:
                obj_id = str(h.get("objectID", ""))
                title = _clean_text(str(h.get("title") or ""))
                if not title or not obj_id:
                    continue
                url = str(h.get("url") or f"https://news.ycombinator.com/item?id={obj_id}")
                story_text = _clean_text(str(h.get("story_text") or ""))
                created = str(h.get("created_at") or utc_now_iso())[:10]
                points = h.get("points") or 0
                num_comments = h.get("num_comments") or 0
                full_text = f"{title}. {story_text} (HN points={points}, comments={num_comments})".strip()
                tags = infer_niche_tags(full_text)
                cards.append(
                    IdeaCard(
                        id=make_card_id("hackernews", url),
                        name=title[:120],
                        summary=title[:220],
                        problem=story_text[:300] or f"HN discussion: {title[:180]}",
                        customer="developers & early adopters" if "devtools" in tags else "startup users",
                        niche_tags=tags,
                        stage="launched" if "show hn" in title.lower() else "idea",
                        funding_usd=None,
                        source="hackernews",
                        url=url,
                        published_at=created,
                        text=full_text[:1500],
                    )
                )
        except Exception as exc:
            errors.append(f"hn page={page}: {exc}")

    return cards, errors


async def scout_hackernews_firebase_top(
    m5: M5Client,
    limit: int = 30,
    run_id: str | None = None,
) -> tuple[list[IdeaCard], list[str]]:
    """Fetch Show HN story IDs & items directly from official HN Firebase API via M5."""
    cards: list[IdeaCard] = []
    errors: list[str] = []
    try:
        ids_payload = await m5.fetch(
            "https://hacker-news.firebaseio.com/v0/showstories.json",
            source="hackernews",
            run_id=run_id,
        )
        story_ids = ids_payload.get("data", [])
        if not isinstance(story_ids, list):
            return cards, ["hn_firebase returned non-list"]
        for sid in story_ids[:limit]:
            try:
                item = await m5.fetch(
                    f"https://hacker-news.firebaseio.com/v0/item/{sid}.json",
                    source="hackernews",
                    run_id=run_id,
                )
                d = item.get("data", {})
                if not isinstance(d, dict) or not d.get("title"):
                    continue
                title = _clean_text(str(d["title"]))
                url = str(d.get("url") or f"https://news.ycombinator.com/item?id={sid}")
                body = _clean_text(str(d.get("text") or ""))
                ts_raw = d.get("time")
                pub = (
                    datetime.fromtimestamp(int(ts_raw), tz=timezone.utc).strftime("%Y-%m-%d")
                    if ts_raw
                    else utc_now_iso()[:10]
                )
                full_text = f"{title}. {body} (HN score={d.get('score', 0)})".strip()
                tags = infer_niche_tags(full_text)
                cards.append(
                    IdeaCard(
                        id=make_card_id("hackernews", url),
                        name=title[:120],
                        summary=title[:220],
                        problem=body[:300] or title[:200],
                        customer="developers & makers",
                        niche_tags=tags,
                        stage="launched",
                        source="hackernews",
                        url=url,
                        published_at=pub,
                        text=full_text[:1500],
                    )
                )
            except Exception as exc:
                errors.append(f"hn_firebase item={sid}: {exc}")
    except Exception as exc:
        errors.append(f"hn_firebase showstories: {exc}")
    return cards, errors


async def scout_github(
    m5: M5Client,
    query: str = "stars:>50",
    pages: int = 1,
    per_page: int = 50,
    run_id: str | None = None,
) -> tuple[list[IdeaCard], list[str]]:
    """Fetch repositories from GitHub REST Search API via M5."""
    cards: list[IdeaCard] = []
    errors: list[str] = []

    for page in range(1, pages + 1):
        try:
            payload = await m5.fetch(
                "https://api.github.com/search/repositories",
                source="github",
                params={
                    "q": query,
                    "sort": "stars",
                    "order": "desc",
                    "per_page": per_page,
                    "page": page,
                },
                run_id=run_id,
            )
            if payload.get("status_code") != 200:
                errors.append(f"github page={page} status={payload.get('status_code')}")
                continue
            items = payload.get("data", {}).get("items", [])
            for repo in items:
                url = str(repo.get("html_url") or "")
                name = str(repo.get("full_name") or repo.get("name") or "")
                if not url or not name:
                    continue
                desc = _clean_text(str(repo.get("description") or "Open-source software project"))
                topics = [str(t) for t in (repo.get("topics") or [])]
                lang = str(repo.get("language") or "")
                stars = repo.get("stargazers_count") or 0
                pub = str(repo.get("created_at") or utc_now_iso())[:10]
                full_text = (
                    f"{name}: {desc}. Language: {lang}. Topics: {', '.join(topics)}. Stars: {stars}."
                )
                tags = infer_niche_tags(full_text, extra_tags=topics)
                cards.append(
                    IdeaCard(
                        id=make_card_id("github", url),
                        name=name[:120],
                        summary=desc[:220],
                        problem=desc[:300],
                        customer="software developers" if "devtools" in tags else "technical users",
                        niche_tags=tags,
                        stage="launched",
                        source="github",
                        url=url,
                        published_at=pub,
                        text=full_text[:1500],
                    )
                )
        except Exception as exc:
            errors.append(f"github page={page}: {exc}")

    return cards, errors


async def scout_devto(
    m5: M5Client,
    tag: str | None = None,
    pages: int = 1,
    per_page: int = 50,
    run_id: str | None = None,
) -> tuple[list[IdeaCard], list[str]]:
    """Fetch articles/launches from Dev.to official public API via M5."""
    cards: list[IdeaCard] = []
    errors: list[str] = []

    for page in range(1, pages + 1):
        try:
            params: dict[str, Any] = {"per_page": per_page, "page": page}
            if tag:
                params["tag"] = tag
            payload = await m5.fetch(
                "https://dev.to/api/articles",
                source="devto",
                params=params,
                run_id=run_id,
            )
            if payload.get("status_code") != 200:
                errors.append(f"devto page={page} status={payload.get('status_code')}")
                continue
            items = payload.get("data", [])
            if not isinstance(items, list):
                continue
            for art in items:
                url = str(art.get("url") or "")
                title = _clean_text(str(art.get("title") or ""))
                if not url or not title:
                    continue
                desc = _clean_text(str(art.get("description") or ""))
                tag_list = [str(t) for t in (art.get("tag_list") or [])]
                pub = str(art.get("published_at") or utc_now_iso())[:10]
                reactions = art.get("positive_reactions_count") or 0
                full_text = f"{title}. {desc} Tags: {', '.join(tag_list)}. Reactions: {reactions}."
                tags = infer_niche_tags(full_text, extra_tags=tag_list)
                cards.append(
                    IdeaCard(
                        id=make_card_id("devto", url),
                        name=title[:120],
                        summary=(desc or title)[:220],
                        problem=desc[:300] or title[:200],
                        customer="developers & builders",
                        niche_tags=tags,
                        stage="launched" if "showdev" in tag_list else "idea",
                        source="devto",
                        url=url,
                        published_at=pub,
                        text=full_text[:1500],
                    )
                )
        except Exception as exc:
            errors.append(f"devto page={page}: {exc}")

    return cards, errors


async def scout_yc_directory(
    m5: M5Client,
    limit: int = 350,
    run_id: str | None = None,
) -> tuple[list[IdeaCard], list[str]]:
    """Fetch public YC company directory JSON via M5 (yc-oss.github.io)."""
    cards: list[IdeaCard] = []
    errors: list[str] = []
    try:
        payload = await m5.fetch(
            "https://yc-oss.github.io/api/companies/all.json",
            source="yc",
            run_id=run_id,
        )
        if payload.get("status_code") != 200:
            return cards, [f"yc status={payload.get('status_code')}"]
        rows = payload.get("data", [])
        if not isinstance(rows, list):
            return cards, ["yc returned non-list"]
        # Take most recent batches first if launched_at present
        for item in rows[:limit]:
            name = _clean_text(str(item.get("name") or ""))
            url = str(item.get("url") or item.get("website") or "")
            if not name or not url:
                continue
            one_liner = _clean_text(str(item.get("one_liner") or ""))
            long_desc = _clean_text(str(item.get("long_description") or ""))
            batch = str(item.get("batch") or "unknown")
            industries = [str(x) for x in (item.get("industries") or [])]
            launched_ts = item.get("launched_at")
            if isinstance(launched_ts, (int, float)) and launched_ts > 0:
                pub = datetime.fromtimestamp(int(launched_ts), tz=timezone.utc).strftime("%Y-%m-%d")
            else:
                pub = "2024-01-01"
            full_text = f"{name} (YC {batch}): {one_liner}. {long_desc}".strip()
            tags = infer_niche_tags(full_text, extra_tags=industries)
            cards.append(
                IdeaCard(
                    id=make_card_id("yc", url),
                    name=name[:120],
                    summary=(one_liner or long_desc or name)[:220],
                    problem=long_desc[:300] or one_liner[:200],
                    customer=", ".join(industries[:2]) or "B2B / consumers",
                    niche_tags=tags,
                    stage="seed",
                    source="yc",
                    url=url,
                    published_at=pub,
                    text=full_text[:1500],
                )
            )
    except Exception as exc:
        errors.append(f"yc: {exc}")
    return cards, errors
