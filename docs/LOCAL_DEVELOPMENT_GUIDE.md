# Local development

Use a disposable database and bucket for experiments. A Supabase project with asymmetric access tokens supplies identity. There is no guest login. Do not share the server key or put it in browser code.

## Windows with Docker Desktop

Use Linux containers. In PowerShell open the extracted project root containing compose.yaml. Do not extract over an existing checkout with unsaved changes.

```powershell
Copy-Item .env.example .env -ErrorAction Stop
notepad .env
docker compose config --quiet
docker compose up --build -d
docker compose ps
Invoke-RestMethod http://127.0.0.1:8000/ready
Start-Process http://127.0.0.1:8000/docs
```

Set POSTGRES_PASSWORD to a fresh random alphanumeric value. Replace YOUR_PROJECT in both identity URLs and check the audience. The Compose file supplies internal database and broker URLs. Keep the private storage root on the named volume. These Windows instructions are unverified. Native Windows prefork workers are outside the tested configuration.

## Linux

```bash
cp -n .env.example .env
# Edit .env as described above
docker compose up --build -d
docker compose logs --tail=40 migrate api dispatcher worker
curl -fsS http://127.0.0.1:8000/ready
docker compose down
```

The migration service upgrades before the app starts. Stopping preserves named volumes. On limited laptops leave STITCHAI_CONCURRENCY=1, set STITCHAI_ACTIVE=1 and use 256 px previews. No web development server is needed. Stop Compose when finished.

## Python without Docker

Install PostgreSQL 16 and Redis on a private interface. Create the empty stitch database owned by the development role. Export STITCHAI_DATABASE_URL (postgresql+psycopg), STITCHAI_REDIS_URL, STITCHAI_ROOT (a writable absolute directory outside the checkout), STITCHAI_ISSUER and STITCHAI_JWKS into each shell. Native processes read environment variables directly. Compose reads .env.

```bash
python3.12 -m venv .venv
. .venv/bin/activate
pip install -e ./packages/embroidery-engine -e ./packages/shared-schemas -e ./services/api pytest==8.4.2 psutil==7.2.2
alembic upgrade head
alembic check
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
# Run each service in its own terminal using the same environment
uvicorn stitchai_api.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers --no-access-log
python -m stitchai_api.worker
celery -A stitchai_api.worker:app worker -l WARNING --without-gossip --without-mingle
```

Use the host and port parameters on Uvicorn for overrides. See API_SPECIFICATION.md for requests. To run tests, stop the services, select a separate empty test database, private test directory and Redis instance, set STITCHAI_ENV=test and STITCHAI_PROVIDER=local, then run the commands in TESTING_STRATEGY.md. The tests start their own worker. Never point the harness at shared storage or a live broker.

## Phase 12 browser

The Compose setup above now includes web. Set NEXT_PUBLIC_SUPABASE_URL to the project root URL and NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY to its public key in the root .env before building. Configure the same project's issuer and JWKS on the backend. Allow the trusted application origin and auth callback in Supabase. Never put the service role key in apps/web. Open http://127.0.0.1:3000 after the services are healthy. These Compose and Windows steps remain unverified.

For a native frontend against the running local API, install Node 24 and run from the extracted project root. Use a free port 3000. The web example points API_ORIGIN at http://127.0.0.1:8000. Edit the two public values in apps/web/.env.local.

```bash
cd apps/web
cp -n .env.example .env.local
# Edit .env.local before starting
npm ci
npm run dev
```

```powershell
Set-Location .\apps\web
Copy-Item .env.example .env.local -ErrorAction Stop
notepad .env.local
npm ci
npm run dev
```

For lighter routine use, stop the development server and run npm run build once followed by npm start. Keep one worker, use a 256 px preview and close other tabs. Do not run the browser suite on your live database. See FRONTEND_TESTING_GUIDE.md for the separate local identity test.

## Phase 12.1

Use WINDOWS_SETUP_GUIDE.md and LOW_RESOURCE_DEVELOPMENT.md for the new default laptop profile. The current backend requires Pillow 13 and a patched PyJWT. From a new Python 3.12 environment use python -m pip install -r services/api/runtime.lock ./services/api ./packages/embroidery-engine ./packages/shared-schemas pytest psutil. See ENVIRONMENT_CONFIGURATION.md.

## Phase 12.3

The [single-user setup](DOCKER_FREE_SETUP.md) runs without hosted services. Use a fresh workspace for this option.
