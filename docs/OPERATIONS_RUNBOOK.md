# Operator runbook

In the API environment run the following private checks.

```bash
curl -fsS http://127.0.0.1:8000/health
curl -fsS http://127.0.0.1:8000/ready
celery -A stitchai_api.worker:app inspect ping --timeout 4
python -m stitchai_api.operations
python -m stitchai_api.maintenance
alembic current
```

Readiness requires migrated jobs, Redis and a live dispatcher heartbeat. Check the worker independently. The operations CLI reports current UTC hour request totals, mean latency, errors, storage errors, broker depth, durable state counts, terminal success and failure fractions, retry share, average ended attempt duration, rejection groups and the latest worker child peak RSS in KiB. DB counters cover retained rows. Unavailable Redis can drop telemetry. No public metrics endpoint is added.

Correlate the returned request ID and structured worker job, attempt, stage, duration and error fields. Keep sensitive logs private. For a queue stall check worker heartbeat, active cap, dispatcher heartbeat, Redis reachability and database locks. Restore the failed service. Reconciliation redispatches leased jobs and fences old attempts. Do not manually set final state. One automatic retry and an eligible manual retry allow at most three attempts. Investigate repeated failure before requesting more work. For storage errors verify the bucket, access policy and checksums. Never hand-publish a machine file.

For a suspected disclosure, close gateway access, preserve redacted audit evidence, revoke credentials, rotate affected keys, invalidate sessions and verify two-workspace isolation before reopening. Use BACKUP_AND_RECOVERY.md if records or objects are inconsistent.
