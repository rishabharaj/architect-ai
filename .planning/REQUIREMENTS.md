# Requirements: Architect AI Python Backend

## Functional Requirements

### FR-1: Backward-Compatible & RESTful AI Endpoints
- `POST /api/architect-ai` MUST preserve the exact request/response contract of the original Next.js route (`action`: `"analyze"`, `"next_question"`, `"generate_guide"`, `"chat"`).
- `OPTIONS /api/architect-ai` MUST handle CORS preflight.
- Dedicated REST endpoints: `POST /api/architect/analyze`, `POST /api/architect/next-question`, `POST /api/architect/generate-guide`, `POST /api/architect/chat`.
- `chat` MUST stream OpenAI-compatible SSE chunks (`data: {"choices":[{"delta":{"content":"..."}}]}\n\n`) terminating with `data: [DONE]\n\n`.

### FR-2: AI Reliability & Resilience
- Concurrency limiter capped at `MAX_CONCURRENT_REQUESTS` (default `50`); for SSE streams, slot MUST stay held until the stream finishes, errors, or disconnects.
- Per-IP token-bucket rate limiter (`8` burst, `8` refill per `10s`, periodic stale-bucket cleanup).
- LRU TTL cache (`1000` max entries, `3600s` TTL) for `analyze`, `next_question`, and `generate_guide`.
- In-flight request deduplication for identical concurrent non-streaming requests.
- Multi-key Fireworks API pool (`FIREWORKS_API_KEYS` / `FIREWORKS_API_KEY`) paired 1-to-1 by index with `FIREWORKS_PROXY_URLS`.
- Least-connections then least-recently-used key selection.
- Cooldowns: progressive backoff on 429/rate limits (`3s`, `6s`, `12s`, capped `15s`); `24h` disable on 401/403/restricted organization.
- Response cleaning: strip `<think>...</think>` blocks and markdown code fences, then extract JSON with string-aware bracket matching.

### FR-3: Authentication & Account Management
- `POST /api/auth/signup`: Create user, bcrypt hash password, optional verification token/email, return session tokens (or verification prompt if `REQUIRE_EMAIL_VERIFICATION=true`).
- `POST /api/auth/signin`: Verify credentials, issue JWT access token + opaque rotating refresh token.
- `POST /api/auth/google`: Verify Google ID token when `GOOGLE_CLIENT_ID` is set; upsert user; issue session tokens.
- `POST /api/auth/refresh`: Rotate refresh token and issue a fresh token pair.
- `POST /api/auth/signout`: Revoke refresh token.
- `GET /api/auth/me`: Return authenticated user profile (including blueprint count).
- `POST /api/auth/forgot-password`: Always return generic success message (anti-enumeration); create hashed reset token and send email if SMTP configured.
- `POST /api/auth/reset-password`: Validate reset token, update password, revoke active refresh tokens.
- `POST /api/auth/verify-email`: Verify email token and mark `email_verified=true`.
- `POST /api/auth/resend-verification`: Re-send verification email without leaking account existence.

### FR-4: Blueprint & Chat Persistence
- Full CRUD under `/api/blueprints` scoped strictly to the authenticated user: list, create, get, patch (rename/update fields), delete.
- `POST /api/blueprints/sync`: Sync a guest session (from browser `localStorage`) into the authenticated user's account.
- Chat history persistence under `/api/blueprints/{blueprint_id}/messages`: list (`GET`), append (`POST`), clear (`DELETE`).
- SQLite foreign keys enforced (`PRAGMA foreign_keys=ON`) so deleting a user/blueprint cascades cleanly.

### FR-5: Blueprint Export
- `POST /api/export/markdown` and `POST /api/export/pdf` accept `{ idea, architecture, guide }` and return downloadable file attachments.
- `GET /api/blueprints/{blueprint_id}/export?format=md|pdf` exports an authenticated user's saved blueprint.
- PDF generation MUST work without external system binaries and safely handle Unicode/emoji characters.

### FR-6: Knowledge Base API
- `GET /api/knowledge-base`: Return all categories and tech options.
- `GET /api/knowledge-base/{category}`: Return a single category (case-insensitive) or 404.

### FR-7: Frontend Integration
- Next.js frontend communicates solely with the Python FastAPI backend (`next.config.js` rewrite + `src/lib/api.ts`).
- Obsolete Next.js API route (`app/api/architect-ai/route.ts`), unused Supabase callback (`app/auth/callback/route.ts`), Firebase client (`src/lib/firebase.ts`), and `firestore.rules` removed.
- New `/auth/reset-password` page added to complete the auth flow.

## Non-Functional Requirements
- Zero secrets hardcoded; all config loaded from environment / `.env`.
- Full automated test coverage (`pytest`), strict linting (`ruff`), static typing (`mypy`), and syntax/build checks.
- OpenAPI docs exposed at `/docs` and health check at `/health` (reporting DB status and configured key pool size without leaking keys).
