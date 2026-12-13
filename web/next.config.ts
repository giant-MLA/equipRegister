import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // The runner image only needs the standalone server bundle.
  output: "standalone",
  // Auth-scoped, always-fresh data: opt out of the static-by-default cache model.
  cacheComponents: false,
  devIndicators: false,
  // `next dev` otherwise writes an AGENTS.md into web/ on every start.
  agentRules: false,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
