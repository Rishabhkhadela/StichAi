# Release and rollback

- Record the release SHA, engine version and immutable container digests. Rebuild from runtime.lock and package-lock.json. Recheck advisories, notices, credentials and generated schema drift.
- Verify local tests, browser evidence, pixel parity, protected holes, strict DST rejection and historical hashes. Require green remote CI, actual image builds and container restart tests.
- Confirm private HTTPS access, two hosted identities, JWT rotation and recovery, private storage isolation, operational metrics and alerts.
- Stop new submissions and drain active work before snapshotting. Save a verified matching database and object backup. Never migrate retained data using the disposable downgrade drill.
- Apply reviewed migrations once. Revision 002 adds indexes only, 003 adds design revisions and approvals, and 004 adds three scheduling columns with defaults. Estimate lock duration against actual staging volume. Start matching workers, dispatcher, API and Studio. Verify readiness and an authenticated end-to-end conversion.
- Use a release-specific queue. Match versioned engine, input schemas, worker and dispatcher. Preserve immutable source records. Older engine jobs require a compatible worker. Do not rewrite their version marker.

## Rollback

Close intake. Stop dispatch and gracefully drain or cancel attempts. Restore the prior web and backend images as a set, along with compatible secrets and queue. Index revision 002 can remain for a compatible previous binary. Only use alembic downgrade 001 after an approved compatibility review. If incompatible data was written, restore the paired database and object snapshot and reconcile newer writes separately. Check access, job history, artifact hashes and rejection examples before reopening. Remote rollback remains unverified.
