from __future__ import annotations

import asyncio
import time
from collections import defaultdict, deque
from collections.abc import Callable

from app.core.errors import RateLimited


class RateLimiter:
    """In-process sliding-window limiter.

    Deliberately simple: the Compose topology runs a single API instance. A
    Redis-backed limiter is the documented post-v1 upgrade path.
    """

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = asyncio.Lock()

    async def hit(self, key: str, *, limit: int, window_seconds: int) -> None:
        async with self._lock:
            now = self._clock()
            bucket = self._hits[key]
            cutoff = now - window_seconds
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= limit:
                retry_after = max(1, int(bucket[0] + window_seconds - now) + 1)
                raise RateLimited(retry_after=retry_after)

            bucket.append(now)
            if len(self._hits) > 10_000:
                self._prune(cutoff)

    def _prune(self, cutoff: float) -> None:
        empty = [key for key, bucket in self._hits.items() if not bucket or bucket[-1] <= cutoff]
        for key in empty:
            del self._hits[key]

    async def reset(self) -> None:
        async with self._lock:
            self._hits.clear()
