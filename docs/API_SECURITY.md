# API security

Configure an HTTPS issuer ending in /auth/v1 and its exact /.well-known/jwks.json endpoint. The audience defaults to authenticated. The service accepts ES256 or RS256 with matching key algorithm and kid, verifies the signature, issuer, audience, issued time, expiration, optional not-before and UUID subject, and requires the authenticated role. Key sets cache for five minutes and refresh for unknown identifiers. Legacy shared-secret JWTs are unsupported. Missing development keys deny authentication. Production settings require explicit trusted identity configuration, private hosted storage and credentialed database and broker URLs.

Use TLS at the boundary, restrict network access, strip untrusted forwarded headers and configure proxy allowlists explicitly. The provided Uvicorn command disables proxy headers and access logs. Set STITCHAI_ORIGINS to an exact JSON array. Cookies are unnecessary. Redis enforces 60 mutations per subject per fixed minute. Put connection, pre-auth rate and request size limits on the reverse proxy as well, including limits on invalid JWT attempts and downloads. Keep Swagger behind administrative access in production.

Raw PNG and JPEG bodies bypass filename parsing. Upload validation checks real decoding and rejects frames, excessive dimensions, malformed signatures and missing terminal markers. JSON commands are capped at 32 KiB. Errors return a stable code and retryable flag. Requests and job transitions log identifiers, timing and state without authorization headers, body or storage URLs. Do not enable SQL or HTTP debug logging with real data. Review secret rotation, token revocation windows and hosted policies separately before launch.

## Phase 12.1

See SECURITY_HARDENING_REPORT.md for per-peer ingress, per-subject reads, upload concurrency, production TLS and admission limits. Administrative OpenAPI is disabled in production. Client error codes stay free of submitted content.


## Phase 12.2

See [Strict machine-grid planning](MACHINE_GRID_PLANNING.md) and [the release audit](PHASE12_2_AUDIT.md). Engine 0.5.0 adds strict grid candidates and traceable diagnostics. Create a new design version to reprocess older artwork. Existing authorization, attempt fencing and physical review requirements remain in force. Training and staging acceptance are pending.
