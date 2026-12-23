from __future__ import annotations

import asyncio
import time
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any


@dataclass
class _CacheEntry:
    data: Any
    timestamp: float


class TTLCache:
    """Bounded LRU cache with per-entry TTL expiration."""

    def __init__(self, *, max_size: int = 1000, ttl_seconds: float = 3600.0) -> None:
        self._max_size = max_size
        self._ttl_seconds = ttl_seconds
        self._store: OrderedDict[str, _CacheEntry] = OrderedDict()

    @staticmethod
    def build_key(action: str, payload: str) -> str:
        return f"{action}:{payload.lower().strip()}"

    def get(self, key: str) -> Any | None:
        entry = self._store.get(key)
        if entry is None:
            return None
        if time.monotonic() - entry.timestamp >= self._ttl_seconds:
            del self._store[key]
            return None
        self._store.move_to_end(key)
        return entry.data

    def set(self, key: str, data: Any) -> None:
        if key in self._store:
            self._store.move_to_end(key)
        self._store[key] = _CacheEntry(data=data, timestamp=time.monotonic())
        while len(self._store) > self._max_size:
            self._store.popitem(last=False)

    def clear(self) -> None:
        self._store.clear()

    def __len__(self) -> int:
        return len(self._store)


class InFlightDeduplicator:
    """Deduplicates concurrent async calls sharing the same key."""

    def __init__(self) -> None:
        self._inflight: dict[str, asyncio.Task[Any]] = {}

    async def run(self, key: str, factory: Callable[[], Awaitable[Any]]) -> Any:
        existing = self._inflight.get(key)
        if existing is not None:
            return await asyncio.shield(existing)

        async def _runner() -> Any:
            return await factory()

        task: asyncio.Task[Any] = asyncio.create_task(_runner())
        self._inflight[key] = task
        try:
            return await asyncio.shield(task)
        finally:
            if self._inflight.get(key) is task:
                # Only remove once done (shield ensures caller cancellation won't kill shared task)
                if task.done():
                    self._inflight.pop(key, None)
                else:

                    def _cleanup(t: asyncio.Task[Any], k: str = key) -> None:
                        if self._inflight.get(k) is t:
                            self._inflight.pop(k, None)

                    task.add_done_callback(_cleanup)

    def clear(self) -> None:
        self._inflight.clear()
