from __future__ import annotations

import asyncio
import json
import logging
import random
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any, TypeVar

import httpx

from app.config import Settings
from app.core.cache import InFlightDeduplicator, TTLCache
from app.core.json_utils import extract_json
from app.services.key_pool import APIKeyPool

logger = logging.getLogger(__name__)

T = TypeVar("T")

RETRY_DELAYS_SECONDS = (0.05, 0.15, 0.30)

ANALYZE_SCHEMA = """{
  "categories": ["string array of relevant architecture categories"],
  "question": {
    "id": "string",
    "category": "string",
    "question": "string",
    "options": [{"label": "string", "description": "string"}],
    "suggestions": ["string array of additional features/categories"]
  }
}"""

NEXT_QUESTION_SCHEMA = """{
  "question": {
    "id": "string",
    "category": "string",
    "question": "string",
    "options": [{"label": "string", "description": "string"}],
    "suggestions": ["string array of additional categories/features"]
  },
  "details": {
    "credentials": ["string array"],
    "apis": ["string array"],
    "libraries": ["string array"],
    "services": ["string array"]
  }
}"""

GUIDE_SCHEMA = """{
  "guide": {
    "projectStructure": ["string array of file/folder paths"],
    "implementationSteps": [{"step": 1, "title": "string", "description": "string"}],
    "deploymentSteps": ["string array"],
    "envVars": ["string array"]
  }
}"""


class AIEngineError(Exception):
    """Typed error raised by the AI engine with an associated HTTP status code."""

    def __init__(self, message: str, status_code: int = 500) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class _UpstreamAPIError(Exception):
    def __init__(self, message: str, status_code: int) -> None:
        super().__init__(message)
        self.status_code = status_code


def _is_key_invalid_error(status_code: int | None, message: str) -> bool:
    return (
        status_code in (401, 403)
        or "organization_restricted" in message
        or "invalid_api_key" in message
        or "Organization has been restricted" in message
    )


def _is_rate_limit_error(status_code: int | None, message: str) -> bool:
    return (
        status_code == 429
        or "429" in message
        or "rate_limit" in message
        or "Too Many Requests" in message
        or "tokens per minute" in message
    )


def _format_decisions_inline(decisions: list[dict[str, Any]]) -> str:
    return ", ".join(f"{d.get('category', '')}: {d.get('selection', '')}" for d in decisions)


def _format_decisions_multiline(decisions: list[dict[str, Any]]) -> str:
    return "\n".join(f"{d.get('category', '')}: {d.get('selection', '')}" for d in decisions)


class AIEngine:
    """Resilient Fireworks AI / OpenAI-compatible architecture engine."""

    def __init__(
        self,
        settings: Settings,
        *,
        http_client: httpx.AsyncClient | None = None,
        cache: TTLCache | None = None,
        deduplicator: InFlightDeduplicator | None = None,
        key_pool: APIKeyPool | None = None,
    ) -> None:
        self.settings = settings
        self.key_pool = key_pool or APIKeyPool(settings.api_keys_list, settings.proxy_urls_list)
        self.cache = cache or TTLCache(
            max_size=settings.cache_max_size,
            ttl_seconds=settings.cache_ttl_seconds,
        )
        self.deduplicator = deduplicator or InFlightDeduplicator()
        self._semaphore = asyncio.Semaphore(settings.max_concurrent_requests)
        self._owns_client = http_client is None
        self._client = http_client or httpx.AsyncClient(
            limits=httpx.Limits(
                max_connections=max(settings.max_concurrent_requests * 2, 100),
                max_keepalive_connections=settings.max_concurrent_requests,
            )
        )

    async def aclose(self) -> None:
        """Close the underlying HTTP client pool if owned by this engine."""
        if self._owns_client:
            await self._client.aclose()

    def _endpoint_for(self, proxy_url: str | None) -> str:
        if proxy_url:
            return f"{proxy_url.rstrip('/')}/chat/completions"
        return self.settings.fireworks_api_url

    async def _with_retry(
        self,
        operation: Callable[[str, str | None], Awaitable[T]],
    ) -> T:
        if self.key_pool.size == 0:
            raise AIEngineError(
                "No API keys configured. Please configure FIREWORKS_API_KEY in the environment variables.",
                status_code=500,
            )

        max_retries = self.settings.ai_max_retries
        total_attempts = max(max_retries, self.key_pool.size * 2)
        last_error: Exception | None = None

        for attempt in range(total_attempts + 1):
            key_state = self.key_pool.acquire()
            if key_state is None:
                raise AIEngineError(
                    "No active API keys available in pool.",
                    status_code=503,
                )

            wait_time = self.key_pool.remaining_cooldown(key_state)
            if wait_time > 0:
                logger.info("All API keys in cooldown. Waiting %.1fs...", wait_time)
                await asyncio.sleep(wait_time)

            try:
                result = await operation(key_state.key, key_state.proxy_url)
            except Exception as exc:
                last_error = exc
                msg = str(exc)
                status_code = exc.status_code if isinstance(exc, _UpstreamAPIError) else None
                key_invalid = _is_key_invalid_error(status_code, msg)
                rate_limited = _is_rate_limit_error(status_code, msg)
                self.key_pool.release(
                    key_state,
                    is_rate_limited=rate_limited,
                    is_key_invalid=key_invalid,
                )

                if key_invalid or rate_limited:
                    label = "restricted/invalid" if key_invalid else "rate-limited"
                    logger.warning(
                        "Key %s (attempt %d/%d). Rotating...",
                        label,
                        attempt + 1,
                        total_attempts + 1,
                    )
                    if attempt < total_attempts:
                        if self.key_pool.healthy_count() > 0:
                            continue
                        if rate_limited:
                            base = RETRY_DELAYS_SECONDS[min(attempt, len(RETRY_DELAYS_SECONDS) - 1)]
                            await asyncio.sleep(base + random.uniform(0.0, 0.05))
                            continue

                    if key_invalid:
                        raise AIEngineError(
                            "API key or organization has been restricted. Please check your API keys in environment variables.",
                            status_code=401,
                        ) from exc
                    raise AIEngineError(
                        "All API keys are rate limited. Please wait a moment and try again.",
                        status_code=429,
                    ) from exc

                if attempt < max_retries:
                    base = RETRY_DELAYS_SECONDS[min(attempt, len(RETRY_DELAYS_SECONDS) - 1)]
                    await asyncio.sleep(base + random.uniform(0.0, 0.05))
                    continue

                raise AIEngineError(msg, status_code=status_code or 502) from exc
            else:
                self.key_pool.release(key_state)
                return result

        raise AIEngineError(str(last_error) if last_error else "AI request failed", status_code=502)

    async def _call_json_mode(
        self,
        system_prompt: str,
        user_prompt: str,
        json_schema: str,
    ) -> dict[str, Any] | None:
        full_system_prompt = (
            f"{system_prompt}\n\n"
            f"You MUST respond with valid JSON matching this exact schema:\n"
            f"{json_schema}\n\n"
            "IMPORTANT: Do NOT include any thinking, reasoning, or explanation. "
            "Do NOT wrap in markdown code fences. Output ONLY the raw JSON object."
        )

        async def _send(api_key: str, proxy_url: str | None) -> dict[str, Any]:
            url = self._endpoint_for(proxy_url)
            response = await self._client.post(
                url,
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {api_key}",
                },
                json={
                    "model": self.settings.fireworks_model,
                    "messages": [
                        {"role": "system", "content": full_system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "response_format": {"type": "json_object"},
                    "temperature": 0.5,
                    "max_tokens": 4096,
                },
                timeout=self.settings.ai_request_timeout_seconds,
            )
            if response.is_error:
                raise _UpstreamAPIError(
                    f"Fireworks API error {response.status_code}: {response.text}",
                    status_code=response.status_code,
                )
            data: dict[str, Any] = response.json()
            return data

        async with self._semaphore:
            result = await self._with_retry(_send)

        choices = result.get("choices") or []
        if not choices:
            return None
        text = (choices[0].get("message") or {}).get("content")
        if not text:
            return None
        return extract_json(text)

    async def analyze(self, idea: str) -> dict[str, Any]:
        cache_key = TTLCache.build_key("analyze", idea)
        cached = self.cache.get(cache_key)
        if cached is not None:
            return dict(cached)

        async def _compute() -> dict[str, Any]:
            system_prompt = (
                "You are a product architect AI. Given a startup idea, determine which architecture "
                "categories are RELEVANT (typically 5-10 from: Platform, Frontend, Backend, Database, "
                "Authentication, Payments, Notifications, Search, Analytics, Deployment, Infrastructure, "
                "File Storage, CI/CD, Caching, Messaging/Queue, CDN, Monitoring, Email Service, etc. "
                "or custom ones). Generate the first architecture decision question for the first "
                "category. Each question should have between 2 and 6 options depending on how many "
                "meaningful choices exist for that category. Simple binary decisions can have 2 options; "
                'complex ones can have up to 6. The "suggestions" should be additional '
                "features/categories the user might want to consider."
            )
            parsed = await self._call_json_mode(
                system_prompt,
                f"Startup idea: {idea}",
                ANALYZE_SCHEMA,
            )
            return parsed or {"question": None, "categories": []}

        result: dict[str, Any] = await self.deduplicator.run(cache_key, _compute)
        self.cache.set(cache_key, result)
        return result

    async def next_question(
        self,
        idea: str,
        decisions: list[dict[str, Any]],
        remaining_categories: list[str],
    ) -> dict[str, Any]:
        if not remaining_categories:
            return {"complete": True}

        next_category = remaining_categories[0]
        decisions_str = _format_decisions_inline(decisions)
        cache_key = TTLCache.build_key("next_question", f"{idea}|{decisions_str}|{next_category}")
        cached = self.cache.get(cache_key)
        if cached is not None:
            return dict(cached)

        async def _compute() -> dict[str, Any]:
            system_prompt = (
                "You are a product architect AI. Based on the startup idea and previous decisions, "
                f'generate the next architecture decision question for the "{next_category}" category. '
                "Each question should have between 2 and 6 options depending on how many meaningful "
                "choices exist. Simple binary decisions can have 2 options; complex ones can have up "
                'to 6. Make options contextually relevant. The "details" field describes what\'s needed '
                'for the PREVIOUS selection. The "suggestions" should be additional categories/features '
                "not yet covered."
            )
            parsed = await self._call_json_mode(
                system_prompt,
                f"Idea: {idea}\nPrevious decisions: {decisions_str}",
                NEXT_QUESTION_SCHEMA,
            )
            if parsed:
                return {
                    "question": parsed.get("question"),
                    "details": parsed.get("details"),
                    "complete": False,
                }
            return {"question": None, "complete": True}

        result: dict[str, Any] = await self.deduplicator.run(cache_key, _compute)
        self.cache.set(cache_key, result)
        return result

    async def generate_guide(
        self,
        idea: str,
        decisions: list[dict[str, Any]],
    ) -> dict[str, Any]:
        decisions_str = _format_decisions_multiline(decisions)
        cache_key = TTLCache.build_key("guide", f"{idea}|{decisions_str}")
        cached = self.cache.get(cache_key)
        if cached is not None:
            return dict(cached)

        async def _compute() -> dict[str, Any]:
            system_prompt = (
                "You are a product architect. Generate a complete implementation guide "
                "based on the architecture decisions."
            )
            parsed = await self._call_json_mode(
                system_prompt,
                f"Idea: {idea}\nArchitecture:\n{decisions_str}",
                GUIDE_SCHEMA,
            )
            return parsed or {"guide": None}

        result: dict[str, Any] = await self.deduplicator.run(cache_key, _compute)
        self.cache.set(cache_key, result)
        return result

    async def open_chat_stream(
        self,
        idea: str,
        decisions: list[dict[str, Any]],
        message: str,
        history: list[dict[str, str]],
    ) -> AsyncIterator[str]:
        """Establish upstream SSE stream first (so HTTP 429/401/5xx propagate properly),
        then return an async iterator that holds the concurrency slot until finished.
        """
        decisions_str = _format_decisions_inline(decisions)
        system_prompt = (
            f'You are an AI architect assistant. The user is building: "{idea}". '
            f"Their architecture decisions so far: {decisions_str}. "
            "Help them with technical questions about APIs, databases, deployment, "
            "authentication, libraries, and implementation. Be concise and practical. "
            "Keep answers short (3-5 sentences max unless asked for detail)."
        )
        messages = [
            {"role": "system", "content": system_prompt},
            *[
                {
                    "role": "assistant" if item.get("role") == "assistant" else "user",
                    "content": item.get("content", ""),
                }
                for item in history
            ],
            {"role": "user", "content": message},
        ]

        await self._semaphore.acquire()
        response: httpx.Response | None = None
        try:

            async def _open_stream(api_key: str, proxy_url: str | None) -> httpx.Response:
                url = self._endpoint_for(proxy_url)
                req = self._client.build_request(
                    "POST",
                    url,
                    headers={
                        "Content-Type": "application/json",
                        "Authorization": f"Bearer {api_key}",
                    },
                    json={
                        "model": self.settings.fireworks_model,
                        "messages": messages,
                        "stream": True,
                        "temperature": 0.5,
                        "max_tokens": 800,
                    },
                    timeout=self.settings.ai_stream_timeout_seconds,
                )
                resp = await self._client.send(req, stream=True)
                if resp.is_error:
                    body = await resp.aread()
                    await resp.aclose()
                    raise _UpstreamAPIError(
                        f"Fireworks API error {resp.status_code}: {body.decode('utf-8', errors='replace')}",
                        status_code=resp.status_code,
                    )
                return resp

            response = await self._with_retry(_open_stream)
        except Exception:
            if response is not None:
                await response.aclose()
            self._semaphore.release()
            raise

        resp = response

        async def _iterate() -> AsyncIterator[str]:
            try:
                async for line in resp.aiter_lines():
                    stripped = line.strip()
                    if not stripped.startswith("data: "):
                        continue
                    json_str = stripped[6:].strip()
                    if not json_str or json_str == "[DONE]":
                        continue
                    try:
                        parsed = json.loads(json_str)
                    except json.JSONDecodeError:
                        continue
                    choices = parsed.get("choices") or []
                    if not choices:
                        continue
                    text = (choices[0].get("delta") or {}).get("content")
                    if text:
                        chunk = json.dumps({"choices": [{"delta": {"content": text}}]})
                        yield f"data: {chunk}\n\n"

                yield "data: [DONE]\n\n"
            finally:
                await resp.aclose()
                self._semaphore.release()

        return _iterate()

    async def stream_chat(
        self,
        idea: str,
        decisions: list[dict[str, Any]],
        message: str,
        history: list[dict[str, str]],
    ) -> AsyncIterator[str]:
        """Convenience async generator yielding OpenAI-compatible SSE lines."""
        iterator = await self.open_chat_stream(idea, decisions, message, history)
        async for chunk in iterator:
            yield chunk
