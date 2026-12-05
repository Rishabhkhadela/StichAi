# Tasks

Updated 2026-12-05.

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

## Phase 5 and later

- [ ] Satin rails, width-aware stitch angles, pull compensation and sew-outs.
- [ ] Tatami fill and underlay geometry with density/angle controls and sew-outs.
- [ ] Sequencing, jumps, trims, color changes, hoop and machine constraints.
- [ ] Editable STAI/versioning and stitch-accurate preview.
- [ ] DST with independent parser/sew-out checks; PES/EXP/JEF later.
- [ ] Web UI, auth, projects, uploads/jobs, database/storage, Redis/Celery, billing and operations.
- [ ] ML recommendations only after labeled deterministic-baseline data/evaluation.
