# Deployment checklist

Compose is a single-host development configuration. See LOCAL_DEVELOPMENT_GUIDE.md. For staging, use TLS and credentialed private PostgreSQL and Redis, a private bucket and asymmetric Supabase Auth. Set STITCHAI_ENV=production and inject values through a secret manager. Keep services unreachable from the Internet except the protected API gateway. Rotate credentials and test a backup restore.

Build the non-root image, review dependency distributions and vulnerabilities, take a database backup, run alembic upgrade head once and check alembic current. Never run the destructive initial downgrade on retained data. Start the dispatcher and bounded Linux workers before accepting traffic. Give API and worker identical engine packages and limits. Use one BLAS thread per child, memory quotas and controlled worker replacement. Stop intake and drain active attempts before engine changes. Roll back with a compatible image and an approved database recovery plan.

Monitor /health, /ready, celery -A stitchai_api.worker:app inspect ping, the maintenance counters and stale oldest jobs. Readiness checks PostgreSQL, Redis and dispatcher, not actual task consumption. Check processing and publication duration via job results. Review failed-attempt events, queue depth and storage orphan counts. No hosted deployment or image publishing is automated. CI uses disposable credentials. Validate Docker, real hosted authentication, download policy, backup recovery, large images and physical output independently.

## Phase 12 Studio

Build apps/web/Dockerfile from the repository root. Compose sets the internal origin to http://api:8000 and binds web to loopback port 3000. Supply only the public project URL and publishable key as browser build arguments. Keep service keys exclusively on the backend. Validate TLS, callback allowlists, authenticated storage, restrictive CSP, backup recovery and container startup before external access. No public deployment has been performed.

## Phase 12.1

Use PRIVATE_STAGING_GUIDE.md only after approval. The local compose.yaml uses development mode. Never overlay the production file on that stack. Follow RELEASE_CHECKLIST.md and BACKUP_AND_RECOVERY.md.
