# Reproducing the browser checks

Use Linux, Node 24, Python 3.12 and the dependencies in LOCAL_DEVELOPMENT_GUIDE.md. Start disposable PostgreSQL 16 and Redis exclusively for these checks. Set STITCHAI_DATABASE_URL, STITCHAI_REDIS_URL and STITCHAI_ROOT in the shell. Use an empty test database and a test directory outside the checkout. Stop existing API, workers and development servers. The harness owns ports 3000 and 8000. Never point it at real storage or a shared broker.

```bash
export STITCHAI_ENV=test STITCHAI_PROVIDER=local OPENBLAS_NUM_THREADS=1
export STITCHAI_ROOT="$(mktemp -d)"
alembic upgrade head
python -m pytest -q
python scripts/openapi12.py
cd apps/web
npm ci
npm run types
git diff --exit-code -- src/contract.ts ../../packages/shared-schemas/openapi.json
npm run check
npm run lint
npm test
npx playwright install --with-deps chromium
export API_ORIGIN=http://127.0.0.1:8000
export NEXT_PUBLIC_SUPABASE_URL=http://127.0.0.1:8000
export NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=local-test-publishable
npm run build
cd ../..
bash scripts/fullstack12.sh
cd apps/web
node e2e/performance.mjs
```

The loopback identity adapter is available only during the test. Use a separate build for hosted login. STITCHAI_CHROMIUM can point at an existing Chromium binary. The storage fault operates only in the harness-created browser directory. A browser route abort injects a connection refusal for recovery testing. All successful responses and downloads come from real services. Playwright uses one sequential workflow sharing synthetic data. Scenario N also runs in the separate renderer benchmark and unit tests.

Browser evidence goes in outputs/phase12. Rerunning replaces those reports and screenshots. The audit and manifest describe the delivered run. Keep failure traces private because they can contain session data. CI checks generated contract drift, types, lint, Vitest, build and Playwright after backend verification. CI does not deploy.

For a fresh full archive including the historical outputs, aggregate after the browser run and renderer benchmark. In apps/web run npm test -- --reporter=json --outputFile=/tmp/studio-unit.json. From the repository root run python scripts/report12.py /tmp/studio-unit.json. This checks the saved historical SHA-256 list and the generated API contract. It does not generate browser evidence on its own.

## Object workflow and Windows

`apps/web/e2e/objects.spec.ts` reads a drawing as objects, accepts one of two offered places, prepares the optimized version, compares three versions and approves the last one. Give a file name to run one workflow: `bash scripts/fullstack12.sh objects.spec.ts`.

On Windows, use Git Bash and private PostgreSQL and Redis on their own ports. Celery has no prefork there, so the worker uses threads and has no hard time limit.

```bash
export STITCHAI_PYTHON="D:/path/to/python.exe" STITCHAI_POOL=threads
export STITCHAI_CHROMIUM="C:/path/to/chrome.exe"
export STITCHAI_ROOT="D:/short/path"   # long paths break private storage on Windows
bash scripts/fullstack12.sh
```
