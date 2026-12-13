# StitchAI 12.3 engineering audit

**Local Studio works on the tested Linux host. Conversion and cold-redraw targets remain open. Keep training and release on hold.**

## Checkpoint and evidence

Git main was clean at d5f8aa2, matching origin/main and the full tree of archived 7670b30. The tree was 0c10cbdf626004662f70939fe363400bbb319928. GitHub Actions 48937543959 succeeded on the starting commit. Local changes in this release have no remote CI result. Use git log -1 in the full ZIP for the actual release ID. There was no push.

The host ran Linux x86-64, Python 3.12.16, Node 24.24, npm 11.21.3 and software-rendered Chromium 158.0.8127.0. Existing web dependencies were reused for hosted verification. Disposable PostgreSQL 16.2, Redis 6.2.14, Celery, private temporary storage and test-only signed identities served the hosted workflow. A fresh smaller virtual environment and TypeScript install served the standalone workflow. No production accounts or machine were used. An interruption required rebuilding temporary QA services. All 4,079 pre-existing output files matched their pre-change hashes.

The verification ZIP contains the contents of outputs/phase12.3. Read benchmark_summary.json, conversion_before_after.json and root_cause_analysis_84.json together. Every baseline case retains settings, actual rejection text, segmentation and strategy evidence where available, and a remediation or preservation decision. Stages stopped by a budget have no invented downstream measurements. Scores and area ratios describe geometry. They cannot certify stitch appearance or wearable quality.

## Measured outcomes

| Fixed split | Inputs | Native | Supported | Review | Unsupported | Resource | Strict before | Strict now | Trim / grid / hoop first rejection |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Original | 20 | 19 | 13 | 2 | 4 | 1 | 6 | 8 | 4 / 0 / 1 |
| Prior development | 48 | 45 | 35 | 1 | 9 | 3 | 10 | 17 | 8 / 10 / 0 |
| Prior locked, now regression | 16 | 15 | 10 | 2 | 3 | 1 | 2 | 6 | 2 / 2 / 0 |
| New project drawings | 36 | 35 | 26 | 3 | 6 | 1 | — | 3 | 17 / 5 / 1 |
| New locked illustrations | 24 | 9 | 5 | 0 | 4 | 15 | — | 0 | 1 / 4 / 0 |

All 144 inputs ingested. The matched 84 rose from 18 (21.43%) to 31 (36.90%). All 18 original strict files remained eligible. The 20 rose from 30% to 40%. Both provisional goals of 34 and 12 were missed. The five original resource failures persist. All 34 current accepted files were independently decoded, reproduced from verified native documents and checked for complete segment containment against their own source regions. No protected-hole intrusions or unauthorized stitch length outside the guard were detected. Rejected cases received no ordinary machine file. Quantization, trims, hoop travel and physical approval were never overridden.

The 36 development drawings include 20 block glyphs. E and lower-case a exported. Thin-stripe also exported. The 24 held-back drawings use distinct Lucide illustrations from the development set, with the same upstream library as three older regression icons. The manifest was frozen before one evaluation. File verification afterward replayed saved plans without tuning on that split. This is an observed baseline, with no expert truth or customer accuracy estimate. Fifteen illustrations exceeded the connected-component ceiling. The other nine need geometric or machine planning work. See locked_evaluation_results.json.

## Findings and implementation

- The branched T previously failed the single-column strategy. Two exact slabs qualify a common-source tatami trial. Re-entering the bar at an existing vertex preserves each segment. It produced 138 stitches with 97.04% modeled coverage and approximately 4.01 mm² residual. Piece-level strategy suggestions are diagnostic. Arbitrary mixed-stitch emission across a junction remains open.
- The protected rectangle now uses a side-aware order and legal direction choices. All 369 stitches remain. Four trims became zero. Multi and islands fell from two cuts to one each. Gradient and low-resolution retain seven. Across 15 trim-first cases the total fell from 80 to 70. Multicolor-3 increased from one to two under the weighted travel objective. See MULTICOLOR_SEQUENCING.md for the tradeoff. No jump implies a machine cut.
- Four of 16 original grid failures recovered. They are variable-1, asymmetric-1, straight-3 and variable-3. Every remaining grid-first case also contains mandatory trims. Seven other satin failures gained a validated station plan. Full displacement, minimum length, hole, guard and hoop gates remain. See machine_grid_optimization.json, adjacent-hole and impossible-corridor tests. The 5 mm hoop still rejects the 30 mm artwork.
- The pointed terminal is 0.25 mm wide with 3.125 mm² below the 1 mm threshold. The 1 mm gate holds. Corridor and curved lettering retain review. Mountain, Camera and Bike remain unsupported. Closed and tapered columns still need work. The original arc, rounded and straight satin cases remain eligible.
- The fragmented JPEG has 105 components in the first mask and 708 over eight. Four colors yield 189 and two yield 50, but mean color error grows from 6.57 to 20.29 ΔE. Even the two-color version remains unsupported. The local comparison requires manual selection and a new version. All 26 separate four- and two-color trials produced zero eligible exports. Opaque alpha overlap is trivially one and does not establish visual fidelity.
- Timings include diagnostics, replay and rendering. The earlier splits took 15.59, 33.96 and 14.29 seconds, compared with 20.55, 44.71 and 18.33 seconds. New sets took 54.80 and 30.04 seconds. Maximum sampled process RSS was 105.37 MB. Samples may miss short peaks. Parallel workloads and host changes limit comparability.

## Studio and tests

| Verification | Before | After |
|---|---:|---:|
| Python | 346 in 58.86 s | 381 in 105.15 s |
| Web unit | 47 | 48 |
| TypeScript, ESLint and production build | Passed | Passed |
| Hosted full-stack browser | 43.8 s | 51.4 s |

The existing Starlette TestClient deprecation warning remains. The T and hole tests now require validated output. Pointed remains the unsupported control. The old 29 mm rounded rejection became eligible, so 26 mm tests a surviving grid rejection. The old unsafe rounding and impossible-corridor tests still run. STAI 1.0.0 is retained. Engine 0.6.0 uses a new search setting. Persisting numeric defaults can change JSON 0 to 0.0, so compare the same stored configuration in both workers. Their native, machine, technical, processed, realistic and scene downloads matched for lettering and JPEG. Multi matched including the absence of a machine file. No hosted identity conclusion follows.

Local scenarios A–W passed in Linux. X is blocked. Single-origin loopback startup measured 0.803 s. Idle server RSS was 78.30 MB. Summed child and server peak samples reached 181.70 MB. PNG, JPEG and multicolor submit-to-preview times were 2.40, 2.38 and 2.35 s. Render stages were 170, 220 and 266 ms. Post-GC browser JS was 2.66 MB. Four jobs occupied 1.73 MB excluding the runtime. Shared pages can be double-counted. Three displayed stage histories, restored database integrity and matching downloaded DST are recorded in local_performance_report.json. Use WINDOWS_LOCAL_SETUP.md to start.

PowerShell scripts parsed and 19 pinned Windows x64 distribution files were downloadable. Actual Windows startup, Docker startup and container conversion, live provider account flows, private provider storage and staging are blocked. The static production marker scan found no private markers in 22 chunks. Historical operational results are labeled separately. All nine sew-out packs remain unapproved. Eight are strict. The two-color control under experimental is the only three-jump sample.

## Reproduction

In a disposable checkout use the existing hosted test services and environment from TESTING_STRATEGY.md. Run python -m pytest -q. In apps/web run npm run check, npm run lint, npm test and npm run build. Set STITCHAI_EVIDENCE to a fresh absolute directory with a trailing slash before bash scripts/fullstack12.sh. For the local drill install Playwright and psutil in the test driver environment and use a fresh application root. Keep production data separate.

~~~sh
python scripts/local.py setup --root /tmp/stitchai-clean
python scripts/local_browser123.py --root /tmp/stitchai-clean --out /tmp/stitchai-results
~~~

For fresh evidence, keep the supplied manifests unchanged. Run scripts/evaluate122.py on the starting revision in its own clean directory with outputs/phase12.2 created. Copy that directory into outputs/phase12.3/baseline/eval in the new checkout. Run python scripts/evaluate123.py, python scripts/palette123.py, python scripts/report123.py and python scripts/samples123.py once. The assessment scripts refuse existing case directories. Keep archived evidence separate. Use the supplied render reports and sustained reports for the exact runs. Future comparisons need a different unseen split.

## Simulator and memory

The thread renderer reuses the current path for the ordered second stroke. It still draws every shadow, color and highlight in sequence. The 105 reference images matched. Two paired batches of three runs per version produced these median cold redraws on software Chromium, in ms. Other simultaneous workloads introduce variation.

| Events | Original | Candidate | Original in reversed run | Candidate in reversed run |
|---|---:|---:|---:|---:|
| 1,000 | 64.2 | 78.9 | 78.5 | 69.8 |
| 10,000 | 151.8 | 140.5 | 154.5 | 153.2 |
| 50,000 | 368.8 | 418.0 | 407.0 | 411.7 |
| 100,000 | 746.5 | 747.7 | 733.8 | 777.3 |

At 100k the candidate was 0.16% and 5.93% slower. The 50% speedup goal failed. Small scenes were variable. Playback measured 61.85 and 62.11 FPS with reverse seeks of 5.6 and 5.8 ms and cached restores of 1.7 and 1.9 ms. These metrics describe the isolated renderer. Browser interaction and timeline results are recorded separately. See simulator_before_after.json.

Each of three concurrent browser sessions opened and closed 51 scenes spanning 1k–100k movements. Sessions lasted 907.33, 906.16 and 907.05 seconds. Post-GC closed-editor JS grew by 1.222, 1.151 and 1.140 MB from first to last. The last ten medians were 7.91–7.92 MB, up 0.11–0.14 MB from the preceding ten. Scene-size mix varies at the window boundaries. See memory_lifecycle_report.json and the three full sample logs.

The renderer owns up to four canvas checkpoints and clears their backing dimensions, index and prefix buffers on disposal. Viewer cleanup cancels animation callbacks and releases the player. Scene queries have zero inactive retention. Object URLs are revoked on cleanup or after the download delay. The editor unregisters its unload listener. These code checks cannot attribute the residual growth. No exact detached-node census, worker retention attribution or GPU memory measure was obtained. The data establish neither a leak nor a stable plateau.

## Release decision

The isolated local FastAPI service uses SQLite, a private file root and one spawned conversion worker. The browser uses shared playback in a smaller local shell. No Docker, hosted login, PostgreSQL, Redis or Supabase credentials are needed for standalone conversion. Loopback, Host and Origin checks, unauthorized access, data tampering, private file guards, worker interruption, queue limits and backup restoration were exercised. See standalone_security_report.json for test scope. No live Supabase connection was configured. The broader operational matrix has one fresh pass, 17 historical passes and eight blocked checks. The new standalone matrix has 23 fresh passes and one Windows block.

This is a local engineering checkpoint. Repeated automated tests, digital export verification and the tested local workflow passed. Conversion targets, cold rendering, residual memory growth, independent illustration support and external validation remain open. Hold Phase 13 training and production release. Collect fresh independently digitized designs, machine observations and operator labels before revisiting the decision.
