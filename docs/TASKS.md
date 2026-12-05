# Tasks

Updated 2026-12-05.

## Phase 1: foundation and preprocessing

- [x] Monorepo structure, AGENTS.md and product documentation.
- [x] Installable, framework-independent engine package.
- [x] PNG/JPEG signature and decoder validation; byte/pixel limits; EXIF orientation; RGBA and alpha preservation; explicit compositing; optional median denoising.
- [x] Synthetic raster fixtures, minimal FastAPI health endpoint and Windows setup.
- [x] Regression tests; Pillow decompression-bomb errors normalized to ImageValidationError.
- [ ] Verify Python 3.12 (development and tests use Python 3.11.7).
- [ ] Physical sew-out (no stitch generator exists).

## Phase 2: color segmentation and audit

- [x] Configurable alpha foreground mask; transparent RGB ignored; opaque white retained.
- [x] sRGB to CIELAB D65/2-degree conversion, exact-color path and seeded deterministic weighted K-means.
- [x] Configurable maximum colors and seed; default cap 8.
- [x] CIE76 Euclidean merge threshold; default 10; configurable minimum color coverage and per-color binary masks.
- [x] 8-connected scanline components, cropped region masks and 4-connected hole counts.
- [x] Optional component filtering; exclusions and warnings explicitly account for removed foreground.
- [x] Stable color/region IDs; pixel, run, region and output-mask-memory complexity limits.
- [x] Five new synthetic fixtures: transparent/white foreground, letter counters, disconnected islands, intentional nearby colors and JPEG compression artifacts.
- [x] Installable segmentation CLI and deterministic debug artifact writer; exact input copy, preprocessed/quantized artwork, color masks, connected-region image, palette and stats/config JSON.
- [x] CIE76 comparison at 5, 10 and 15; default 10 retained both intentional nearby colors in the supplied fixture.
- [x] Repeatability, disjoint masks, complete foreground accounting, holes, artifact completeness and stale-output replacement covered by tests.
- [x] Full suite: 45 passed, 1 third-party deprecation warning on Python 3.11.7.
- [x] Local artifacts generated for all 7 synthetic raster files under outputs/phase2/ (Git-ignored).
- [ ] Validate defaults on a licensed real-world logo corpus; synthetic results do not establish customer-artwork quality.
- [ ] Verify Python 3.12.

## Later phases

- [ ] Region editing, topology-preserving contours and pixel-to-mm transform.
- [ ] Running, satin, tatami and underlay generation with geometry tests and physical sew-outs.
- [ ] Sequencing, jumps, trims, color changes and machine/hoop constraints.
- [ ] Editable STAI documents, stitch previews and DST export.
- [ ] Web UI, authentication, projects, database/storage/jobs, billing, more machine formats and future ML recommendations.
