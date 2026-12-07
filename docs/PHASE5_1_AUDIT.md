# Phase 5.1 satin coverage audit

## Outcome

The 30 mm raster column meets the provisional 95% geometric area target. Both ends of its skeleton were extended by 2.880795 mm. The final path passes every movement check and retains a measured 0.197368 mm start gap. The straight-column defect is addressed. The raster arc remains a false rejection and the pointed-cap result requires review.

## Baseline and root cause

The two uploaded ZIPs were byte-identical. The uploaded branch was main at `830923d`, following `918192e`, `f6e55ae`, and `edd45cd`. It included the saved Phase 5.1 plan and uncommitted model changes. Both were retained. A separate extraction of committed HEAD passed all 137 tests in 7.59 s on Linux with Python 3.12.16. The prior Windows run had reported 137 tests in 9.18 s on 3.11.7. Re-running the original 12-case benchmark reproduced four passing, eight review or unsupported. The original benchmark raster uses **40 mm**. Its separate CLI regression uses **30 mm**.

The graph orders skeleton pixels between its degree-one endpoints. On the rounded raster its endpoints lie at ±12.119205 mm. Phase 5 assigned rail stations over that skeleton’s length alone, then could trim invalid terminal sections inward. It had no mechanism to sample the artwork beyond those endpoints. The validator checked every emitted movement but had no measurement for artwork omitted by the column. The saved plan preceded the engine changes. All 20 original Phase 5 output files matched the uploaded bytes after the sprint.

## 30 mm rounded artwork

| Measurement | Phase 5 | Phase 5.1 |
|---|---:|---:|
| Source area | 123.586685 mm² | 123.586685 mm² |
| Source dimensions | 30 × 4.172185 mm | 30 × 4.172185 mm |
| Envelope / intersection area | 101.127144 mm² | 122.759330 mm² |
| Uncovered area | 22.459541 mm² | 0.827354 mm² |
| Area coverage | 81.8269% | 99.3305% |
| Generated axial span | 24.238411 mm | 29.802632 mm |
| Longitudinal coverage | 80.7947% | 99.3421% |
| Start / end gap | 2.880795 / 2.880795 mm | 0.197368 / ~0 mm |
| Length of each rail | 24.238411 mm | 30.458612 mm |
| Needle positions / movements | 123 / 122 | 152 / 151 |
| Mean stitch length | 4.176913 mm | 4.123826 mm |
| Mean same-rail spacing | 0.397351 mm | 0.402257 mm |
| Uncovered components / largest | 2 / 11.229771 mm² | 3 / 0.668427 mm² |
| Overflow / crossings / outside movements | 0 / 0 / 0 | 0 / 0 / 0 |

Rail length includes travel around the narrowing cap. The revised straight column has same-rail spacing of 0.394737–0.559161 mm against the existing 0.4 mm target and 0.25 mm tolerance. Its alternating direction change reaches 174.58°. Its maximum cross-section rotation is 0°. An independent exact 30 × 4 mm box yields 151 positions, 150 movements, 0.2 mm progression, 0.4 mm same-side returns and 100% envelope coverage within numerical tolerance.

## Generation and validation

- An outward ray follows a local terminal tangent. Extension requires a simple contained open centerline, a stable chord, an exterior hit inside the distance bound and a contained extension segment. Automatic processing rejects holes and disconnected polygons. The result retains original, extended, and trimmed centerlines plus both endpoint decisions.
- Cross-sections use the unique connected clipped interval containing the current station. Invalid terminal sections can be trimmed. An invalid internal section rejects the candidate. Sampling adjusts to rail length, local rotation and rail travel. A bounded inward offset can keep connecting quadrilateral cells inside the original polygon. The validator rechecks final path lengths, width, crossings, containment, cell validity, cell overlaps, overflow, gaps and endpoint concentration. A return spacing below 25% of the configured target in the first or last two returns triggers an endpoint concentration error.
- The envelope is the union of valid adjacent section cells. Area coverage is intersection area divided by full source area with holes preserved. Difference in each direction gives uncovered and overflow area. Counts and largest area refer to connected uncovered polygons above 1e-9 mm². Longitudinal coverage applies to collinear section midpoints projected along their common axis. Curved columns report terminal tangent gaps and omit the global axial ratio. The endpoint gap threshold uses the configured geometry tolerance.
- Stitch path validity, envelope status, residual artwork area, and physical embroidery quality have separate meanings. `meets_target` records residual artwork even when the path is accepted. `review` retains geometry and warnings for inspection. Validation warning totals include emitted generation warnings of warning severity and validator warnings. The approximate widths in suitability assessments are separate advisory metadata. Machine embroidery behavior and physical thread coverage were not measured.

## Benchmark classification

The first 12 rows are the original fixtures. The last four add the actual 30 mm regression, a circular arc, a pointed tip, and a capsule. Both revisions used the same fixtures, dimensions, engine defaults for shared controls, process environment, and source selection. A dash means no envelope or no meaningful common projection axis. Phase 5 coverage was computed retrospectively from actual Phase 5 cross-sections. Whether the engine accepted a case and whether its envelope passes independent inspection are reported separately.

### Baseline

| Fixture | Mode | Expected | Engine | Path validation | Area | Axial | Movements | Assessment |
|---|---|---|---|---|---:|---:|---:|---|
| straight-reference (30 × 4 mm rectangle) | explicit | yes | supported | pass | 100.00% | 100.00% | 150 | supported and valid |
| tapered-variable-width (asymmetric variable width) | explicit | yes | supported | pass | 100.00% | — | 151 | supported and valid — 0.000658 mm² of artwork remains outside the envelope |
| hole-crossing-rejection (rails spanning a hole) | explicit | no | review | fail | 100.00% | 100.00% | 150 | correctly rejected unsupported geometry — needle position or full stitch segment leaves source polygon — envelope overflow 4 mm² |
| sinusoidal-variable-column (smooth S) | automatic-centerline | yes | supported | pass | 98.84% | — | 172 | supported but invalid envelope — 1.606133 mm² of artwork remains outside the envelope |
| straight_column.png (40 mm rounded rectangle) | automatic-raster | yes | supported | pass | 81.83% | 80.79% | 162 | supported but incomplete coverage — envelope area coverage below configured target, longitudinal coverage below configured target, terminal gap exceeds geometry tolerance |
| curved_border.png (open raster arc) | automatic-raster | yes | unsupported | no path | — | — | 0 | incorrectly rejected supported geometry — narrow sections need explicit rail review |
| tapered_variable_column.png (unbranched raster taper) | automatic-raster | yes | unsupported | no path | — | — | 0 | incorrectly rejected supported geometry — rail correspondence has an internal discontinuity near 3.3840 mm |
| simple_letter_stroke_I.png (over-width rectangle at 40 mm scale) | automatic-raster | no | unsupported | no path | — | — | 0 | correctly rejected unsupported geometry — estimated width exceeds maximum satin width; tatami or explicit decomposition is a future task |
| branched_letter_A.png (branched letter) | automatic-raster | no | unsupported | no path | — | — | 0 | correctly rejected unsupported geometry — skeleton has branch points; a single opposing-rail column is ambiguous |
| letter_O_hole.png (closed loop with hole) | automatic-raster | no | unsupported | no path | — | — | 0 | correctly rejected unsupported geometry — closed-loop centerlines are not supported in Phase 5 |
| wide_region.png (over-width rectangle) | automatic-raster | no | unsupported | no path | — | — | 0 | correctly rejected unsupported geometry — estimated width exceeds maximum satin width; tatami or explicit decomposition is a future task |
| fragmented_jpeg.jpg (fragmented JPEG selected region) | automatic-raster | no | unsupported | no path | — | — | 0 | correctly rejected unsupported geometry — automatic rails require one simple hole-free polygon; use explicit rails and containment validation |
| straight-30mm (original 30 mm regression) | automatic-raster | yes | supported | pass | 81.83% | 80.79% | 122 | supported but incomplete coverage — envelope area coverage below configured target, longitudinal coverage below configured target, terminal gap exceeds geometry tolerance |
| circular-arc (analytic annular segment) | automatic-centerline | yes | supported | pass | 98.11% | — | 104 | supported but invalid envelope — 1.135506 mm² of artwork remains outside the envelope |
| pointed-cap (flat start and triangular tip) | automatic-centerline | yes | supported | pass | 84.21% | 80.00% | 120 | supported but incomplete coverage — envelope area coverage below configured target, longitudinal coverage below configured target, terminal gap exceeds geometry tolerance |
| rounded-caps (capsule) | automatic-centerline | yes | supported | pass | 82.36% | 80.00% | 120 | supported but incomplete coverage — envelope area coverage below configured target, longitudinal coverage below configured target, terminal gap exceeds geometry tolerance |

### Improved

| Fixture | Mode | Expected | Engine | Path validation | Area | Axial | Movements | Assessment |
|---|---|---|---|---|---:|---:|---:|---|
| straight-reference (30 × 4 mm rectangle) | explicit | yes | supported | pass | 100.00% | 100.00% | 150 | supported and valid |
| tapered-variable-width (asymmetric variable width) | explicit | yes | supported | pass | 100.00% | — | 151 | supported and valid — 0.000658 mm² of artwork remains outside the envelope |
| hole-crossing-rejection (rails spanning a hole) | explicit | no | review | fail | 100.00% | 100.00% | 150 | correctly rejected unsupported geometry — needle position or full stitch segment leaves source polygon — envelope overflow 4 mm² |
| sinusoidal-variable-column (smooth S) | automatic-centerline | yes | supported | pass | 98.83% | — | 172 | supported and valid — 1.626821 mm² of artwork remains outside the envelope |
| straight_column.png (40 mm rounded rectangle) | automatic-raster | yes | supported | pass | 99.06% | 99.02% | 210 | supported and valid — 2.066800 mm² of artwork remains outside the envelope |
| curved_border.png (open raster arc) | automatic-raster | yes | unsupported | no path | — | — | 0 | incorrectly rejected supported geometry — narrow sections need explicit rail review |
| tapered_variable_column.png (unbranched raster taper) | automatic-raster | yes | supported | pass | 98.24% | — | 216 | supported and valid — 3.421249 mm² of artwork remains outside the envelope |
| simple_letter_stroke_I.png (over-width rectangle at 40 mm scale) | automatic-raster | no | unsupported | no path | — | — | 0 | correctly rejected unsupported geometry — estimated width exceeds maximum satin width; tatami or explicit decomposition is a future task |
| branched_letter_A.png (branched letter) | automatic-raster | no | unsupported | no path | — | — | 0 | correctly rejected unsupported geometry — skeleton has branch points; a single opposing-rail column is ambiguous |
| letter_O_hole.png (closed loop with hole) | automatic-raster | no | unsupported | no path | — | — | 0 | correctly rejected unsupported geometry — closed-loop centerlines are not supported in Phase 5 |
| wide_region.png (over-width rectangle) | automatic-raster | no | unsupported | no path | — | — | 0 | correctly rejected unsupported geometry — estimated width exceeds maximum satin width; tatami or explicit decomposition is a future task |
| fragmented_jpeg.jpg (fragmented JPEG selected region) | automatic-raster | no | unsupported | no path | — | — | 0 | correctly rejected unsupported geometry — automatic rails require one simple hole-free polygon; use explicit rails and containment validation |
| straight-30mm (original 30 mm regression) | automatic-raster | yes | supported | pass | 99.33% | 99.34% | 151 | supported and valid — 0.827354 mm² of artwork remains outside the envelope |
| circular-arc (analytic annular segment) | automatic-centerline | yes | supported | pass | 98.09% | — | 104 | supported and valid — 1.144993 mm² of artwork remains outside the envelope |
| pointed-cap (flat start and triangular tip) | automatic-centerline | yes | review | pass | 99.63% | 97.33% | 146 | supported but incomplete coverage — terminal gap exceeds geometry tolerance |
| rounded-caps (capsule) | automatic-centerline | yes | supported | pass | 99.59% | 98.69% | 153 | supported and valid — 0.472668 mm² of artwork remains outside the envelope |

### Totals and resource observations

| Run / mode | Expected supported / unsupported | Valid supported paths | Correct rejections | Accepted outright | Incomplete | Invalid generated paths | Errors | Mean / minimum accepted area coverage | Runtime | Peak traced Python memory |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline / all | 10 / 6 | 8 | 6 | 8 | 4 | 1 | 0 | 90.90% / 81.83% | 23.828 s | 13.54 MiB |
| baseline / automatic | 8 / 5 | 6 | 5 | 6 | 4 | 0 | 0 | 87.86% / 81.83% | 23.643 s | 13.54 MiB |
| baseline / explicit | 2 / 1 | 2 | 1 | 2 | 0 | 1 | 0 | 100.00% / 100.00% | 0.185 s | 0.20 MiB |
| improved / all | 10 / 6 | 9 | 6 | 8 | 1 | 1 | 0 | 99.14% / 98.09% | 25.340 s | 13.53 MiB |
| improved / automatic | 8 / 5 | 7 | 5 | 6 | 1 | 0 | 0 | 98.86% / 98.09% | 25.087 s | 13.53 MiB |
| improved / explicit | 2 / 1 | 2 | 1 | 2 | 0 | 1 | 0 | 100.00% / 100.00% | 0.253 s | 0.30 MiB |

One of ten expected supported geometries was incorrectly rejected. The raster arc’s estimated minimum width is 0.301 mm, with a median of 2.707 mm. The approximate-width gate requests explicit-rail review. Exploratory attempts to bypass that gate still produced discontinuous cross-sections. The shipped gate is preserved. At the pointed tip the 1 mm minimum column width forces a terminal gap of 0.8 mm. That path is valid and its geometric area coverage is 99.63%, but it remains incomplete. The six expected unsupported inputs were correctly withheld. The explicit hole test produces diagnostic invalid stitches with 4 mm² of envelope overflow. No invalid path received supported status.

Geometry classification was 15/16 (93.75%) counting an incomplete valid path as support for its geometry. A stricter calculation using only the final `supported` status gives 14/16 (87.50%), below 90%. On the original 12 cases the revised final-status score is 11/12. The eight outright accepted cases have mean area coverage of 99.14% and minimum 98.09%. Case-level movement counts, actual spacing deviations, stage times, validation and peak memory are in `benchmark_summary.json`. Memory is per-case tracemalloc peak. Native GEOS/Pillow allocations and operating-system peak RSS are outside this measurement. Timings are observed runs, not performance guarantees.

The circular arc’s actual inner/outer mean penetration spacings are 0.3500/0.4045 mm, and the S curve’s are 0.3337/0.4644 mm. The raster taper reached 98.24% area coverage. Width, spacing and curvature are calculated from the final correspondence and actual needle path. Physical penetration density on fabric remains unverified.

## Tests and deliverables

The final full suite passed 158 tests in 12.37 s on Python 3.12.16 with one Starlette test-client deprecation warning. All 137 former cases ran. The explicit CLI cleanup fixture spans 4 mm of a 5 mm source. Its expected exit code was corrected to 2 with an incomplete-coverage assertion. It still passes path validation and preserves unrelated files. The remaining 21 cases exercise the new geometry and diagnostics. The installed CLI reproduced 31 byte-identical output files on a repeat run. The remaining statistics file includes runtime and memory observations. The code uses the project's existing NumPy, Pillow and Shapely dependencies.

- Engine changes cover `satin_models.py`, `satin_geometry.py`, `satin_generation.py`, `satin_validation.py`, `satin_cli.py`, and new modules `satin_coverage.py` and `satin_diagnostics.py`.
- Benchmark and tests are in `scripts/benchmark_phase5_1.py`, `tests/test_satin_engine.py`, and `tests/test_satin_coverage.py`.
- Project guidance is updated in README, AGENTS, ENGINE_SPECIFICATION, ARCHITECTURE, TESTING_STRATEGY, TASKS, ROADMAP and RESEARCH. The saved plan accompanies this audit.
- Per-case raw results and measurements are under `outputs/phase5_1/baseline/` and `outputs/phase5_1/improved/`. The combined report is `outputs/phase5_1/benchmark_summary.json`. Both straight-column overlay sets are available in `outputs/phase5_1/baseline/straight_column/` and `outputs/phase5_1/straight_column/`.
- The improved CLI directory includes the requested original/extended centerlines, paired end-cap detail, extension view, envelope, overlay, uncovered and overflow rasters, needle detail, rail profile, structured coverage statistics, plus all legacy previews. Geometry views carry a physical scale. Output directories are included in the delivered ZIP and are Git-ignored by project convention.

## Reproduction

From the updated repository root with the engine and development dependencies installed, use PowerShell:

```powershell
python -m pytest -q
git worktree add --detach ../StichAi-phase5-baseline 830923d
python scripts/benchmark_phase5_1.py --baseline-root ../StichAi-phase5-baseline
stitchai-satin --input datasets/synthetic/phase5/straight_column.png --width-mm 30 --region-id region-1cb8ea1b4729-00001e-00000f-00000c3b --segmentation-profile vectorization --output outputs/phase5_1/straight_column
```

## Acceptance and readiness

The main regression, 95% area criterion, independent longitudinal measurement, hole and overflow checks, deterministic geometry, vector diagnostics, common stitch models and full tests passed. Synthetic geometry classification meets the 90% aim under the valid-path definition. Strict automatic acceptance falls short of that aim. The supplied artifacts retain the failing arc and partial tip. The Phase 5.1 suite was verified on Linux 3.12.16. The updated engine has not been retested on the user's Windows 3.11.7 installation.

Phase 6 design can proceed using explicit review and unsupported states at the boundary. Broader automatic satin acceptance should wait for raster-arc work and additional evaluation. No Phase 6 implementation, customer-artwork accuracy or physical sew-out result is part of this checkpoint.
