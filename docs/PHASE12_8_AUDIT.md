# StitchAI 12.8 engineering audit

**Local evaluation candidate. Hold Phase 13 and public deployment.** All mandatory digitally executable checks passed. Native Windows is BLOCKED. Physical approval is PENDING. The export and sequencing targets remain unmet.

## Checkpoint and scope

The original clean main at 7b34b676db5597fd310c0467ba658603ba047f33 followed aa2e425. GitHub main was b1d8e2b9d851173a65365f3b9ddefc45d26ce355 at both inspections. The checkout already contained three local commits. The release Git ID and tree are recorded outside the commit in outputs/phase12.8/repository_checkpoint.json. No push, public deployment or training occurred. The hosted application remains separate from local region editing. The native 1.0.0 format and existing planner IDs remain compatible.

Reproduction used Linux x86-64, Python 3.12.16, Node 24.24.0 and npm 11.21.3. Both rounds passed TypeScript, ESLint and the Next production build. The baseline passed 457 Python tests in 163.68 seconds and 52 frontend tests. The final suite passed 479 Python tests in 153.46 seconds and 59 frontend tests, 538 total. Both emitted the existing Starlette TestClient dependency warning. The hosted Playwright workflow passed against disposable database, queue and object storage. No private service credentials were required for standalone Studio.

## Editor and validation

The loopback inspector links source, segments, vectors, playback and thread groups. Region edits cover Automatic, Running, Satin, Tatami, corresponding physical controls, applicable underlays and custom RGB. See REGION_EDITING_GUIDE.md and INTERACTIVE_DIGITIZING.md. No cross-version reuse was introduced. The parent hash, source and region must match before submitting. Every edit is a new job with new files. Parent and child hashes were reread after repeated navigation. The 90° fill and color edit recompiled independently. A forced running stitch on the wide shape retained the source and published no DST. A multicolor edit preserved its other region and required cuts. When assessing a rejected version the test initially assumed there would be an export thread chart. It now verifies absence where the compiler withheld it. A synthetic fixture was also corrected to deserialize its parent exactly as the worker does.

See editor/ and release-editor/ for real screenshots, edited native files, strict binaries and independent reads. Two runs each made 12 further edits with undo and redo. Heap after forced GC rose by 125,916 and 121,960 bytes while retaining 12 history entries. Both gained 72 DOM nodes and 12 listeners. Active image URLs stayed at six and dropped to zero on clearing. A single polling timer remained. No browser workers were observed. DOM counters cannot rule out detached retainers, allocator fragmentation or substantial offscreen/GPU memory. Verify on the owner's laptop before setting a memory budget.

## Conversion outcomes

| Fixed synthetic inputs | 12.7 | 12.8 |
|---|---:|---:|
| Ingested | 144 | 144 |
| Native | 138 | 138 |
| Supported | 111 | 111 |
| Review / unsupported | 8 / 19 | 8 / 19 |
| Strict DST | 77 | 78 |
| Strict rate | 53.47% | 54.17% |
| Same-color / cross-color detachments | 98 / 58 | 96 / 58 |
| Plan / cut / grid first | 27 / 26 / 6 | 27 / 25 / 6 |
| Resource / hoop first | 6 / 2 | 6 / 2 |
| Recorded seconds / peak process MB | 236.91 / 105.63 | 180.17 / 102.24 |

The last line includes evaluation and concurrent test load. Use only the paired conversion report for performance attribution. Median sequencing improved by 26.68% against the 30% goal. Pooled p95 wall time fell from 3494.70 to 2480.34 ms. See ENGINE_PERFORMANCE.md, sequencing_profile.json and controlled_performance_report.json for timings, predicate counts and limits.

The single gain was new_development/comb, 203 penetrations. A fitted perpendicular row plan covered 96.91% of the modeled area and eliminated two detachments. All 77 prior fixed exports remained byte-identical. The 85-export target was missed by seven. An alternative on glyph-H reached zero logical cuts but rounded connectors crowded or overlapped. It was discarded. The original safe rejection stands.

The 27 plan-first cases include unresolved tapers, narrow terminal intervals, incomplete coverage, multiple disconnected shapes and unsupported skeletons. No fragment was discarded. Inspect rejection_matrix_144.json for per-region evidence and fixed_144.csv for all individual outcomes. All six grid-first cases have multiple regions and required cuts. A diagnostic route exists on the grid for lettering-0 and Eye, but their current streams still need detachment. Crown, Rocket, gradient-stair and Camera fail the bounded grid study. The cut-first gradient-0 also fails grid diagnostics. No tolerance, thread rule or protected-hole control was relaxed. A failed bounded search does not prove global impossibility.

The six resource failures had 605–879 components at the initial eight-color review setting. The diagnostic experiment builds exact indexed RGBA, scanline spans and shared boundary counts. On these noisy inputs, run bytes alone exceeded raw RGBA before adding the palette. Reconstruction was exact, yet geometry complexity did not change. The production limit stays at 64 regions.

## Independent outcomes

All 216 observed cases were rerun. The older 72 outside the fixed set remained at 34 strict results, including 3/12 pictographs, 12/12 Liberation Sans, 8/24 earlier holdout and 11/24 most recent holdout. All 111 previously accepted files across the 216 still match. A new frozen set of 32 synthetic emblems yielded 29 native documents, 11 supported plans, 15 review, three unsupported and three resource failures. Six exported, four hit cuts and one hit rounding. No unexpected execution errors occurred. Different cohort composition prevents a success-rate trend claim. The new results do not show improved customer accuracy. See REAL_ARTWORK_DATASET.md. There are no authorized customer or expert references in this release.

Across 248 inputs the audit independently read 118 strict DST files. It checked 36,380 stitched records and 8,738 attached jump records. No protected void intrusion or unauthorized overflow was detected. Maximum point deviation was 0.070486 mm. Rejected jobs had no strict binary. The original 29,982 historical checks passed, then 39,768 files through 12.7 were inventoried and verified again. All 19 operator samples retained their strict bytes. The first trial order is running, straight, single, glyph-O, protected-hole and arc. No trial has physical approval.

## Rendering and standalone

The normalized playback source hashes match. The controlled 100k-event GPU-disabled comparison used three alternating pairs. Median baseline and current full draws were 776.9 and 860.9 ms. Reverse seeks were 91.1 and 101.5 ms. Incremental steps were 0.2 ms on both. These differences on unchanged code show variance. No renderer gain is claimed. Separate instrumentation attributed about 510 ms to highlight strokes, the largest stroke category. Grouping highlights can alter overlap order. No speculative renderer change was shipped. All 105 pixel and prefix comparisons passed. simulator_benchmark.json includes parsing, initial paint, quarter, half, reverse, warm, playback and isolated copy observations.

An 86-file lightweight installation was extracted in a Unicode path with spaces. The test ZIP was 254,751 bytes and extracted source was 793,333 bytes. First setup requires dependency downloads. On Linux the isolated Python environment and local Node modules used about 164 MB combined. Readiness took 0.91 seconds, idle RSS was 79 MB and the largest sampled parent-plus-child RSS was 181.78 MB. Doctor, setup, cancel, retry, private access, port collision, history, actual conversion, backup, restore, restart and shutdown passed. The extracted editor also completed the second 12-cycle drill. Playwright opened the authorized URL. Windows browser opening, OS locks, privileges and native execution require the Windows guide. Linux success cannot close that gate.

## Reproduction and evidence

Use separate clean trees and fresh output paths. Keep scripts, engine source, shared schemas and services/api on the Python path. Never rerun destructive tests against private storage.

- Run python -m pytest -q with disposable database and queue services. In apps/web run npm run check, npm run lint, npm test and npm run build. The hosted browser harness is scripts/fullstack12.sh.
- Use scripts/observed128.py with a fresh directory for each of before and after. Run the reference with 7b34b67 modules and the same harness. Execute scripts/control128.py with the baseline checkout and evidence root alone. Freeze before evaluating new artwork.
- In a fresh release tree run scripts/evaluate128.py once, then decode128.py, counters128.py, cohort128.py, representation128.py, analysis128.py and table128.py. The new cohort is observed regression data from now on.
- Run scripts/editor_browser128.py with a fresh initialized disposable data root and an output folder alongside before. Under apps/web use e2e/pixels128.mjs, e2e/control128.mjs and e2e/profile128.mjs with Node and Chromium. Use the separate archive_verification.json for final ZIP hashes and extraction results. The original frozen.sha256 captures working-copy endings. release_sources.sha256 covers distributed source bytes.
