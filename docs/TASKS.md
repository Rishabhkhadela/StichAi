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

## Phase 4 and later

- [ ] Deterministic running-stitch path generation and geometry tests.
- [ ] Satin, tatami, and underlay algorithms with physical sew-outs.
- [ ] Sequencing, jumps, trims, color changes, pull compensation, and machine/hoop limits.
- [ ] Editable STAI, stitch-accurate preview, and DST encoder with independent parser checks and sew-outs.
- [ ] Web UI, auth, projects, API uploads/jobs, database/storage, billing, more machine formats, and ML strategy recommendations after the deterministic baseline.
