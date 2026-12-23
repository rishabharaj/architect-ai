from __future__ import annotations

import time
from dataclasses import dataclass


@dataclass
class _RateBucket:
    tokens: int
    last_refill: float


class TokenBucketRateLimiter:
    """Per-IP token-bucket rate limiter matching the original Architect AI defaults.

    Default: 8 burst tokens, refilling 8 tokens per 10-second window, cleaning stale
    buckets every 60 seconds.
    """

    def __init__(
        self,
        *,
        max_tokens: int = 8,
        refill_tokens: int = 8,
        window_seconds: float = 10.0,
        cleanup_interval_seconds: float = 60.0,
    ) -> None:
        self._max_tokens = max_tokens
        self._refill_tokens = refill_tokens
        self._window_seconds = window_seconds
        self._cleanup_interval_seconds = cleanup_interval_seconds
        self._buckets: dict[str, _RateBucket] = {}
        self._last_cleanup = time.monotonic()

    def _cleanup(self, now: float) -> None:
        if now - self._last_cleanup <= self._cleanup_interval_seconds:
            return
        self._last_cleanup = now
        stale_threshold = self._window_seconds * 6
        stale_keys = [
            key
            for key, bucket in self._buckets.items()
            if now - bucket.last_refill > stale_threshold
        ]
        for key in stale_keys:
            del self._buckets[key]

    def allow(self, key: str) -> bool:
        """Consume one token for `key`. Return True if permitted, False if limited."""
        now = time.monotonic()
        self._cleanup(now)

        bucket = self._buckets.get(key)
        if bucket is None:
            bucket = _RateBucket(tokens=self._max_tokens, last_refill=now)
            self._buckets[key] = bucket

        elapsed = now - bucket.last_refill
        if elapsed >= self._window_seconds:
            refills = int(elapsed // self._window_seconds)
            bucket.tokens = min(self._max_tokens, bucket.tokens + refills * self._refill_tokens)
            bucket.last_refill = now

        if bucket.tokens <= 0:
            return False

        bucket.tokens -= 1
        return True

    def reset(self) -> None:
        """Clear all tracked rate-limit buckets."""
        self._buckets.clear()
        self._last_cleanup = time.monotonic()
