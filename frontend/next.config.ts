import type { NextConfig } from "next";

const apiUrl = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  // Enable React Strict Mode for better development warnings
  reactStrictMode: true,

  // Output standalone build for Docker deployment (use default Next.js output on Vercel)
  ...(process.env.VERCEL ? {} : { output: "standalone" }),

  // Expose environment variables to the browser
  env: {
    NEXT_PUBLIC_API_URL: apiUrl,
  },

  // Image optimization
  images: {
    domains: [],
  },

  // HTTP Security Headers
  async headers() {
    return [
      {
        source: "/(.*)",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          {
            key: "Permissions-Policy",
            value: "camera=(), microphone=(), geolocation=()",
          },
          {
            key: "Content-Security-Policy",
            value: [
              "default-src 'self'",
              "script-src 'self' 'unsafe-inline' 'unsafe-eval'",
              "style-src 'self' 'unsafe-inline'",
              "img-src 'self' data: blob:",
              "font-src 'self' data:",
              `connect-src 'self' ${apiUrl} https://*.onrender.com http://localhost:8000 http://127.0.0.1:8000`,
              "frame-ancestors 'none'",
              "base-uri 'self'",
              "form-action 'self'",
            ].join("; "),
          },
        ],
      },
    ];
  },
};

export default nextConfig;
