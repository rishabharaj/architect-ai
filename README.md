# 🏗️ Architect AI

[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Next.js](https://img.shields.io/badge/Next.js-14_Frontend-black?style=for-the-badge&logo=next.js)](https://nextjs.org/)
[![Fireworks AI](https://img.shields.io/badge/Fireworks_AI-DeepSeek_V4_Flash-f26522?style=for-the-badge)](https://fireworks.ai/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg?style=for-the-badge)](https://opensource.org/licenses/MIT)

**Architect AI** transforms startup ideas into complete technical blueprints. This repository now runs on a **complete Python FastAPI backend** (`backend/`) replacing the Next.js API route, client-side Firebase Auth/Firestore, hardcoded knowledge base, placeholder chat persistence, and client-side PDF export.

---

## 🔥 Features

- **💡 AI Idea Analysis & Guided Decisions**: Multi-step MCQ architecture workflow powered by Fireworks AI (`deepseek-v4-flash-0731`) or any OpenAI-compatible endpoint.
- **💬 Streaming AI Architect Chat**: OpenAI-compatible Server-Sent Events (SSE) with persistent per-blueprint chat history.
- **🛡️ Production Resilience**:
  - Multi-key pool (`FIREWORKS_API_KEYS`) with 1-to-1 reverse proxy pairing (`FIREWORKS_PROXY_URLS`, compatible with [cloudflare-proxy-worker.js](./cloudflare-proxy-worker.js))
  - Least-connections + LRU key selection, progressive 429 cooldowns, 24h disabled cooldown for invalid/restricted keys
  - Async concurrency semaphore (held for the full lifetime of SSE streams)
  - Per-IP token-bucket rate limiter (8 burst / 10s window)
  - Bounded LRU TTL cache (1000 entries, 60m TTL) & in-flight request deduplication
  - `<think>...</think>` stripping & string-aware JSON extraction
- **🔐 Self-Contained Auth**: Email/password signup & signin (`bcrypt` + JWT access tokens + rotating opaque refresh tokens), optional Google ID token OAuth (`GOOGLE_CLIENT_ID`), optional email verification, and anti-enumeration forgot/reset password flow.
- **🗄️ Async Database**: SQLAlchemy 2.0 defaulting to zero-config SQLite (`aiosqlite`), PostgreSQL-ready via `DATABASE_URL` (`asyncpg`).
- **📄 Server-Side Export**: Download blueprints as Markdown (`.md`) or pure-Python PDF (`.pdf` via `fpdf2`).
- **📚 Knowledge Base API**: Structured technology comparison catalog served from FastAPI.

---

## 📁 Project Structure

```
backend/
├── pyproject.toml              # Dependencies, ruff, mypy, pytest config
├── .env.example                # Backend environment configuration
├── Dockerfile                  # Production container image
├── app/
│   ├── main.py                 # FastAPI app factory, lifespan, CORS, /health
│   ├── config.py               # Pydantic settings
│   ├── core/                   # Security, rate limiter, TTL cache/dedup, JSON extractor
│   ├── db/                     # Async SQLAlchemy base, session, ORM models
│   ├── schemas/                # Pydantic v2 request/response schemas
│   ├── services/               # Key pool, AI engine, auth, export, knowledge base
│   └── api/
│       ├── deps.py             # Auth, DB, rate-limit dependencies
│       └── routes/             # architect, auth, blueprints, export, knowledge_base
└── tests/                      # Unit & integration test suite (pytest)

app/                            # Next.js 14 App Router UI (proxies /api/* to FastAPI)
src/
├── components/                 # React UI components wired to Python backend
├── hooks/                      # useAuth & useArchitect hooks
└── lib/                        # Typed API client (api.ts) & export client
```

---

## 🚀 Getting Started

### 1. Start the Python Backend

Using [`uv`](https://docs.astral.sh/uv/) (recommended):

```bash
cd backend
cp .env.example .env
# Edit .env and add FIREWORKS_API_KEY (or FIREWORKS_API_KEYS) and a strong JWT_SECRET_KEY

uv sync --extra dev
uv run uvicorn app.main:app --reload --port 8000
```

Or with Docker:

```bash
cd backend
docker build -t architect-ai-backend .
docker run -p 8000:8000 --env-file .env architect-ai-backend
```

Interactive OpenAPI docs: `http://127.0.0.1:8000/docs`  
Health check: `http://127.0.0.1:8000/health`

### 2. Start the Next.js Frontend (Optional)

In a second terminal from the repository root:

```bash
cp .env.local.example .env.local
npm install
npm run dev
```

Next.js automatically proxies `/api/*` and `/health` to `BACKEND_URL` (default `http://127.0.0.1:8000`).

### 3. Running with PostgreSQL (Optional)

```bash
cd backend
uv sync --extra postgres
# Set in .env:
# DATABASE_URL=postgresql+asyncpg://user:password@localhost:5432/architect_ai
```

---

## 🔌 API Endpoints

| Group | Method & Path | Description |
|-------|---------------|-------------|
| **System** | `GET /health` | Database, AI pool, and config status |
| **AI (Legacy-compatible)** | `POST /api/architect-ai` | Unified action endpoint (`analyze`, `next_question`, `generate_guide`, `chat` SSE) |
| **AI (REST)** | `POST /api/architect/analyze` | Determine categories & first question |
| | `POST /api/architect/next-question` | Next question & previous selection details |
| | `POST /api/architect/generate-guide` | Implementation guide generation |
| | `POST /api/architect/chat` | Streaming SSE chat |
| **Auth** | `POST /api/auth/signup` | Register account |
| | `POST /api/auth/signin` | Sign in & receive JWT + refresh token |
| | `POST /api/auth/google` | Verify Google ID token (`GOOGLE_CLIENT_ID`) |
| | `POST /api/auth/refresh` | Rotate refresh token |
| | `POST /api/auth/signout` | Revoke refresh token |
| | `GET /api/auth/me` | Current user profile & blueprint count |
| | `POST /api/auth/forgot-password` | Request password reset (anti-enumeration) |
| | `POST /api/auth/reset-password` | Complete password reset |
| | `POST /api/auth/verify-email` | Verify email token |
| | `POST /api/auth/resend-verification` | Resend email verification link |
| **Blueprints** | `GET /api/blueprints` | List user's saved blueprints |
| | `POST /api/blueprints` | Create blueprint |
| | `POST /api/blueprints/sync` | Sync guest browser session to account |
| | `GET /api/blueprints/{id}` | Get blueprint |
| | `PATCH /api/blueprints/{id}` | Update or rename blueprint |
| | `DELETE /api/blueprints/{id}` | Delete blueprint (cascades messages) |
| | `GET /api/blueprints/{id}/messages` | List blueprint chat messages |
| | `POST /api/blueprints/{id}/messages` | Save chat message |
| | `DELETE /api/blueprints/{id}/messages` | Clear blueprint chat history |
| **Export** | `POST /api/export/markdown` | Export payload as `.md` |
| | `POST /api/export/pdf` | Export payload as `.pdf` |
| | `GET /api/blueprints/{id}/export?format=md\|pdf` | Export saved blueprint |
| **Knowledge Base** | `GET /api/knowledge-base` | List all categories & tech options |
| | `GET /api/knowledge-base/{category}` | Get single category |

---

## 🧪 Tests & Quality Checks

```bash
cd backend
uv run ruff check app tests
uv run mypy app
uv run pytest
```

---

## License

Code is released under the MIT License – see [LICENSE](./LICENSE).
Original concept by [Rishabharaj Sharma](https://github.com/rishabharaj).
