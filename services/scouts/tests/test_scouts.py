"""Unit tests for M4 Scouts (routes via M5, handles source failure and empty source)."""

from __future__ import annotations

import httpx
import pytest

from services.scouts.src.sources import M5Client, scout_devto, scout_github, scout_hackernews


@pytest.mark.anyio
async def test_scouts_parse_hn_github_devto_via_m5() -> None:
    async def mock_handler(request: httpx.Request) -> httpx.Response:
        import json

        body = json.loads(request.content.decode())
        src = body["source"]
        if src == "hackernews":
            return httpx.Response(
                200,
                json={
                    "url": body["url"],
                    "source": "hackernews",
                    "status_code": 200,
                    "content_type": "application/json",
                    "data": {
                        "hits": [
                            {
                                "objectID": "123",
                                "title": "Show HN: Local CLI for SQLite schema diffs",
                                "story_text": "Tired of manual migrations",
                                "url": "https://example.com/sqldiff",
                                "created_at": "2026-10-01T00:00:00Z",
                                "points": 42,
                                "num_comments": 9,
                            }
                        ]
                    },
                },
            )
        if src == "github":
            return httpx.Response(
                200,
                json={
                    "url": body["url"],
                    "source": "github",
                    "status_code": 200,
                    "content_type": "application/json",
                    "data": {
                        "items": [
                            {
                                "full_name": "acme/sql-diff",
                                "html_url": "https://github.com/acme/sql-diff",
                                "description": "Fast CLI tool for database schema comparison",
                                "topics": ["cli", "sqlite"],
                                "language": "Python",
                                "stargazers_count": 320,
                                "created_at": "2026-09-12T00:00:00Z",
                            }
                        ]
                    },
                },
            )
        return httpx.Response(
            200,
            json={
                "url": body["url"],
                "source": "devto",
                "status_code": 200,
                "content_type": "application/json",
                "data": [
                    {
                        "title": "Why students struggle with Docker Compose",
                        "url": "https://dev.to/test/docker-students",
                        "description": "Devtools pain points",
                        "tag_list": ["docker", "beginners"],
                        "published_at": "2026-08-15T00:00:00Z",
                        "positive_reactions_count": 18,
                    }
                ],
            },
        )

    transport = httpx.MockTransport(mock_handler)
    async with httpx.AsyncClient(transport=transport) as client:
        m5 = M5Client(tools_url="http://tools-mock", client=client)
        hn_cards, hn_errs = await scout_hackernews(m5, pages=1)
        gh_cards, gh_errs = await scout_github(m5, pages=1)
        dev_cards, dev_errs = await scout_devto(m5, pages=1)

    assert len(hn_cards) == 1 and not hn_errs
    assert hn_cards[0].source == "hackernews"
    assert len(gh_cards) == 1 and not gh_errs
    assert gh_cards[0].source == "github"
    assert len(dev_cards) == 1 and not dev_errs
    assert dev_cards[0].source == "devto"


@pytest.mark.anyio
async def test_scout_source_failure_graceful() -> None:
    async def fail_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(502, json={"detail": "upstream down"})

    transport = httpx.MockTransport(fail_handler)
    async with httpx.AsyncClient(transport=transport) as client:
        m5 = M5Client(tools_url="http://tools-mock", client=client)
        cards, errs = await scout_hackernews(m5, pages=1)

    assert cards == []
    assert len(errs) == 1
