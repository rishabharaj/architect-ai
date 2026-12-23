/** @type {import('next').NextConfig} */
const explicitBackendUrl = (
  process.env.BACKEND_URL ||
  process.env.NEXT_PUBLIC_BACKEND_URL ||
  ""
).replace(/\/$/, "");

const isVercel = Boolean(process.env.VERCEL);

const nextConfig = {
  reactStrictMode: true,
  output: undefined,
  async rewrites() {
    // On Vercel without an external BACKEND_URL, vercel.json routes /api/* to api/index.py.
    if (isVercel && !explicitBackendUrl) {
      return [];
    }
    const backendUrl = explicitBackendUrl || "http://127.0.0.1:8000";
    return [
      {
        source: "/api/:path*",
        destination: `${backendUrl}/api/:path*`,
      },
      {
        source: "/health",
        destination: `${backendUrl}/health`,
      },
    ];
  },
};

module.exports = nextConfig;
