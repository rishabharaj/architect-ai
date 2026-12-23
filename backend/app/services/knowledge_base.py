from __future__ import annotations

from app.schemas.knowledge_base import KBCategory, TechOption

KNOWLEDGE_BASE: list[KBCategory] = [
    KBCategory(
        name="Frontend",
        icon="🖥️",
        options=[
            TechOption(
                name="Next.js",
                description="Full-stack React framework with SSR, SSG, and API routes.",
                pros=["SEO-friendly SSR/SSG", "File-based routing", "Built-in API routes", "Excellent DX"],
                cons=["Vercel lock-in risk", "Complex caching model", "Heavier bundle than SPA"],
                credentials=[],
                libraries=["next", "react", "react-dom"],
                bestFor="Content-heavy apps, SEO-critical products, full-stack projects",
            ),
            TechOption(
                name="React + Vite",
                description="Lightweight SPA setup with blazing-fast HMR.",
                pros=["Ultra-fast dev server", "Minimal config", "Flexible deployment", "Small footprint"],
                cons=["No SSR out of box", "Manual routing setup", "No built-in API layer"],
                credentials=[],
                libraries=["react", "react-dom", "vite", "react-router-dom"],
                bestFor="SPAs, dashboards, internal tools, rapid prototyping",
            ),
            TechOption(
                name="Remix",
                description="Web-standard focused framework with nested routing.",
                pros=["Progressive enhancement", "Nested layouts", "Web standards first", "Great error handling"],
                cons=["Smaller ecosystem", "Learning curve", "Less community resources"],
                credentials=[],
                libraries=["@remix-run/react", "@remix-run/node"],
                bestFor="Complex UIs with nested data needs, progressive web apps",
            ),
        ],
    ),
    KBCategory(
        name="Backend",
        icon="⚙️",
        options=[
            TechOption(
                name="Supabase",
                description="Open-source Firebase alternative with Postgres, Auth, and Realtime.",
                pros=["Instant API from schema", "Built-in auth", "Realtime subscriptions", "Row-level security"],
                cons=["Postgres-only", "Vendor-specific RLS syntax", "Limited compute for complex logic"],
                credentials=["SUPABASE_URL", "SUPABASE_ANON_KEY", "SUPABASE_SERVICE_ROLE_KEY"],
                libraries=["@supabase/supabase-js"],
                bestFor="MVPs, real-time apps, projects needing fast auth + DB setup",
            ),
            TechOption(
                name="Node.js + Express",
                description="Flexible, minimal backend framework for custom APIs.",
                pros=["Maximum flexibility", "Huge ecosystem", "Easy to learn", "Great for microservices"],
                cons=["Everything is manual", "No built-in ORM", "Security is DIY"],
                credentials=[],
                libraries=["express", "cors", "helmet", "dotenv"],
                bestFor="Custom APIs, microservices, when you need full control",
            ),
            TechOption(
                name="Firebase",
                description="Google's serverless backend with NoSQL, Auth, and Cloud Functions.",
                pros=["Zero server management", "Great mobile SDKs", "Generous free tier", "Real-time DB"],
                cons=["NoSQL limitations", "Vendor lock-in", "Complex pricing at scale", "Limited querying"],
                credentials=["FIREBASE_API_KEY", "FIREBASE_PROJECT_ID", "FIREBASE_AUTH_DOMAIN"],
                libraries=["firebase", "firebase-admin"],
                bestFor="Mobile apps, rapid prototypes, real-time features",
            ),
        ],
    ),
    KBCategory(
        name="Database",
        icon="🗄️",
        options=[
            TechOption(
                name="PostgreSQL",
                description="Advanced open-source relational database.",
                pros=["ACID compliant", "Rich data types (JSONB)", "Extensions ecosystem", "Battle-tested"],
                cons=["Complex tuning", "Vertical scaling limits", "Steeper learning curve"],
                credentials=["DATABASE_URL"],
                libraries=["pg", "prisma", "drizzle-orm"],
                bestFor="Complex queries, relational data, financial applications",
            ),
            TechOption(
                name="MongoDB",
                description="Document-oriented NoSQL database.",
                pros=["Flexible schema", "Horizontal scaling", "Great for unstructured data", "Easy to start"],
                cons=["No ACID by default", "Memory hungry", "Weak joins", "Data duplication"],
                credentials=["MONGODB_URI"],
                libraries=["mongoose", "mongodb"],
                bestFor="Content management, IoT, rapidly evolving schemas",
            ),
            TechOption(
                name="PlanetScale",
                description="Serverless MySQL platform with branching workflows.",
                pros=["Git-like branching", "Serverless scaling", "Non-blocking schema changes", "MySQL compatible"],
                cons=["No foreign keys", "MySQL only", "Cost at scale", "Limited regions"],
                credentials=["DATABASE_URL"],
                libraries=["@planetscale/database", "prisma"],
                bestFor="High-traffic apps, teams wanting DB branching, MySQL shops",
            ),
        ],
    ),
    KBCategory(
        name="Authentication",
        icon="🔐",
        options=[
            TechOption(
                name="Supabase Auth",
                description="Built-in auth with email, OAuth, and magic links.",
                pros=["Integrated with DB", "Row-level security", "Multiple providers", "Free tier"],
                cons=["Tied to Supabase", "Limited customization", "Email templates basic"],
                credentials=["SUPABASE_URL", "SUPABASE_ANON_KEY"],
                libraries=["@supabase/supabase-js"],
                bestFor="Supabase projects, quick auth setup, RLS-based security",
            ),
            TechOption(
                name="Clerk",
                description="Drop-in auth with pre-built UI components.",
                pros=["Beautiful pre-built UI", "Easy integration", "Multi-factor auth", "Organization support"],
                cons=["Pricing at scale", "Vendor lock-in", "Limited free tier"],
                credentials=["CLERK_PUBLISHABLE_KEY", "CLERK_SECRET_KEY"],
                libraries=["@clerk/nextjs", "@clerk/clerk-react"],
                bestFor="SaaS products, teams wanting quick beautiful auth",
            ),
            TechOption(
                name="NextAuth.js",
                description="Flexible open-source auth for Next.js.",
                pros=["Open source", "Many providers", "Database adapters", "Full control"],
                cons=["Next.js only", "Complex config", "Breaking changes between versions"],
                credentials=["NEXTAUTH_SECRET", "NEXTAUTH_URL"],
                libraries=["next-auth"],
                bestFor="Next.js projects needing custom auth flows",
            ),
        ],
    ),
    KBCategory(
        name="Payments",
        icon="💳",
        options=[
            TechOption(
                name="Stripe",
                description="Industry-standard payment processing platform.",
                pros=["Excellent docs", "Subscription support", "Global payments", "Webhooks"],
                cons=["Complex API", "Fees add up", "Disputes handling", "Learning curve"],
                credentials=["STRIPE_SECRET_KEY", "STRIPE_PUBLISHABLE_KEY", "STRIPE_WEBHOOK_SECRET"],
                libraries=["stripe", "@stripe/stripe-js", "@stripe/react-stripe-js"],
                bestFor="SaaS subscriptions, marketplaces, e-commerce",
            ),
            TechOption(
                name="Lemon Squeezy",
                description="Merchant of record for digital products.",
                pros=["Handles taxes/VAT", "Simple API", "Built-in checkout", "Digital product focus"],
                cons=["Higher fees", "Less customizable", "Smaller ecosystem", "Limited regions"],
                credentials=["LEMONSQUEEZY_API_KEY", "LEMONSQUEEZY_WEBHOOK_SECRET"],
                libraries=["@lemonsqueezy/lemonsqueezy.js"],
                bestFor="Digital products, indie hackers, global tax compliance",
            ),
        ],
    ),
    KBCategory(
        name="Deployment",
        icon="🚀",
        options=[
            TechOption(
                name="Vercel",
                description="Optimized platform for frontend frameworks.",
                pros=["Zero-config deploys", "Edge network", "Preview deployments", "Great DX"],
                cons=["Expensive at scale", "Vendor lock-in", "Cold starts", "Limited compute"],
                credentials=["VERCEL_TOKEN"],
                libraries=["vercel"],
                bestFor="Next.js apps, JAMstack sites, frontend-heavy projects",
            ),
            TechOption(
                name="Railway",
                description="Simple cloud platform for full-stack apps.",
                pros=["One-click deploy", "Built-in databases", "Fair pricing", "Great logs"],
                cons=["Smaller community", "Limited regions", "No edge functions"],
                credentials=["RAILWAY_TOKEN"],
                libraries=[],
                bestFor="Full-stack apps, backend services, side projects",
            ),
            TechOption(
                name="Docker + Fly.io",
                description="Container-based deployment on edge infrastructure.",
                pros=["Run anywhere", "Edge deployment", "Persistent volumes", "Low latency"],
                cons=["Docker knowledge needed", "Config complexity", "Debugging harder"],
                credentials=["FLY_API_TOKEN"],
                libraries=[],
                bestFor="Custom runtimes, edge computing, global low-latency apps",
            ),
        ],
    ),
]


def list_categories() -> list[KBCategory]:
    return KNOWLEDGE_BASE


def get_category(name: str) -> KBCategory | None:
    target = name.strip().lower()
    for category in KNOWLEDGE_BASE:
        if category.name.lower() == target:
            return category
    return None
