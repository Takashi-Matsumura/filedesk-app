import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "standalone",
  poweredByHeader: false,
  images: { unoptimized: true, maximumDiskCacheSize: 0 }, // 画像の変換は使わないので、窓口（/_next/image）を閉じ、読み取り専用の場所に置き場を作らせない
  experimental: {
    agentFeedback: true,
  },
  // cacheComponents は使わない。proxy.ts の nonce 付き CSP と併用できず、画面も人ごとに違うため
  headers: async () => [
    {
      source: "/:path*",
      headers: [
        { key: "X-Content-Type-Options", value: "nosniff" },
        { key: "X-Frame-Options", value: "DENY" },
        { key: "Referrer-Policy", value: "no-referrer" },
      ],
    },
  ],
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
