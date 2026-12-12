const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
const key = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY;
if (url && new URL(url).origin !== url)
  throw Error("Use a Supabase origin without a path or trailing slash");
if (
  key &&
  !key.startsWith("sb_publishable_") &&
  !(key === "local-test-publishable" && url === "http://127.0.0.1:8000")
)
  throw Error("Expected a Supabase publishable key");
export default {
  poweredByHeader: false,
  devIndicators: false,
  experimental: { cpus: 2 },
  images: { unoptimized: true },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "no-referrer" },
          { key: "X-Frame-Options", value: "DENY" },
          {
            key: "Permissions-Policy",
            value: "camera=(), microphone=(), geolocation=()",
          },
        ],
      },
    ];
  },
};
