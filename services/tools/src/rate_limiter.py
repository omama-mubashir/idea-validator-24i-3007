"""Allow-list, robots.txt compliance, per-domain rate limiting, and response caching."""

from __future__ import annotations

import asyncio
import hashlib
import json
import time
from typing import Any
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx

ALLOWED_DOMAINS: frozenset[str] = frozenset(
    {
        "hacker-news.firebaseio.com",
        "hn.algolia.com",
        "api.github.com",
        "dev.to",
        "yc-oss.github.io",
        "api.producthunt.com",
        "www.reddit.com",
        "oauth.reddit.com",
    }
)

# Minimum seconds between requests per domain
DOMAIN_MIN_INTERVAL_SEC: dict[str, float] = {
    "hacker-news.firebaseio.com": 0.05,
    "hn.algolia.com": 0.15,
    "api.github.com": 0.40,
    "dev.to": 0.35,
    "yc-oss.github.io": 0.25,
    "api.producthunt.com": 0.50,
    "www.reddit.com": 1.00,
    "oauth.reddit.com": 1.00,
}


class ToolGatekeeper:
    """Enforces domain allow-list, robots.txt, rate limits, and in-memory TTL cache."""

    def __init__(self, user_agent: str, cache_ttl_sec: int = 1800) -> None:
        self.user_agent = user_agent
        self.cache_ttl_sec = cache_ttl_sec
        self._last_req_ts: dict[str, float] = {}
        self._domain_locks: dict[str, asyncio.Lock] = {}
        self._robots_cache: dict[str, tuple[float, RobotFileParser]] = {}
        self._response_cache: dict[str, tuple[float, dict[str, Any]]] = {}

    def is_allowed_domain(self, url: str) -> tuple[bool, str]:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"}:
            return False, f"Unsupported scheme '{parsed.scheme}'"
        host = (parsed.hostname or "").lower()
        if host not in ALLOWED_DOMAINS:
            return False, f"Domain '{host}' is not in M5 allow-list"
        return True, host

    def cache_key(self, url: str, params: dict[str, Any]) -> str:
        raw = json.dumps({"url": url, "params": params}, sort_keys=True)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def get_cached(self, key: str) -> dict[str, Any] | None:
        entry = self._response_cache.get(key)
        if not entry:
            return None
        ts, payload = entry
        if time.time() - ts > self.cache_ttl_sec:
            self._response_cache.pop(key, None)
            return None
        return payload

    def set_cached(self, key: str, payload: dict[str, Any]) -> None:
        self._response_cache[key] = (time.time(), payload)

    async def wait_rate_limit(self, host: str) -> None:
        lock = self._domain_locks.setdefault(host, asyncio.Lock())
        async with lock:
            min_interval = DOMAIN_MIN_INTERVAL_SEC.get(host, 0.5)
            now = time.monotonic()
            last = self._last_req_ts.get(host, 0.0)
            wait = min_interval - (now - last)
            if wait > 0:
                await asyncio.sleep(wait)
            self._last_req_ts[host] = time.monotonic()

    async def check_robots(self, client: httpx.AsyncClient, url: str, host: str) -> bool:
        now = time.time()
        cached = self._robots_cache.get(host)
        if cached and (now - cached[0]) < 3600:
            rp = cached[1]
            return rp.can_fetch(self.user_agent, url)

        parsed = urlparse(url)
        robots_url = f"{parsed.scheme}://{host}/robots.txt"
        rp = RobotFileParser()
        try:
            resp = await client.get(robots_url, headers={"User-Agent": self.user_agent}, timeout=5.0)
            if resp.status_code == 200:
                rp.parse(resp.text.splitlines())
            else:
                rp.parse(["User-agent: *", "Allow: /"])
        except Exception:
            # If robots.txt is unreachable on a JSON API host, allow official API endpoint cautiously
            rp.parse(["User-agent: *", "Allow: /"])
        self._robots_cache[host] = (now, rp)
        return rp.can_fetch(self.user_agent, url)
