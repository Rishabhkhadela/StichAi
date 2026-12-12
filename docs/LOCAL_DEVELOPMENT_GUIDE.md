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
