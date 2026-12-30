# Tasks

Updated 2026-12-30.

## Phase 1: foundation and preprocessing

- [x] Monorepo structure, AGENTS.md, product specifications, and Windows setup.
- [x] Installable framework-independent engine package and minimal FastAPI health endpoint.
- [x] PNG/JPEG signature and decoder validation; byte/pixel limits; EXIF; RGBA/alpha; explicit background compositing; denoising.
- [x] Synthetic raster fixtures and preprocessing unit tests.
- [x] Python 3.11.7 development/test baseline.
- [ ] Verify Python 3.12.

## Phase 2: color segmentation and audit

- [x] Configurable alpha foreground; transparent RGB ignored and opaque white retained.
- [x] sRGB to CIELAB D65/2-degree conversion, exact colors, seeded deterministic weighted K-means, configurable CIE76 merging.
- [x] Per-color disjoint masks, scanline connected components, stable IDs, 4-connected background hole counts, and explicit filter accounting.
- [x] Noise/configuration limits, structured warnings, synthetic fixtures, segmentation CLI, and deterministic debug outputs.
- [x] CIE76 threshold comparisons at 5, 10, and 15; see `docs/PHASE2_AUDIT.md`.
- [x] Phase 2 audit and previous full-suite record: 45 passing tests; current full suite also includes Phase 3 tests.
- [x] Local outputs under `outputs/phase2/`, excluded from Git.
- [ ] Evaluate licensed real logos and tune defaults on representative customer artwork.

## Phase 3: vectorization and geometry analysis

- [x] Project-owned exact pixel-cell contour tracing to Polygon/MultiPolygon with disconnected pieces and holes.
- [x] Centered millimeter coordinate transforms for artwork/canvas bounds, +Y up, aspect-ratio and round-trip checks.
- [x] Stable geometry IDs, JSON-safe geometry/result models, validity repair, and auditable repair deltas.
- [x] Topology-preserving optional simplification with raster IoU, area, boundary, component, and hole checks plus fallback.
- [x] Area/perimeter/bounds/centroid/rotated rectangle/orientation/compactness/component/vertex metrics.
- [x] Project-owned Euclidean distance transform and Zhang–Suen centerline/width estimates marked approximate.
- [x] Geometry-only JPEG-fragment, narrow-width, adjacency, and review warnings; no default region removal or merging.
- [x] SVG path export and CLI artifact generation for the synthetic corpus; output paths are under ignored `outputs/phase3/`.
- [x] Deterministic fixtures for A/B/O/P/R counters, disconnected objects, near colors, compressed JPEG, transparency, concavities, thin/single-pixel details, nested shapes, and diagonal contacts.
- [x] Full pytest suite: 73 passed, one Starlette/AnyIO deprecation warning on Python 3.11.7.
- [x] Phase 3 audit and measured artifacts/results documented in `docs/PHASE3_AUDIT.md`.
- [ ] Python 3.12 compatibility verification.
- [ ] Licensed real-logo evaluation, profiling at limits, and sew-out-based stitchability assessment.

## Phase 4: running-stitch generation

- [x] Shared validated stitch models, finite mm coordinates, stable JSON, and common command vocabulary.
- [x] Continuous arc-length resampling, open/closed paths, reversal, corner anchoring, bounded simplification, bounds and deviation.
- [x] Deterministic single, double-running and per-segment bean strategies.
- [x] Explicit exterior/interior/all-boundary/user-polyline/unbranched-skeleton selection; holes/disconnected paths preserved, branches rejected.
- [x] Independent validation for movement constraints, continuity, endpoints/closure, corners, deviation, bounds, provenance and complexity.
- [x] Installed `stitchai-running` CLI (image, existing vector JSON and user-polyline inputs) and actual-coordinate diagnostics under Git-ignored `outputs/phase4/`; safe manifest cleanup.
- [x] Synthetic benchmarks for concavity, lettering with holes, curved outlines, disconnected regions and a selected largest JPEG region; see `docs/PHASE4_AUDIT.md`.
- [x] Full suite result is recorded in the Phase 4 audit.
- [x] Local Phase 4 commit created after final verification; no GitHub push.
- [ ] Evaluate licensed artwork and calibrate settings.
- [ ] Physical sew-outs on representative machines, materials and threads; production readiness remains unclaimed.
- [ ] Python 3.12 verification.

## Phase 5: bounded satin-column generation

- [x] Record the pre-change plan in `docs/PHASE5_PLAN.md`; preserve the Phase 1–4 baseline.
- [x] Add validated JSON models and reuse the common stitch-point/command/path system with a satin strategy.
- [x] Build deterministic skeleton graph topology, ordered path extraction, tangent/normal estimation, bounded smoothing, and source reliability diagnostics.
- [x] Add deterministic rule-based satin suitability categories without invented confidence scores.
- [x] Support explicit opposing rails with unequal vertices/lengths and monotonic normalized-arc-length correspondence.
- [x] Support automatic normal cross-sections for a single unbranched centerline and a unique centerline-containing polygon interval; reject ambiguity and record terminal trims.
- [x] Generate endpoint-inclusive alternating rail penetrations and validate length, width, spacing, full segment containment, holes, crossings and complexity.
- [x] Add installed `stitchai-satin` CLI and all requested SVG/PNG/JSON artifacts with manifest-scoped cleanup.
- [x] Add reproducible raster/geometry fixtures and explicit/automatic benchmark coverage, including unsupported outcomes.
- [x] Focused Phase 5 suite: 14 tests passed; full suite: 137 passed with one pre-existing AnyIO deprecation warning. Benchmark measurements are recorded in `docs/PHASE5_AUDIT.md`.
- [ ] Expand licensed-logo validation; broad raster typography and pixelated curves can remain unsupported or fail review.
- [ ] Physical sew-outs on representative machines, fabrics, stabilizers and threads.
- [ ] Verify Python 3.12 compatibility.

## Phase 6 and later

- [x] Bounded tatami fill, staggered rows, angle selection, validation, diagnostics and synthetic benchmark.
- [ ] Fabric calibration and physical sew-outs.
- [ ] Sequencing, jumps, trims, color changes, hoop and machine constraints.
- [ ] Editable STAI/versioning and stitch-accurate preview.
- [ ] DST with independent parser/sew-out checks; PES/EXP/JEF later.
- [ ] Web UI, auth, projects, uploads/jobs, database/storage, Redis/Celery, billing and operations.
- [ ] ML recommendations only after labeled deterministic-baseline data/evaluation.

## Phase 5.1

- [x] Extend eligible endpoints, preserve extension decisions, evaluate local spacing and measure coverage independently.
- [x] Generate and test the scale-labeled coverage overlay, endpoint detail, spacing profile and structured measurements.
- [x] Compare both engines on the same 16 synthetic cases and record results in `PHASE5_1_AUDIT.md`.
- [ ] Resolve the thin raster arc and evaluate additional artwork. The pointed tip requires explicit terminal-gap review at the configured minimum width.

## Phase 6 evaluation

Keep pixelated satin arcs, constrained pointed caps, JPEG fragmentation, complex lettering, Windows Python 3.12 verification and physical testing open. See `PHASE6_AUDIT.md` for the fill benchmark and readiness decision.

## Phase 7

- [x] Generate center walk, edge walk, sparse zigzag and sparse tatami foundations.
- [x] Regenerate compensated satin and tatami geometry, retain original paths, and validate ordered local layers.
- [x] Exercise analytical and synthetic fixtures and record results in PHASE7_AUDIT.md.
- [ ] Calibrate fabric presets and concentration advisories with physical sew-outs.

## Phase 8

- [x] Consume local layered plans, sequence dependencies, emit and replay a machine-independent command stream.
- [x] Compare deterministic routes and classify analytical, realistic synthetic and rejection cases.
- [ ] Extend hidden travel beyond direct contained segments and evaluate route quality on licensed artwork.
- [ ] Calibrate exposure, reinforcement and material-sensitive settings through sew-outs.

## Phase 9

Implemented STAI 1.0.0, generic DST encoding, strict DST inspection and digital round-trip checks. Machine- and material-specific validation remains open.

## Phase 10 simulation

Implemented native and machine scene adapters, technical previews, procedural thread/fabric appearance, Canvas playback, QA views and measured synthetic benchmarks.

## Phase 11 backend

Implemented local asynchronous workflow, immutable configurations, migration, identity verification, scoped access, private adapters, idempotent dispatch, retry, cancellation and diagnostics. See PHASE11_AUDIT.md. Pending live Supabase, container and Windows validation, hosted retention and physical calibration.

## Phase 12 Studio

Verified the local private Studio workflow, generated API types, signed test identities, mobile browser flow and simulator benchmarks. Outstanding work includes hosted Supabase, Docker, Windows, CI execution, broader accessibility checks and large-scene reverse seek performance.

## Phase 12.1

Local hardening and recovery evidence are recorded in PHASE12_1_AUDIT.md. Open work includes live provider isolation, Windows, actual containers, deployment approval, long-term memory and cold redraw costs.


## Phase 12.2

See [Training remains on hold](PHASE13_DATASET_READINESS.md) and [the release audit](PHASE12_2_AUDIT.md). Engine 0.5.0 adds strict grid candidates and traceable diagnostics. Create a new design version to reprocess older artwork. Existing authorization, attempt fencing and physical review requirements remain in force. Training and staging acceptance are pending.

## Phase 12.3

Completed local conversion, persisted versions, parity tests, branch fill, closed-grid validation and frozen evaluation. Open work includes the 34/84 target, heterogeneous subregion emission, redraw cost, Windows and operator checks.

## Phase 12.4

Implemented bounded pigment recovery, topology diagnostics, mixed slabs, contour ordering, row fitting, launcher checks and browser profiling. See PHASE12_4_AUDIT.md. Open work includes higher strict conversion on counter-heavy art, Windows verification, cold redraw improvement, memory attribution, protected hosted staging and physical testing.


## Phase 12.5

Completed the paired 144-case evaluation, strict grid and connector work, packet preparation and Linux verification. Pending native Windows, redraw optimization, physical review and customer evaluation. See [the audit](PHASE12_5_AUDIT.md).

## Phase 12.7

- [x] Reproduce 144 fixed designs, retain all 67 prior byte streams and evaluate the independent cohorts separately.
- [x] Add bounded row and transfer search, strengthen process and artifact checks, review-only indexing, decoded movement audits and strict operator packets.
- [x] Exercise the isolated standalone build on Linux with Unicode and space-containing paths.
- [ ] Native Windows standard-user drill and representative machine approval.
- [ ] Further reduce unresolved cuts, grid failures and topology limits. Verify performance under controlled laptop conditions. Keep Phase 13 on hold.

## Phase 12.8

Digital gates passed for bounded routing, immutable local region editing, the standalone installation, hosted regression and independent decoding. Fixed strict results reached 78/144 and paired median sequencing improved 26.68%. Remaining work includes the Windows drill, physical trials, authorized customer data, difficult contour and grid failures, and a larger independent evaluation. See PHASE12_8_AUDIT.md.

## Phase 13.1

- [x] Reproduce Windows error 109 and verify the corrected worker on Windows.
- [x] Add private optional inference transport, SDXL lab code, review UI, deterministic preparation and 40 briefs.
- [ ] Execute CUDA trials, compare actual models and evaluate genuine artwork through the strict engine.
- [ ] Restore access to historical outputs for a read-only recheck. Exercise hosted creative permissions in PostgreSQL and complete physical verification.

## Phase 13.2

- [x] Prepare self-contained GPU notebooks, prompt modes and a bounded private ZIP handoff.
- [x] Verify the supplied preliminary Euler artifact and prepare unapproved botanical revisions.
- [x] Record both owner approvals and preserve both digital rejections without altering safety gates.
- [ ] Obtain the separate official DPM-Solver++ smoke package and qualify supported genuine conversions.
- [ ] Exercise genuine reference changes, supported conversion and live generation. Keep independent evaluation frozen.

## Phase 13.2.1 • Digitizing development

- [x] Preserve the be64385 baseline and reproduce both approved failures. See [engine audit](PHASE13_2_1_ENGINE_AUDIT.md).
- [x] Add budgeted local segmentation, exact compaction, cropped skeleton analysis and orthogonal fill recovery. Preserve protected holes, compulsory trims, overlays and strict decoded checks.
- [x] Exercise 18 development attempts with 11 supported native and 7 strict outputs, including zero strict outputs for the two owner-approved revisions. Verify Windows worker, 550 Python passes with 31 skips and 61 frontend passes.
- [ ] Reach the stated conversion targets. Resolve branched satin, narrow features, short intervals, travel and grid failures without losing artwork. Neither botanical job is eligible.
- [ ] Obtain licensed professional comparison pairs, independent authorization, expert inspection and physical sew-outs. Keep staging blocked. Official GPU smoke remains pending separately.

## 13.2.2 multicolor engineering checkpoint

- [x] Preserve nine strict exports and check five separate multicolor experiments on two explicit controller profiles. See PHASE13_2_2_MULTICOLOR.md.
- [x] Provide an isolated Windows installation and worker check in verify-windows.cmd.
- [ ] Confirm Windows behavior on the affected computer, import and sew on target controllers, and investigate any missing or duplicate cuts.
- [ ] Recheck both original approved botanical revisions and keep their approval evidence.
- [ ] Resolve vine and buta without removing details. Strict 12 and 15 targets remain unmet.

## Phase 13.2.2 release qualification

- Complete in the isolated Linux copy — repeat development decoding, recovery-preserving underlay experiments, separately measured compensation and bounded transfer trials, size diagnostics, operator records, licensed supplementary challenge, local hosted workflow exercise and configuration preflight.
- Blocked — owner botanical inputs, Windows worker verification, authorization and execution of the independent cohort, physical sew-outs, controller evidence and real private-host qualification. Hold launch and profile promotion. See RELEASE_1322.md.

## 13.2.2 adaptive digitizing

- [x] Bounded local component admission, adaptive grid rows, route comparison, worker and fabric studies. See ADAPTIVE_RECOVERY.md.
- [ ] Resolve remaining narrow details with approval, assess the separate T4 comparison, reduce high travel and qualify blocked fabric cases.
- [ ] Obtain approved botanical files, Windows evidence, independent authorization, controller traces and physical sew-outs before release.

## Object digitizing

- [x] Read artwork as an editable object graph with lines, columns, fills, rings, lattices, layers and small marks. See OBJECT_DIGITIZING.md.
- [x] Compare finished stitches with the raw source pixels and hold the native file in review when they differ.
- [x] Convert all 23 development and challenge designs natively, including Vine, Buta, Fish and Diya, without deleting marks.
- [x] Install and run on one clean Windows 11 computer, including a 42 second object job in the supervised worker.
- [x] Prepare 52 of 56 fabric cases as an explicit saved version. The other four are a drawing of lines alone.
- [x] Carry the long moves of Diya, Border and reference B in the Melco J4 profile by its documented rule. Add the documented Brother count of eight.
- [x] Read scroll folds, ring systems and small colored grids whole, also in enlarged designs.
- [x] Build and compare maximum fidelity, optimized and enlarged candidates. Explain every detail that cannot be sewn as drawn.
- [x] Review proposals, limits, threads, sewing order and versions in Studio, and approve the artwork of one exact version.
- [x] Say why a conversion stopped. See WINDOWS_TROUBLESHOOTING.md.
- [x] Prepare a frozen protocol for an independent evaluation.
- [x] Shorten large conversions by 17 to 40 percent without changing a stitch.
- [x] Find a J5 route for enlarged A. Diya and B have none, because two parts of one thread lie too far apart for any order. The machine list says so.
- [x] Spread the landings of split satin, so that they no longer form two rows.
- [x] Explain the higher other-color number of B, and report the part beside another thread as its own number.
- [x] Convert, edit, compare and approve object designs in the hosted API and web app.
- [x] Test hosted object jobs with real workers under cancel, interruption, time limit, failing storage, damaged files and two tenants.
- [x] Check controller files with an independent reader against the makers' documents.
- [x] Write one safe report about stopped conversions with `diagnose-local.ps1`.
- [x] Write the runner for the independent evaluation and rehearse it with disclosed designs.
- [x] Convert 20 real, complex pictures from museums and Wikimedia Commons at four sizes. See REAL_WORLD_COMPLEX_ARTWORK_CHALLENGE.md.
- [x] Read scans and photographs with paper grain, uneven light and brush shades.
- [x] Keep every mark and the order of the threads in the optimized mode.

Waiting for the owner:

- [ ] Accept or refuse the four small marks and the narrow openings of reference A, each on its own.
- [x] Allow one run of the independent cohort. Run on 2026-12-24 at `305694c`: 5 of 5 converted. The set is now development.
- [ ] Name a person outside the development who chooses new customer artwork and seals it with `scripts/unseen_set.py`. The rules are in UNSEEN_ARTWORK_PROTOCOL.md.
- [ ] Run `diagnose-local.ps1` on the computer that reports WORKER INTERRUPTED. The cause there is not confirmed. Here the message appeared only after closing Studio during a job, and Retry finished the job.
- [ ] Name a qualified operator and a machine for the sew-out packets. A package with only the first five strict samples is ready.
- [ ] Answer the 203 questions of the private review page: reference B, pale parts, closer shades and silver. The 112 openings have their own page. Nothing is answered beforehand.
- [ ] Provide a private host and test accounts for the live checks in PRIVATE_STAGING_GUIDE.md.
- [ ] Supply larger pictures of the references. They would help more than any setting.
- [x] Allow the run of the ten reserved complex pictures at the frozen commit. Run on 2026-12-25 at `118c265`: at 100 mm 8 of 10 converted, 4 with experimental files. The set is now development. See RESERVED_ARTWORK_RESULTS.md.

Open engineering work:

- [ ] Calibrate fabric amounts and promote a machine profile. Both need sewn samples first.
- [ ] Build and restart the containers, and test the hard time limit and the memory limit on Linux. `infrastructure/private/rehearsal.sh` does this on a host with Docker. Its first run at GitHub on 2026-12-30 failed, because the worker lacked a package. That is repaired, and a passing run is still missing.
- [ ] Separate shades of one hue in photographs.
- [x] Let a person mark an area as artwork or as bare cloth, in both Studios. Pale parts with a clear edge are read as artwork, and the design waits for a confirmation when the fixed measure does not see them.
- [ ] Offer the smallest area in Studio. The engine names it when it refuses a picture with too many shapes.
- [x] Let a person name the cloth color and the surroundings: API, web Studio and engine.
- [x] Add these two colors to the local Studio.
- [ ] Tell the cloth in a photograph from a wide wall behind it without help.
- [x] Shorten the list of details from two minutes to a few seconds on large designs. The optimized mode still takes about as long as a second conversion.
- [x] Compare the direction of the rows with the thread visible in a photograph (`source-direction-1`), and offer to turn a fill. Nothing is turned without an answer.
- [x] Follow a bent shape inside one fill. Offered only where both versions were sewn and the curved one is better.
- [x] Store large native designs in a shared form, about a third of the size, with the same content after reading.
- [ ] Find out why the Melco check refuses the initial F at 150 mm.
- [x] Read the thin edge of a photograph as its surroundings, as in r10, and name a doubtful cloth color. The birds of r01 need a named cloth color.
- [x] Sew parts whose hue differs clearly although they are as bright as the cloth, as the leaves of r04 and the red parts of r07.
- [x] Repair the two faults of r10: recursion depth at 50 mm, a collapsing polygon at 150 mm.
- [x] Compare all 30 complex pictures before and after these repairs. See ARTWORK_REPAIR_RESULTS.md. Two gained files, columbine lost its files.
- [x] Give a pale thread the color that the picture shows. Columbine has its files again, and the limit of 15 did not change.
- [x] Give small accents a thread of their own. The flower centers of r04 are gold again.
- [x] Reach a small thread that lies far apart by sewing it in two visits. It costs a stop, and the user has to ask for it.
- [x] Name a design as doubtful when many of its colors are lost, as in r02. The visual check `perceptual-1` compares the picture with the stitches, and the Studio shows the places.
- [x] Compare all 30 complex pictures again after the work on large designs and pale parts. See ADVANCED_SCALABLE_SEMANTIC_DIGITIZING.md: all 30 convert, 22 give experimental files, 5 more after a confirmation.
- [ ] Run `notebooks/FOREGROUND_T4.ipynb` once on a real T4. It was only read and checked here.
- [x] Bring the designs above 180 s and the median time down. Alone, every design of the 30 now stays below 180 s, and the median is below 60 s. The profile is flat, so more needs work on several parts.
- [x] Pass a controlled test with 1,500 and 2,000 drawn objects, within the time, memory and document limits.
- [ ] Keep large designs below 180 s when several of them run at once.
- [ ] Read more fine detail in large designs without taking the grain of a sketch for drawing. Only crowded pictures are read from more pixels now.
- [x] Give the dark cloth between small dark red flowers back, as in patchwork. See PROFESSIONAL_EMBROIDERY_QUALITY_AND_FINAL_DIGITAL_QUALIFICATION.md for what is still lost.
- [ ] Owner's decision on reference B: the two missing "dots" are places where black lines cross. Two candidates exist, one with dots and a better one that continues the lines. The approved version is unchanged.
- [ ] A person has to look at the openings in `datasets/complex_artwork/opening_review.json`. So far two AI readers did.
- [x] Draw a missed line, area or opening in the web Studio, extend and join lines, move an outline, choose thread and stitches. Each correction gets new stitches and all checks.
- [x] Try every offered change before it is offered, so that a changed version can still be sewn.
- [ ] Finish every complete job of a design with about 1,900 shapes within 180 s. Patchwork needs 188 s as drawn. In Production it needs 194 to 199 s when the picture is read anew, and 86 s with a kept reading. Peacock in Production needs 188 to 194 s and 99 s. No single part stands out any more. See FINAL_ENGINEERING_FREEZE_AND_QUALIFICATION.md.
- [x] Bring peacock in Production from 798 MB below 768 MB without leaving out a check. It needs 636 MB, and the highest use of all 30 designs is 728 MB.
- [x] Bring the first job of r07 below 180 s. It needs 152 s on a quiet computer.
- [x] Keep Production from losing visible color (r03, r04, r07, r09). It joins only threads that hardly differ, and any other pair is a question of its own.
- [x] Freeze the engine at `663afab`. See FINAL_ENGINEERING_FREEZE_AND_QUALIFICATION.md.
- [x] Read a picture once for all of its versions. A finished reading is kept per workspace, and the median changed version takes 45 s instead of 88 s. The stitches are the same.
- [x] Say in the size table when a larger design would pass 2,000 shapes. Patchwork from 125 mm and coral from 150 mm are refused.
- [x] Let a person decide each disputed place as artwork or cloth, in both Studios.
- [x] Offer three ways to sew one artwork, with sizes and the kind of every tiny mark.
