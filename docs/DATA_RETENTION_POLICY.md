# Retention

DELETE archives the project and immediately removes API access. Active jobs block archival. Sources, immutable designs, successful artifacts, events, failed attempts, audit rows and idempotency records remain until an operator-approved purge. Foreign keys restrict parent removal. Account removal, workspace purge, backup expiry and legal holds require a separate policy and implementation.

Run python -m stitchai_api.maintenance for counts and a local dry run. Add --apply only after reviewing the count. The command considers recognized local source and attempt keys older than 24 hours, skips active jobs and linked objects, and leaves unrelated files alone. Normal exceptions also trigger best-effort deletion of staged artifacts. Hosted orphan cleanup currently requires a private inventory compared to database references and active attempts. Never purge a bucket by age alone. No compliance claim is made.
