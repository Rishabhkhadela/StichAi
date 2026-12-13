# Optional hosted mode

Skip this entire page for the local launcher. For the existing hosted stack use [the provider guide](SUPABASE_SETUP_GUIDE.md), [the environment inventory](ENVIRONMENT_CONFIGURATION.md) and [the release checklist](RELEASE_CHECKLIST.md). No credentials are needed in chat.

1. In an authorized test project configure confirmation, redirects, an asymmetric signing key and a private bucket. Block direct user and anonymous bucket reads. Keep email and reset URLs restricted to the authorized Studio origin.
2. The web build receives NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY. Set API_ORIGIN server-side. Never assign a privileged value to a public variable.
3. Set STITCHAI_ENV, STITCHAI_ISSUER (ending in /auth/v1), STITCHAI_AUDIENCE, STITCHAI_JWKS, STITCHAI_PROVIDER=supabase, STITCHAI_ENDPOINT, STITCHAI_BUCKET, STITCHAI_SERVICE_KEY and STITCHAI_ORIGINS privately. Set STITCHAI_DATABASE_URL and STITCHAI_REDIS_URL with the existing production TLS requirements. Configure the matching worker queue, limits and root. Keep secrets outside Git.
4. Run migrations, start the existing API and workers, and build Studio. Verify two independent accounts, email confirmation, refresh, recovery, wrong-tenant denial, denied direct object reads and authorized downloads. Use private staging only after approval.

Live hosted checks remain blocked. Disposable test credentials and local mode cannot establish provider behavior.
