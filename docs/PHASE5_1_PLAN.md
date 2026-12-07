# Phase 5.1 implementation plan

Baseline checkpoint: `830923d feat(engine): implement satin stitch generation`, clean working tree, Python 3.11.7, 137 tests passing. Python 3.12 remains unverified. Preserve all Phase 5 files and outputs under `outputs/phase5/`; Phase 5.1 artifacts belong under `outputs/phase5_1/`.

## Confirmed defect and root cause

The saved straight raster result has 123 needle positions, 122 movements, 24.2384106 mm rail lengths, and no stitch-validation errors. The artwork is 30 mm wide. The actual centerline endpoints at approximately ±12.1192053 mm span only 80.7947% of the artwork's 30 mm longitudinal extent. The automatic rail code builds its station domain from the caller-supplied skeleton line, samples only within that interval, and trims ambiguous terminal cross-sections inward. It does not extend skeleton endpoints to polygon end caps and no existing result model measures the unrepresented artwork. Stitch-segment containment therefore passes while the satin envelope omits both ends.

## Ordered work

1. Preserve and reproduce the Phase 5 baseline: run the full suite and all 12 benchmark cases with outputs routed to `outputs/phase5_1/baseline/`. Record each case's expected support label, observed result, validation, coverage where an envelope exists, and rejection rationale.
2. Add validated, backwards-compatible models for endpoint-extension diagnostics and geometric coverage. Add a configurable minimum area coverage ratio (provisional 0.95), distinguish path validity from coverage status, and keep new fields optional for older serialized results.
3. Add deterministic, bounded endpoint extension for an ordered open centerline. Estimate endpoint tangents from stable local windows, intersect only the outward ray with the source polygon, find the first exit from the polygon, and stop before terminal width/stitch constraints become degenerate. Reject ambiguous, hole-crossing, reversing, or out-of-polygon extensions. Preserve original and accepted extended centerlines separately.
4. Improve normal estimation and cross-section correspondence using arc-length/tangent windows and adaptive station intervals bounded by cross-section displacement, curvature, width change, stitch limits, and complexity caps. Retain the existing exact geometry checks and reject unresolved discontinuities.
5. Build end geometry only from valid adjacent cross-sections. Use their quadrilateral cells (and validated terminal cells where possible) as the geometric envelope; never use a convex hull. Intersect/difference against the complete source polygon, including holes, and measure area coverage, overflow, disconnected uncovered components, longitudinal coverage, and terminal gaps.
6. Make an otherwise valid path `review` when the configured envelope-coverage target is not met. Keep physical thread coverage, sewability, and artwork completeness separate from path validity and geometric envelope coverage.
7. Extend independent validation for repeated/zero movements, terminal concentration, cell validity/overlap, holes, overflow, and coverage consistency. Preserve every existing check and report warning counts consistently.
8. Add manifest-owned Phase 5.1 SVG/PNG/JSON diagnostics at 1200–1600 px with physical scale, legend, true vector geometry, source/rails/centerlines/envelope/uncovered/overflow/path layers, and no fabricated stitch rendering. Never rewrite Phase 5 artifacts.
9. Add analytical and synthetic regressions for flat/rounded/tapered caps, explicit 30×4 mm rails, extension safety, area/longitudinal coverage, holes/concavities, curved/S-shaped/variable-width columns, deterministic sampling, artifact generation, and rejection behavior.
10. Re-run the same 12 original cases plus focused new cases, compare baseline and improved coverage/status/spacing/runtime/memory, update project docs and `docs/PHASE5_1_AUDIT.md`, then run the entire test suite and `git diff --check`.
11. Create local commit `fix(engine): improve satin coverage and endpoint handling` only if acceptance checks justify it. Do not push.

## Safety and acceptance boundary

Endpoint extension is limited to geometry-supported simple columns and may stop short of a degenerate tip. Every proposed needle movement must still pass the existing polygon and machine-independent length constraints. When coverage conflicts with those constraints, retain the uncovered geometry and report why. A synthetic benchmark classification target is not evidence of customer-logo accuracy. No machine encoder, sew-out claim, Phase 6 fill method, frontend, storage, database, or paid service is in scope.
