# Phase 13.1 audit | 15 December 2026

**Partial implementation. Genuine inference BLOCKED. No release or deployment.**

## Source and history

The clean main checkout in D:/Stich and live origin HEAD both resolved to b23f691b189ef965cdf2b86bfccbe2bc1ff74a2b. Its parent 784bf40 has tree 2e2e32d90be554bc1a52036734beb2426e7514c8, consistent with the previous audit. The reported d69fdd6 and 3ee92e0 are not this checkout's first-parent commits. The owner's E drive is at b1d8e2b with substantial pending changes. It was inspected read-only. There was no reset, history replacement or push.

The baseline archive collected 493 tests. [GitHub Actions 49528927186](https://github.com/Rishabhkhadela/StichAi/actions/runs/49528927186) recorded 493 passing Python tests. The web image then failed TypeScript resolution for standalone workflow and editor imports. Both files are now explicitly included in the web build stage and allowlist. Docker and remote CI reruns remain pending. No hosted API schema changes were made.

The historical 18/20 browser result, 50,855 file hashes, 248 cases and 118 eligible exports are previous report figures only. No Phase 12.9 output archive or tracked DST files were available to recheck. Earlier audit files, benchmarks, tests and engine algorithms remain in place.

## Windows result

No initial windows-smoke.json was present in either repository. The fresh 12.9 private installation reproduced WORKER_INTERRUPTED on Windows 11 AMD64, Python 3.12.10 isolated. Child import, spawn, heartbeat, pipeline stages, staging and ready all succeeded. Exit was 0. The parent's next poll failed with WinError 109. The parent now stops at the terminal ready message and handles that specific closed-pipe error as EOF. Exit status, cancellation, timeout, integrity and publication checks still apply. This confirms one concrete cause. Older installations with different evidence require separate diagnosis.

Two fresh post-fix smoke runs passed. The first smoke counter measured dictionary keys. The corrected confirmation counted 448 decoded records and compared the independent decode and recompiled bytes. Two clean shutdowns and all 14 persisted file hashes passed. Fresh startup took 2.75 s and restart 1.63 s. Conversion took 4.07 s and download plus verification 0.18 s in the confirmation run. Tests exercise child crash, cancellation, timeout and sharing errors.

## Creative workflow and limits

Standalone Studio adds structured prompts, ten presets, discovery and consent, bounded serial concept batches, per-job history, saved references, comparison and explicit choice. It adds threshold and outline revisions and bounded measurements before approval. The original source, approval and conversion gates remain intact. See [architecture](AI_GENERATION_ARCHITECTURE.md) and [preparation](AI_REFINEMENT.md).

The separate SDXL lab is optional. It includes an explicit download command, batch runner, GPU service and CPU evaluation handoff. SDXL was chosen provisionally over FLUX.1-schnell for smaller selected weight transfer and shared text and image pipelines. No CUDA runtime or authorized remote provider was available. Neither model was executed. There is no measured quality winner, GPU timing, genuine reference or AI refinement outcome, or generated-artwork ZIP. Zero of 28 development and zero of 12 independent prompts were attempted. No conversion or eligibility rates are estimable. Human and expert review are pending.

## Verification

The full Windows suite passed 491 tests in 368.16 s. There were 27 isolated PostgreSQL and Redis skips, four POSIX executable fixture skips and one Starlette deprecation warning. The subsequent focused run passed 32 tests including three additional checks for cohort integrity, authorized conversion evaluation and large raster analysis. Across both runs 494 distinct Python cases passed. Ruff checks and formatting passed on the backend workflow scope and new generation code.

The initial baseline collector used an invalid environment label. Correcting it to development collected all 493. The first Windows suite encountered two missing symlink privileges and an open Pillow handle. Tests now fall back to genuine NTFS junctions only on error 1314 and release the PNG before the CLI regenerates it. The hosted local storage backend also rejects junctions. No validation threshold changed.

The web suite passed 61 tests in a fresh temporary Windows copy with the same lockfile and application sources. TypeScript, ESLint and the production Next build passed. The slower project drive had timed out starting Vitest workers, including a one-thread retry. The separate Studio browser harness initially omitted the workspace lock and could not shut down cleanly. After lock acquisition the rerun completed with clean shutdown. Screenshot and JSON evidence is in outputs/phase13.1/retest.

Chrome tested dashboard, mobile layout, brief, image upload, 75% revision, byte preservation, comparison, approval, engine preview, editor, blocked and eligible downloads. Unapproved digitizing returned 409. The two-color fixture produced a supported preview with 436 stitches. A required logical trim blocked ordinary DST and direct access returned 404. The single-color fixture's downloaded bytes matched the manifest and decoded independently. The successful rerun measured 44.625 s from digitize to preview during heavy local disk activity. These are CPU fixtures, separate from model evaluation.

The A–X matrix records 16 passed and eight blocked. Health, generation, reference, AI refinement and generated handoff lack a genuine provider. Hosted permissions and tenant endpoints lack live isolated verification. The candidate SQL and an in-memory membership test are preparation only. No live Supabase, production secrets, customer projects, public deployments or physical sew-outs were used.

## Handoff

The verification archive records the final local commit, reports, checksums and screenshots. Ordinary setup excludes model dependencies. The AI setup package contains separate GPU instructions and no weights. Phase 13.2 can begin controlled validation work. Hold release until genuine inference, independent conversions, historical recheck, hosted authorization, Docker CI and physical calibration are resolved.
