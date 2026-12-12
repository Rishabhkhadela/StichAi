# Phase 11 implementation order

Start from clean 1303a22 and compare the 1,458 historical hashes after testing.
1. Freeze direct dependencies, configure limits and migrate a disposable PostgreSQL instance.
2. Adapt the Phase 7 region planner, Phase 9 strict export and Phase 10 viewer behind a worker-only pipeline. Preserve all regions and gate DST on the whole design.
3. Implement private storage, JWKS verification, role checks and immutable version APIs.
4. Use the queued database row for durable dispatch. Fence attempts, stage objects privately and commit metadata atomically.
5. Exercise actual broker delivery, tenancy, corruption, cancellation, failures and measured load. Package local results without pushing.

Direct backend license review before installation: FastAPI, Pydantic/settings, SQLAlchemy, Alembic, PyJWT and redis-py use MIT, Celery and Uvicorn BSD, HTTPX BSD, psycopg LGPL, cryptography Apache/BSD. Test-only server binaries will stay outside the distribution.
