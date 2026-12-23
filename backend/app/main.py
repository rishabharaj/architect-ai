from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any

import httpx
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker
from starlette.responses import Response

from app.api.routes import architect, auth, blueprints, export, knowledge_base
from app.config import Settings, get_settings
from app.core.rate_limit import TokenBucketRateLimiter
from app.db.session import check_db_health, create_engine_and_session, init_db
from app.services.ai_engine import AIEngine, AIEngineError
from app.services.auth_service import AuthError

logger = logging.getLogger(__name__)


def create_app(
    settings: Settings | None = None,
    *,
    http_client: httpx.AsyncClient | None = None,
    engine: AsyncEngine | None = None,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
) -> FastAPI:
    """Create and configure the Architect AI FastAPI application."""
    cfg = settings or get_settings()
    init_lock = asyncio.Lock()
    owns_engine = engine is None

    async def _ensure_initialized(target_app: FastAPI) -> None:
        if getattr(target_app.state, "initialized", False):
            return
        async with init_lock:
            if getattr(target_app.state, "initialized", False):
                return
            db_engine = engine
            db_session_factory = session_factory
            if db_engine is None or db_session_factory is None:
                db_engine, db_session_factory = create_engine_and_session(cfg.database_url)

            await init_db(db_engine)

            ai_engine = AIEngine(cfg, http_client=http_client)
            rate_limiter = TokenBucketRateLimiter(
                max_tokens=cfg.rate_limit_tokens,
                refill_tokens=cfg.rate_limit_refill,
                window_seconds=cfg.rate_limit_window_seconds,
                cleanup_interval_seconds=cfg.rate_limit_cleanup_seconds,
            )

            target_app.state.settings = cfg
            target_app.state.db_engine = db_engine
            target_app.state.session_factory = db_session_factory
            target_app.state.ai_engine = ai_engine
            target_app.state.rate_limiter = rate_limiter
            target_app.state.initialized = True

            logger.info(
                "Architect AI backend ready (env=%s, keys=%d, model=%s)",
                cfg.environment,
                ai_engine.key_pool.size,
                cfg.fireworks_model,
            )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        await _ensure_initialized(app)
        try:
            yield
        finally:
            if getattr(app.state, "initialized", False):
                await app.state.ai_engine.aclose()
                if owns_engine:
                    await app.state.db_engine.dispose()
                app.state.initialized = False

    app = FastAPI(
        title=cfg.app_name,
        version="1.0.0",
        description=(
            "Complete Python FastAPI backend for Architect AI: AI architecture analysis, "
            "streaming chat, JWT/OAuth auth, blueprint & chat persistence, Markdown/PDF export, "
            "and knowledge base APIs."
        ),
        lifespan=lifespan,
    )

    @app.middleware("http")
    async def ensure_state_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        # Serverless runtimes that skip ASGI lifespan still initialize lazily on first request.
        await _ensure_initialized(app)
        return await call_next(request)

    origins = cfg.cors_origin_list
    allow_wildcard = "*" in origins
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=not allow_wildcard,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(AIEngineError)
    async def handle_ai_error(_request: Request, exc: AIEngineError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"error": exc.message})

    @app.exception_handler(AuthError)
    async def handle_auth_error(_request: Request, exc: AuthError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"error": exc.message, "detail": exc.message})

    @app.get("/health", tags=["System"])
    async def health_check() -> dict[str, Any]:
        db_ok = await check_db_health(app.state.db_engine)
        key_pool_size = app.state.ai_engine.key_pool.size
        return {
            "status": "ok" if db_ok else "degraded",
            "environment": cfg.environment,
            "database": "ok" if db_ok else "error",
            "aiConfigured": key_pool_size > 0,
            "keyPoolSize": key_pool_size,
            "model": cfg.fireworks_model,
            "fastModel": cfg.fireworks_fast_model or cfg.fireworks_model,
            "fastModelEndpointConfigured": bool(cfg.fast_model_api_url and cfg.fireworks_fast_model),
            "hybridGraphEnabled": cfg.use_hybrid_graph,
            "googleOAuthConfigured": bool(cfg.google_client_id),
        }

    @app.get("/api/metrics", tags=["System"])
    async def get_metrics() -> dict[str, Any]:
        return {
            "usage": app.state.ai_engine.metrics.to_dict(),
            "cacheEntries": len(app.state.ai_engine.cache),
            "hybridGraphEnabled": cfg.use_hybrid_graph,
        }

    app.include_router(architect.router)
    app.include_router(auth.router)
    app.include_router(blueprints.router)
    app.include_router(export.router)
    app.include_router(knowledge_base.router)

    return app


app = create_app()
