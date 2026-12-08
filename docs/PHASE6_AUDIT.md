# Phase 6 audit — deterministic tatami fill

## Baseline and scope

The uploaded Git checkout was clean at `92af89e` before Phase 6. Its 158 baseline tests passed in 12.48 s. The Phase 6 implementation plan was recorded before edits. The source and configuration of the running and satin engines were retained. All 100 Phase 5.1 output files were checked byte-for-byte against the previous delivery. Earlier commits remain in the Git history.

## Geometry, routing and status

Each selected Phase 3 region retains its millimeter geometry, holes, components and thread color. The engine checks topology, area, oriented bounding widths, narrow corridors, vertex limits and fragmentation advisories. Its reported width measurements are estimates. A negative half-row-spacing buffer that splits a connected component identifies a narrow corridor for review.

The explicit angle is modulo 180°. Auto mode ranks twelve angles in 15° increments by short intervals, excess intervals across rows, total intervals, movement lower bound and then angle. Each component has a centered parallel-row lattice. Polygon intersections yield connected line intervals. Tangential points produce no fill movements. Short intervals remain in the result with a reason. Candidate, interval and stitch limits bound work, and the CLI requires explicit selection for at most 16 regions.

Each interval retains both endpoints. Its subdivision count starts near length divided by the target stitch length and stays between the feasible minimum and maximum counts. Nonzero stagger phases add one subdivision where feasible, then shift interior stations by a bounded phase offset while preserving endpoint stitch lengths. Row parity reverses travel. A local connector is legal only between adjacent rows of the same component with a contained full segment and a valid stitch length. Otherwise the engine begins an independent path. The routing can be reversed deterministically.

The independent validator checks station placement and ordering, actual commands and destinations, source provenance, length, same-interval progression, stagger offsets, duplicate segments, close penetrations and local connectors. It uses full-segment containment with a 1e-8 mm numerical tolerance. An invalid generated path cannot receive supported status. A review can retain valid movements when the artwork has residual coverage or width concerns. Unsupported geometry retains a reason.

Coverage uses actual generated row movements, each modeled as a flat-ended band of width equal to the configured row spacing. Consecutive movements of one interval are coalesced for buffering. Local connectors are excluded. The union is measured before intersection with the source. Source intersection, raw overflow, uncovered components, largest gap, raw overlap with holes and individual component ratios are reported. Missing rows, uncovered isolated islands and short intervals remain visible. Curved boundaries can have positive modeled overflow even when every physical-coordinate movement is contained. These measurements describe planar geometry. No physical thread coverage or thread consumption was measured.

## Analytical fixtures and validation

| Fixture | Rows | Row movements | Local connectors | Row length | Modeled area |
|---|---:|---:|---:|---:|---:|
| 30 × 20 mm rectangle, stagger cycle 1 | 50 | 500 | 0 | 1,500 mm | 600 mm² |
| Same rectangle, stagger cycle 4 | 50 | 537 | 0 | 1,500 mm | 600 mm² |
| Same rectangle with centered 6 × 4 mm hole, cycle 1 | 50 | 480 | 0 | 1,440 mm | 576 mm² |

The first row is at −9.8 mm and the last at +9.8 mm. Each unstaggered stitch is 3 mm. The default pattern has 13 zero-phase rows with ten movements and 37 offset rows with eleven, giving 537. The 0.4 mm connector between adjacent straight row ends would fall below the 0.5 mm stitch minimum, so those rows remain separate paths. The hole fixture contains 60 generated intervals. Both reference areas agree within floating-point tolerance.

The installed CLI independently processed the rectangular-hole PNG at 30 mm width and reported 576 mm² covered, zero hole crossings, zero outside stitches and 0.4 mm row spacing. Of 26 files including the cleanup manifest, 25 matched byte-for-byte on a repeated CLI run. The timing and memory sidecar varied. The full suite on Linux Python 3.12.16 passed 192 tests in 14.07 s with one Starlette test-client deprecation warning. This includes 158 baseline cases, 32 focused tatami cases and two existing parametrized raster tests applied to the new fixtures.

## Synthetic benchmark

All 20 labeled cases were run. Each actual status matched the expected status. The 12 supported cases achieved 98.97–100% modeled area coverage. All five review cases retained their generated movements for inspection. The three unsupported cases produced no path. No generated benchmark path had a zero-length movement, a hole crossing or an out-of-region segment. The 20/20 figure is agreement with development-fixture labels. Independent customer artwork and sew-outs remain unevaluated.

| Case | Expected / actual | Angle ° | Rows | Paths | Movements | Connectors | Coverage % | Raw overflow mm² | Seconds | Peak KiB | Validation or reason |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| reference | supported / supported | 0.0 | 50 | 50 | 500 | 0 | 100.000 | 0.000000 | 0.1894 | 523.0 | Pass |
| staggered | supported / supported | 0.0 | 50 | 50 | 537 | 0 | 100.000 | 0.000000 | 0.1784 | 421.9 | Pass |
| rotated | supported / supported | 37 | 50 | 50 | 537 | 0 | 100.000 | 0.000000 | 0.2041 | 421.1 | Pass |
| disk | supported / supported | 0.0 | 40 | 26 | 210 | 14 | 99.320 | 1.611327 | 0.0848 | 165.6 | Pass |
| ellipse | supported / supported | 0 | 26 | 10 | 183 | 16 | 98.996 | 2.260007 | 0.1134 | 132.0 | Pass |
| triangle | review / review | 0.0 | 35 | 34 | 132 | 0 | 99.224 | 0.874286 | 0.0685 | 123.4 | unfillable short intervals retained |
| L-shape | supported / supported | 0.0 | 30 | 30 | 82 | 0 | 100.000 | 0.000000 | 0.0357 | 95.8 | Pass |
| U-shape | supported / supported | 0.0 | 35 | 60 | 145 | 0 | 100.000 | 0.000000 | 0.0776 | 166.0 | Pass |
| star | review / review | 0.0 | 43 | 35 | 141 | 12 | 97.940 | 1.789978 | 0.0691 | 146.0 | unfillable short intervals retained |
| donut | supported / supported | 0.0 | 40 | 40 | 207 | 14 | 98.970 | 2.529496 | 0.0852 | 184.3 | Pass |
| rectangular-hole | supported / supported | 0.0 | 50 | 60 | 480 | 0 | 100.000 | 0.000000 | 0.1777 | 398.6 | Pass |
| two-holes | supported / supported | 0.0 | 50 | 80 | 529 | 0 | 100.000 | 0.000000 | 0.2017 | 457.1 | Pass |
| islands | supported / supported | 0.0 | 20 | 20 | 64 | 0 | 100.000 | 0.000000 | 0.0361 | 65.5 | Pass |
| narrow-neck | review / review | 0.0 | 10 | 20 | 54 | 0 | 99.338 | 0.000000 | 0.0338 | 60.4 | sub-row-width corridor separates usable fill areas |
| tiny-island | review / review | 0.0 | 51 | 50 | 537 | 0 | 99.993 | 0.000000 | 0.1591 | 420.8 | incomplete component coverage; unfillable short intervals retained; component narrower than one row spacing |
| thin-strip | unsupported / unsupported | — | 0 | 0 | 0 | 0 | — | — | 0.0013 | 1.9 | all components below usable fill width or area |
| self-intersection | unsupported / unsupported | — | 0 | 0 | 0 | 0 | — | — | 0.0001 | 1.1 | invalid or degenerate polygon |
| complexity-limit | unsupported / unsupported | — | 0 | 0 | 0 | 0 | — | — | 0.0022 | 5.3 | all candidate angles exceed complexity limits |
| logo | supported / supported | 90 | 40 | 47 | 169 | 0 | 100.000 | 0.600000 | 0.1495 | 166.1 | Pass |
| fragmented-jpeg | review / review | 0.0 | 13 | 2 | 4 | 0 | 62.625 | 1.907438 | 0.0104 | 15.9 | incomplete component coverage; unfillable short intervals retained; large modeled boundary overflow; source region has fragmentation advisory |

The summed per-case generation and validation time was 1.878 s. The maximum per-case traced Python allocation was 523.0 KiB. Timing excludes fixture setup and rendering. Tracemalloc excludes native GEOS allocations. The fragmented JPEG pipeline took 2.108 s to preprocess and vectorize into 197 regions. Only its explicitly identified benchmark region was filled.

For the staggered rectangular reference, buffering each stitch separately took a median of 40.88 ms across three trials. Buffering contiguous runs took 4.82 ms, with the same modeled area of 600 mm². This is a comparison of coverage construction on one fixture. Full per-case statistics, counts, raw overflow and failure reasons are in `outputs/phase6/benchmark_summary.json`.

## Files, dependencies and reproduction

- New engine modules under `packages/embroidery-engine/src/stitchai_engine/` include `tatami.py`, `tatami_models.py`, `tatami_validation.py`, `tatami_cli.py` and `tatami_debug.py`. The common stitch type gained tatami and the package registers the CLI entry point.
- New fixtures are under `datasets/synthetic/phase6/`. Dedicated tests and benchmark are `tests/test_tatami.py` and `scripts/benchmark_phase6.py`. README, AGENTS, spec, architecture, design format, testing strategy, research, tasks and roadmap were updated.
- The implementation uses existing Shapely/GEOS primitives for clipping, containment and unions and the existing raster pipeline. Stitch planning, stagger, routing, validation policy and diagnostics are project code. No new runtime dependency was added.
- CLI output for the raster reference is in `outputs/phase6/raster_hole/`. The benchmark includes `reference/`, `staggered/`, `rectangular-hole/` and `logo/`. The 25 diagnostics include input/provenance, candidates, rotated geometry, scanlines, intervals, directions, stagger, needle points, connectors, length and coverage layers, statistics and validation. In a vector-only job `original.png` represents the supplied vector geometry. Raw input pixels are available only when an image was supplied.

The following commands use forward-slash paths and run from the checkout root in either Linux or Windows PowerShell, with project and test dependencies installed:

```sh
python -m pip install -e packages/embroidery-engine
python -m pytest -q
python scripts/benchmark_phase6.py
stitchai-tatami --input datasets/synthetic/phase6/rectangle_with_hole.png --width-mm 30 --list-regions
stitchai-tatami --input datasets/synthetic/phase6/rectangle_with_hole.png --width-mm 30 --region-id region-9735c3afaacc-000000-000000-00003840 --stagger-cycle 1 --output outputs/phase6/raster_hole
```

For saved Phase 3 geometry, use `--vector-json` in place of raster input and dimensions. Specify `--auto-angle` for angle search and repeat `--region-id` for multiple regions. Angle and row-spacing defaults are engineering settings pending material calibration.

## Acceptance and Phase 7 readiness

The full baseline, analytical references, angle selection, deterministic output, hole and component isolation, safe connector tests, configurable length constraints, review status, independent coverage, benchmark target and diagnostic requirements passed on the synthetic corpus. The narrow corridor retains a review warning despite its high overall area coverage. All unsupported inputs remain accounted for in the denominator.

Proceed to Phase 7 development with explicit review and unsupported outcomes. Raster-arc satin extraction, pointed satin caps, fragmentation of JPEG artwork, complex lettering decomposition, Windows Python 3.12 verification and physical sew-outs remain open. Actual underlay, pull compensation, global sequencing, machine encoding, commercial throughput and sew-out quality remain outside this phase.
