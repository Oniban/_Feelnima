/** @type {import('next').NextConfig} */
const nextConfig = {
  outputFileTracingRoot: __dirname,
  async rewrites() {
    const backend = process.env.NEXT_PUBLIC_BACKEND_URL || "http://localhost:8000";
    return [
      {
        source: "/api/recommend",
        destination: `${backend}/api/recommend`,
      },
    ];
  },
};

module.exports = nextConfig;
