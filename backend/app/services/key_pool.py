from __future__ import annotations

import time
from dataclasses import dataclass

INVALID_KEY_COOLDOWN_SECONDS = 24 * 60 * 60  # 24 hours
PERMANENT_COOLDOWN_THRESHOLD_SECONDS = 3600.0
BASE_RATE_LIMIT_COOLDOWN_SECONDS = 3.0
MAX_RATE_LIMIT_COOLDOWN_SECONDS = 15.0


@dataclass
class KeyState:
    key: str
    active_requests: int = 0
    last_used_at: float = 0.0
    cooldown_until: float = 0.0
    consecutive_failures: int = 0
    proxy_url: str | None = None


class APIKeyPool:
    """Least-connections + LRU API key pool with cooldowns and 1-to-1 proxy pairing."""

    def __init__(self, keys: list[str], proxy_urls: list[str] | None = None) -> None:
        proxies = proxy_urls or []
        self._states: list[KeyState] = [
            KeyState(
                key=key.strip(),
                proxy_url=(proxies[idx].strip().rstrip("/") or None)
                if idx < len(proxies)
                else None,
            )
            for idx, key in enumerate(keys)
            if key.strip()
        ]

    @property
    def size(self) -> int:
        return len(self._states)

    def healthy_count(self) -> int:
        now = time.monotonic()
        return sum(1 for state in self._states if now >= state.cooldown_until)

    def acquire(self) -> KeyState | None:
        """Select the best available API key using least-connections then LRU."""
        if not self._states:
            return None

        now = time.monotonic()
        available = [state for state in self._states if now >= state.cooldown_until]

        if not available:
            # All keys in cooldown: pick the soonest temporary cooldown (ignore 24h disabled keys)
            temporary = [
                state
                for state in self._states
                if (state.cooldown_until - now) < PERMANENT_COOLDOWN_THRESHOLD_SECONDS
            ]
            if not temporary:
                return None
            temporary.sort(key=lambda s: s.cooldown_until)
            best = temporary[0]
        else:
            available.sort(key=lambda s: (s.active_requests, s.last_used_at))
            best = available[0]

        best.active_requests += 1
        best.last_used_at = now
        return best

    def release(
        self,
        state: KeyState,
        *,
        is_rate_limited: bool = False,
        is_key_invalid: bool = False,
    ) -> None:
        """Release a key slot and apply progressive or permanent cooldowns as needed."""
        state.active_requests = max(0, state.active_requests - 1)
        now = time.monotonic()
        if is_key_invalid:
            state.cooldown_until = now + INVALID_KEY_COOLDOWN_SECONDS
        elif is_rate_limited:
            state.consecutive_failures += 1
            cooldown = min(
                BASE_RATE_LIMIT_COOLDOWN_SECONDS * (2 ** (state.consecutive_failures - 1)),
                MAX_RATE_LIMIT_COOLDOWN_SECONDS,
            )
            state.cooldown_until = now + cooldown
        else:
            state.consecutive_failures = 0

    def remaining_cooldown(self, state: KeyState) -> float:
        return max(0.0, state.cooldown_until - time.monotonic())
