from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.db.session import create_engine_and_session, init_db
from app.main import create_app


def make_settings(**overrides: Any) -> Settings:
    defaults: dict[str, Any] = {
        "environment": "test",
        "database_url": "sqlite+aiosqlite:///:memory:",
        "jwt_secret_key": "test-secret-key-at-least-32-bytes-long-for-hs256",
        "fireworks_api_keys": "fw-test-key-1,fw-test-key-2",
        "fireworks_proxy_urls": "",
        "require_email_verification": False,
        "google_client_id": "",
        "rate_limit_tokens": 100,
        "rate_limit_refill": 100,
        "rate_limit_window_seconds": 10.0,
    }
    defaults.update(overrides)
    return Settings(**defaults)


async def build_test_app(
    *,
    settings: Settings | None = None,
    transport_handler: Callable[[httpx.Request], httpx.Response] | None = None,
) -> tuple[FastAPI, AsyncClient, Any]:
    cfg = settings or make_settings()
    engine, session_factory = create_engine_and_session(cfg.database_url)
    await init_db(engine)

    mock_http: httpx.AsyncClient | None = None
    if transport_handler is not None:
        mock_http = httpx.AsyncClient(transport=httpx.MockTransport(transport_handler))

    app = create_app(
        cfg,
        http_client=mock_http,
        engine=engine,
        session_factory=session_factory,
    )
    # Manually enter lifespan so state is initialized cleanly
    ctx = app.router.lifespan_context(app)
    await ctx.__aenter__()

    client = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")

    async def cleanup() -> None:
        await client.aclose()
        await ctx.__aexit__(None, None, None)
        if mock_http is not None:
            await mock_http.aclose()
        await engine.dispose()

    return app, client, cleanup


@pytest.fixture
async def test_client() -> AsyncIterator[AsyncClient]:
    _app, client, cleanup = await build_test_app()
    try:
        yield client
    finally:
        await cleanup()
