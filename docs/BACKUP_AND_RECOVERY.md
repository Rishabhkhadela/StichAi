# Backup and recovery

Use a consistent point across metadata and private objects. Stop new requests, drain or safely cancel queued and active work, then stop the dispatcher and workers. Record migration head and engine build. Take a PostgreSQL custom-format dump and a matching private storage snapshot with version IDs and SHA-256 inventory. Include original artwork, configurations, immutable versions, validation summaries, charts, previews, native documents, simulations and machine files. Exclude credentials and tokens. Encrypt backups, restrict access and monitor completion. Redis is a delivery layer. PostgreSQL owns outstanding jobs.

On an isolated Linux machine with PostgreSQL 16 client and server tools, redis-server, Python project dependencies, pytest, psutil and free ports 55432, 56379 and 8000, run the following as an unprivileged user.

```bash
python scripts/recovery121.py
```

Use only an isolated runner. The temporary cluster uses local trust on loopback. The drill creates its own database and storage, exercises service faults, stops writers, runs pg_dump -Fc and pg_restore --exit-on-error into a new database and copies objects into a distinct root. It verifies the project, hashes, independent DST decode and native regeneration. Temporary data is removed at exit. See outputs/phase12.1/backup_restore_report.json. No customer data or secrets are shipped.

For a real restore, isolate traffic and restore matching schema, object snapshot and application version. Verify all referenced objects and checksums, memberships, attempts and archive states. Decode exported bytes and regenerate a sample from STAI. Start a clean release-compatible broker, worker and dispatcher. Inspect expired leases and reject stale publications. Restore API and web access only after a two-account smoke test. Keep old snapshots until acceptance.

Data after the last consistent snapshot may be lost. A database-only rewind can leave future objects orphaned. Hosted recovery windows, backups and point-in-time restore were not tested. Define retention with the operator before intake. Archive removes visibility and does not purge data. Inspect local unreferenced files older than 24 hours with python -m stitchai_api.maintenance. Review before using --apply. No automatic hosted deletion is configured.
