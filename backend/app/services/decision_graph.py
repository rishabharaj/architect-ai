from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from app.schemas.knowledge_base import KBCategory, TechOption

# Estimated tokens avoided per graph-served step (prompt + schema + reasoning + JSON output)
ESTIMATED_TOKENS_PER_ANALYZE_FULL = 1400
ESTIMATED_TOKENS_PER_ANALYZE_HYBRID = 220
ESTIMATED_TOKENS_PER_NEXT_QUESTION = 1150


@dataclass(frozen=True)
class GraphOption:
    label: str
    description: str
    pros: tuple[str, ...] = ()
    cons: tuple[str, ...] = ()
    credentials: tuple[str, ...] = ()
    apis: tuple[str, ...] = ()
    libraries: tuple[str, ...] = ()
    services: tuple[str, ...] = ()
    best_for: str = ""
    # Optional ecosystem-specific library overrides keyed by lowercase substring in prior choices
    ecosystem_libraries: dict[str, tuple[str, ...]] = field(default_factory=dict)
    # Selection keywords that boost this option's rank when found in earlier decisions/idea
    boost_when: tuple[str, ...] = ()


@dataclass(frozen=True)
class GraphCategory:
    name: str
    icon: str
    question: str
    options: tuple[GraphOption, ...]
    keywords: tuple[str, ...] = ()
    default_core: bool = False


DECISION_GRAPH: tuple[GraphCategory, ...] = (
    GraphCategory(
        name="Platform",
        icon="🖥️",
        question="What primary platform should your product target first?",
        default_core=True,
        keywords=("app", "platform", "website", "web", "mobile", "desktop", "ios", "android"),
        options=(
            GraphOption(
                label="Web app only",
                description="Fastest MVP launch via browsers with instant updates and easy SEO.",
                pros=("Single codebase", "Instant deploys", "No app-store review"),
                cons=("Limited native device APIs", "No store presence"),
                best_for="SaaS, marketplaces, dashboards, content platforms",
                boost_when=("saas", "dashboard", "builder", "marketplace", "portal", "notes"),
            ),
            GraphOption(
                label="Mobile apps (iOS & Android)",
                description="Best for on-the-go usage, push notifications, GPS, and camera access.",
                pros=("Native UX", "Push notifications", "Offline & GPS support"),
                cons=("App store review", "Longer release cycle"),
                best_for="Delivery, fitness, social, driver/courier apps",
                boost_when=("delivery", "courier", "gps", "mobile", "ios", "android", "fitness"),
            ),
            GraphOption(
                label="Both web and mobile",
                description="Cover desktop workflows and mobile users from day one.",
                pros=("Widest reach", "Tailored UX per device"),
                cons=("Higher initial effort", "More surfaces to maintain"),
                best_for="Consumer marketplaces and multi-role platforms",
                boost_when=("local", "restaurant", "marketplace", "social", "uber"),
            ),
            GraphOption(
                label="Progressive Web App (PWA)",
                description="Installable web app with offline support and zero app-store friction.",
                pros=("Cross-platform", "Installable", "Single web codebase"),
                cons=("Restricted iOS background features",),
                best_for="Budget-friendly mobile-first web MVPs",
            ),
            GraphOption(
                label="Desktop app",
                description="Local-first software for power users, developers, or offline workflows.",
                pros=("Deep OS integration", "Fast local compute"),
                cons=("Packaging & auto-update overhead",),
                best_for="Developer tools, editors, local AI apps",
                boost_when=("desktop", "offline", "editor", "local-first"),
            ),
        ),
    ),
    GraphCategory(
        name="Frontend",
        icon="🎨",
        question="Which frontend framework fits your product best?",
        default_core=True,
        options=(
            GraphOption(
                label="Next.js",
                description="Full-stack React framework with SSR, SSG, and API routes.",
                pros=("SEO-friendly SSR/SSG", "File-based routing", "Built-in API routes", "Excellent DX"),
                cons=("Vercel lock-in risk", "Complex caching model", "Heavier bundle than SPA"),
                libraries=("next", "react", "react-dom"),
                best_for="Content-heavy apps, SEO-critical products, full-stack projects",
                boost_when=("web", "seo", "saas", "marketplace", "builder", "pwa"),
            ),
            GraphOption(
                label="React + Vite",
                description="Lightweight SPA setup with blazing-fast HMR.",
                pros=("Ultra-fast dev server", "Minimal config", "Flexible deployment", "Small footprint"),
                cons=("No SSR out of box", "Manual routing setup", "No built-in API layer"),
                libraries=("react", "react-dom", "vite", "react-router-dom"),
                best_for="SPAs, dashboards, internal tools, rapid prototyping",
                boost_when=("dashboard", "internal", "spa", "tool", "admin"),
            ),
            GraphOption(
                label="React Native (Expo)",
                description="Cross-platform iOS & Android apps using React and TypeScript.",
                pros=("Shared TS/React code", "Fast OTA updates", "Huge ecosystem"),
                cons=("Heavier native bridging for edge cases",),
                credentials=("EXPO_TOKEN",),
                libraries=("expo", "react-native", "expo-router"),
                services=("Expo EAS",),
                best_for="Mobile MVPs built by web/React teams",
                boost_when=("mobile", "ios", "android", "both web and mobile", "delivery"),
            ),
            GraphOption(
                label="Flutter",
                description="Single Dart codebase compiling to smooth native mobile, web, and desktop UI.",
                pros=("Consistent 60fps UI", "Strong multi-platform support"),
                cons=("Requires Dart", "Larger binary size"),
                libraries=("flutter", "go_router", "riverpod"),
                best_for="Polished cross-platform mobile apps",
                boost_when=("mobile", "ios", "android", "desktop"),
            ),
            GraphOption(
                label="Remix",
                description="Web-standard focused framework with nested routing.",
                pros=("Progressive enhancement", "Nested layouts", "Web standards first", "Great error handling"),
                cons=("Smaller ecosystem", "Learning curve", "Less community resources"),
                libraries=("@remix-run/react", "@remix-run/node"),
                best_for="Complex UIs with nested data needs, progressive web apps",
            ),
            GraphOption(
                label="SvelteKit",
                description="Lean compiled frontend with minimal client JavaScript and fast DX.",
                pros=("Small bundles", "Simple reactivity", "Great performance"),
                cons=("Smaller hiring pool & ecosystem",),
                libraries=("@sveltejs/kit", "svelte"),
                best_for="Fast web apps and small indie teams",
            ),
        ),
    ),
    GraphCategory(
        name="Backend",
        icon="⚙️",
        question="Which backend architecture should power your APIs and business logic?",
        default_core=True,
        options=(
            GraphOption(
                label="FastAPI (Python)",
                description="High-performance async Python API framework with auto OpenAPI docs.",
                pros=("Fast async I/O", "Type-safe Pydantic", "Best AI/ML ecosystem"),
                cons=("Separate service from JS frontend",),
                libraries=("fastapi", "uvicorn", "pydantic", "httpx"),
                best_for="AI apps, data-heavy APIs, clean Python microservices",
                boost_when=("ai", "ml", "resume", "llm", "python", "data", "analytics"),
            ),
            GraphOption(
                label="Supabase",
                description="Open-source Firebase alternative with Postgres, Auth, and Realtime.",
                pros=("Instant API from schema", "Built-in auth", "Realtime subscriptions", "Row-level security"),
                cons=("Postgres-only", "Vendor-specific RLS syntax", "Limited compute for complex logic"),
                credentials=("SUPABASE_URL", "SUPABASE_ANON_KEY", "SUPABASE_SERVICE_ROLE_KEY"),
                libraries=("@supabase/supabase-js",),
                services=("Supabase",),
                best_for="MVPs, real-time apps, projects needing fast auth + DB setup",
                boost_when=("mvp", "notes", "realtime", "collaboration", "student"),
            ),
            GraphOption(
                label="Node.js + Express",
                description="Flexible, minimal backend framework for custom APIs.",
                pros=("Maximum flexibility", "Huge ecosystem", "Easy to learn", "Great for microservices"),
                cons=("Everything is manual", "No built-in ORM", "Security is DIY"),
                libraries=("express", "cors", "helmet", "dotenv"),
                best_for="Custom APIs, microservices, when you need full control",
            ),
            GraphOption(
                label="Firebase",
                description="Google's serverless backend with NoSQL, Auth, and Cloud Functions.",
                pros=("Zero server management", "Great mobile SDKs", "Generous free tier", "Real-time DB"),
                cons=("NoSQL limitations", "Vendor lock-in", "Complex pricing at scale", "Limited querying"),
                credentials=("FIREBASE_API_KEY", "FIREBASE_PROJECT_ID", "FIREBASE_AUTH_DOMAIN"),
                libraries=("firebase", "firebase-admin"),
                services=("Firebase",),
                best_for="Mobile apps, rapid prototypes, real-time features",
                boost_when=("mobile", "chat", "realtime"),
            ),
            GraphOption(
                label="Django + DRF",
                description="Batteries-included Python framework with admin, ORM, and auth.",
                pros=("Built-in admin panel", "Mature security", "Fast CRUD development"),
                cons=("Heavier than FastAPI", "Opinionated structure"),
                libraries=("django", "djangorestframework"),
                best_for="Admin-heavy SaaS, marketplaces, and internal operations",
            ),
        ),
    ),
    GraphCategory(
        name="Database",
        icon="🗄️",
        question="Which primary database fits your data model?",
        default_core=True,
        options=(
            GraphOption(
                label="PostgreSQL",
                description="Advanced open-source relational database.",
                pros=("ACID compliant", "Rich data types (JSONB)", "Extensions ecosystem", "Battle-tested"),
                cons=("Complex tuning", "Vertical scaling limits", "Steeper learning curve"),
                credentials=("DATABASE_URL",),
                libraries=("pg", "prisma", "drizzle-orm"),
                ecosystem_libraries={
                    "fastapi": ("sqlalchemy", "asyncpg", "alembic"),
                    "django": ("psycopg[binary]",),
                    "python": ("sqlalchemy", "asyncpg"),
                },
                services=("Neon / Supabase / RDS",),
                best_for="Complex queries, relational data, financial applications",
                boost_when=("marketplace", "delivery", "saas", "notes", "supabase", "fastapi", "postgres"),
            ),
            GraphOption(
                label="MongoDB",
                description="Document-oriented NoSQL database.",
                pros=("Flexible schema", "Horizontal scaling", "Great for unstructured data", "Easy to start"),
                cons=("No ACID by default", "Memory hungry", "Weak joins", "Data duplication"),
                credentials=("MONGODB_URI",),
                libraries=("mongoose", "mongodb"),
                ecosystem_libraries={"fastapi": ("motor", "beanie"), "python": ("motor", "pymongo")},
                services=("MongoDB Atlas",),
                best_for="Content management, IoT, rapidly evolving schemas",
            ),
            GraphOption(
                label="SQLite / Turso (libSQL)",
                description="Zero-config embedded or edge-replicated SQL database.",
                pros=("Fast reads", "Ultra-simple ops", "Low cost"),
                cons=("Limited concurrent heavy writes",),
                credentials=("DATABASE_URL",),
                libraries=("@libsql/client", "drizzle-orm"),
                ecosystem_libraries={"fastapi": ("sqlalchemy", "aiosqlite"), "python": ("aiosqlite",)},
                services=("Turso",),
                best_for="Lightweight apps, MVPs, edge-read workloads",
            ),
            GraphOption(
                label="PlanetScale",
                description="Serverless MySQL platform with branching workflows.",
                pros=("Git-like branching", "Serverless scaling", "Non-blocking schema changes", "MySQL compatible"),
                cons=("No foreign keys", "MySQL only", "Cost at scale", "Limited regions"),
                credentials=("DATABASE_URL",),
                libraries=("@planetscale/database", "prisma"),
                services=("PlanetScale",),
                best_for="High-traffic apps, teams wanting DB branching, MySQL shops",
            ),
        ),
    ),
    GraphCategory(
        name="Authentication",
        icon="🔐",
        question="How should users sign up and authenticate?",
        default_core=True,
        options=(
            GraphOption(
                label="JWT + Email/Password (Self-hosted)",
                description="Full control with bcrypt passwords, JWT access tokens, and rotating refresh tokens.",
                pros=("Zero vendor cost", "No lock-in", "Complete customization"),
                cons=("You manage reset emails & security",),
                credentials=("JWT_SECRET_KEY",),
                libraries=("pyjwt", "bcrypt"),
                ecosystem_libraries={
                    "node": ("jsonwebtoken", "bcryptjs"),
                    "express": ("jsonwebtoken", "bcryptjs"),
                    "next": ("jose", "bcryptjs"),
                },
                best_for="Custom Python/Node backends with full data ownership",
                boost_when=("fastapi", "django", "python"),
            ),
            GraphOption(
                label="Supabase Auth",
                description="Built-in auth with email, OAuth, and magic links.",
                pros=("Integrated with DB", "Row-level security", "Multiple providers", "Free tier"),
                cons=("Tied to Supabase", "Limited customization", "Email templates basic"),
                credentials=("SUPABASE_URL", "SUPABASE_ANON_KEY"),
                libraries=("@supabase/supabase-js",),
                services=("Supabase Auth",),
                best_for="Supabase projects, quick auth setup, RLS-based security",
                boost_when=("supabase",),
            ),
            GraphOption(
                label="Clerk",
                description="Drop-in auth with pre-built UI components.",
                pros=("Beautiful pre-built UI", "Easy integration", "Multi-factor auth", "Organization support"),
                cons=("Pricing at scale", "Vendor lock-in", "Limited free tier"),
                credentials=("CLERK_PUBLISHABLE_KEY", "CLERK_SECRET_KEY"),
                libraries=("@clerk/nextjs", "@clerk/clerk-react"),
                services=("Clerk",),
                best_for="SaaS products, teams wanting quick beautiful auth",
                boost_when=("next.js", "saas"),
            ),
            GraphOption(
                label="NextAuth.js",
                description="Flexible open-source auth for Next.js.",
                pros=("Open source", "Many providers", "Database adapters", "Full control"),
                cons=("Next.js only", "Complex config", "Breaking changes between versions"),
                credentials=("NEXTAUTH_SECRET", "NEXTAUTH_URL"),
                libraries=("next-auth",),
                best_for="Next.js projects needing custom auth flows",
                boost_when=("next.js",),
            ),
        ),
    ),
    GraphCategory(
        name="Payments",
        icon="💳",
        question="How will you handle billing and payments?",
        default_core=True,
        keywords=("pay", "payment", "subscription", "saas", "marketplace", "delivery", "store", "shop", "ecommerce", "e-commerce", "buy", "sell", "freelance", "checkout", "pricing", "monetize", "bill"),
        options=(
            GraphOption(
                label="Stripe",
                description="Industry-standard payment processing platform.",
                pros=("Excellent docs", "Subscription support", "Global payments", "Webhooks"),
                cons=("Complex API", "Fees add up", "Disputes handling", "Learning curve"),
                credentials=("STRIPE_SECRET_KEY", "STRIPE_PUBLISHABLE_KEY", "STRIPE_WEBHOOK_SECRET"),
                apis=("Stripe Checkout", "Stripe Billing", "Stripe Webhooks"),
                libraries=("stripe", "@stripe/stripe-js", "@stripe/react-stripe-js"),
                ecosystem_libraries={"fastapi": ("stripe",), "python": ("stripe",)},
                services=("Stripe",),
                best_for="SaaS subscriptions, marketplaces, e-commerce",
                boost_when=("marketplace", "delivery", "saas", "subscription"),
            ),
            GraphOption(
                label="Razorpay",
                description="Leading payment gateway for India (UPI, cards, netbanking, wallets).",
                pros=("Strong UPI support", "Simple local compliance"),
                cons=("Mostly India-focused",),
                credentials=("RAZORPAY_KEY_ID", "RAZORPAY_KEY_SECRET", "RAZORPAY_WEBHOOK_SECRET"),
                apis=("Razorpay Orders", "Razorpay Webhooks"),
                libraries=("razorpay",),
                services=("Razorpay",),
                best_for="India-first apps and local delivery/commerce",
                boost_when=("india", "upi", "inr"),
            ),
            GraphOption(
                label="Lemon Squeezy",
                description="Merchant of record for digital products.",
                pros=("Handles taxes/VAT", "Simple API", "Built-in checkout", "Digital product focus"),
                cons=("Higher fees", "Less customizable", "Smaller ecosystem", "Limited regions"),
                credentials=("LEMONSQUEEZY_API_KEY", "LEMONSQUEEZY_WEBHOOK_SECRET"),
                apis=("Lemon Squeezy API",),
                libraries=("@lemonsqueezy/lemonsqueezy.js",),
                services=("Lemon Squeezy",),
                best_for="Digital products, indie hackers, global tax compliance",
                boost_when=("digital", "resume", "builder", "template"),
            ),
            GraphOption(
                label="No payments for MVP",
                description="Validate usage first and integrate billing after traction.",
                pros=("Faster launch", "Zero payment compliance overhead"),
                cons=("No day-one revenue",),
                best_for="Free community apps, student platforms, early prototypes",
                boost_when=("student", "notes", "free", "open source"),
            ),
        ),
    ),
    GraphCategory(
        name="Deployment",
        icon="🚀",
        question="Where should you deploy and host the application?",
        default_core=True,
        options=(
            GraphOption(
                label="Vercel",
                description="Optimized platform for frontend frameworks.",
                pros=("Zero-config deploys", "Edge network", "Preview deployments", "Great DX"),
                cons=("Expensive at scale", "Vendor lock-in", "Cold starts", "Limited compute"),
                credentials=("VERCEL_TOKEN",),
                libraries=("vercel",),
                services=("Vercel",),
                best_for="Next.js apps, JAMstack sites, frontend-heavy projects",
                boost_when=("next.js", "web"),
            ),
            GraphOption(
                label="Railway",
                description="Simple cloud platform for full-stack apps.",
                pros=("One-click deploy", "Built-in databases", "Fair pricing", "Great logs"),
                cons=("Smaller community", "Limited regions", "No edge functions"),
                credentials=("RAILWAY_TOKEN",),
                services=("Railway",),
                best_for="Full-stack apps, backend services, side projects",
                boost_when=("fastapi", "postgres", "redis"),
            ),
            GraphOption(
                label="Docker + Fly.io",
                description="Container-based deployment on edge infrastructure.",
                pros=("Run anywhere", "Edge deployment", "Persistent volumes", "Low latency"),
                cons=("Docker knowledge needed", "Config complexity", "Debugging harder"),
                credentials=("FLY_API_TOKEN",),
                services=("Fly.io",),
                best_for="Custom runtimes, edge computing, global low-latency apps",
            ),
            GraphOption(
                label="Render",
                description="Managed containers, cron jobs, and Postgres with predictable pricing.",
                pros=("Easy Docker deploys", "Managed Postgres & Redis"),
                cons=("Cold starts on free tier",),
                credentials=("RENDER_API_KEY",),
                services=("Render",),
                best_for="Python/Node backends needing persistent services",
            ),
        ),
    ),
    GraphCategory(
        name="File Storage",
        icon="📦",
        question="Where should uploaded files, PDFs, or media assets live?",
        keywords=("file", "upload", "pdf", "image", "photo", "video", "media", "note", "notes", "resume", "document", "portfolio", "design", "share"),
        options=(
            GraphOption(
                label="Cloudflare R2",
                description="S3-compatible object storage with zero egress fees.",
                pros=("Zero egress bandwidth fees", "S3-compatible API", "Generous free tier"),
                cons=("Fewer native AWS integrations",),
                credentials=("R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET_NAME"),
                apis=("S3-compatible API",),
                libraries=("@aws-sdk/client-s3",),
                ecosystem_libraries={"fastapi": ("boto3",), "python": ("boto3",)},
                services=("Cloudflare R2",),
                best_for="High-download media, shared notes, PDFs, and design portfolios",
                boost_when=("notes", "share", "pdf", "image", "video", "design"),
            ),
            GraphOption(
                label="Supabase Storage",
                description="Object storage integrated directly with Supabase Auth & RLS.",
                pros=("Unified auth policies", "Simple setup"),
                cons=("Tied to Supabase project",),
                credentials=("SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY"),
                libraries=("@supabase/supabase-js",),
                services=("Supabase Storage",),
                best_for="Apps already running on Supabase",
                boost_when=("supabase",),
            ),
            GraphOption(
                label="AWS S3",
                description="Battle-tested industry standard object storage.",
                pros=("Massive durability", "Lifecycle policies", "Deep AWS integration"),
                cons=("Egress costs add up", "IAM setup verbosity"),
                credentials=("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_REGION", "S3_BUCKET"),
                apis=("AWS S3 REST API",),
                libraries=("@aws-sdk/client-s3",),
                ecosystem_libraries={"fastapi": ("boto3",), "python": ("boto3",)},
                services=("AWS S3",),
                best_for="Enterprise apps or existing AWS stacks",
            ),
            GraphOption(
                label="Cloudinary",
                description="Media storage with on-the-fly image/video resizing and optimization.",
                pros=("Instant image transforms", "Built-in CDN"),
                cons=("Pricing scales fast with bandwidth",),
                credentials=("CLOUDINARY_URL",),
                libraries=("cloudinary",),
                services=("Cloudinary",),
                best_for="Image-heavy marketplaces and social apps",
            ),
        ),
    ),
    GraphCategory(
        name="Search",
        icon="🔍",
        question="How should users search and filter content?",
        keywords=("search", "filter", "discover", "marketplace", "notes", "restaurant", "catalog", "store", "shop", "directory", "job", "design", "share"),
        options=(
            GraphOption(
                label="PostgreSQL Full-Text Search",
                description="Built-in indexing & trigram search with zero extra infrastructure.",
                pros=("No extra service", "Transactional consistency", "Free"),
                cons=("Less typo-tolerance than dedicated engines",),
                libraries=("pg_trgm",),
                best_for="MVPs and apps already using PostgreSQL",
                boost_when=("postgres", "supabase"),
            ),
            GraphOption(
                label="Meilisearch",
                description="Fast, typo-tolerant open-source search engine.",
                pros=("Instant as-you-type UX", "Easy self-hosting", "Typo tolerant"),
                cons=("Extra service to sync & host",),
                credentials=("MEILI_HOST", "MEILI_MASTER_KEY"),
                libraries=("meilisearch",),
                services=("Meilisearch Cloud / Docker",),
                best_for="Marketplaces, note libraries, and product catalogs",
            ),
            GraphOption(
                label="Typesense",
                description="Memory-efficient open-source alternative to Algolia.",
                pros=("Fast faceted search", "Clean API", "Vector search built in"),
                cons=("Needs RAM sizing",),
                credentials=("TYPESENSE_HOST", "TYPESENSE_API_KEY"),
                libraries=("typesense",),
                services=("Typesense Cloud",),
                best_for="Faceted filters and semantic + keyword hybrid search",
            ),
            GraphOption(
                label="Algolia",
                description="Fully managed enterprise search-as-a-service.",
                pros=("Zero ops", "Great UI widgets", "Global edge speed"),
                cons=("Cost scales with record/search volume",),
                credentials=("ALGOLIA_APP_ID", "ALGOLIA_API_KEY"),
                libraries=("algoliasearch",),
                services=("Algolia",),
                best_for="Funded teams prioritizing zero-ops search UX",
            ),
        ),
    ),
    GraphCategory(
        name="Notifications",
        icon="🔔",
        question="How should you notify users about updates and events?",
        keywords=("notify", "notification", "delivery", "order", "alert", "chat", "message", "booking", "social", "realtime", "real-time", "marketplace"),
        options=(
            GraphOption(
                label="Firebase Cloud Messaging (FCM)",
                description="Free, reliable cross-platform push notifications for mobile and web.",
                pros=("Free tier unlimited", "iOS/Android/Web support"),
                cons=("Setup requires certs & service accounts",),
                credentials=("FIREBASE_PROJECT_ID", "FCM_SERVER_KEY"),
                libraries=("firebase-admin",),
                services=("FCM",),
                best_for="Mobile apps and delivery/order updates",
                boost_when=("mobile", "firebase", "delivery"),
            ),
            GraphOption(
                label="In-App + Email (Resend)",
                description="Simple persistent in-app feed plus transactional email alerts.",
                pros=("Fastest to ship", "Works everywhere without opt-in friction"),
                cons=("Not instant background lock-screen push",),
                credentials=("RESEND_API_KEY",),
                libraries=("resend",),
                services=("Resend",),
                best_for="Web SaaS, student platforms, marketplaces",
                boost_when=("web", "saas", "notes"),
            ),
            GraphOption(
                label="OneSignal",
                description="Managed push, email, and SMS orchestration platform.",
                pros=("Easy dashboards & segmentation", "Mobile + Web SDKs"),
                cons=("Cost at higher subscriber tiers",),
                credentials=("ONESIGNAL_APP_ID", "ONESIGNAL_API_KEY"),
                services=("OneSignal",),
                best_for="Marketing + transactional push campaigns",
            ),
            GraphOption(
                label="Twilio (SMS / WhatsApp)",
                description="Programmable SMS, OTP, and WhatsApp order/booking notifications.",
                pros=("High open rates", "Global carrier coverage"),
                cons=("Per-message cost", "Sender registration rules"),
                credentials=("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_FROM_NUMBER"),
                libraries=("twilio",),
                services=("Twilio",),
                best_for="Time-sensitive delivery, booking, and OTP workflows",
                boost_when=("delivery", "booking", "restaurant"),
            ),
        ),
    ),
    GraphCategory(
        name="AI/LLM Integration",
        icon="🤖",
        question="Which AI/LLM setup should power your intelligent features?",
        keywords=("ai", "llm", "gpt", "gemini", "claude", "chatbot", "resume", "generate", "assistant", "copilot", "summary", "recommend", "rag", "ml"),
        options=(
            GraphOption(
                label="Fireworks AI (Open-weights Serverless)",
                description="Fast OpenAI-compatible serverless inference for DeepSeek, Llama, and Qwen.",
                pros=("Low latency", "Competitive per-token cost", "OpenAI-compatible API"),
                cons=("Catalog rotates quickly — keep model ID configurable",),
                credentials=("FIREWORKS_API_KEY",),
                apis=("OpenAI-compatible /chat/completions",),
                libraries=("httpx", "openai"),
                services=("Fireworks AI",),
                best_for="Fast JSON extraction, chat, and cost-efficient open models",
            ),
            GraphOption(
                label="Gemini API",
                description="Google's multimodal models with generous context windows and structured output.",
                pros=("Long context", "Strong multimodal support", "Structured JSON output"),
                cons=("Rate limits on free tier",),
                credentials=("GEMINI_API_KEY",),
                libraries=("google-genai",),
                services=("Google AI Studio / Vertex AI",),
                best_for="Multimodal PDF/image/document analysis and resume builders",
                boost_when=("pdf", "resume", "image", "notes"),
            ),
            GraphOption(
                label="OpenAI API",
                description="Mature ecosystem for tool calling, structured outputs, and embeddings.",
                pros=("Broad SDK support", "Reliable structured outputs"),
                cons=("Higher cost at scale on flagship models",),
                credentials=("OPENAI_API_KEY",),
                libraries=("openai",),
                services=("OpenAI",),
                best_for="Rapid AI feature shipping with broad library compatibility",
            ),
            GraphOption(
                label="Hybrid (Rules + Small Model)",
                description="Serve deterministic flows from Python rules and reserve the LLM for novel tasks.",
                pros=("80-90% lower token cost", "Sub-10ms deterministic UX"),
                cons=("Requires initial rule/catalog design",),
                best_for="High-volume apps minimizing latency and API bills",
            ),
        ),
    ),
    GraphCategory(
        name="Caching",
        icon="⚡",
        question="Do you need a caching layer for speed and rate limiting?",
        keywords=("cache", "caching", "redis", "rate limit", "scale", "high traffic", "realtime", "feed", "social", "delivery"),
        options=(
            GraphOption(
                label="Upstash Redis",
                description="Serverless Redis over HTTP/TLS ideal for Vercel and edge apps.",
                pros=("Zero idle cost", "Works in serverless", "Global rate limiting"),
                cons=("Per-command billing at very high volume",),
                credentials=("UPSTASH_REDIS_REST_URL", "UPSTASH_REDIS_REST_TOKEN"),
                libraries=("@upstash/redis", "@upstash/ratelimit"),
                ecosystem_libraries={"fastapi": ("upstash-redis",), "python": ("upstash-redis",)},
                services=("Upstash",),
                best_for="Serverless rate limits, API caching, and session stores",
            ),
            GraphOption(
                label="Managed Redis",
                description="Persistent low-latency Redis instance for heavy caching and queues.",
                pros=("Sub-ms TCP latency", "Full Redis data structures"),
                cons=("Monthly fixed instance cost",),
                credentials=("REDIS_URL",),
                libraries=("redis",),
                services=("Redis Cloud / Railway Redis",),
                best_for="Dedicated Python/Node servers and background queues",
            ),
            GraphOption(
                label="In-Memory LRU + Edge Cache",
                description="Keep caching zero-dependency for MVP using HTTP cache headers + LRU.",
                pros=("Zero cost", "No extra service"),
                cons=("Not shared across serverless instances",),
                best_for="Early MVPs before multi-instance scale",
            ),
        ),
    ),
    GraphCategory(
        name="Analytics",
        icon="📊",
        question="How will you measure product usage and conversions?",
        keywords=("analytics", "metrics", "tracking", "growth", "funnel", "dashboard"),
        options=(
            GraphOption(
                label="PostHog",
                description="All-in-one product analytics, session replay, and feature flags.",
                pros=("Generous free tier", "Funnels + replays", "Open source"),
                cons=("Heavier client snippet if unconfigured",),
                credentials=("POSTHOG_KEY", "POSTHOG_HOST"),
                libraries=("posthog-js",),
                ecosystem_libraries={"fastapi": ("posthog",), "python": ("posthog",)},
                services=("PostHog",),
                best_for="SaaS startups tracking funnels and experiments",
            ),
            GraphOption(
                label="Plausible",
                description="Lightweight, privacy-friendly, cookie-free web analytics.",
                pros=("Tiny script", "GDPR friendly", "Simple dashboard"),
                cons=("Less deep user-level event tracking",),
                services=("Plausible",),
                best_for="Marketing sites and privacy-first web apps",
            ),
            GraphOption(
                label="Vercel Analytics",
                description="Zero-config Web Vitals and traffic analytics for Vercel apps.",
                pros=("Built into Vercel", "No cookies"),
                cons=("Basic event insights",),
                libraries=("@vercel/analytics",),
                services=("Vercel",),
                best_for="Simple traffic insights on Vercel deployments",
            ),
        ),
    ),
    GraphCategory(
        name="Email Service",
        icon="✉️",
        question="Which transactional email provider should send verification and alerts?",
        keywords=("email", "smtp", "newsletter", "verify", "digest", "invite"),
        options=(
            GraphOption(
                label="Resend",
                description="Modern developer-first transactional email API with React Email templates.",
                pros=("Great DX", "Clean API", "Generous starter tier"),
                cons=("Smaller enterprise feature set",),
                credentials=("RESEND_API_KEY",),
                libraries=("resend",),
                services=("Resend",),
                best_for="Startups sending auth emails, receipts, and notifications",
            ),
            GraphOption(
                label="AWS SES",
                description="Ultra-low-cost transactional email at massive scale.",
                pros=("Cheapest per 1,000 emails", "High throughput"),
                cons=("Sandbox exit review", "More DNS/IAM setup"),
                credentials=("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_REGION"),
                libraries=("boto3",),
                services=("AWS SES",),
                best_for="High-volume email workloads",
            ),
            GraphOption(
                label="Postmark",
                description="Transactional email focused on top-tier deliverability.",
                pros=("Reliable inbox placement", "Clear message streams"),
                cons=("Higher cost per email than SES",),
                credentials=("POSTMARK_SERVER_TOKEN",),
                services=("Postmark",),
                best_for="Critical password resets and receipts",
            ),
        ),
    ),
    GraphCategory(
        name="Monitoring",
        icon="🩺",
        question="How will you catch errors and monitor uptime in production?",
        keywords=("monitor", "logging", "sentry", "uptime", "observability", "production"),
        options=(
            GraphOption(
                label="Sentry",
                description="Real-time exception tracking, stack traces, and performance traces.",
                pros=("Great Python + JS SDKs", "Release tracking", "Alerts"),
                cons=("Quota tuning needed on noisy apps",),
                credentials=("SENTRY_DSN",),
                libraries=("sentry-sdk", "@sentry/nextjs"),
                services=("Sentry",),
                best_for="Every production web/mobile/API app",
            ),
            GraphOption(
                label="Better Stack",
                description="Structured logs, uptime checks, and status pages in one tool.",
                pros=("Fast setup", "Nice incident alerts"),
                cons=("Paid tiers for longer retention",),
                credentials=("BETTER_STACK_TOKEN",),
                services=("Better Stack",),
                best_for="Small teams wanting logs + uptime together",
            ),
            GraphOption(
                label="OpenTelemetry + Axiom",
                description="Vendor-neutral tracing and structured log ingestion.",
                pros=("Open standard", "Fast log queries"),
                cons=("Slightly more initial setup",),
                credentials=("AXIOM_TOKEN", "AXIOM_DATASET"),
                services=("Axiom",),
                best_for="Multi-service backends needing deep traces",
            ),
        ),
    ),
    GraphCategory(
        name="CI/CD",
        icon="🔄",
        question="How should builds, tests, and deployments be automated?",
        keywords=("ci", "cd", "pipeline", "automation", "github actions", "deploy"),
        options=(
            GraphOption(
                label="GitHub Actions",
                description="Automated linting, type-checks, pytest, and builds on every push/PR.",
                pros=("Built into GitHub", "Huge action marketplace", "Free public minutes"),
                cons=("YAML maintenance",),
                services=("GitHub Actions",),
                best_for="Most GitHub-hosted repositories",
            ),
            GraphOption(
                label="Vercel Git Integration",
                description="Automatic preview deployments per PR and zero-config production deploys.",
                pros=("Zero YAML", "Instant PR preview links"),
                cons=("Doesn't replace test suites by itself",),
                services=("Vercel",),
                best_for="Frontend/serverless apps deployed on Vercel",
            ),
        ),
    ),
)

_CATEGORY_BY_KEY: dict[str, GraphCategory] = {c.name.lower(): c for c in DECISION_GRAPH}
_CORE_KB_ORDER: tuple[str, ...] = (
    "Frontend",
    "Backend",
    "Database",
    "Authentication",
    "Payments",
    "Deployment",
)
_BASE_ANALYZE_CATEGORIES: tuple[str, ...] = (
    "Platform",
    "Frontend",
    "Backend",
    "Database",
    "Authentication",
)


def _tokenize(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9+.#-]+", text.lower()))


def get_graph_category(name: str) -> GraphCategory | None:
    return _CATEGORY_BY_KEY.get(name.strip().lower())


def list_all_category_names() -> list[str]:
    return [c.name for c in DECISION_GRAPH]


def _decision_context_text(idea: str, decisions: list[dict[str, Any]]) -> str:
    parts = [idea]
    for entry in decisions:
        parts.append(str(entry.get("category") or ""))
        parts.append(str(entry.get("selection") or ""))
    return " ".join(parts).lower()


def _rank_options(cat: GraphCategory, context_text: str) -> list[GraphOption]:
    def _score(opt: GraphOption) -> int:
        return sum(1 for kw in opt.boost_when if kw in context_text)

    # Stable sort preserves curated order on ties
    return sorted(cat.options, key=_score, reverse=True)


def _resolve_libraries(opt: GraphOption, context_text: str) -> list[str]:
    for key, libs in opt.ecosystem_libraries.items():
        if key in context_text:
            return list(libs)
    return list(opt.libraries)


def suggest_categories_for_idea(idea: str) -> tuple[list[str], list[str], bool]:
    """Select relevant architecture categories from the 0-token keyword graph.

    Returns `(selected_categories, extra_suggestions, is_confident)`.
    `is_confident` is True when at least one domain-specific optional category matched,
    allowing `analyze` to complete entirely with 0 LLM tokens.
    """
    lowered = idea.lower()
    tokens = _tokenize(idea)

    selected: list[str] = list(_BASE_ANALYZE_CATEGORIES)
    matched_optional: list[tuple[int, str]] = []

    for cat in DECISION_GRAPH:
        if cat.name in selected or cat.name == "Deployment":
            continue
        score = sum(
            1
            for kw in cat.keywords
            if (kw in lowered if " " in kw else kw in tokens or kw in lowered)
        )
        if score > 0:
            matched_optional.append((score, cat.name))

    matched_optional.sort(key=lambda item: item[0], reverse=True)
    for _score, name in matched_optional[:4]:
        selected.append(name)

    selected.append("Deployment")

    selected_set = set(selected)
    suggestions = [c.name for c in DECISION_GRAPH if c.name not in selected_set][:6]
    is_confident = len(matched_optional) >= 1
    return selected, suggestions, is_confident


def build_question_payload(
    category_name: str,
    idea: str,
    decisions: list[dict[str, Any]],
    *,
    remaining_categories: list[str] | None = None,
) -> dict[str, Any] | None:
    """Build a standard MCQ question payload from the decision graph (0 LLM tokens)."""
    cat = get_graph_category(category_name)
    if cat is None:
        return None

    context = _decision_context_text(idea, decisions)
    ranked = _rank_options(cat, context)

    covered = {str(d.get("category") or "").lower() for d in decisions}
    covered.add(cat.name.lower())
    if remaining_categories:
        covered.update(c.lower() for c in remaining_categories)

    suggestions = [c.name for c in DECISION_GRAPH if c.name.lower() not in covered][:5]
    slug = re.sub(r"[^a-z0-9]+", "-", cat.name.lower()).strip("-")

    return {
        "id": f"graph-{slug}",
        "category": cat.name,
        "question": cat.question,
        "options": [{"label": opt.label, "description": opt.description} for opt in ranked],
        "suggestions": suggestions,
    }


def lookup_selection_details(
    category_name: str,
    selection: str,
    idea: str,
    decisions: list[dict[str, Any]],
) -> dict[str, list[str]] | None:
    """Look up credentials/APIs/libraries/services for a chosen option (0 LLM tokens)."""
    cat = get_graph_category(category_name)
    if cat is None:
        return None

    target = selection.strip().lower()
    matched: GraphOption | None = None
    for opt in cat.options:
        if opt.label.lower() == target:
            matched = opt
            break
    if matched is None:
        for opt in cat.options:
            if target in opt.label.lower() or opt.label.lower() in target:
                matched = opt
                break
    if matched is None:
        return None

    context = _decision_context_text(idea, decisions)
    return {
        "credentials": list(matched.credentials),
        "apis": list(matched.apis),
        "libraries": _resolve_libraries(matched, context),
        "services": list(matched.services),
    }


def collect_required_env_vars(idea: str, decisions: list[dict[str, Any]]) -> list[str]:
    """Collect deduplicated required env vars for all known stack selections."""
    seen: dict[str, None] = {}
    for entry in decisions:
        cat = str(entry.get("category") or "")
        sel = str(entry.get("selection") or "")
        details = lookup_selection_details(cat, sel, idea, decisions)
        if details:
            for cred in details["credentials"]:
                seen[cred] = None
    return list(seen.keys())


def build_compact_rag_context(idea: str, decisions: list[dict[str, Any]]) -> str:
    """Build a short, high-signal context snippet (~<=150 tokens) for AI chat."""
    lines: list[str] = []
    for entry in decisions[:10]:
        cat = str(entry.get("category") or "")
        sel = str(entry.get("selection") or "")
        details = lookup_selection_details(cat, sel, idea, decisions)
        if not details:
            continue
        extras: list[str] = []
        if details["libraries"]:
            extras.append("libs=" + ",".join(details["libraries"][:4]))
        if details["credentials"]:
            extras.append("env=" + ",".join(details["credentials"][:4]))
        if extras:
            lines.append(f"- {cat}: {sel} ({'; '.join(extras)})")
    return "\n".join(lines)


def build_kb_categories() -> list[KBCategory]:
    """Convert the decision graph into Knowledge Base API models.

    Keeps the original 6 core categories first, followed by the expanded catalog.
    """
    ordered: list[GraphCategory] = []
    for name in _CORE_KB_ORDER:
        cat = get_graph_category(name)
        if cat is not None:
            ordered.append(cat)
    for cat in DECISION_GRAPH:
        if cat.name not in _CORE_KB_ORDER:
            ordered.append(cat)

    result: list[KBCategory] = []
    for cat in ordered:
        result.append(
            KBCategory(
                name=cat.name,
                icon=cat.icon,
                options=[
                    TechOption(
                        name=opt.label,
                        description=opt.description,
                        pros=list(opt.pros),
                        cons=list(opt.cons),
                        credentials=list(opt.credentials),
                        libraries=list(opt.libraries),
                        bestFor=opt.best_for,
                    )
                    for opt in cat.options
                ],
            )
        )
    return result
