# Project: Architect AI — Complete Python Backend

## Vision
Convert the Next.js full-stack [architect-ai](https://github.com/rishabharaj/architect-ai) repository into a complete, production-ready **Python FastAPI backend** that replaces the Next.js API route (`app/api/architect-ai/route.ts`), client-side Firebase Auth & Firestore persistence, hardcoded knowledge base, placeholder chat persistence, and export logic—while keeping the existing Next.js frontend wired cleanly to the Python backend.

## Scope
- Complete async Python backend under `backend/`:
  - **AI Architecture Engine**: Fireworks AI (`accounts/fireworks/models/deepseek-v4-flash-0731`) OpenAI-compatible client supporting `analyze`, `next_question`, `generate_guide`, and streaming SSE `chat`, plus configurable base URL for Groq/OpenRouter/OpenAI/Ollama.
  - **Reliability & Resilience**: Concurrency semaphore (50 slots, properly held for full SSE stream duration), per-IP token-bucket rate limiter (8 burst / 10s window), async-safe LRU TTL cache (1000 entries, 60m TTL), in-flight request deduplication, multi-key pool with 1-to-1 proxy URL pairing, least-connections/LRU selection, progressive 429 cooldown, 24h invalid-key cooldown, jittered retry/backoff, `<think>` block stripping, and bracket-matching JSON extraction.
  - **Authentication & Users**: Email/password signup & signin (`bcrypt`), JWT access + rotating refresh tokens, optional email verification (`REQUIRE_EMAIL_VERIFICATION`), anti-enumeration forgot/reset password flow with optional SMTP delivery, optional Google OAuth ID token verification (`GOOGLE_CLIENT_ID`), and `GET /api/auth/me`.
  - **Database & Persistence**: SQLAlchemy 2.0 async ORM defaulting to zero-config SQLite (`aiosqlite`) with PostgreSQL support via `DATABASE_URL` (`asyncpg`). Models for users, refresh tokens, password reset tokens, email verification tokens, blueprints, and chat messages (with cascading foreign keys enabled on SQLite too).
  - **Blueprints & Chat API**: Full CRUD, ownership isolation, guest session sync (`POST /api/blueprints/sync`), and chat message history persistence/clearing per blueprint.
  - **Export Service**: Server-side Markdown (`.md`) and pure-Python PDF (`.pdf` via `fpdf2`) generation with HTML/XSS safety and Unicode fallback.
  - **Knowledge Base API**: REST endpoints serving the structured technology catalog matching the frontend's KnowledgeBasePanel.
- **Frontend Integration**: Wire the existing Next.js app to the Python FastAPI backend (`src/lib/api.ts`, `next.config.js` rewrites, `useAuth`, `useArchitect`, `AppSidebar`, `AIChatPanel`, `KnowledgeBasePanel`, `exportBlueprint`, auth pages) and remove obsolete Next.js API route & Firebase client files.
- **Packaging & Ops**: `pyproject.toml`, `.env.example`, `Dockerfile`, updated `README.md`, and comprehensive `pytest` test suite.

## Technical Stack
- **Runtime**: Python 3.13+ managed via `uv`
- **Web Framework**: FastAPI + Uvicorn
- **Config / Validation**: Pydantic v2 + pydantic-settings
- **Database**: SQLAlchemy 2.0 (async) + `aiosqlite` (default) / `asyncpg` (PostgreSQL optional)
- **HTTP Client**: `httpx` (async, pooled, streaming SSE, proxy URL routing)
- **Auth & Crypto**: `PyJWT`, `bcrypt`, optional `google-auth`
- **PDF Export**: `fpdf2` (pure Python, no native OS library dependencies)
- **QA**: `pytest`, `pytest-asyncio`, `ruff`, `mypy`
