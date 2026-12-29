# Private staging design

No deployment is active. PRIVATE_LINUX_DEPLOYMENT_CHECKLIST.md describes the finished package and has the steps in order. This page holds the reasons behind it. Prefer one private Linux host behind a VPN or identity-aware HTTPS gateway with an explicit tester allowlist. An alternative is a managed private container service with the same five processes. Use private, verified TLS PostgreSQL and Redis, asymmetric Supabase identity and a private object bucket. Avoid public database schemas. Place only the loopback web listener behind the gateway. Limit outbound access to required providers. Ports 5432, 6379 and 8000 remain unexposed in the staging file.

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

## Release qualification from e35cdcf

Keep staging disabled until the owner authorizes a private test. Local browser and disposable database results cannot establish hosted access control. Evaluate the hosted build separately from the loopback creative workspace. Never expose the loopback server or forward its session URL. Keep generation disabled without an approved private provider, access checks and quotas. Require explicit artwork approval before conversion.

1. Provision the private network and gateway allowlist. Disable public registration. Create two testers with separate workspaces. Set a dedicated release queue and a private bucket with anonymous listing, reading and writing denied. Keep the service key server-side. Verify backup restoration before migration.
2. Inject infrastructure/staging.env.example values through a secret manager. Compose expects a protected .env.staging sibling of compose.staging.yaml for its service env_file. Use a private deployment copy outside the owner's checkout. Never bake secrets into build context or logs. Validate the environment used by both build and runtime. From the source root with the Python dependencies installed, run the offline check first.

~~~bash
export PYTHONPATH="$PWD:$PWD/packages/embroidery-engine/src:$PWD/packages/shared-schemas/src:$PWD/services/api"
python scripts/private_beta_check.py
~~~

3. A nonzero exit blocks deployment. The check rejects disabled production validation, untrusted TLS service settings, identity mismatches, missing private HTTPS origins, public exposure of the service key and shared default queues. It cannot verify live credentials, cloud permissions, gateway policy or backup restoration.
4. Run the private Compose commands above only after authorization. Confirm the API is reachable only from the gateway or web tier. For failed migration, drain the release queue, preserve versioned objects and restore the matching database and service image set.
5. Test anonymous and expired sessions, project switching, cross-tenant object IDs and stale signed URLs. Require authentication failure or denial with no object bytes, thumbnails or metadata disclosure. Exercise upload, version review, conversion, cancellation, previews, strict download and independent decode. Prove that unsupported designs cannot download. Interrupt the worker and later storage. Verify a single published result after retry, attempt fencing and readable failure status. Check retention, deletion, monitoring and rollback. Any missing isolation or unsafe worker outcome blocks invitations.
