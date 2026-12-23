from __future__ import annotations

import json

import httpx

from tests.conftest import build_test_app, make_settings


async def test_health_endpoint() -> None:
    _app, client, cleanup = await build_test_app()
    try:
        resp = await client.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"
        assert data["database"] == "ok"
        assert data["aiConfigured"] is True
        assert data["keyPoolSize"] == 2
    finally:
        await cleanup()


async def test_analyze_caches_and_strips_think_blocks() -> None:
    upstream_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal upstream_calls
        upstream_calls += 1
        assert request.headers["authorization"].startswith("Bearer fw-test-key-")
        payload = {
            "categories": ["Platform", "Frontend", "Backend"],
            "question": {
                "id": "q1",
                "category": "Platform",
                "question": "Which platform?",
                "options": [
                    {"label": "Web", "description": "Browser app"},
                    {"label": "Mobile", "description": "iOS & Android"},
                ],
                "suggestions": ["Push Notifications"],
            },
        }
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": f"<think>pondering</think>```json\n{json.dumps(payload)}\n```"
                        }
                    }
                ]
            },
        )

    settings = make_settings(use_hybrid_graph=False)
    _app, client, cleanup = await build_test_app(settings=settings, transport_handler=handler)
    try:
        r1 = await client.post("/api/architect-ai", json={"action": "analyze", "idea": "Notes app"})
        r2 = await client.post("/api/architect/analyze", json={"idea": "  notes app  "})
        assert r1.status_code == 200
        assert r2.status_code == 200
        assert r1.json()["categories"] == ["Platform", "Frontend", "Backend"]
        assert r2.json() == r1.json()
        assert upstream_calls == 1  # served from cache on second request
    finally:
        await cleanup()


async def test_next_question_and_completion() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "question": {
                                        "id": "q2",
                                        "category": "Backend",
                                        "question": "Choose backend",
                                        "options": [
                                            {"label": "FastAPI", "description": "Python async"},
                                            {"label": "Express", "description": "Node.js"},
                                        ],
                                        "suggestions": ["Caching"],
                                    },
                                    "details": {
                                        "credentials": [],
                                        "apis": [],
                                        "libraries": ["fastapi"],
                                        "services": [],
                                    },
                                }
                            )
                        }
                    }
                ]
            },
        )

    settings = make_settings(use_hybrid_graph=False)
    _app, client, cleanup = await build_test_app(settings=settings, transport_handler=handler)
    try:
        r1 = await client.post(
            "/api/architect-ai",
            json={
                "action": "next_question",
                "idea": "Notes app",
                "decisions": [{"category": "Platform", "selection": "Web"}],
                "remainingCategories": ["Backend"],
            },
        )
        assert r1.status_code == 200
        assert r1.json()["complete"] is False
        assert r1.json()["question"]["category"] == "Backend"

        r2 = await client.post(
            "/api/architect-ai",
            json={
                "action": "next_question",
                "idea": "Notes app",
                "decisions": [],
                "remainingCategories": [],
            },
        )
        assert r2.status_code == 200
        assert r2.json() == {"complete": True}
    finally:
        await cleanup()


async def test_generate_guide_and_unknown_action() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "guide": {
                                        "projectStructure": ["backend/", "frontend/"],
                                        "implementationSteps": [
                                            {"step": 1, "title": "Init", "description": "Scaffold"}
                                        ],
                                        "deploymentSteps": ["Deploy container"],
                                        "envVars": ["DATABASE_URL="],
                                    }
                                }
                            )
                        }
                    }
                ]
            },
        )

    settings = make_settings(use_hybrid_graph=False)
    _app, client, cleanup = await build_test_app(settings=settings, transport_handler=handler)
    try:
        resp = await client.post(
            "/api/architect-ai",
            json={
                "action": "generate_guide",
                "idea": "Notes app",
                "decisions": [{"category": "Backend", "selection": "FastAPI"}],
            },
        )
        assert resp.status_code == 200
        assert resp.json()["guide"]["projectStructure"] == ["backend/", "frontend/"]

        bad = await client.post("/api/architect-ai", json={"action": "unknown", "idea": "x"})
        assert bad.status_code == 400
    finally:
        await cleanup()


async def test_key_rotation_on_401_and_proxy_url() -> None:
    seen_urls: list[str] = []
    seen_auth: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_urls.append(str(request.url))
        auth = request.headers["authorization"]
        seen_auth.append(auth)
        if "bad-key" in auth:
            return httpx.Response(401, text='{"error": "invalid_api_key"}')
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"categories":["Backend"],"question":null}'}}]},
        )

    settings = make_settings(
        fireworks_api_keys="bad-key,good-key",
        fireworks_proxy_urls="https://proxy-a.workers.dev,https://proxy-b.workers.dev",
        use_hybrid_graph=False,
    )
    _app, client, cleanup = await build_test_app(settings=settings, transport_handler=handler)
    try:
        resp = await client.post("/api/architect-ai", json={"action": "analyze", "idea": "Proxy test"})
        assert resp.status_code == 200
        assert seen_urls == [
            "https://proxy-a.workers.dev/chat/completions",
            "https://proxy-b.workers.dev/chat/completions",
        ]
        assert seen_auth == ["Bearer bad-key", "Bearer good-key"]
    finally:
        await cleanup()


async def test_streaming_chat_sse_and_slot_release() -> None:
    class _SSEStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b'data: {"choices":[{"delta":{"content":"Hello "}}]}\n\n'
            yield b'data: {"choices":[{"delta":{"content":"world"}}]}\n\n'
            yield b"data: [DONE]\n\n"

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "text/event-stream"},
            stream=_SSEStream(),
        )

    settings = make_settings(max_concurrent_requests=1)
    app, client, cleanup = await build_test_app(settings=settings, transport_handler=handler)
    try:
        async with client.stream(
            "POST",
            "/api/architect-ai",
            json={
                "action": "chat",
                "idea": "Notes app",
                "decisions": [],
                "message": "Hi",
                "history": [],
            },
        ) as resp:
            assert resp.status_code == 200
            assert "text/event-stream" in resp.headers["content-type"]
            body = (await resp.aread()).decode("utf-8")
        assert '"content": "Hello "' in body
        assert '"content": "world"' in body
        assert "data: [DONE]" in body
        # Semaphore slot must be fully released after stream completes
        assert app.state.ai_engine._semaphore._value == 1
    finally:
        await cleanup()


async def test_streaming_chat_returns_401_before_stream_headers() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, text='{"error": "invalid_api_key"}')

    settings = make_settings(fireworks_api_keys="bad-only", max_concurrent_requests=1)
    app, client, cleanup = await build_test_app(settings=settings, transport_handler=handler)
    try:
        resp = await client.post(
            "/api/architect-ai",
            json={
                "action": "chat",
                "idea": "Notes app",
                "decisions": [],
                "message": "Hi",
                "history": [],
            },
        )
        assert resp.status_code == 401
        assert app.state.ai_engine._semaphore._value == 1
    finally:
        await cleanup()


async def test_rate_limit_enforced_on_architect_endpoint() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"categories":[],"question":null}'}}]},
        )

    settings = make_settings(
        rate_limit_tokens=1,
        rate_limit_refill=1,
        rate_limit_window_seconds=60,
        use_hybrid_graph=False,
    )
    _app, client, cleanup = await build_test_app(settings=settings, transport_handler=handler)
    try:
        r1 = await client.post("/api/architect/analyze", json={"idea": "first"})
        r2 = await client.post("/api/architect/analyze", json={"idea": "second"})
        assert r1.status_code == 200
        assert r2.status_code == 429
    finally:
        await cleanup()
