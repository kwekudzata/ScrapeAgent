"""Async request queue manager with concurrency control."""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Callable, Coroutine

from config import settings

logger = logging.getLogger(__name__)


class QueueManager:
    """Manages a request queue with limited concurrency."""

    def __init__(self, max_concurrent: int | None = None):
        self.max_concurrent = max_concurrent or settings.MAX_CONCURRENT
        self._semaphore = asyncio.Semaphore(self.max_concurrent)
        self._active = 0
        self._total_processed = 0
        self._lock = asyncio.Lock()

    async def submit(
        self, coro_func: Callable[..., Coroutine], *args: Any, **kwargs: Any
    ) -> Any:
        """Submit a coroutine to the queue. Waits if at capacity."""
        await self._semaphore.acquire()
        async with self._lock:
            self._active += 1

        try:
            result = await coro_func(*args, **kwargs)
            return result
        finally:
            async with self._lock:
                self._active -= 1
                self._total_processed += 1
            self._semaphore.release()

    def get_status(self) -> dict:
        return {
            "active_requests": self._active,
            "max_concurrent": self.max_concurrent,
            "total_processed": self._total_processed,
        }


# Module-level singleton
queue_manager = QueueManager()
