/** @type {import('next').NextConfig} */
const nextConfig = {
  outputFileTracingRoot: __dirname,
  webpack: (config) => {
    config.resolve.alias = {
      ...config.resolve.alias,
      sharp$: false,
      "onnxruntime-node$": false,
    };
    return config;
  },
  async rewrites() {
    const backend = process.env.NEXT_PUBLIC_BACKEND_URL || "http://localhost:8000";
    return [
      {
        source: "/api/recommend/stream",
        destination: `${backend}/api/recommend/stream`,
      },
      {
        source: "/api/feedback",
        destination: `${backend}/api/feedback`,
      },
      {
        source: "/api/recommend",
        destination: `${backend}/api/recommend`,
      },
      {
        source: "/api/status",
        destination: `${backend}/api/status`,
      },
      {
        source: "/health",
        destination: `${backend}/health`,
      },
    ];
  },
};

module.exports = nextConfig;
