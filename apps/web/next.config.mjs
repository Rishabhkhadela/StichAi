const origin = process.env.API_ORIGIN || "http://127.0.0.1:8000";
export default {
  poweredByHeader: false,
  devIndicators: false,
  experimental: { cpus: 2 },
  async rewrites() {
    return [
      { source: "/api/v1/:path*", destination: origin + "/api/v1/:path*" },
    ];
  },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          {
            key: "Content-Security-Policy",
            value:
              "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; img-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline' " +
              (process.env.NODE_ENV === "development" ? "'unsafe-eval'" : "") +
              "; connect-src 'self' " +
              (process.env.NEXT_PUBLIC_SUPABASE_URL || "") +
              (process.env.NODE_ENV === "development" ? " ws:" : ""),
          },
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "no-referrer" },
          { key: "X-Frame-Options", value: "DENY" },
        ],
      },
    ];
  },
};
