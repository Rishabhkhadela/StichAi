# StitchAI Phase 12.9 engineering audit

**Local evaluation candidate, 15 December 2026. Native Windows is a critical open blocker. Genuine sketch inference is unavailable. No public deployment or push.**

## Checkpoint and preservation

The working tree began clean at 3ee92e0f61d04fb17287593b899e3a99e3853d67 on main. The Phase 12.8 audit and implementation retain region inspection, stitch controls, immutable edits, native serialization and independent machine verification. The 12.8 suite reproduced on Linux with 479 Python tests in 277.62 s and 59 frontend tests. The new evidence includes SHA-256 checks for all 50,855 pre-existing output files. The historical 248-case audit rechecked source provenance, native status and absence or presence of strict files, including independent decoding of 118 eligible DST files. These are repeated checks on preserved files, not new customer-artwork benchmarks. No engine algorithm or machine eligibility threshold changed.

## What changed

The standalone entry page now starts at a responsive creative dashboard. The primary action records the creator's idea. There are separate paths for reference sketches and finished imports. SQLite stores the brief, gallery, parent revisions, owner decisions and generation records. Approval is bound to revision and file hash. The existing standalone editor opens the actual job from the selected artwork. The conversion pipeline change is confined to lint and formatting. The local and hosted security boundaries remain separate. The hosted Next.js app still has its prior authenticated workflow. Multi-tenant creative features have not shipped.

See [workflow](CREATIVE_DESIGN_WORKFLOW.md), [architecture](SAAS_ARCHITECTURE.md), [approval](ARTWORK_APPROVAL.md), [provider evaluation](SKETCH_GENERATION_ARCHITECTURE.md) and [product roadmap](UPDATED_DEVELOPMENT_ROADMAP.md). The release metadata and changed-file list are in outputs/phase12.9/repository_checkpoint.json. Test snapshots refer to the pre-commit HEAD or show an unknown commit in a test folder without Git metadata. The lightweight release embeds BUILD_COMMIT.

## Owner-side interruption

The owner reports WORKER INTERRUPTED on every conversion even though the server opens. The affected build and root cause are unknown. Previously both parent exceptions and a child exiting without a valid final message could yield the same label. The isolated spawned child now reports its runtime and pulse before conversion, with import exceptions captured where possible. The parent records startup, PID, stage, exit code, cancellation or timeout, restart recovery and publication events. Exception frames retain only file basenames, functions and line numbers, exception class and OS error codes. The report omits exception text, absolute paths, credentials, job names, source and configuration. A child that dies before the wrapper runs cannot provide its own traceback. An unavailable database can also limit telemetry.

The controller keeps the existing private interpreter, spawn guard, resource bounds, sharing retries, integrity checks, cancellation, deadline and shutdown behavior. No silent retries or watchdog increase. An intentional Linux child termination after startup produced exit -9, WORKER_INTERRUPTED and no published artifacts. An independent exit-7 test also withheld publication. This reproduces a possible symptom, without identifying the Windows cause. [Windows verification](WINDOWS_TROUBLESHOOTING.md) requires a new private root and actual owner-side execution.

## Verification and measurements

| Check | Result |
| --- | --- |
| Linux x86-64, Python 3.12.16 | 493 passed in 345.37 s, one existing Starlette TestClient deprecation warning |
| Node 24.24.0, npm 11.21.3 | 61 frontend tests passed, TypeScript, ESLint and Next production build passed |
| Hosted integration | Playwright passed with disposable PostgreSQL, Redis, worker and private test storage. Foreign job denial and expired authentication were verified. |
| Backend CI subset | Ruff checks and formatting passed on the workflow scope. mypy configuration check passed. No hosted CI rerun or Docker build claimed. |
| Local installation | Fresh doctor, setup and smoke passed on Linux without Docker. Two clean shutdowns and 14 persisted files verified after restart. |
| Local browser | Desktop and mobile dashboard, brief, import, scale, original byte comparison, approval, preview, editor, download, error drill and diagnostics passed. |
| Synthetic provider | Separate disposable test doubles checked output, timeout, cancellation and malformed data. No genuine generated concepts. |

The first focused invocation without a queue failed three hosted parity cases. These passed with disposable infrastructure. A full run revealed a compatibility regression in the first error message of the direct worker protocol. The supervised wrapper now opts into diagnostic messages explicitly. The complete rerun passed with the original regression test intact. The browser harness was adjusted to wait for decoded images without weakening CSP and to check separate eligible and rejected examples.

A 120 × 60 two-color sample was scaled to 90 × 45 without changing the original. An unapproved submission returned HTTP 409 and created zero jobs. Approving the original produced a supported preview. The required thread-change trim prevented strict export and direct download returned 404. A separate 120 × 60 single-color direct import produced an eligible download that matched the manifest and decoded independently. The fresh smoke also recompiled the native plan, matched the bytes and compared decoded moves. No physical sew-out has been performed.

The clean Linux control started in 2.52 s, finished the single-color job in 2.09 s, read and checked outputs in 0.36 s, and restarted in 2.86 s. The sampled worker peak was 86,560 KiB, not total process-tree memory. The separate browser run took 4.28 s from clicking digitize to the ready preview. Worker conversion measured 1.08 s for the two-color input and 0.96 s for the single-color input. These are single observations under concurrent QA load. They are not throughput forecasts. Genuine inference speed and VRAM are unknown.

## Evidence and readiness

The A–T matrix records 18 passing local or existing hosted scenarios. E is blocked by the absence of a genuine provider, S by the lack of native Windows execution. F covers missing capability and a failing test double only. Conditional gates are open. The verification ZIP includes actual browser images, test reports, Linux control runs and a sanitized interruption drill. The decorative flower is unrelated to the test artwork. No generation model, private database or credential is included.

Run python -m pytest -q in the isolated backend test environment described by the existing backend workflow. In apps/web run npm run check, npm run lint, npm test and npm run build. Run bash scripts/fullstack12.sh only against disposable test infrastructure. On Linux, scripts/product_browser129.py accepts a fresh, preconfigured empty root and output directory and deliberately interrupts only a child process belonging to the disposable server. For ordinary users use the Windows smoke procedure instead.

## Git and synchronization

GitHub main was 784bf405e5fa1a31df0acf6855a819afcb9f7d14. Its source tree 2e2e32d90be554bc1a52036734beb2426e7514c8 matched the local 12.8 tree. The checkout's cached origin/main was b1d8e2b. Local commits 719ccc6, aa2e425, 7b34b67 and 3ee92e0 correspond to the combined remote change. The observed divergence was four local and one remote commit, becoming five and one after the release commit. The stale tracking ref alone displays five ahead. Remote runs 49058222870 and 49455701086 failed at Ruff import sorting. Local formatting was repaired too. Remote CI remains unchanged.

Keep the local history. If synchronization is authorized later, use the complete archive in a separate working folder. Confirm a clean tree and save the local release id before switching. The following creates a candidate branch locally only. Stop if the remote advanced or the two baseline trees differ.

```powershell
git status --short
$release = git rev-parse HEAD
git fetch origin
if ($LASTEXITCODE -ne 0) { throw 'Fetch failed' }
if ((git rev-parse origin/main) -ne (git rev-parse --verify 784bf405e5fa1a31df0acf6855a819afcb9f7d14)) { throw 'Review newer GitHub work first' }
git diff --exit-code "$release^" origin/main
if ($LASTEXITCODE -ne 0) { throw 'Review different source trees' }
git switch -c reconcile/phase-12.9 origin/main
if ($LASTEXITCODE -ne 0) { throw 'Branch creation failed' }
git cherry-pick $release
```

Rerun checks before any separately authorized publication. No force push, history reset or change to the owner's E drive was made. Phase 13.1 is suitable for internal planning and controlled creative trials. Hold release approval pending Windows evidence, model evaluation, hosted creative isolation and physical testing.
