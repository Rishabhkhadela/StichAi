# Retention

DELETE archives the project and immediately removes API access. Active jobs block archival. Sources, immutable designs, successful artifacts, events, failed attempts, audit rows and idempotency records remain until an operator-approved purge. Foreign keys restrict parent removal. Account removal, workspace purge, backup expiry and legal holds require a separate policy and implementation.

Run python -m stitchai_api.maintenance for counts and a local dry run. Add --apply only after reviewing the count. The command considers recognized local source and attempt keys older than 24 hours, skips active jobs and linked objects, and leaves unrelated files alone. Normal exceptions also trigger best-effort deletion of staged artifacts. Hosted orphan cleanup currently requires a private inventory compared to database references and active attempts. Never purge a bucket by age alone. No compliance claim is made.

## Kept readings

Added on 2026-12-28. With `STITCHAI_READINGS` set, a worker keeps the finished reading of an artwork, so that a changed version does not read the same picture again. A kept reading holds the objects, their plans and the settings. It does not hold the picture.

| Rule | Value |
|---|---|
| Kept for, hosted | 1 day after it was made, `STITCHAI_READINGS_DAYS` changes it (1 to 30) |
| Kept for, Studio on one computer | 7 days |
| Most space, all workspaces together | 512 MB, then the oldest go first. `STITCHAI_READINGS_MIB` changes it |
| Largest entry | 32 MB packed, 256 MB unpacked |
| Found by | The same workspace, picture, crop, size, settings, engine code and library versions |

These readings are a convenience. They may be deleted at any time, without a backup, and a job then reads the picture again with the same result. They do not belong in a backup. Archiving a project leaves them until they expire. An operator who has to remove a customer's data at once also empties the folder. Without `STITCHAI_READINGS`, nothing is kept.
