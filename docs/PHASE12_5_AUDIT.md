# StitchAI Phase 12.5 engineering audit

**The fixed digital export target passed. Native Windows, physical validation, cold redraw and release readiness remain open.** The release keeps the current standalone and hosted architectures. There was no deployment, training or GitHub push.

## Checkpoint and reproducibility

Local main and GitHub HEAD both resolved to b1d8e2b9d851173a65365f3b9ddefc45d26ce355. The checkout was clean. Its source tree c89775ea89d9f4e10a0aa52d4a013b151728e3c5 matched archived cb27b4b. Engine 0.8.0 uses contour-3 and STAI 1.0.0. Older version paths remain available. The distribution checkpoint records the local release hash. Reprocessing creates a new version.

Before edits the original 8,539 historical hashes passed. The new inventory covers all 15,168 pre-phase output files. The baseline reproduced the status, settings, native generation, strict results and reasons for all 144 fixed inputs and the 12 observed pictographs. No benchmark settings or historical artifacts were replaced.

## Digital results

| Cohort | Cases | Native | Strict before | Strict after | Cut / grid / hoop first after |
|---|---:|---:|---:|---:|---:|
| Original | 20 | 19 | 8 | 8 | 5 / 1 / 1 |
| Development | 48 | 45 | 17 | 19 | 7 / 9 / 0 |
| Former locked | 16 | 15 | 6 | 6 | 3 / 1 / 0 |
| Later drawings | 36 | 35 | 4 | 16 | 6 / 3 / 1 |
| Observed Lucide | 24 | 24 | 1 | 3 | 13 / 3 / 0 |
| Fixed total | 144 | 138 | 36 | 52 | 34 / 17 / 2 |
| DejaVu regression | 12 | 12 | 0 | 0 | 4 / 0 / 0 |
| New Liberation Sans | 12 | 12 | — | 2 | 8 / 0 / 0 |

All fixed inputs were ingested. Both runs had 105 supported plans, eight review, 25 unsupported and six region-budget failures. The strict rate increased from 25.00% to 36.11%. All 36 retained files were byte-identical. Sixteen additional exports passed. The round-trip checks detected no protected-hole intrusion or unauthorized stitch overflow. The largest point displacement was 0.070486 mm. Independent verification also checked 11,007 decoded stitches and 2,075 attached jump records against continuous source guards and bounded background voids. The locked set added 677 stitches and 242 attached jumps to that check. No ordinary export was written for rejected artwork.

Logical cuts fell from 455 to 274. Of the 38 original cut-first cases, 14 now export, 11 had color changes and five also failed the bounded lattice analysis. Of 29 original grid-first cases, 28 also had cuts. Two now export and ten are cut-first. The final diagnostic lattice found 19 infeasible cases within its search, all with cuts. A budget limit remains inconclusive. See rejection_matrix_144.json for the complete paired record. A decoded file is conclusive when ordinary rounding succeeds but the general fallback graph would exceed its limit.

- [Global planning](GLOBAL_MACHINE_GRID_PLANNING.md) checks shared endpoints, closure, full segments, guards, owner cells, hoop and thread state. The normalizer and independent decode remain mandatory.
- [Sequencing](CUT_AWARE_SEQUENCING.md) tests contained visible links, retaining dependency and color barriers. [Trim feasibility](TRIM_FEASIBILITY.md) explains the certificate scope, firmware uncertainty and operator trials. Added top stitches may change sheen and density. Quantization statistics count only additions at encoding.
- [Contour traversal](COMPLEX_CONTOUR_TRAVERSAL.md) covers Cloud, TreePine, protected voids and mixed cells. No mixed strategy won the final fixed comparison. Running, satin, tatami and underlay keep their earlier restrictions.
- [Lettering](CURVED_LETTERING.md) separates the observed 13/20 block result from the held-out 2/12. The independent DejaVu set still has five review, three unsupported and four cut rejections. None of these results measures customer accuracy.

## Fidelity and cost

The review-only four-neighbor proposal requires at least three opaque neighbors within CIE76 distance six. It preserves alpha and isolated pixels, reports per-color components, holes, neighboring color differences and error against the unfiltered source. On the fragmented JPEG, eight-color regions fell from 708 to 611 and mean error from 6.57 to 6.54. Noisy weave fell from 694 to 690 at mean error 5.49. Two-color proposals achieved 50 and 25 regions but mean errors reached 20.29 and 18.78. No proposal was applied. All six production limits remain.

Cumulative per-case processing for the 144 increased from 161.19 to 207.92 seconds, about 29%. Maximum sampled individual process RSS rose from 100.16 to 100.86 MB. These include verification and rendering under concurrent workloads. They are neither elapsed batch time nor total machine memory. More routing work and repeated replay are costs to address.

## Verification and remaining gates

| Check | Baseline | Final |
|---|---:|---:|
| Python 3.12.16 | 403 in 103.95 s | 424 in 111.23 s |
| Frontend | 49 | 50 |
| TypeScript, ESLint, production build | Passed | Passed |
| Standalone browser and restore | Passed | Passed |
| Disposable hosted browser | 49.1 s | 48.1 s |

The first baseline run could not reach a database in another execution environment. The repeat ran the services in the same isolated session. One existing Starlette TestClient deprecation warning remains. A new test initially assumed a fixed start on a rotatable loop. It now verifies the actual repeated coordinates and closure. A second assumed polygon interiors could count all counters. The independent complement test identified both 96 mm² voids in the block eight. Two former mixed rejection examples now assert full alternate tatami validation and byte replay. Version tests expect 0.8.0 and retain explicit historical coverage.

Linux, Node 24.24, npm 11.21.3 and Chromium 158 served the application checks. PostgreSQL, Redis, Celery and disposable identities were used only for hosted workflows. The new local installation used Python and Node in a spaced Unicode directory with SQLite and one spawned child. Startup took 0.602 s, idle RSS 76.85 MB and sampled combined peak 176.97 MB. PNG, JPEG and multicolor preview times were 1.66, 1.55 and 2.31 s. Restore recovered four jobs and matched the exported bytes. Standalone scenarios A–W passed on Linux. [Windows execution](WINDOWS_RUNTIME_VALIDATION.md) remains blocked.

The [renderer experiment](SIMULATOR_RENDER_OPTIMIZATION.md) preserved 105 pixel comparisons but was 6.35% slower at 100k and was discarded. [Two 15-minute sessions](BROWSER_MEMORY_ANALYSIS.md) show browser timing retention. There is no leak-free conclusion.

The sample archive holds 52 fixed strict outputs. Thirteen strict operator packets and one isolated experimental control have pending approval, checksums, profiles, charts, operator records and independent decoding. No actual photographs, physical measurements or machine approval exist. [Phase 13 remains on hold](PHASE13_READINESS.md).
