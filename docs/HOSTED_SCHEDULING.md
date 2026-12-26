# How the hosted service shares a computer

Added on 2026-12-26. The rules are in `services/api/stitchai_api/capacity.py`, their use in `jobs.py`, `worker.py` and `main.py`. They came on top of what JOB_PROCESSING_SPECIFICATION.md describes: states, idempotency, attempts, cancellation and cleanup. Nothing here is deployed.

## The settings

All names carry the prefix `STITCHAI_`. API, dispatcher and workers need the same values.

| Setting | Default | Meaning |
|---|---|---|
| `CONCURRENCY` | 1 | Jobs that one worker container is asked to run at once |
| `WORKER_MEMORY_KIB` | 786432 | Memory planned for one job, 768 MB |
| `MEMORY_BUDGET_MIB` | not set | Memory for all jobs of one worker container |
| `ACTIVE` | 2 | Jobs of one workspace that run at once |
| `QUEUED` | 12 | Jobs of one person that wait |
| `SERVICE_ACTIVE` | not set | Jobs of everyone that run at once. Set it to the sum over all workers |
| `SERVICE_QUEUED` | 100 | Jobs of everyone that wait, 500 at most |
| `LARGE_ACTIVE` | 1 | Large jobs of everyone that run at once |
| `TIMEOUT` | 180 | Seconds that one attempt may run |

A setting that is not wanted must be absent. An empty value such as `STITCHAI_SERVICE_ACTIVE=` stops the program at the start.

## Memory and processors

A worker starts as many jobs at once as `CONCURRENCY` says, but never more than fit:

* **Memory.** The budget divided by the memory of one job. Without a budget, the limit of the container counts, less 256 MB for the rest. Without such a limit, the memory of the computer counts.
* **Processors.** The number the container may use.

At least one job is always possible. With the 2 GB of `compose.staging.yaml`, two jobs fit. The worker writes both numbers to its log at the start, as `configured` and `allowed`.

`WORKER_MEMORY_KIB` replaces a worker process after a job that used more. It does not stop a job in the middle. Only the memory limit of the container does that.

## Large jobs

A job is large if it reads objects, also through `auto`, **and** the picture file has more than 40 KB inside the crop. File size times the share of the crop decides, so the answer costs nothing and is always the same. One large job runs at a time by default. Smaller ones may pass it.

**This rule is weak.** It comes from 20 pictures at 100 mm:

* The three pictures at or below 40 KB took at most 45 s and 340 MB.
* Above it, times went from 27 to 155 s, and memory up to 783 MB. File size hardly orders them, with a rank correlation of 0.25.
* The number of pixels and the proportions said nothing. Edges in a small copy of the picture did a little better, 0.37, but would need the picture again.
* One picture was measured at three sizes. It took 137 s at 50 mm, 79 s at 100 mm and 102 s at 150 mm, so the size in mm is not used.

So `large` is a careful guess. It keeps two possibly heavy jobs apart. It does not predict a time, and nobody should show it to a customer as one.

## Whose turn it is

The dispatcher asks every half second which waiting jobs may start. Whoever has the fewest jobs under way comes first, then the oldest job. A job that was handed over holds its place for 10 seconds, or until it starts.

A person is the first owner of a workspace. Several workspaces of one owner share the places in the queue and the running jobs. Before, each workspace had its own 12, and one person could make any number of them.

One lock in PostgreSQL covers the choice and the start. So several dispatchers together hand over no more than allowed, and a late copy in the broker starts no second large job.

## When it is full

| Code | Status | Meaning |
|---|---|---|
| `QUEUE_FULL` | 429 | This person has as many waiting jobs as allowed |
| `SERVICE_BUSY` | 503 | The whole service has as many waiting jobs as allowed |

Both carry `Retry-After: 60`. A repeated request with the same idempotency key is not refused. It finds the job that waits already. Requests in the same moment from different workspaces can exceed `SERVICE_QUEUED` by a few.

## What is repeated

| Cause | Repeated by itself | By a person |
|---|---|---|
| Storage did not answer | once | yes |
| The worker was lost | once, as a large job | yes |
| Out of time, small job | once, as a large job | yes |
| Out of time, large job | **no** | yes |
| Out of memory inside the program | **no**, `RESOURCE_LIMIT_EXCEEDED` | no |
| Other errors | no | no |

Three attempts are the most in every case. If the system itself kills a process for lack of memory, the program sees a lost worker.

## Waiting and running

The two times are kept apart, and **the 180 seconds count running only**.

* `queued_ms` in the results of a job, and on every attempt in the database, is the time from entering the queue to the start. The short pause before a repeat belongs to it.
* `duration_ms` in the results is the time of the run.
* `python -m stitchai_api.operations` shows `mean_queued_s`, `longest_queued_s`, `oldest_waiting_s`, `active_large` and, for runs, `mean_ended_attempt_s`. It shows no person and no workspace.

Before, handing a job over again reset the only time that was noted, so long waits looked short.

## The database

Migration `004` adds `large` and `sent` to jobs, and `queued_ms` to attempts. On a private PostgreSQL 17, it was applied, taken back and applied again with rows in the tables. The structure after taking it back equals `003`, and no row was lost. Taking it back loses the waiting times and both marks. A row without the new fields, as the former program writes it, is accepted.

## What was tested, and what was not

Tested on Windows, with a private PostgreSQL and Redis: the rules above, two dispatchers at once, full queues, late copies, lost workers, cancellation, and the 74 hosted tests from before.

**Not verified:**

* Real memory and processor limits of a Linux container. The reading of the two system files is tested only with files made for the test.
* The hard time limit, and the replacement of a worker process that used too much memory. Windows has no worker processes of that kind.
* Two real large jobs beside small ones under load, and several worker containers.
* The 40 KB on other pictures, other computers or real customer artwork.
* The former program itself running on the new tables. Only one of its rows was tried.
