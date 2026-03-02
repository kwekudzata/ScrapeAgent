"""Token-bucket rate limiter and robots.txt checker."""

from __future__ import annotations

import asyncio
import time
import logging
from typing import Dict
from urllib.parse import urlparse

import httpx
from urllib.robotparser import RobotFileParser

from config import settings

logger = logging.getLogger(__name__)


class TokenBucket:
    """Simple token-bucket rate limiter per domain."""

    def __init__(self, max_tokens: int, refill_period: float):
        self.max_tokens = max_tokens
        self.refill_period = refill_period
        self.tokens = max_tokens
        self.last_refill = time.monotonic()
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        """Wait until a token is available."""
        async with self._lock:
            self._refill()
            while self.tokens < 1:
                wait_time = self.refill_period / self.max_tokens
                await asyncio.sleep(wait_time)
                self._refill()
            self.tokens -= 1

    def _refill(self) -> None:
        now = time.monotonic()
        elapsed = now - self.last_refill
        new_tokens = elapsed * (self.max_tokens / self.refill_period)
        self.tokens = min(self.max_tokens, self.tokens + new_tokens)
        self.last_refill = now


class RateLimiter:
    """Manages per-domain rate limiting."""

    def __init__(self):
        self._buckets: Dict[str, TokenBucket] = {}

    def _get_domain(self, url: str) -> str:
        parsed = urlparse(url)
        return parsed.netloc or parsed.path

    async def acquire(self, url: str) -> None:
        domain = self._get_domain(url)
        if domain not in self._buckets:
            self._buckets[domain] = TokenBucket(
                max_tokens=settings.RATE_LIMIT_REQUESTS,
                refill_period=settings.RATE_LIMIT_PERIOD,
            )
        await self._buckets[domain].acquire()

    def get_status(self) -> Dict[str, dict]:
        status = {}
        for domain, bucket in self._buckets.items():
            bucket._refill()
            status[domain] = {
                "available_tokens": round(bucket.tokens, 2),
                "max_tokens": bucket.max_tokens,
                "refill_period_seconds": bucket.refill_period,
            }
        return status


class RobotsChecker:
    """Checks robots.txt before scraping a URL."""

    def __init__(self):
        self._cache: Dict[str, RobotFileParser] = {}
        self._cache_time: Dict[str, float] = {}
        self._cache_ttl = 3600  # 1 hour

    async def is_allowed(self, url: str, user_agent: str = "*") -> bool:
        """Check if the URL is allowed by robots.txt."""
        parsed = urlparse(url)
        robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
        domain = parsed.netloc

        # Check cache
        if domain in self._cache:
            age = time.monotonic() - self._cache_time.get(domain, 0)
            if age < self._cache_ttl:
                parser = self._cache[domain]
                return parser.can_fetch(user_agent, url)

        # Fetch robots.txt
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.get(robots_url)
                if resp.status_code == 200:
                    parser = RobotFileParser()
                    parser.parse(resp.text.splitlines())
                    self._cache[domain] = parser
                    self._cache_time[domain] = time.monotonic()
                    return parser.can_fetch(user_agent, url)
                else:
                    # No robots.txt → everything is allowed
                    return True
        except Exception as exc:
            logger.warning(f"Could not fetch robots.txt for {domain}: {exc}")
            return True  # Allow if we can't check


# Module-level singletons
rate_limiter = RateLimiter()
robots_checker = RobotsChecker()
