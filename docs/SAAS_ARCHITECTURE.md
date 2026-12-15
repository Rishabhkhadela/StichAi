# Product boundaries and storage

| Domain | Working implementation | Next hosted step |
| --- | --- | --- |
| Workspace and identities | Local process, local bearer session, one private SQLite root. The existing hosted app has its own authentication, membership, PostgreSQL and private storage. | Bind every creative record, object and queue attempt to workspace membership. |
| Creative projects | Local FastAPI routes under /api/creative and dashboard in apps/local. Briefs store purpose and dimensions independently of machine controls. | PostgreSQL migrations and object references, authenticated tenant APIs and Next.js integration. |
| Generation | Opt-in text adapter, one active request, isolated executable and independent cancellation. | Sandboxed worker pool, quotas and attempt fencing. |
| Artwork and approval | Immutable bytes in SQLite, parent links, hash and source metadata, ordered decisions. | Separate private objects from metadata. Add customer identity, grants and signed decisions. |
| Embroidery | Jobs, STAI, editing records, machine validation and independent decode reuse the existing engine. | Preserve existing tenant controls and introduce approval foreign keys. |
| Simulation and export | Existing viewer, chronological playback, validation report, guarded local files and existing hosted artifact service. | Recheck membership and revision ownership on every download. |
| Usage and subscriptions | No billing integration. | Meter authorized compute and storage only after defining entitlements and cancellation semantics. |

## Local persistence version 1

Opening an existing workspace adds tables with idempotent DDL and records creative_schema version 1. briefs.id owns concepts.owner, decisions.owner and generations.owner. A concept has an immutable id, optional parent, SHA-256, provenance and BLOB. Fresh imports and derivatives insert a review decision in the same SQLite statement through a trigger. A serialized writer lock protects approval checks, source reads and job submission. The host is a single process. Do not run two instances on the same data directory.

A creative embroidery revision uses its concept id as jobs.project. Each independent job has an immutable source hash, config, engine version, output manifest and result. Edit ancestry is in config.parent, retry ancestry in retry_of. Ordinary legacy uploads use a distinct randomly assigned project. Existing job contents and native formats are unchanged. The latest decision for the creative project governs new submissions in that lineage. Prior validated work is retained.

Generation uses queued, running, cancelling, cancelled, failed, completed and interrupted states. Conversion retains its previous queue and failed stage codes, including INTERRUPTED for recovery. Ready, approval, review and eligible export views derive from actual decisions and results. Back up the entire stopped workspace before any upgrade. A restored 12.8 database remains readable by the new code. No reverse migration is attempted.

The local module is never mounted by the hosted server. Hosted authentication and schema contracts are unchanged. There is no anonymous hosted creative endpoint. Local authorization protects loopback HTTP, not a compromised operating system account. Workspace data is private but unencrypted on disk.
