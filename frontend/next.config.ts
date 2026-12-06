import type { NextConfig } from "next";

// Il browser parla solo con Next; Next inoltra /api al backend FastAPI.
// In Docker IIP_API_URL e' http://api:8000, in sviluppo http://127.0.0.1:8000.
const api = process.env.IIP_API_URL ?? "http://127.0.0.1:8000";

const config: NextConfig = {
  output: "standalone",
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${api}/api/:path*` }];
  },
};

export default config;
