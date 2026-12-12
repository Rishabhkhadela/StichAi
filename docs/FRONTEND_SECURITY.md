# Studio security boundary

Supabase JS manages PKCE, browser session persistence, token refresh and local sign-out. Limit allowed callback URLs to the trusted Studio origin and /auth/callback, including the recovery query. Do not expose the service role key. A client redirect is a usability feature. FastAPI verifies the signed token and workspace permission on each operation. Owner, admin, member and viewer permissions remain server decisions.

Session changes replace the private React tree. Workspace switches remove previous data queries and remount the workspace. Only the preferred workspace identifier is saved per user in sessionStorage. An ID alone never grants access. The SDK persists its own session. Browser scripts therefore need strong XSS protections. No custom token logs, arbitrary return URLs, public storage links or shared service-worker caches are used.

Render text via React escaping. Preview only PNG/JPEG blobs and release object URLs. Keep HTML simulators and SVG files as downloads. Treat downloaded HTML as executable active content and open only trusted verified copies in isolation. Filenames are restricted to known extensions and simple characters. DST requires a published file and successful execution, supported quality and exported machine status. Unsaved settings disable export. The API independently checks artifact access.

Next sets nosniff, no-referrer, DENY and CSP constraints on frames, connections, sources and embedded objects. The current build permits inline framework scripts and styles. Adopt per-response nonces, test CSP reporting, validate TLS and hosted callbacks, audit dependencies and arrange independent penetration testing before public use. This local exercise is not a full security assessment.

The browser harness requires a disposable test environment and loopback. It generates an ephemeral signing key, test identities and password. Only that process mounts the test issuer and allows local browser preflight. Deployed API routing, verification, CORS and worker behavior remain independent. Never expose the harness to a network.

## Phase 12.1

The current nonce-based page CSP supersedes the Phase 12 inline-script policy. Inline styles are still required for interactive layout. The API relay restricts origins, path grammar, redirects, body size, headers and timeout. See SECURITY_HARDENING_REPORT.md.
