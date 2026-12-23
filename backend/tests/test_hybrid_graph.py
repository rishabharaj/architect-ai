from __future__ import annotations

import json

import httpx

from app.services.decision_graph import lookup_selection_details
from ml.build_dataset import build_examples
from tests.conftest import build_test_app, make_settings


async def test_hybrid_graph_serves_analyze_and_next_question_with_zero_llm_calls() -> None:
    llm_calls = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal llm_calls
        llm_calls += 1
        return httpx.Response(500, text="LLM should not be called")

    _app, client, cleanup = await build_test_app(transport_handler=handler)
    try:
        r_analyze = await client.post(
            "/api/architect-ai",
            json={"action": "analyze", "idea": "A food delivery app for local restaurants"},
        )
        assert r_analyze.status_code == 200
        a_data = r_analyze.json()
        assert a_data["source"] == "graph"
        assert "Payments" in a_data["categories"]
        assert "Notifications" in a_data["categories"]
        assert a_data["question"]["category"] == "Platform"

        r_next = await client.post(
            "/api/architect-ai",
            json={
                "action": "next_question",
                "idea": "A food delivery app for local restaurants",
                "decisions": [
                    {"category": "Backend", "selection": "FastAPI (Python)"},
                ],
                "remainingCategories": ["Database", "Deployment"],
            },
        )
        assert r_next.status_code == 200
        n_data = r_next.json()
        assert n_data["source"] == "graph"
        assert n_data["complete"] is False
        assert n_data["question"]["category"] == "Database"
        assert n_data["details"]["libraries"] == ["fastapi", "uvicorn", "pydantic", "httpx"]

        # Verify ecosystem-aware library lookup (Python libraries for FastAPI stack)
        pg_details = lookup_selection_details(
            "Database",
            "PostgreSQL",
            "AI SaaS",
            [{"category": "Backend", "selection": "FastAPI (Python)"}],
        )
        assert pg_details is not None
        assert "sqlalchemy" in pg_details["libraries"]
        assert "asyncpg" in pg_details["libraries"]

        r_metrics = await client.get("/api/metrics")
        assert r_metrics.status_code == 200
        usage = r_metrics.json()["usage"]
        assert usage["graph_hits"] == 2
        assert usage["llm_calls"] == 0
        assert usage["estimated_tokens_saved"] >= 2000
        assert llm_calls == 0
    finally:
        await cleanup()


async def test_hybrid_analyze_falls_back_to_compact_category_llm_call() -> None:
    captured_bodies: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_bodies.append(json.loads(request.content.decode("utf-8")))
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "categories": ["Platform", "Frontend", "Backend", "Database", "Deployment"],
                                    "suggestions": ["Monitoring", "Caching"],
                                }
                            )
                        }
                    }
                ],
                "usage": {"prompt_tokens": 90, "completion_tokens": 30},
            },
        )

    settings = make_settings(analyze_max_tokens=220)
    _app, client, cleanup = await build_test_app(settings=settings, transport_handler=handler)
    try:
        resp = await client.post(
            "/api/architect-ai",
            json={"action": "analyze", "idea": "Zorbqlx frobnitz utility"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["source"] == "hybrid"
        assert data["question"]["category"] == "Platform"
        assert data["question"]["suggestions"] == ["Monitoring", "Caching"]
        assert len(captured_bodies) == 1
        assert captured_bodies[0]["max_tokens"] == 220

        usage = (await client.get("/api/metrics")).json()["usage"]
        assert usage["prompt_tokens"] == 90
        assert usage["completion_tokens"] == 30
    finally:
        await cleanup()


async def test_model_404_falls_back_to_next_model() -> None:
    tried_models: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        tried_models.append(body["model"])
        if body["model"] == "dead-fast-model":
            return httpx.Response(404, text='{"error":{"message":"Model not found"}}')
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "categories": ["Platform", "Frontend", "Backend", "Database"],
                                    "suggestions": [],
                                }
                            )
                        }
                    }
                ]
            },
        )

    settings = make_settings(
        fireworks_fast_model="dead-fast-model",
        fireworks_model="live-primary-model",
    )
    _app, client, cleanup = await build_test_app(settings=settings, transport_handler=handler)
    try:
        resp = await client.post(
            "/api/architect-ai",
            json={"action": "analyze", "idea": "Zorbqlx utility"},
        )
        assert resp.status_code == 200
        assert tried_models == ["dead-fast-model", "live-primary-model"]
        usage = (await client.get("/api/metrics")).json()["usage"]
        assert usage["model_fallbacks"] == 1
    finally:
        await cleanup()


async def test_generate_guide_merges_required_env_vars_and_chat_trims_history() -> None:
    seen_chat_messages: list[dict[str, str]] = []

    class _SSEStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b'data: {"choices":[{"delta":{"content":"Ok"}}]}\n\n'
            yield b"data: [DONE]\n\n"

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        if body.get("stream"):
            seen_chat_messages.extend(body["messages"])
            return httpx.Response(
                200, headers={"content-type": "text/event-stream"}, stream=_SSEStream()
            )
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "guide": {
                                        "projectStructure": ["backend/", "app/"],
                                        "implementationSteps": [
                                            {"step": 1, "title": "Init", "description": "Setup"}
                                        ],
                                        "deploymentSteps": ["Deploy"],
                                        "envVars": ["DATABASE_URL=postgres://..."],
                                    }
                                }
                            )
                        }
                    }
                ]
            },
        )

    settings = make_settings(max_chat_history_messages=4, chat_max_tokens=300)
    _app, client, cleanup = await build_test_app(settings=settings, transport_handler=handler)
    try:
        r_guide = await client.post(
            "/api/architect-ai",
            json={
                "action": "generate_guide",
                "idea": "SaaS billing app",
                "decisions": [
                    {"category": "Database", "selection": "PostgreSQL"},
                    {"category": "Payments", "selection": "Stripe"},
                ],
            },
        )
        assert r_guide.status_code == 200
        env_vars = r_guide.json()["guide"]["envVars"]
        assert "DATABASE_URL=postgres://..." in env_vars
        assert "STRIPE_WEBHOOK_SECRET=" in env_vars
        assert "STRIPE_SECRET_KEY=" in env_vars

        long_history = [
            {"role": "user" if i % 2 == 0 else "assistant", "content": f"msg-{i}"}
            for i in range(12)
        ]
        async with client.stream(
            "POST",
            "/api/architect-ai",
            json={
                "action": "chat",
                "idea": "SaaS billing app",
                "decisions": [{"category": "Database", "selection": "PostgreSQL"}],
                "message": "latest question",
                "history": long_history,
            },
        ) as resp:
            assert resp.status_code == 200
            await resp.aread()

        # system (1) + trimmed history (4) + current user msg (1) = 6
        assert len(seen_chat_messages) == 6
        assert seen_chat_messages[1]["content"] == "msg-8"
        assert "DATABASE_URL" in seen_chat_messages[0]["content"]
    finally:
        await cleanup()


def test_kaggle_dataset_builder_produces_valid_examples() -> None:
    examples = build_examples()
    assert len(examples) >= 50
    sample = examples[0]
    assert [m["role"] for m in sample["messages"]] == ["system", "user", "assistant"]
    parsed = json.loads(sample["messages"][2]["content"])
    assert "categories" in parsed


async def test_local_fast_model_endpoint_and_fireworks_fallback() -> None:
    seen_urls: list[str] = []
    fail_local = False

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        seen_urls.append(url)
        if url.startswith("http://ollama:11434"):
            if fail_local:
                return httpx.Response(503, text="ollama warming up")
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "content": json.dumps(
                                    {
                                        "categories": ["Platform", "Frontend", "Backend", "Database"],
                                        "suggestions": ["Caching"],
                                    }
                                )
                            }
                        }
                    ],
                    "usage": {"prompt_tokens": 55, "completion_tokens": 22},
                },
            )
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "categories": ["Platform", "Frontend", "Backend", "Deployment"],
                                    "suggestions": ["Monitoring"],
                                }
                            )
                        }
                    }
                ]
            },
        )

    settings = make_settings(
        fast_model_api_url="http://ollama:11434/v1/chat/completions",
        fast_model_api_key="ollama",
        fireworks_fast_model="qwen2.5:3b",
        fireworks_model="accounts/fireworks/models/deepseek-v4p1-flash",
    )
    _app, client, cleanup = await build_test_app(settings=settings, transport_handler=handler)
    try:
        r_ok = await client.post(
            "/api/architect-ai",
            json={"action": "analyze", "idea": "Zorbqlx frobnitz alpha"},
        )
        assert r_ok.status_code == 200
        assert seen_urls == ["http://ollama:11434/v1/chat/completions"]
        usage1 = (await client.get("/api/metrics")).json()["usage"]
        assert usage1["local_model_hits"] == 1
        assert usage1["llm_calls"] == 0

        fail_local = True
        r_fb = await client.post(
            "/api/architect-ai",
            json={"action": "analyze", "idea": "Zorbqlx frobnitz beta"},
        )
        assert r_fb.status_code == 200
        assert seen_urls[-2].startswith("http://ollama:11434")
        assert seen_urls[-1].startswith("https://api.fireworks.ai")
        usage2 = (await client.get("/api/metrics")).json()["usage"]
        assert usage2["local_model_hits"] == 2
        assert usage2["model_fallbacks"] == 1
        assert usage2["llm_calls"] == 1
    finally:
        await cleanup()
