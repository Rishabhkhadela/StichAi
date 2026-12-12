# Supabase staging verification

Use an authorized disposable project with asymmetric signing and two unrelated test accounts. No hosted project was created or accessed in this run. Keep registration invite-only or restrict authorized staging accounts through the gateway and provider. Configure confirmation email, recovery email and exact callback destinations under the approved application origin. Include /auth/callback and /auth/callback?recovery=1. Use http://127.0.0.1:3000 only for the local browser profile. Do not enable arbitrary wildcard redirects.

Set NEXT_PUBLIC_SUPABASE_URL to the HTTPS project origin without a trailing slash. Supply its sb_publishable_ key via NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY. Set STITCHAI_ISSUER to the origin plus /auth/v1 and STITCHAI_JWKS to the issuer plus /.well-known/jwks.json. Audience is authenticated. For private hosted storage set STITCHAI_ENDPOINT to the same project origin, STITCHAI_PROVIDER to supabase and STITCHAI_BUCKET to a dedicated private bucket. Inject the sb_secret_ service credential only into server processes. Production requires the modern secret format. Never place that secret in a browser build argument, issue, test report or repository.

Disable public listing and reads. Grant no browser role direct object access, including authenticated users. Authorize all access through FastAPI and server-controlled object names. Keep application tables outside the exposed provider schema. If using hosted PostgreSQL revoke direct anonymous and authenticated grants and confirm the API schema allowlist with an administrator. Keep the service database role separate from browser roles. No RLS policy was introduced for the private server-only database.

## Hosted acceptance procedure

1. Confirm both accounts separately. Check confirmation return, login, refresh, reload, sign-out, password reset and expired links in distinct browser profiles.
2. Verify real issuer, audience, expiry, asymmetric signature, JWKS discovery and rejection of wrong keys. Coordinate a disposable signing rotation and check behavior across the five-minute cache window.
3. Create unrelated workspaces. Upload synthetic artwork, generate eligible and rejected results, verify hashes and MIME types. Check that swapping resource identifiers denies source, version, scene, history and artifact reads in both directions.
4. Confirm anonymous and native authenticated storage listing and direct object reads are denied. Test cancellation, object-service interruption and a retry. Reconcile published hashes and quarantine orphan candidates before deletion.
5. Record dates, status codes and redacted outcomes only. Verify session revocation after provider logout and the expected lifetime of already-issued JWTs.

Every live step above remains blocked. The local ES256 adapter exercises application behavior independently of these checks.
