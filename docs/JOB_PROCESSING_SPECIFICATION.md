# Jobs and recovery

CREATED enters QUEUED in the creation transaction. QUEUED can enter RUNNING or CANCELLED. RUNNING can enter SUCCEEDED, FAILED or CANCEL_REQUESTED. A cancellation request leads to CANCELLED. Only eligible FAILED jobs return to QUEUED. A fresh attempt starts its own progress sequence. Events contain the transition timestamp and elapsed milliseconds since the prior update. Read them in creation order. A succeeded job can still have REVIEW, UNSUPPORTED or INVALID quality. Physical approval stays UNVERIFIED. An unassessed job retains PENDING quality. Machine state progresses from NOT_REQUESTED or PENDING to EXPORTED or REJECTED when requested. Eligibility and publishing occur in one successful transaction with no externally observable ELIGIBLE interval.

Idempotency keys are unique within workspace and operation. Same-body replays return the original job, including after completion. Different content gives 409. Project and workspace row locks serialize submissions and enforce the default 12 waiting jobs and two running jobs. Both count per person, that is over all workspaces of one owner, and 100 jobs may wait in the whole service. See [HOSTED_SCHEDULING.md](HOSTED_SCHEDULING.md). One worker process is the default. Automatic retries may temporarily return a running job to a full waiting queue.

The dispatcher scans every half second, leases up to 50 rows, defers saturated workspaces and rechecks unclaimed jobs after ten seconds. It pauses new dispatch when the ready list reaches 100. Delivery is at least once. Attempt number, current state and database locks fence stale or duplicate delivery. No result backend is required. Heartbeat loss is visible via readiness. Check worker availability separately with celery inspect ping.

Cooperative cancellation is checked at stage changes and the final publish lock. A native operation may finish first. Unpublished private objects are cleaned after failure. Soft time limit defaults to 180 seconds and hard to 190 seconds. Another 20 seconds allows recovery before reconciliation. Storage outages, timeouts and lost workers get one automatic retry with two seconds of backoff. A timeout of a job marked as large is not repeated automatically, because the same work needs the same time again. A third attempt needs an authorized explicit retry. Failed attempts keep events and error codes. Deterministic failures require a new diagnosis or changed configuration. Production uses Linux prefork. A worker killed before its exception handler runs leaves private objects for orphan review.

## Object jobs under failure

`tests/test_hosted_object_reliability.py` runs object jobs through the real path: API, PostgreSQL, Redis, dispatcher and Celery worker, with private file storage.

| Event | Result |
|---|---|
| The same request sent twice at once | One job |
| Two tenants at the same time | Equal files for equal artwork, each tenant with its own copies. Every address of the other tenant answers 404 |
| Cancelled while a worker is busy | CANCELLED, and no file stays in storage |
| The worker is killed | A second attempt, WORKER_INTERRUPTED in the history, one set of results with the same native file |
| The time limit | One more attempt for a small job and none for a large one, then FAILED with PROCESSING_TIMEOUT. A manual retry works later |
| Storage fails while publishing | The files already written are removed. The next attempt publishes one full set |
| A stored file is damaged | 409 on download, and no edit or proposal builds on it |
| A request without a valid sign-in | 401 at every address except the two health checks |
| Too many edits, or artwork with thousands of parts | Refused with a clear code |

Three things cannot be shown on Windows, because its worker has no processes of its own: the hard limit of 190 seconds, the memory limit of a worker, and the memory record in the operational summary. Run the same tests on Linux before a private beta. Live identity, storage and gateway checks are in PRIVATE_STAGING_GUIDE.md.
