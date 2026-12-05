# Database schema

No database is implemented. The local Phase 3 CLI writes debug artifacts to `outputs/phase3/`; these are temporary, ignored by Git, and are not stored in a database or object store.

Proposed future PostgreSQL tables: users; organizations/memberships; projects; assets (key, MIME, size, dimensions, hash, validation); designs; design_revisions (versioned STAI JSON and author); digitization_jobs (state/progress/error/engine settings); exports (format/state/key/report/expiry); usage_events/subscriptions. Tenant foreign keys and row-level security. Large files belong in object storage. Define retention, deletion, and audit rules before launch. Proposal only.
