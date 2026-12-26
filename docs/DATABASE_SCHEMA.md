# PostgreSQL revision 001

All 14 tables have UUID primary keys and timezone-aware creation timestamps. Foreign keys restrict deletion. Use alembic upgrade head and alembic check from the repository root. The initial downgrade drops all application tables and belongs only in an empty disposable test environment.

| Table | Ownership and constraints |
|---|---|
| profiles | Unique external UUID subject, no password |
| workspaces | Personal or business name and kind |
| members | Unique workspace and profile pair with constrained role |
| projects | Indexed workspace, name and archive timestamp |
| uploads | Project, unique private key, SHA-256, bytes, MIME and dimensions |
| versions | Project and source, source digest, engine revision and immutable API configuration JSON |
| jobs | Workspace, version, state and progress checks, quality, machine, attempt number, stage, updated and indexed dispatch deadline |
| attempts | Unique job and number, start, end and error |
| events | Job, number, state, stage, progress, interval and error |
| artifacts | Unique storage key and unique name per attempt, version, validated metadata, engine, bytes and digest |
| exports | Job and requesting profile |
| summaries | Unique attempt and JSON diagnostic report |
| idempotency | Unique workspace, operation and key plus request digest and original job |
| audit | Workspace, actor, resource UUID and mutation action |

Binary data remains in the object store. Membership, matching project/source and version immutability are enforced in the application. Direct privileged SQL can bypass those application rules. Keep the database off public schemas and restrict credentials. No PostgreSQL row-level security has been tested. See AUTHORIZATION_POLICY.md and DATA_RETENTION_POLICY.md.

Revision 004 adds `jobs.large`, `jobs.sent` and `attempts.queued_ms` for scheduling. Revision 002 adds indexes for workspace history and job dispatch. Revision 003 adds `versions.parent_id` and `versions.change` (where a version comes from) and one table:

| Table | Ownership and constraints |
|---|---|
| approvals | Version, job and deciding profile, SHA-256 of the approved stitches, yes or no. Rows are only added |
