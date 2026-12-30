# Checklist for a private Linux host with Supabase

Written on 2026-12-26, renewed on 2026-12-29. **Nothing here was deployed.** Docker is not installed on the computer where this was written. So no image was built and no container was started here. GitHub did both once, see "Rehearse first". The hosted Supabase steps were not run either. What was tested is marked as **tested**, and where.

Do these steps only after the owner has authorized a private test. Tick a line only after you saw the result yourself. Stop at the first line that fails.

## 1. The package

| File | What it does |
|---|---|
| `compose.staging.yaml` | web, API, dispatcher, worker and migration, with hosted services of your choice |
| `compose.private.yaml` | on top of it: PostgreSQL, Redis and an HTTPS gateway on the same host, limits for memory and processors, a closed network, restarts |
| `infrastructure/private/certificates.sh` | an authority of your own and three certificates. It never replaces one |
| `infrastructure/private/Caddyfile` | the entrance: HTTPS only, and only from the address ranges that you name |
| `infrastructure/private/rehearsal.sh` | starts everything once with throwaway values and checks it, then removes it |
| `python -m stitchai_api.backup` | copies stored files with their checksums, and puts them back |

- [ ] **Rehearse first**, on the Linux host with Docker and before any real key is there: `bash infrastructure/private/rehearsal.sh`. It needs no Supabase project. It checks the start, limits, users, refused plain connections, HTTPS, the closed door without a sign-in, a restored dump, a killed worker and a lost Redis. It was only run against a stand-in for Docker (**tested**: a failure of any step stops it). GitHub can run it too, with `.github/workflows/private-stack.yml`. **Its first run there, on 2026-12-30, failed: the worker lacked a package. That is repaired, but no run has passed yet.**
- [ ] **Certificates:** `bash infrastructure/private/certificates.sh YOUR_PRIVATE_HOST`, then move `certs/ca.key` off this host. Testers have to trust `ca.crt`. The rules behind it were **tested** on Windows with PostgreSQL 17 and Memurai: verified connections work for the program, the migrations and the queue. A plain connection, another host name and an unknown authority are refused.
- [ ] **Queue.** `STITCHAI_QUEUE=staging-v040` in the example is refused on purpose. Choose a name for this release.
- [ ] **Leave out** optional settings that you do not need. An empty value stops the start (**tested**).
- [ ] **A hosted database instead?** Use `compose.staging.yaml` alone, with a schema of its own as in step 2. That file sets a limit for the worker only.

In every command below, add `-f compose.private.yaml` after `-f compose.staging.yaml` if you use the whole package.

## 2. Supabase and the services around it

- [ ] A separate project for the test, with asymmetric signing keys. Public registration is off. See SUPABASE_SETUP_GUIDE.md.
- [ ] A private bucket for this release. Reading, writing and listing without the service key are refused.
- [ ] A PostgreSQL database with TLS. If it is the one of the project, make a schema for the application, and keep it out of the list of schemas that the project offers:

  ```sql
  create schema stitchai;
  ```

  Name it in the address, `...?sslmode=verify-full&options=-csearch_path%3Dstitchai`. All 16 tables then lie in that schema and none in `public` (**tested** on a private PostgreSQL 17, together with one whole job).
- [ ] Use the direct connection or the session pooler. The transaction pooler was not tested.
- [ ] A Redis with TLS and a password, reached with `rediss://`.
- [ ] A private entrance: a VPN, or an HTTPS gateway with a list of allowed testers. Only the web service listens, on `127.0.0.1:3000`. Ports 5432, 6379 and 8000 stay closed.
- [ ] Two test persons with separate workspaces.

## 3. Settings

- [ ] Copy `infrastructure/staging.env.example` to `.env.staging` beside `compose.staging.yaml`, or let a secret store write it. Git ignores the file (**tested**). Only the operator can read it: `chmod 600 .env.staging`.
- [ ] Fill in the empty values. The service key starts with `sb_secret_`, the public one with `sb_publishable_`. `NEXT_PUBLIC_SUPABASE_URL` equals `STITCHAI_ENDPOINT`.
- [ ] Check them without any connection, from the root of the repository, with Python 3.12 and the packages of `services/api/runtime.lock`:

  ```bash
  set -a; . ./.env.staging; set +a
  export PYTHONPATH="$PWD:$PWD/packages/embroidery-engine/src:$PWD/packages/shared-schemas/src:$PWD/services/api"
  python scripts/private_beta_check.py
  ```

  Write values with `&`, `[` or `"` in single quotes, or the shell changes them. As documented, Compose takes the quotes away again, which was not tried here. The check must say `Static inputs passed`. This was **tested** with invented values on Windows: the example as it is, the example queue and weaker TLS are refused, and a complete set passes. It opens no connection, so it cannot find a wrong password.

## 4. Memory of the workers

One job is planned with 768 MB. The report of the freeze names the highest measured use. Leave some room. HOSTED_SCHEDULING.md explains the rules.

| Limit of the worker container | Jobs at once | Settings |
|---|---:|---|
| 2 GB, as in the file | 1, to begin with | `STITCHAI_CONCURRENCY=1` |
| 2 GB | 2 at most | `STITCHAI_CONCURRENCY=2` |
| 4 GB | 4 at most | `STITCHAI_CONCURRENCY=4` |

- [ ] Begin with one job at a time, and `STITCHAI_LARGE_ACTIVE=1`.
- [ ] Set `STITCHAI_SERVICE_ACTIVE` to the sum of all workers. With one worker and one job, that is 1.
- [ ] The log of the worker says how many jobs it allows. It needs `STITCHAI_LOG_LEVEL=INFO` and shows `configured` and `allowed`. A worker that was asked for two jobs and had room for one started with one (**tested** on Windows). The numbers in the table come from the rule, not from a container.
- [ ] `compose.low.yaml` is made for the development file. PRIVATE_STAGING_GUIDE.md names only `compose.staging.yaml` for a private host. Do not mix them unchecked.

## 5. A backup before every migration

- [ ] No new jobs, and none under way: `durable_jobs` in the report of step 7 shows no `QUEUED`, `RUNNING` or `CANCEL_REQUESTED`.
- [ ] Note the release and the revision: `git rev-parse HEAD` and `alembic current`.
- [ ] Save the database, with `pg_dump` and `pg_restore` of the same main version as the server. Older tools refuse a newer server. Tools from 17 on write a setting that a server up to 16 refuses on restore (`transaction_timeout`, **tested** with 17 and 14):

  ```bash
  pg_dump -Fc --no-owner -n stitchai -f stitchai-before-004.dump "$BACKUP_URL"
  sha256sum stitchai-before-004.dump
  ```

  `BACKUP_URL` is the address without `+psycopg`. Without a schema of its own, leave out `-n stitchai`.
- [ ] Copy the stored files right after the dump, while no job runs. A dump holds no pictures and no machine files.

  ```bash
  docker compose ... run --rm -v "$PWD/backup:/backup" api python -m stitchai_api.backup save /backup
  docker compose ... run --rm -v "$PWD/backup:/backup" api python -m stitchai_api.backup check /backup
  ```

  The folder must belong to user 10001. Every file is compared with its checksum in the database. The end is `"failed": 0`. **Tested** with PostgreSQL 17 and a local folder of files, not with a Supabase bucket.
- [ ] Restore both into an empty place and compare: `pg_restore --exit-on-error -d EMPTY_DATABASE stitchai-before-004.dump`. A dump of a small database at revision `004` was restored with equal rows (**tested** on Windows, without a bucket). Then `... stitchai_api.backup restore /backup` fills the empty storage and never replaces a file. `scripts/recovery121.py` repeats a larger drill on an isolated Linux machine. It was not run now. The database and a folder of files together were restored in the same way by `tests/test_hosted_recovery.py`, and the machine file written again was equal (**tested** on Windows).
- [ ] Keep the backup encrypted and away from this host.

## 6. Migration 004 and the way back

`004` adds two marks to jobs and the waiting time to attempts. The new columns allow empty values or have a default, so existing rows stay as they are.

- [ ] Build and check:

  ```bash
  docker compose --env-file .env.staging -f compose.staging.yaml config --quiet
  docker compose --env-file .env.staging -f compose.staging.yaml build
  ```

- [ ] Migrate alone, and look at the result:

  ```bash
  docker compose --env-file .env.staging -f compose.staging.yaml run --rm migrate
  docker compose --env-file .env.staging -f compose.staging.yaml run --rm migrate alembic current
  ```

  The second one says `004 (head)`.

**The way back**, if the new version must go:

- [ ] Close the entrance, wait for running jobs or cancel them, then stop `dispatcher`, `worker` and `api`.
- [ ] Usually nothing has to change in the database. The former version does not know the new columns, and their defaults fill them. One row in its form was accepted (**tested**). The former program itself was not run on these tables.
- [ ] If the columns must go, take a backup first, and then, still with the **new** image:

  ```bash
  docker compose --env-file .env.staging -f compose.staging.yaml run --rm migrate alembic downgrade 003
  ```

  No row is lost, but the waiting times and both marks are. The structure equals `003` afterwards, and `004` can be applied again (**tested**, with `alembic` and rows in the tables, outside a container).
- [ ] Never downgrade below `003` with data that you want to keep. The approvals of designs live in `003`.
- [ ] Start the former images as a set: API, dispatcher, worker and web.

## 7. Start and health

- [ ] Start and look:

  ```bash
  docker compose --env-file .env.staging -f compose.staging.yaml up -d --wait
  docker compose --env-file .env.staging -f compose.staging.yaml ps
  docker compose --env-file .env.staging -f compose.staging.yaml exec api python -m stitchai_api.operations
  ```

- [ ] All four services are healthy. This is what each check really sees:

| Service | Check | It does not see |
|---|---|---|
| `api` | `/ready`: database, Redis, and a sign of life from the dispatcher in the last 15 s | whether a worker takes jobs |
| `dispatcher` | its own sign of life in Redis | whether jobs really start |
| `worker` | an answer to `celery inspect ping` | whether a conversion succeeds |
| `web` | the start page | whether signing in works |

- [ ] So look at `oldest_waiting_s` and `active_large` in the report too. An old waiting job while nothing runs means that something is wrong, even if all checks are green.
- [ ] The report also shows `mean_queued_s` and `mean_ended_attempt_s`. Waiting and running are two figures. Only running counts against the 180 seconds.
- [ ] All testers may share one incoming address behind the web service. `INGRESS_PER_MINUTE` then counts them together, 2400 by default.

## 8. The first private test

- [ ] Person A and person B sign in from separate browsers. Neither can open a project, job, picture or file of the other, also not with its address.
- [ ] A strict design converts and downloads, and its checksum fits. A design that needs cuts is refused as strict DST.
- [ ] A person with a full queue reads that the queue is full, and the other person can still start a job.
- [ ] Stop the worker during a job: `docker compose --env-file .env.staging -f compose.staging.yaml kill worker`, then `up -d worker`. The job runs once more and publishes one result. This takes up to three and a half minutes, because the lease must end first.
- [ ] Cancel a running job. No file of it stays.
- [ ] Restart the host. The services come back in the way you chose in step 1.
- [ ] Write down dates and results without names, addresses or keys.

## 9. Cleaning up

- [ ] `python -m stitchai_api.maintenance` lists files without an owner, but only in local storage. The bucket has no such tool. Look there by hand, and move files aside before deleting any.
- [ ] `docker compose ... down` stops the services. It does not touch the hosted database or the bucket.

## What remains open

Every step with Docker, with Supabase, with real certificates, with a gateway and on Linux. Physical quality of the machine files is a separate matter and stays blocked, see SEWOUT_RECORDS.md.
