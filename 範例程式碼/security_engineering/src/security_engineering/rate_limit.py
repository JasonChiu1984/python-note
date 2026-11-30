from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field


@dataclass
class SlidingWindowRateLimiter:
    """Single-process teaching limiter; production needs a shared store with TTL."""

    limit: int
    window_seconds: float
    attempts: dict[str, deque[float]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.limit < 1:
            raise ValueError("limit must be at least 1")
        if not self.window_seconds > 0:
            raise ValueError("window_seconds must be positive")

    def _expire(self, bucket: deque[float], now: float) -> None:
        while bucket and now - bucket[0] >= self.window_seconds:
            bucket.popleft()

    def allow(self, key: str, now: float) -> bool:
        bucket = self.attempts.setdefault(key, deque())
        self._expire(bucket, now)
        if len(bucket) >= self.limit:
            return False
        bucket.append(now)
        return True

    def prune(self, now: float) -> int:
        """Drop keys whose attempts have all expired; return how many were removed.

        Without this, every distinct key ever seen (for example spoofed user
        names) stays in memory forever.
        """
        stale = []
        for key, bucket in self.attempts.items():
            self._expire(bucket, now)
            if not bucket:
                stale.append(key)
        for key in stale:
            del self.attempts[key]
        return len(stale)
