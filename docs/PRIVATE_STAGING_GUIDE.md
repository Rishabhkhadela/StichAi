# Private staging design

No deployment is active. Prefer one private Linux host behind a VPN or identity-aware HTTPS gateway with an explicit tester allowlist. An alternative is a managed private container service with the same five processes. Use private, verified TLS PostgreSQL and Redis, asymmetric Supabase identity and a private object bucket. Avoid public database schemas. Place only the loopback web listener behind the gateway. Limit outbound access to required providers. Ports 5432, 6379 and 8000 remain unexposed in the staging file.

A planning estimate for a single concurrent job is 2–4 vCPU, 4–8 GiB RAM and 20 GiB local space plus separately sized storage, backup capacity and build headroom. Validate capacity with representative workload measurements. No infrastructure was purchased.

After authorization, copy infrastructure/staging.env.example to .env.staging outside source control or supply it from a secret manager. Inject credentialed PostgreSQL and Redis URLs, trust roots, provider origin, issuer, JWKS, secret and public keys. Configure HTTPS gateway authentication first. Validate the web project origin matches the server. Use the standalone file independently of local Compose.

```bash
docker compose --env-file .env.staging -f compose.staging.yaml config --quiet
docker compose --env-file .env.staging -f compose.staging.yaml build
docker compose --env-file .env.staging -f compose.staging.yaml up -d --wait
docker compose --env-file .env.staging -f compose.staging.yaml ps
docker compose --env-file .env.staging -f compose.staging.yaml exec api python -m stitchai_api.operations
```

These are unexecuted operator instructions. Require an authenticated two-user smoke test, a clean logo download with native regeneration, a trim rejection, mobile inspection, a worker restart and a rollback rehearsal. Stop at any failed boundary. See SUPABASE_SETUP_GUIDE.md and RELEASE_CHECKLIST.md. There is no verified staging URL.
