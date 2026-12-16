import math
import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable

from fastapi import HTTPException, status


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter."""

    def __init__(self, time_fn: Callable[[], float] = time.monotonic):
        self._time_fn = time_fn
        self._lock = threading.Lock()
        self._events: dict[tuple[str, str], deque[float]] = defaultdict(deque)

    def check(self, scope: str, key: str, limit: int, window_seconds: int) -> None:
        now = self._time_fn()
        cutoff = now - window_seconds
        bucket_key = (scope, key)
        with self._lock:
            q = self._events[bucket_key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= limit:
                retry_after = max(1, math.ceil(q[0] + window_seconds - now))
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many requests. Please try again later.",
                    headers={"Retry-After": str(retry_after)},
                )
            q.append(now)

    def reset(self, scope: str | None = None) -> None:
        with self._lock:
            if scope is None:
                self._events.clear()
            else:
                for k in [k for k in self._events if k[0] == scope]:
                    del self._events[k]


rate_limiter = SlidingWindowRateLimiter()
