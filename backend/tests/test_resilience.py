from __future__ import annotations

import asyncio
import time

from app.core.cache import InFlightDeduplicator, TTLCache
from app.core.rate_limit import TokenBucketRateLimiter
from app.services.key_pool import APIKeyPool


def test_ttl_cache_lru_and_expiry() -> None:
    cache = TTLCache(max_size=2, ttl_seconds=0.05)
    cache.set("k1", 1)
    cache.set("k2", 2)
    assert cache.get("k1") == 1  # touches k1 -> k2 becomes LRU
    cache.set("k3", 3)
    assert cache.get("k2") is None
    assert cache.get("k1") == 1
    assert cache.get("k3") == 3
    time.sleep(0.06)
    assert cache.get("k1") is None


async def test_inflight_deduplicator_runs_once() -> None:
    dedup = InFlightDeduplicator()
    calls = 0

    async def expensive() -> dict[str, int]:
        nonlocal calls
        calls += 1
        await asyncio.sleep(0.03)
        return {"value": 42}

    results = await asyncio.gather(
        dedup.run("same", expensive),
        dedup.run("same", expensive),
        dedup.run("same", expensive),
    )
    assert calls == 1
    assert results == [{"value": 42}, {"value": 42}, {"value": 42}]


def test_token_bucket_rate_limiter() -> None:
    limiter = TokenBucketRateLimiter(max_tokens=2, refill_tokens=2, window_seconds=0.05)
    assert limiter.allow("1.2.3.4") is True
    assert limiter.allow("1.2.3.4") is True
    assert limiter.allow("1.2.3.4") is False
    assert limiter.allow("5.6.7.8") is True  # isolated per IP
    time.sleep(0.06)
    assert limiter.allow("1.2.3.4") is True


def test_key_pool_pairing_lru_and_cooldowns() -> None:
    pool = APIKeyPool(
        keys=["k1", "k2"],
        proxy_urls=["https://proxy1.example.com/", "https://proxy2.example.com"],
    )
    assert pool.size == 2
    first = pool.acquire()
    assert first is not None and first.key == "k1"
    assert first.proxy_url == "https://proxy1.example.com"

    # While k1 is active, k2 should be chosen (least-connections)
    second = pool.acquire()
    assert second is not None and second.key == "k2"
    assert second.proxy_url == "https://proxy2.example.com"

    # Mark k1 permanently invalid (24h cooldown)
    pool.release(first, is_key_invalid=True)
    pool.release(second, is_rate_limited=True)
    assert pool.healthy_count() == 0
    assert pool.remaining_cooldown(first) > 3600
    assert 0 < pool.remaining_cooldown(second) <= 3.1

    # Acquire skips 24h disabled key and returns temporarily rate-limited k2
    next_key = pool.acquire()
    assert next_key is not None and next_key.key == "k2"
    pool.release(next_key, is_key_invalid=True)
    assert pool.acquire() is None
