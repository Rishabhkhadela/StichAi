# Phase 12.7 engineering audit

**Local digital candidate. Native Windows and physical machine acceptance are blocked. Hold Phase 13 and public rollout.**

## Starting state

The verified 12.6 checkout started clean on main at `aa2e4251f727fd799374f7d22da808b15d58a84c`, tree `f649648b70ca6fbf97d259c3291541fa34a87211`. It included local 12.5 commit `719ccc6`. GitHub main was observed at `b1d8e2b9d851173a65365f3b9ddefc45d26ce355`. No reset, force push or publication was performed. The final commit and tree are recorded outside the commit in repository_checkpoint.json. The verification archive contains the evidence described here under its root. The full project keeps it in outputs/phase12.7.

The original 21,876-file historical check passed. A fresh 29,982-file inventory including 12.6 was created before editing and verified afterwards. The prior engine actually ran. The fixed input, configuration and eligibility comparisons reproduced the 12.6 matrix, including the prior strict binaries. The new cohort manifest was frozen separately before tuning. Engine sources were hashed again before scoring those cases.

## Fixed configurations

| Measure | 12.6 rerun | 12.7 |
|---|---:|---:|
| Ingested | 144 | 144 |
| Verified STAI | 138 | 138 |
| Supported | 107 | 111 |
| Review | 8 | 8 |
| Unsupported | 23 | 19 |
| Strict DST | 67 | 77 |
| Grid first | 8 | 6 |
| Cut first | 30 | 26 |
| Plan first | 31 | 27 |
| Hoop first | 2 | 2 |
| Resource first | 6 | 6 |
| Logical cuts | 168 | 156 |
| Failed bounded grid diagnostics | 7 | 5 |
| Detected hole intrusions | 0 | 0 |
| Unauthorized stitch overflow, mm | 0 | 0 |

All 67 previously accepted strict DST byte streams matched both the rerun and the archived 12.6 results. The fixed-grid strict yield reached 53.47%, exceeding the provisional 75-file target. Each case has its own source, settings, first diagnostic, secondary blockers, available geometry and color measures and suggested next action in rejection_matrix_144.json. A resource stop before vectorization leaves later values unknown. Gate counts are mutually exclusive only for the first failure. Resolving a quantization issue can expose another blocker.

### Newly eligible designs

| Case | Selected alternative | Modeled area | Stitches |
|---|---|---:|---:|
| curved-1 | fitted horizontal rows | 97.59% | 127 |
| holes-3 | reorder | 99.61% | 375 |
| Anchor | reorder | 98.40% | 299 |
| Flower | reorder | 98.08% | 450 |
| Snowflake | inward lattice ends and split rows | 97.47% | 315 |
| Umbrella | reorder | 98.15% | 226 |
| glyph-C | whole-source fill, 3 components | 100% | 201 |
| glyph-X | whole-source fill, 9 components | 100% | 225 |
| glyph-Y | whole-source fill, 5 components | 100% | 174 |
| glyph-zero | reorder | 100% | 329 |

Coverage describes the digital plan. Disconnected regions and visibly exposed travel still warrant operator review. No claim of fabric coverage follows from these values.

## Geometry and machine limits

The additional contour-5 search is restricted to eligible automatic proposals. Existing valid paths stay on their original planner. On supported reversible tatami rows with matching travel guards, the bounded search considers up to eight starts biased toward constrained ends, two-edge improvements and moving an intact block past its neighbor at up to four expensive breaks. It ranks alternatives deterministically. A cost estimate can prioritize a proposal. Only the real sequencer, replay, validation and strict machine compiler can authorize it.

The fallback for ambiguous automatic classification requires an unfragmented candidate with area at least 25 mm², at most 12 components and 512 vertices, median width at least 1 mm and no flagged tip. It tests the full polygon including every component. Horizontal fill retains the existing scan stations. Lattice proposals move exposed row ends inward to 0.1 mm coordinates, revalidate the row bands and split eligible wide rows at existing internal points, capped at 180 paths. No interval is erased to avoid a hole. The alternate must be supported, issue-free and reach at least 95% modeled area. Explicit settings, requested underlay and compensation remain outside this automatic fallback.

Narrow features, junctions, tapered boundaries, adjacent regions and closed boundaries still use existing analysis and guards. Full-source fill can handle a branched shape without guessing a skeleton traversal. This does not solve general mixed lettering or every closed satin column. Existing mixed decomposition remains available with independent coverage and order checks. The proposed multi-region refit carries neighbors through validation and preserves layer constraints, colors and thread ownership. Cases tiny-1 and lettering-2 now satisfy the grid diagnostic and retain three and one cuts respectively. They remain rejected.

The current route requires 58 cross-color and 98 same-color detachments. The 12 removed cuts were all same-color. The generic writer cannot certify detachment with a jump. See trim_feasibility_report.json for every transfer and grid_planning_report.json for first failures and independent grid witnesses. Inputs outside the current hoop or beyond the region bound cannot proceed at those settings. A search limit alone gives no impossibility proof.

The API engine is 0.10.0 and STAI remains 1.0.0. The independent audit matched all 216 outcomes with presence or absence of DST and checked all 111 accepted files, 33,478 stitch records and 8,202 attached jumps. Maximum fixed point displacement was 0.070486 mm against the 0.070711 mm tolerance. See [machine validation](MACHINE_EXPORT_VALIDATION.md). The 19 strict test packets include no experimental trim profiles. No machine or operator evidence was available.

## Independent artwork and segmentation

The observed DejaVu, Liberation and prior Noto/original results changed from 1/12, 10/12 and 6/24 to 3/12, 12/12 and 8/24. Block glyphs improved from 14/20 to 18/20 inside the fixed set. The new separately locked set produced 11/24 strict exports with no unexpected errors. See [cohort manifest and outcomes](INDEPENDENT_ARTWORK_EVALUATION.md). No claim of commercial accuracy is supported.

The six persistent stops produced 605, 739, 824, 879, 694 and 708 connected regions in the original eight-color review. Two-color proposals reduced those to 24, 24, 22, 30, 25 and 50 but had 95th percentile color differences from 33.4 to 51.0 CIE76 units. None of the 54 proposals for those six inputs cleared the fidelity and complexity checks together. No automatic override was applied. The review representation packs two palette indices per byte and retains one alpha byte per pixel, a small RGB table and the original artwork. It verifies disjoint ownership and exact label round trips. For fragmented-0 the eight original mask planes took 44,800 bytes. Indices, alpha and palette took 8,427 bytes. This measures representation size only. Changing palettes can still erase meaningful colored details.

## Local and hosted runtime

Python 3.12.16, Node 24.24.0 and npm 11.21.3 ran on Linux. The launcher checks Python architecture and runtime pins, isolates start, probes loopback readiness including the worker and database, rejects redirects and stale session tokens, retries transient file-sharing operations and waits for shutdown. Child completion has a bounded grace period subject to cancellation and the deadline. Parent publication checks manifest membership, hashes and DST status. The local browser revokes superseded review image URLs.

Freshly extracted sources and an independent lightweight ZIP ran in paths with spaces and Gujarati text. The final lightweight drill measured 1.76 s to readiness and 79.05 MB summed idle RSS. Peak observed child and parent RSS was 183.01 MB across successful samples. Lettering, JPEG and multicolor preview times were 6.61, 8.71 and 4.14 s. The drill verified private loopback requests, port conflict, project creation, upload, progress, cancel and retry, history, verified downloads, rejected export suppression, simulation, backup, restart and restore. Playwright opened the authorized URL directly. Native automatic operating system browser launch, Windows spawn, ACLs and real Windows sharing behavior remain unverified. No Windows version, exit codes or native logs were inferred from Linux.

The baseline hosted browser needed a retry after a stage visibility timeout. The baseline standalone had a startup timeout and a later interrupted worker before the isolated retry passed. The candidate failed the hosted compare step twice. A version list could update before navigation finished. The editor now disables competing navigation while saving and transitioning. The unchanged hosted workflow passed with all recorded scenarios including version comparison. Production identity handling is unchanged.

## Performance and memory

The eight observed cohorts ran in concurrent processes during QA. The summed 144-case elapsed time moved from 1,288.37 to 976.06 seconds. Sampled peak individual RSS moved from 104.46 to 105.67 MB. These sums include validation and evidence work. Machine contention makes them unsuitable for a throughput comparison with the prior 185.50 s figure. The separate ten-case instrumented study showed a higher cumulative stage time, 121.18 to 157.52 seconds. Performance preservation is unproven.

| Ten observed designs, stage totals in seconds | Before | After |
|---|---:|---:|
| Preprocessing | 0.084 | 0.054 |
| Segmentation | 0.687 | 0.530 |
| Vectorization | 5.508 | 4.567 |
| Strategy selection | 4.345 | 4.176 |
| Generation and candidate work | 38.687 | 46.148 |
| Sequencing | 53.847 | 82.377 |
| Geometry validation | 6.461 | 6.504 |
| Export validation | 4.020 | 5.173 |
| Preview | 7.353 | 7.903 |

Nested native canonical serialization rose from 2.89 to 3.46 seconds and independent decode from 0.108 to 0.137 seconds. These inclusive times overlap other stages. Sequence calls rose from 30 to 32. Shared guards avoid repeated identical containment predicates, and orientation scoring reuses equivalent values. The expanded candidate work still costs time. No decoder was skipped.

Playback retained its four checkpoints. Chromium matched all 105 pixel and prefix comparisons. Two alternating pairs for 100k events had old/current median full redraws of 1,507.6/7,706 ms and half seeks of 27.6/113.65 ms. Two quarter-seek pairs measured 50.9/261.0 ms. The source was identical, so these widely varying readings cannot isolate a renderer effect. Instrumentation measured approximately 631 ms parsing, 999 ms path work, 3,673 ms highlight work and 2,195 ms compositing on the 100k scene. No renderer speedup is claimed.

Two production browser sessions ran 12 open/close cycles each. Forced-GC heap change from cycle four to twelve was +294,444 and +299,744 bytes. The normal resource entry count rose 121 to 315. Clearing timings in the second test tab reduced the count to 3 at the end but retained growth persisted. Both had zero tracked live blob URLs, visible canvas pixels after close, active workers or detached DOM candidates at the sampled endpoints. Handler counts stayed at 353, sampled timeouts at 16 and intervals at one. Query and store signatures stayed at 33 and one. Native canvas backing memory, other tabs and long-lived cache ownership remain uncertain. These observations establish neither a leak nor its absence.

## Reproducing the checks

Use disposable directories. Preserve the shipped evidence. The complete project contains Git history. The lightweight build contains only the local runtime sources, simulator, setup scripts and guides. The latter can run without a development checkout.

1. Follow WINDOWS_USER_GUIDE.md to exercise the standalone application. The full project's scripts/local_browser123.py requires the developer environment, Playwright Chromium and a fresh test-only data root. Never point a destructive recovery drill at a real workspace.
2. Use the repository's isolated test environment and PostgreSQL and Redis only for the hosted backend checks. Apply migrations with `alembic upgrade head` and run `python -m pytest -q`. In apps/web run `npm ci`, `npm run check`, `npm run lint`, `npm test` and `npm run build`. Use scripts/fullstack12.sh with disposable browser test services and a fresh STITCHAI_EVIDENCE directory. Do not supply production credentials.
3. With the engine, scripts, shared schemas and services/api on the Python module path, run `python scripts/observed127.py outputs/replay-127` to reproduce the observed input sets into an unused directory. The evidence run used parallel split processes. For a reference rerun use the 12.6 engine in a separate checkout with the same evaluation harness. The additional 12.7 cohort has already been scored. Its manifest must remain unchanged.
4. The evidence builders use the outputs/phase12.7 layout. To rebuild in a disposable checkout, retain the fixed before cases in baseline and the after cases directly under the phase directory. Run report127.py with baseline, without arguments, then with combine. Run palette127.py and analysis127.py. The ten-case profiles use profile127.py with before and after on the matching code. The independently scored fresh folder and fresh_locked.json, rendered timing pairs and profiles are inputs. Run decode127.py and counters127.py before samples127.py, then evidence127.py. Each name is under scripts. The packet builder refuses a pre-existing sewout folder.
5. The verification ZIP also contains the actual screenshots, allocator summaries, paired rendering results, per-case originals, previews and machine traces. The comparison uses existing playback against commit aa2e425. Pixel and heap harnesses are under apps/web/e2e. Validate the downloaded archives with the separate archive_verification.json. In the extracted full repository use `git fsck --full` and, where available, `sha256sum --quiet -c outputs/phase12.7/historical.sha256`.

## Verification and delivery

The baseline passed 442 Python tests in 558.74 seconds and 51 frontend tests. The final clean run passed 457 Python tests in 291.52 seconds with one Starlette test-client deprecation warning. All 509 Python and frontend tests passed. The candidate passed 52 frontend tests, TypeScript, ESLint, the production build, the standalone Linux browser drill and the authenticated hosted test with 17 recorded scenarios. The separate pixel and memory checks are outside the unit-test count.

Earlier Python runs exposed a malformed-session error ordering regression and service startup races. Session format is now checked locally before confirming ownership and making a request. A valid stale token still cannot authorize a recycled port. The isolated test harness waits for both a live worker and dispatcher heartbeat and bounds cold startup at 60 seconds. Job and export deadlines and production authentication are unchanged. Five focused worker and launcher checks passed. Two in-progress runs were interrupted when the workspace stopped. Their partial logs are excluded from pass counts.

The fixed_144.csv table summarizes each input. The rejection matrix provides the full evidence, with null fields where the pipeline stopped early. Engine freeze hashes cover 70 Python source files as evaluated. The release_sources.sha256 list records the Git representation. Eighteen files differ only by conversion of CRLF to LF. The 24 new artwork inputs and manifest are unchanged. The repository archive includes prior output history and local branches. The four companion packages contain standalone sources, per-case verification evidence, 77 fixed strict exports and 19 operator trials respectively. No private workspace, runtime, credentials, database or installed dependencies are required from the owner to inspect the archives.

The executable local gates passed. The release decision remains **hold** pending native Windows verification, representative machine trials and controlled performance checks. No Phase 13 training, public deployment or GitHub push was performed.
