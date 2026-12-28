# Configuration inventory

Backend names in the following table use the STITCHAI_ prefix. The canonical numeric bounds and defaults are in services/api/stitchai_api/config.py. The browser receives only the two NEXT_PUBLIC settings. Values come from environment injection. Compose uses its local .env and the separate staging configuration uses .env.staging.

| Class | Names | Handling |
| --- | --- | --- |
| Private backend | ENV, HOST, PORT, ROOT | Explicit environment, local filesystem root outside source. Uvicorn CLI controls binding. |
| Database credentials | DATABASE_URL, REDIS_URL | Secrets. Production requires credentialed postgresql+psycopg with sslmode=verify-full and rediss with ssl_cert_reqs=required. Mount a trusted CA if needed. |
| Authentication | ISSUER, AUDIENCE, JWKS, ORIGINS | Match the provider issuer, HTTPS discovery URL and explicit browser origins. Same-origin Studio needs no browser CORS list. |
| Storage credentials | PROVIDER, ENDPOINT, BUCKET, SERVICE_KEY | Private bucket and server-only secret. No public URL generation. |
| Operational inputs | MAX_UPLOAD_BYTES, MAX_SIDE, MAX_PIXELS, UPLOAD_SLOTS, REGIONS, EDGES, VERTICES | File, decoded geometry and concurrency ceilings. Browser relay caps uploads at 10 MiB. |
| Operational outputs | STITCHES, RECORDS, EVENTS, PREVIEW, ARTIFACT_BYTES, TEMP_BYTES | Bound movement, raster and output size. DOWNLOAD_EXPIRY remains reserved. Downloads require live authorization. |
| Scheduling | QUEUE, CONCURRENCY, TIMEOUT, ACTIVE, QUEUED, SERVICE_ACTIVE, SERVICE_QUEUED, LARGE_ACTIVE, WORKER_MEMORY_KIB, MEMORY_BUDGET_MIB | Match API, dispatcher and worker. Use separate queues per release boundary. |
| Kept readings | READINGS, READINGS_DAYS, READINGS_MIB | Optional private folder of the worker, so that a changed version of the same artwork need not be read again. Kept 1 day (1 to 30) and 512 MiB (16 to 65536) at most, separated by workspace. Without READINGS nothing is kept. |
| Monitoring and admission | LOG_LEVEL, REQUESTS_PER_MINUTE, READS_PER_MINUTE, INGRESS_PER_MINUTE | Default 60 mutations per subject across replicas, 600 reads per subject per process and 2400 incoming requests per peer per process. |
| Machine tests | EXPERIMENTAL | Off by default. On, versions may ask for a test package for one unconfirmed machine profile. Leave it off for customers. |
| Test only | CHROMIUM | Optional isolated browser binary. |

Other variables have no STITCHAI_ prefix. NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY are public build settings. API_ORIGIN is a fixed internal server origin. POSTGRES_PASSWORD initializes local Compose. NEXT_TELEMETRY_DISABLED, NODE_ENV, NODE_OPTIONS, PYTHONUNBUFFERED, PYTHONDONTWRITEBYTECODE, OPENBLAS_NUM_THREADS, OMP_NUM_THREADS and MKL_NUM_THREADS control process behavior. STUDIO_BROWSER_TEST, STUDIO_RECOVERY_SUBJECT and STUDIO_PERF belong exclusively to disposable tests. PGHOST, PGPORT, PGUSER and PGDATABASE are scoped to the local restore drill.

Production rejects the test issuer, missing credentials, mismatched provider configuration and weak TLS modes. A deployment still needs real certificate, permission and endpoint tests. Keep secrets in a controlled secret store, rotate on exposure and rebuild browser assets after changing public settings.
