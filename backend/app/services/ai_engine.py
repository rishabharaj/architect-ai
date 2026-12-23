from __future__ import annotations

import asyncio
import json
import logging
import random
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import asdict, dataclass
from typing import Any, TypeVar

import httpx

from app.config import Settings
from app.core.cache import InFlightDeduplicator, TTLCache
from app.core.json_utils import extract_json
from app.schemas.architect import GuideData, MCQuestion
from app.services.decision_graph import (
    ESTIMATED_TOKENS_PER_ANALYZE_FULL,
    ESTIMATED_TOKENS_PER_ANALYZE_HYBRID,
    ESTIMATED_TOKENS_PER_NEXT_QUESTION,
    build_compact_rag_context,
    build_question_payload,
    collect_required_env_vars,
    list_all_category_names,
    lookup_selection_details,
    suggest_categories_for_idea,
)
from app.services.key_pool import APIKeyPool

logger = logging.getLogger(__name__)

T = TypeVar("T")

RETRY_DELAYS_SECONDS = (0.05, 0.15, 0.30)

# Compact schemas to minimize input/output token spend
ANALYZE_CATEGORIES_SCHEMA = '{"categories":["string"],"suggestions":["string"]}'
ANALYZE_SCHEMA = (
    '{"categories":["string"],'
    '"question":{"id":"string","category":"string","question":"string",'
    '"options":[{"label":"string","description":"string"}],"suggestions":["string"]}}'
)
NEXT_QUESTION_SCHEMA = (
    '{"question":{"id":"string","category":"string","question":"string",'
    '"options":[{"label":"string","description":"string"}],"suggestions":["string"]},'
    '"details":{"credentials":["string"],"apis":["string"],"libraries":["string"],"services":["string"]}}'
)
GUIDE_SCHEMA = (
    '{"guide":{"projectStructure":["string"],'
    '"implementationSteps":[{"step":1,"title":"string","description":"string"}],'
    '"deploymentSteps":["string"],"envVars":["string"]}}'
)


@dataclass
class UsageMetrics:
    """In-memory token and hybrid-graph savings counters."""

    graph_hits: int = 0
    cache_hits: int = 0
    local_model_hits: int = 0
    llm_calls: int = 0
    model_fallbacks: int = 0
    estimated_tokens_saved: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0

    def to_dict(self) -> dict[str, int]:
        return asdict(self)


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


def _is_model_not_found_error(status_code: int | None, message: str) -> bool:
    lowered = message.lower()
    return status_code == 404 and ("model not found" in lowered or "not deployed" in lowered)


def _format_decisions_inline(decisions: list[dict[str, Any]]) -> str:
    return ", ".join(f"{d.get('category', '')}: {d.get('selection', '')}" for d in decisions)


def _format_decisions_multiline(decisions: list[dict[str, Any]]) -> str:
    return "\n".join(f"{d.get('category', '')}: {d.get('selection', '')}" for d in decisions)


def _merge_env_vars(existing: list[str], required_keys: list[str]) -> list[str]:
    merged: list[str] = []
    seen_keys: set[str] = set()
    for item in existing:
        text = str(item).strip()
        if not text:
            continue
        key_name = text.split("=", 1)[0].strip()
        if key_name not in seen_keys:
            seen_keys.add(key_name)
            merged.append(text)
    for key_name in required_keys:
        if key_name not in seen_keys:
            seen_keys.add(key_name)
            merged.append(f"{key_name}=")
    return merged


def _validate_question(raw: Any) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    try:
        return MCQuestion.model_validate(raw).model_dump()
    except Exception:
        return None


def _validate_guide(raw: Any) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    try:
        return GuideData.model_validate(raw).model_dump(by_alias=True)
    except Exception:
        return None


class AIEngine:
    """Hybrid 0-token decision graph + resilient Fireworks AI architecture engine."""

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
        self.metrics = UsageMetrics()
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

    def _candidate_models(self, *, prefer_fast: bool) -> list[str]:
        candidates: list[str] = []
        if prefer_fast and self.settings.fireworks_fast_model:
            candidates.append(self.settings.fireworks_fast_model)
        candidates.append(self.settings.fireworks_model)
        candidates.extend(self.settings.fallback_models_list)
        # Deduplicate while preserving order
        return list(dict.fromkeys(m.strip() for m in candidates if m.strip()))

    def _record_usage(self, result: dict[str, Any]) -> None:
        usage = result.get("usage")
        if isinstance(usage, dict):
            self.metrics.prompt_tokens += int(usage.get("prompt_tokens") or 0)
            self.metrics.completion_tokens += int(usage.get("completion_tokens") or 0)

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
                model_missing = _is_model_not_found_error(status_code, msg)
                self.key_pool.release(
                    key_state,
                    is_rate_limited=rate_limited,
                    is_key_invalid=key_invalid,
                )

                # Fail fast on missing model so caller can immediately rotate to fallback model
                if model_missing:
                    raise AIEngineError(msg, status_code=404) from exc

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

    def _has_fast_endpoint(self) -> bool:
        return bool(self.settings.fast_model_api_url and self.settings.fireworks_fast_model)

    async def _call_local_fast_json(
        self,
        full_system_prompt: str,
        user_prompt: str,
        *,
        max_tokens: int,
    ) -> dict[str, Any] | None:
        api_key = self.settings.fast_model_api_key or "local"
        response = await self._client.post(
            self.settings.fast_model_api_url,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
            },
            json={
                "model": self.settings.fireworks_fast_model,
                "messages": [
                    {"role": "system", "content": full_system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "response_format": {"type": "json_object"},
                "temperature": 0.4,
                "max_tokens": max_tokens,
            },
            timeout=self.settings.fast_model_timeout_seconds,
        )
        if response.is_error:
            raise AIEngineError(
                f"Fast model API error {response.status_code}: {response.text}",
                status_code=response.status_code,
            )
        result: dict[str, Any] = response.json()
        self._record_usage(result)
        choices = result.get("choices") or []
        if not choices:
            return None
        text = (choices[0].get("message") or {}).get("content")
        if not text:
            return None
        parsed = extract_json(text)
        if parsed is None:
            raise AIEngineError("Fast model returned invalid JSON", status_code=502)
        return parsed

    async def _call_json_mode(
        self,
        system_prompt: str,
        user_prompt: str,
        json_schema: str,
        *,
        max_tokens: int,
        prefer_fast: bool = False,
    ) -> dict[str, Any] | None:
        full_system_prompt = (
            f"{system_prompt}\n"
            f"Return ONLY raw JSON matching: {json_schema}\n"
            "No reasoning or markdown fences."
        )
        use_local_first = prefer_fast and self._has_fast_endpoint()
        # When fast model lives on a separate endpoint, skip it in Fireworks candidate list.
        models = self._candidate_models(prefer_fast=prefer_fast and not use_local_first)
        last_err: AIEngineError | None = None

        async with self._semaphore:
            if use_local_first:
                try:
                    self.metrics.local_model_hits += 1
                    return await self._call_local_fast_json(
                        full_system_prompt,
                        user_prompt,
                        max_tokens=max_tokens,
                    )
                except Exception as exc:
                    if self.key_pool.size == 0:
                        if isinstance(exc, AIEngineError):
                            raise
                        raise AIEngineError(str(exc), status_code=502) from exc
                    self.metrics.model_fallbacks += 1
                    logger.warning("Local fast endpoint failed (%s). Falling back to Fireworks.", exc)

            for idx, model in enumerate(models):
                if idx > 0:
                    self.metrics.model_fallbacks += 1

                async def _send(
                    api_key: str,
                    proxy_url: str | None,
                    *,
                    selected_model: str = model,
                ) -> dict[str, Any]:
                    url = self._endpoint_for(proxy_url)
                    response = await self._client.post(
                        url,
                        headers={
                            "Content-Type": "application/json",
                            "Authorization": f"Bearer {api_key}",
                        },
                        json={
                            "model": selected_model,
                            "messages": [
                                {"role": "system", "content": full_system_prompt},
                                {"role": "user", "content": user_prompt},
                            ],
                            "response_format": {"type": "json_object"},
                            "temperature": 0.4,
                            "max_tokens": max_tokens,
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

                try:
                    self.metrics.llm_calls += 1
                    result = await self._with_retry(_send)
                except AIEngineError as exc:
                    if exc.status_code == 404 and idx + 1 < len(models):
                        last_err = exc
                        logger.warning("Model %s unavailable (404). Trying fallback.", model)
                        continue
                    raise

                self._record_usage(result)
                choices = result.get("choices") or []
                if not choices:
                    return None
                text = (choices[0].get("message") or {}).get("content")
                if not text:
                    return None
                return extract_json(text)

        if last_err is not None:
            raise last_err
        return None

    async def analyze(self, idea: str) -> dict[str, Any]:
        cache_key = TTLCache.build_key("analyze", idea)
        cached = self.cache.get(cache_key)
        if cached is not None:
            self.metrics.cache_hits += 1
            self.metrics.estimated_tokens_saved += ESTIMATED_TOKENS_PER_ANALYZE_FULL
            return dict(cached)

        if self.settings.use_hybrid_graph:
            graph_cats, graph_suggestions, is_confident = suggest_categories_for_idea(idea)
            if is_confident and graph_cats:
                question = build_question_payload(
                    graph_cats[0],
                    idea,
                    [],
                    remaining_categories=graph_cats[1:],
                )
                if question is not None:
                    question["suggestions"] = graph_suggestions
                    payload: dict[str, Any] = {
                        "categories": graph_cats,
                        "question": question,
                        "source": "graph",
                    }
                    self.metrics.graph_hits += 1
                    self.metrics.estimated_tokens_saved += ESTIMATED_TOKENS_PER_ANALYZE_FULL
                    self.cache.set(cache_key, payload)
                    return payload

        async def _compute() -> dict[str, Any]:
            if self.settings.use_hybrid_graph:
                known_cats = ", ".join(list_all_category_names())
                system_prompt = (
                    f"Pick 5-9 relevant architecture categories (prefer from: {known_cats}) "
                    "and up to 4 optional feature suggestions for the startup idea."
                )
                parsed = await self._call_json_mode(
                    system_prompt,
                    f"Idea: {idea}",
                    ANALYZE_CATEGORIES_SCHEMA,
                    max_tokens=self.settings.analyze_max_tokens,
                    prefer_fast=True,
                )
                cats = [str(c) for c in (parsed or {}).get("categories") or [] if str(c).strip()]
                if cats:
                    first_q = build_question_payload(
                        cats[0],
                        idea,
                        [],
                        remaining_categories=cats[1:],
                    )
                    if first_q is not None:
                        suggestions = [
                            str(s) for s in (parsed or {}).get("suggestions") or [] if str(s).strip()
                        ]
                        if suggestions:
                            first_q["suggestions"] = suggestions
                        self.metrics.estimated_tokens_saved += (
                            ESTIMATED_TOKENS_PER_ANALYZE_FULL - ESTIMATED_TOKENS_PER_ANALYZE_HYBRID
                        )
                        return {"categories": cats, "question": first_q, "source": "hybrid"}

            system_prompt = (
                "Product architect AI. Select 5-9 relevant architecture categories for the startup "
                "idea and generate the first MCQ (2-6 options) plus optional category suggestions."
            )
            parsed_full = await self._call_json_mode(
                system_prompt,
                f"Startup idea: {idea}",
                ANALYZE_SCHEMA,
                max_tokens=self.settings.next_question_max_tokens,
                prefer_fast=True,
            )
            if not parsed_full:
                return {"question": None, "categories": []}
            return {
                "categories": [str(c) for c in parsed_full.get("categories") or []],
                "question": _validate_question(parsed_full.get("question")),
                "source": "llm",
            }

        result: dict[str, Any] = await self.deduplicator.run(cache_key, _compute)
        if result.get("question") is not None:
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
            self.metrics.cache_hits += 1
            self.metrics.estimated_tokens_saved += ESTIMATED_TOKENS_PER_NEXT_QUESTION
            return dict(cached)

        if self.settings.use_hybrid_graph:
            prev_details: dict[str, list[str]] | None = None
            prev_is_known = True
            if decisions:
                last = decisions[-1]
                prev_details = lookup_selection_details(
                    str(last.get("category") or ""),
                    str(last.get("selection") or ""),
                    idea,
                    decisions,
                )
                prev_is_known = prev_details is not None

            graph_q = build_question_payload(
                next_category,
                idea,
                decisions,
                remaining_categories=remaining_categories[1:],
            )
            if graph_q is not None and prev_is_known:
                payload: dict[str, Any] = {
                    "question": graph_q,
                    "details": prev_details,
                    "complete": False,
                    "source": "graph",
                }
                self.metrics.graph_hits += 1
                self.metrics.estimated_tokens_saved += ESTIMATED_TOKENS_PER_NEXT_QUESTION
                self.cache.set(cache_key, payload)
                return payload

        async def _compute() -> dict[str, Any]:
            system_prompt = (
                f'Product architect AI. Generate the next MCQ (2-6 options) for "{next_category}", '
                "details needed for the PREVIOUS choice, and suggested extra categories."
            )
            parsed = await self._call_json_mode(
                system_prompt,
                f"Idea: {idea}\nDecisions: {decisions_str}",
                NEXT_QUESTION_SCHEMA,
                max_tokens=self.settings.next_question_max_tokens,
                prefer_fast=True,
            )
            if parsed:
                validated_q = _validate_question(parsed.get("question"))
                details = parsed.get("details")
                # Prefer curated graph details when the previous choice is known
                if self.settings.use_hybrid_graph and decisions:
                    last = decisions[-1]
                    graph_details = lookup_selection_details(
                        str(last.get("category") or ""),
                        str(last.get("selection") or ""),
                        idea,
                        decisions,
                    )
                    if graph_details is not None:
                        details = graph_details
                return {
                    "question": validated_q,
                    "details": details,
                    "complete": validated_q is None,
                    "source": "llm",
                }
            return {"question": None, "complete": True}

        result: dict[str, Any] = await self.deduplicator.run(cache_key, _compute)
        if result.get("question") is not None:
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
            self.metrics.cache_hits += 1
            return dict(cached)

        async def _compute() -> dict[str, Any]:
            system_prompt = (
                "Product architect. Output a concise, practical implementation guide matching the stack."
            )
            parsed = await self._call_json_mode(
                system_prompt,
                f"Idea: {idea}\nStack:\n{decisions_str}",
                GUIDE_SCHEMA,
                max_tokens=self.settings.guide_max_tokens,
                prefer_fast=False,
            )
            validated_guide = _validate_guide((parsed or {}).get("guide"))
            if validated_guide is None:
                return {"guide": None}

            # Merge exact required env vars from the decision graph so none are missed
            required_env = collect_required_env_vars(idea, decisions)
            if required_env:
                validated_guide["envVars"] = _merge_env_vars(
                    list(validated_guide.get("envVars") or []),
                    required_env,
                )
            return {"guide": validated_guide, "source": "llm"}

        result: dict[str, Any] = await self.deduplicator.run(cache_key, _compute)
        if result.get("guide") is not None:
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
        rag_snippet = build_compact_rag_context(idea, decisions) if self.settings.use_hybrid_graph else ""
        rag_block = f"\nKey stack details:\n{rag_snippet}" if rag_snippet else ""

        system_prompt = (
            f'AI architect assistant. Project: "{idea}". Stack: {decisions_str}.{rag_block}\n'
            "Give concise, practical answers (3-5 sentences max unless asked for detail)."
        )

        # Cap chat history to prevent quadratic token growth in long sessions
        max_hist = max(0, self.settings.max_chat_history_messages)
        trimmed_history = history[-max_hist:] if max_hist > 0 else []

        messages = [
            {"role": "system", "content": system_prompt},
            *[
                {
                    "role": "assistant" if item.get("role") == "assistant" else "user",
                    "content": item.get("content", ""),
                }
                for item in trimmed_history
            ],
            {"role": "user", "content": message},
        ]

        use_local_first = self._has_fast_endpoint()
        models = self._candidate_models(prefer_fast=not use_local_first)
        await self._semaphore.acquire()
        response: httpx.Response | None = None
        last_err: AIEngineError | None = None

        try:
            if use_local_first:
                try:
                    self.metrics.local_model_hits += 1
                    local_key = self.settings.fast_model_api_key or "local"
                    req = self._client.build_request(
                        "POST",
                        self.settings.fast_model_api_url,
                        headers={
                            "Content-Type": "application/json",
                            "Authorization": f"Bearer {local_key}",
                        },
                        json={
                            "model": self.settings.fireworks_fast_model,
                            "messages": messages,
                            "stream": True,
                            "temperature": 0.4,
                            "max_tokens": self.settings.chat_max_tokens,
                        },
                        timeout=self.settings.fast_model_timeout_seconds,
                    )
                    candidate = await self._client.send(req, stream=True)
                    if candidate.is_error:
                        body = await candidate.aread()
                        await candidate.aclose()
                        raise AIEngineError(
                            f"Fast model API error {candidate.status_code}: {body.decode('utf-8', errors='replace')}",
                            status_code=candidate.status_code,
                        )
                    response = candidate
                except Exception as exc:
                    if self.key_pool.size == 0:
                        if isinstance(exc, AIEngineError):
                            raise
                        raise AIEngineError(str(exc), status_code=502) from exc
                    self.metrics.model_fallbacks += 1
                    logger.warning("Local fast chat endpoint failed (%s). Falling back to Fireworks.", exc)

            for idx, model in enumerate(models):
                if response is not None:
                    break
                if idx > 0:
                    self.metrics.model_fallbacks += 1

                async def _open_stream(
                    api_key: str,
                    proxy_url: str | None,
                    *,
                    selected_model: str = model,
                ) -> httpx.Response:
                    url = self._endpoint_for(proxy_url)
                    req = self._client.build_request(
                        "POST",
                        url,
                        headers={
                            "Content-Type": "application/json",
                            "Authorization": f"Bearer {api_key}",
                        },
                        json={
                            "model": selected_model,
                            "messages": messages,
                            "stream": True,
                            "temperature": 0.4,
                            "max_tokens": self.settings.chat_max_tokens,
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

                try:
                    self.metrics.llm_calls += 1
                    response = await self._with_retry(_open_stream)
                    break
                except AIEngineError as exc:
                    if exc.status_code == 404 and idx + 1 < len(models):
                        last_err = exc
                        logger.warning("Chat model %s unavailable (404). Trying fallback.", model)
                        continue
                    raise

            if response is None:
                raise last_err or AIEngineError("No AI model available", status_code=502)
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
