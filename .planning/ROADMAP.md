# Roadmap: Architect AI Python Backend

1. **Phase 1 — Specs & Planning**: Complete codebase audit and write `.planning/` artifacts.
2. **Phase 2 — Backend Scaffold & Core Utilities**: `pyproject.toml`, `.env.example`, `Dockerfile`, config, security helpers, rate limiter, LRU TTL cache + in-flight dedup, JSON cleaner/extractor.
3. **Phase 3 — AI Engine & Key Pool**: Multi-key Fireworks pool with 1-to-1 proxy routing, cooldowns, concurrency semaphore, retries, structured JSON calls, and streaming SSE chat.
4. **Phase 4 — Database, Auth & REST APIs**: Async SQLAlchemy models, session management, auth service & routes, blueprint CRUD + guest sync, chat message persistence, `/api/architect-ai` + `/api/architect/*`.
5. **Phase 5 — Export & Knowledge Base Services**: Pure-Python Markdown/PDF export service & endpoints, knowledge base data & endpoints, FastAPI app wiring & `/health`.
6. **Phase 6 — Frontend Integration & Cleanup**: Add typed API client, Next.js rewrite config, migrate `useAuth`, `useArchitect`, `AppSidebar`, `AIChatPanel`, `KnowledgeBasePanel`, `exportBlueprint`, auth pages, add `/auth/reset-password`, remove obsolete Firebase/Next API route files, update `README.md`.
7. **Phase 7 — 5-Tier Verification Suite**: Syntax check, type check (`mypy`), lint (`ruff`), unit/integration tests (`pytest`), and build/smoke verification.
