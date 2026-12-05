# Phase 3 engineering audit: vectorization and geometry analysis

- Audit date: 2026-12-05
- Workspace: `E:\StichAi`
- Branch baseline: `main`, starting at `edd45cd feat(engine): complete color segmentation and validation`
- Runtime: Windows, Python 3.11.7. Python 3.12 remains unverified.

## Scope and architecture

Phase 3 adds pixel-boundary vectorization and geometry analysis to the independent `stitchai-engine` package. Project-owned code traces the boundary of each foreground pixel cell. Shapely/GEOS is used for polygon validity/repair, guarded simplification, spatial indexing, and geometry operations. No embroidery engine, paid API, web service, or machine encoder is used.

A pixel `(x,y)` occupies `[x,x+1] × [y,y+1]`. The selected artwork or canvas bounds are centered, coordinates are converted to millimeters, and raster Y is flipped to positive physical Y. With no requested physical dimension, the recorded scale is 1 mm per pixel; generated dimensions are therefore not calibrated to a real logo.

Phase 2's 8-connected foreground regions and 4-connected background holes remain the raster reference. Exact grid edges produce Polygon/MultiPolygon rings, including components, counters, and disconnected same-color shapes. Shapely repairs self-touching boundaries by default and records the change. Simplification is disabled by default. If explicitly enabled, it is accepted only after geometry validity, component/hole, area, boundary, and raster-reconstruction checks; otherwise it falls back to the unsimplified geometry with a warning.

Metrics include pixel and polygon area, mm², perimeter, centered bounds, centroid, representative point, rotated rectangle, principal orientation, aspect ratio, compactness, polygon interior rings, components, vertices, estimated local widths, skeleton pixels, endpoints, branches, and convergence. Distance transform and Zhang–Suen thinning are project-owned. Width estimates and region-quality classifications are marked approximate/advisory; no region is deleted or merged.

## Acceptance checks

| Check | Result |
|---|---|
| Existing tests and Phase 3 tests | 73 passed; one Starlette/AnyIO `BlockingPortal` deprecation warning |
| Engine install/import | Editable install succeeded; `stitchai-vectorize --help` and `import stitchai_engine` succeeded |
| Full synthetic CLI run | 18 of 18 inputs produced passing validation reports |
| Per-image raster reconstruction | Minimum IoU 1.000 across all 18 inputs |
| Foreground accounting and geometry overlap | All CLI inputs had assigned foreground and zero cross-color overlap |
| Determinism and JSON | Stable JSON round-trip test passed; repeated CLI run test passed |
| SVG output | Parsed as XML; contains actual SVG `path` elements and no embedded `image` elements |
| Coordinate transform | Artwork/canvas modes, centering, +Y up, aspect checks, and pixel/mm round trips tested |
| Repair and simplification | Repair deltas recorded; tolerance failures restore the original geometry and are tested |
| Noise cleanup | Disabled; source regions remain represented and warnings identify items for review |
| Push to GitHub | None |

The Phase 3 synthetic inputs under `datasets/synthetic/phase3/` include A/B/O/P/R counters, disconnected same-color regions, nearby intentional colors, low-quality JPEG, transparency, concave outlines, diagonal contacts, a nested island, a single white pixel, and thin details.

## Measured synthetic results

The final CLI command was `stitchai-vectorize --input datasets\synthetic --output outputs\phase3`. The run found 18 PNG/JPEG inputs, passed all 18, emitted 1,278 vector regions in total, and generated 380 files including per-design reports, masks, manifests, and the batch summary. The reported per-design processing times sum to 37.92 seconds; the slowest image was 18.23 seconds. The Windows process peak working set was 100,790,272 bytes (about 96.1 MiB) for the whole CLI process. It is process-wide, not a separate per-image peak. Optional Python tracemalloc is disabled by default because it adds runtime overhead and does not include native allocations.

Artifacts are under ignored `outputs/phase3/`. The batch summary is `outputs/phase3/phase3_run_summary.json`; each source has its own directory with the original input, normalized RGBA image, segmentation visualization, per-color masks, raw/output contours, polygon/hole rendering, skeleton and width views (with a fixed 0–5 mm color scale), quality visualization, SVG paths, vector-region JSON, metrics, segmentation statistics, validation, and performance report, and width-scale JSON legend.

### JPEG compression and the 81-region reference

The new low-quality Phase 3 JPEG produced 560 color regions using the vectorization CLI defaults (16 color maximum, merge threshold 0). All 560 remain. Five self-touching boundaries were repaired with 0 px² area change and 0 px boundary displacement. Minimum reconstruction IoU was 1.000. Quality heuristics classified 120 regions as possible compression artifacts, 411 for review, and 29 as normal. Those 537 warning entries are not assertions that the regions are artifacts; no cleanup was applied.

The separate compatibility audit re-ran `datasets/synthetic/synthetic_logo.jpg` with the documented Phase 2 default segmentation configuration (8 colors, CIE76 threshold 10, no component filtering). It reproduced 81 regions, vectorized all 81, passed validation at IoU 1.000, and removed none. The heuristic categories were 14 possible compression artifacts, 64 review, and 3 normal. See `outputs/phase3/synthetic_logo/jpeg_region_quality_81_fixture.json`. The main Phase 3 CLI configuration on that same JPEG generated 345 regions because it deliberately uses 16 colors and threshold zero; these are different configurations and are reported separately.

### Nearby intentional colors and CIE76 thresholds

The intentional red pair has CIE76 ΔE 8.576. The generated `color_merge_threshold_comparison.json` recorded:

| CIE76 merge threshold | Colors retained |
|---:|---:|
| 0 | 2 |
| 5 | 2 |
| 10 | 1 |
| 15 | 1 |

The vectorization CLI default is zero, which preserves the two exact intentional colors. Nonzero values remain configurable and can merge such shades when the distance is within the threshold.

### Topology and details

The A/B/O/P/R fixture produced five disconnected letter regions with seven polygon interior rings; all source raster holes were preserved and the result was valid. The separate nested-ring fixture retained its island and parent relationship. Diagonal contacts were represented as valid disconnected polygon components. Single-pixel white artwork and transparent logos were retained correctly.

For digital corner contacts, a valid OGC Polygon/MultiPolygon can have a different count of interior rings than the source's 4-connected raster-hole count. The implementation records polygon interior-ring metrics separately and verifies hole topology by rasterizing vector output and re-counting holes with the source connectivity rule. The supplied fixtures all reconstruct exactly. Downstream consumers must not substitute polygon ring count for the raster topology validation value.

## Complexity and dependencies

Default limits are 40,000,000 pixels, 1,000 regions, 250,000 total boundary edges, and 2,000,000 output vertices. Exceeding a limit is an explicit structured error; 1,000 regions is the default because region quality and nesting analysis use pairwise comparisons. The maximum limits have not been stress-profiled.

Shapely `>=2.0,<3` is the only new runtime dependency. The tested environment reports Shapely 2.1.2 and GEOS 3.13.1. Shapely is BSD 3-Clause licensed; GEOS is LGPL licensed. License records and packaging follow-up are in `docs/THIRD_PARTY_NOTICES.md`. Python 3.12 and deployment distributions are not verified.

## Remaining limitations

- No stitch paths, running/satin/tatami/underlay, density, pull compensation, sequencing, jumps, trims, color changes, STAI editing, stitch-accurate preview, DST/PES/EXP/JEF, database, UI, billing, or ML are implemented.
- SVG is a vector diagnostic preview, not an embroidery design or STAI document.
- Width/skeleton estimates and compression suspicion scores need validation against real artwork and physical sew-outs.
- The 1 mm/px fallback is not a measured physical size. Customer jobs must supply a dimension before physical geometry is meaningful.
- The vectorizer uses no automatic spatial cleanup. JPEG fragments remain and can increase work and warnings.
- Simplification is optional and tested on synthetic fixtures; the batch run used the default zero tolerance.
- No physical sew-out was performed. This work does not establish machine compatibility or production readiness.
