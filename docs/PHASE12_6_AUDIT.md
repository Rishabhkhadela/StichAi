# StitchAI 12.6 engineering audit

**Local digital checks passed. Native Windows acceptance is blocked. Physical approval is pending. Hold Phase 13 and public rollout.**

## Provenance

Started on clean main at 719ccc68c0b3135f7fcf63b3e8936f96a1725fad after checking the extracted 12.5 tree against the checkout. GitHub main was observed at b1d8e2b. Preserve both local commits. No push was performed. The release hash is in repository_checkpoint.json and archive_verification.json. Evidence paths below are relative to outputs/phase12.6. The fixed baseline used the actual prior code. SHA-256 verification covers 21,876 prior files. Historical results were kept intact.

## Digital results

| Measure | 12.5 rerun | 12.6 |
| --- | ---: | ---: |
| Fixed inputs ingested | 144 | 144 |
| Verified native documents | 138 | 138 |
| Supported plans | 105 | 107 |
| Review / unsupported | 8 / 25 | 8 / 23 |
| Ordinary strict DST | 52 | 67 |
| First block from grid / cuts | 17 / 34 | 8 / 30 |
| First block from plan / hoop / resource | 33 / 2 / 6 | 31 / 2 / 6 |
| Logical cuts | 274 | 168 |
| Separate bounded grid failures | 19 | 7 |
| Cumulative case seconds | 243.89 | 185.50 |
| Maximum sampled process MB | 101.39 | 104.80 |

The 60-file provisional target was exceeded. All 52 prior files matched the original bytes and fresh baseline. Input hashes and configurations matched. Gains came from curved-2, holes-2, Award, BookOpen, Feather, Flame, Heart, Key, Leaf, Moon, Music, glyph-S, wave, small-cross and Mountain. The five fixed groups returned 9 regression, 21 development, 6 former locked, 19 new development and 12 Lucide strict files. These are observed cases.

rejection_matrix_144.json preserves both outcomes for each design including all 92 initial rejections. All 17 grid-first cases also had cuts. First compiler messages and separate grid feasibility answer different questions. Some plans have a feasible alternate placement under detached travel and still have no faithful ordinary encoding. The independent diagnostic checks every cut with its source, destination and reason. Seven remaining grid failures in that diagnostic also have cuts.

## What changed

- For single-layer reversible fill, build a symmetric endpoint visibility matrix, then reverse contiguous subchains touching a cut. The search uses at most 180 paths, 12 starting orders, 36 moves per order and three proposed orders. Full sequence replay decides eligibility. Original validated paths keep their direction or reverse together with their endpoints. Exact-length ordering short-circuits connector search without widening the prior limits.
- For auto-only interrupted routes, a second grid-aware plan can fit fill intervals inside each unchanged region, including rectangular satin candidates at least 2 mm across. Neighbor checks, region identity, thread order, cut rules and coverage still apply. An unresolved cut stays a cut. Automatic open single columns can fall back to a fully validated fill if taper, branching, compression and width guards permit. No speculative skeleton expansion, arbitrary branch ownership or unverified trim convention was introduced.
- The generic machine checks and old native verification paths remain. See MACHINE_EXPORT_SAFETY.md. Across the 144 plus 48 additional cases, 84 strict files yielded 22,563 decoded stitches and 5,357 attached jump records checked independently, with zero protected-void hits. The maximum fixed-set grid error was 0.070486 mm. The umbrella trial that still failed quantized containment was declined.
- The JPEG study compares the original palette, four-neighbor consensus and a bounded 3 × 3 median-neighbor proposal. The last one changes only solid interiors within local Lab limits and chooses existing colors. At eight colors fragmented-1 went from 739 to 694 regions, while fragmented-0 rose from 605 to 607. The six original resource failures remain. Proposals require review, preserve the alpha plane and never replace the source. segmentation_report.json includes component counts, counters, color errors, timing and RSS observations. No claim of preserved semantic detail follows from alpha equality.
- PIPELINE_PERFORMANCE.md details canonical proof reuse, stage timings, the discarded renderer candidate and two sustained browser sessions. INDEPENDENT_ARTWORK_EVALUATION.md records the 24-case holdout. Observed Liberation improved from 2 to 10 of 12 and DejaVu from 0 to 1 of 12. Only 6 of 24 new inputs exported. The holdout is now observed.

## Verification

Linux x86-64, Python 3.12.16, Node 24.24.0, npm 11.21.3 and Chromium 158. Baseline 424 Python and 50 frontend tests. Final 442 Python in 107.88 seconds and 51 frontend tests. One Starlette test-client deprecation warning remains. TypeScript, ESLint, Next production build, standalone browser and hosted browser passed. Hosted QA used disposable local database and queue services. The initial concurrent baseline attempt contended for services and was rerun in isolation.

Two existing assertions changed. Mountain previously required rejection. Its test now requires independent regeneration and precise machine bytes on the validated new plan. The local persistence regression now checks the selected 0.8.0 native planner separately from the 0.9.0 runtime and still compares settings, plans, commands and DST. An initial full run caught this distinction. The subsequent full run passed. The new frontend regression protects quarter seek.

The extracted release candidate used a fresh non-root Linux workspace with Unicode and spaces. Studio ran without Docker, hosted credentials or external conversion services. Startup took 0.70 seconds and lettering, JPEG and multicolor previews took 1.60, 1.58 and 1.57 seconds. The browser exercised authorization, port collision, actual conversions, progress, cancellation, immutable retry, playback, downloads, rejection, restart and restored download equality. Separate automated tests exercised corruption, traversal and interruption. The child rechecks the exact bytes before processing. The controller keeps one active worker and one pending job, retries transient Windows sharing failures only, rejects device names and cleans interrupted staging folders. Native Windows remains untested. Follow WINDOWS_RELEASE_VALIDATION.md.

## Reproduction and remaining work

Use a fresh output root for every run. Keep the archived measurements read-only. With the development environment configured, invoke scripts/evaluate125.py with --out and --split for development, regression, new_development, former_locked, independent, pictographs and locked. Use the starting commit for baseline and the release commit for final. Run scripts/report126.py baseline, then scripts/report126.py without arguments and with combine. The frozen challenge uses scripts/evaluate126.py once. Run counters126.py, samples126.py, palette126.py and evidence126.py after collecting the paired profiles and browser measurements. See the verification archive for the saved inputs, per-case files, logs, timing methods, tests and browser captures. Run the local launcher from the complete project ZIP.

Sixteen ordinary operator packs and one isolated experimental control are pending physical approval. Each packet has checksums and an operator record. Machine-specific behavior, registration, distortion, lettering, thread breaks and sewn results remain unknown. New representative data and real Windows and machine evidence are the next gates. No model training, billing or public deployment was added.
