# StitchAI Phase 12.4 engineering audit

**Local software checks passed. Hold Phase 13 training and production release.** More illustrations now reach geometric planning. Strict export remains limited by cuts, machine-grid constraints and topology. No operator approval, physical sewing, cloud deployment or training occurred.

## Checkpoint

The clean local main branch started at c88ca4cf8cfcdfce7876b04e3b207e8974a1acbc. GitHub main resolved independently to d5f8aa265775df3e37b8360daad1a65ac3777f8d. Phase 12.3 was local. The full project retains both commits and archived branches. Check git log -1 or repository_checkpoint.json for the new commit. There was no push or new GitHub CI run.

Engine 0.7.0 adds contour-2 under STAI 1.0.0. Historical readers and planners retain prior version paths. All 8,539 historical output files matched their SHA-256 inventory, including the older 4,079. The verification ZIP corresponds to outputs/phase12.4. Source hashes are checked before assessment. The fixed 144 used their existing settings. The baseline matched all prior per-input status, strict eligibility and first rejection records.

## Digital conversion

| Fixed cohort | Inputs | STAI before → after | Strict before → after | Current grid / cut / hoop first |
|---|---:|---:|---:|---:|
| Original | 20 | 19 → 19 | 8 → 8 | 1 / 5 / 1 |
| Development | 48 | 45 → 45 | 17 → 17 | 10 / 8 / 0 |
| Former locked | 16 | 15 → 15 | 6 → 6 | 2 / 2 / 0 |
| Newer drawings | 36 | 35 → 35 | 3 → 4 | 4 / 17 / 1 |
| Observed Lucide illustrations | 24 | 9 → 24 | 0 → 1 | 12 / 6 / 0 |
| Total | 144 | 123 → 138 | 34 → 36 | 29 / 38 / 2 |

Strict conversion went from 23.61% to 25.00%. All 34 previous strict cases remained eligible. The original 84 stayed at 31 (36.90%), below the 40-case goal. The 20-case result stayed at 40%. The native file count includes review and unsupported records. The final classification was 105 supported plans, eight review, 25 unsupported and six stopped at the region limit. Among the 105, 36 passed strict export. Grid-first cases can also contain mandatory cuts. Of the 29 grid-first cases, only one was cut-free. The six remaining representation-limit failures are fragmented JPEG variants and noisy weave. No allocation failure was established.

Each accepted file was regenerated from verified STAI, decoded independently and checked for segment containment against its own source guard. Detected protected-hole crossings and unauthorized stitch overflow both totaled zero. Rejected cases had no ordinary DST. All per-artwork comparisons, region features, first failures, target dimensions, masks and recovery decisions are in root_cause_analysis_144.json. Nulls denote measurements that could not be made after rejection or within the skeleton budget. The grid and hoop fields record completed certification only.

## Engineering results

- All 15 former illustration resource failures reached native generation without increasing the 64-region limit. Single-ink normalization preserved alpha and recorded pigment differences. See [topology](TOPOLOGY_AWARE_SEGMENTATION.md). The 24 now include 19 supported plans, five unsupported and one strict export.
- Diamond retained its counter and reached 240 stitches, 97.69% modeled coverage and zero trims, down from nine. Circular seal reached 194 stitches, 97.51% and zero trims, down from 15. Both had a maximum decoded coordinate error of approximately 0.05 mm. See [row planning](COMPLEX_ARTWORK_DECOMPOSITION.md).
- Mountain reached 97.92% modeled coverage and needs seven cuts. Camera reached 97.82% and 99.09% on its two regions with 16 cuts and a grid failure. Bike still has unsupported strokes. These outcomes cannot certify physical quality.
- For the original 15 cut-study inputs, 70 trims became 67. Holes-2 fell from 17 to 15 and multicolor-3 from two to one. Across the 89 plans supported in both runs, 323 became 250. Newly supported cases are excluded only from this matched trim analysis. The complete benchmark retains all failures. Color changes and exposed travel remain strict barriers.
- Two mixed plans were selected. Block I still needs a trim. Plus has no trims but fails grid containment. See [mixed planning](MIXED_STITCH_STRATEGY.md). At 12, 20 and 28 mm, respectively, 6, 2 and 2 of 20 block glyphs exported. Only the 20 mm set belongs to the fixed 144. The [lettering matrix](ADVANCED_LETTERING.md) shows every result.
- The pointed sample retains 3.125 mm² under the 1 mm satin minimum. Its terminal width is 0.25 mm. Changing this tip into an unsupported line would alter the artwork. It remains rejected. The [JPEG comparison](PALETTE_FIDELITY.md) also leaves the fragmented source rejected.
- Twelve independently sourced DejaVu pictographs were frozen separately. All 12 produced native records, four were blocked by cuts, five needed review, three were unsupported and none passed strict export. See independent_evaluation.json and independent_detail.json. The assets differ in source from Lucide and the project drawings. They are rendered symbols, with some related motifs, no operator digitization and no customer accuracy inference. They are now observed regression data.

## Verification

Linux x86-64 used Python 3.12.16, Node 24.24.0, npm 11.21.3 and software-rendered Chromium 158.0.8127.0. PostgreSQL 16.2, Redis 6.2.14, Celery and disposable identities served hosted tests. The local app used its own new runtime, SQLite, a private directory and a spawned worker. A first isolated test invocation could not reach the temporary database. Recreating services in the same test environment resolved it.

| Gate | Baseline | Final |
|---|---:|---:|
| Python | 381 in 102.57 s | 403 in 104.00 s |
| Frontend | 48 | 49 |
| TypeScript, ESLint, production build | Passed | Passed |
| Local browser workflow | Passed | Passed |
| Hosted browser workflow | Previous evidence only | Passed in 48.2 s |

One Starlette TestClient deprecation warning remains. Regression expectations were updated for engine version 0.7.0 and two formerly unsupported illustrations. Mountain and Camera now require supported native plans, measured coverage, retained holes and rejection of machine files. Bike remains unsupported. A new test distinguishes the cut-free grid rejection from a logical cut. No original test was removed.

Cumulative 144-case assessment time rose from 156.72 to 179.43 seconds. Sampled process RSS rose from 106.09 to 107.93 MB. Runs included rendering, decode and verification under concurrent workloads. Affected mixed trials were measured again after bounding floating-point coverage at one. No eligibility changed. Sampling can miss short peaks.

Standalone scenarios A–W passed. Native Windows X remains blocked. Startup was 0.702 s and idle server RSS 78.34 MB. Maximum sampled child-plus-server RSS reached 178.96 MB. PNG, JPEG and multicolor submit-to-preview times were 1.67, 1.58 and 2.34 s. The restored workspace recovered four jobs and matched the downloaded DST. See [verification](WINDOWS_VERIFICATION.md), standalone_acceptance_matrix.json and local/local_performance_report.json.

All 105 pixel references matched. Four paired runs measured only a 0.19% median cold redraw improvement at 100k, below 30%. See [profiling](SIMULATOR_RENDER_PROFILING.md). [Heap analysis](BROWSER_MEMORY_INVESTIGATION.md) identified retained performance records but did not establish stable memory. Hosted Supabase identity and storage, Docker execution, staging, Windows process behavior, machine-specific trims and physical tests remain unverified.

## Operator evidence and next steps

The strict sample ZIP contains the 36 fixed-set successes. The sew-out ZIP includes ten strict controls and one isolated experimental multicolor control. Three jumps cannot guarantee a cut. Each packet has the exact DST hash, independent decoding, thread order and a pending operator record. Record firmware, hoop clearance, actual material stack, stabilization, needle and thread, measured dimensions, defects and authorized photographs. The [reference protocol](INDEPENDENT_DATASET_COLLECTION.md) separates machine, geometry and operator decisions.

Use separate clean evidence directories. Run the Python and web gates in TESTING_STRATEGY.md. From c88ca4c run evaluate123.py with its output root redirected to a fresh directory. Place that evidence under outputs/phase12.4/baseline/eval in an isolated copy of the new checkout. Run python scripts/evaluate124.py, python scripts/extra124.py, python scripts/report124.py and python scripts/samples124.py. Never regenerate the frozen inputs or overwrite an earlier assessment. Use scripts/local_browser123.py with a fresh setup root and explicit --out. For future independent evaluation reserve new artwork before tuning.
