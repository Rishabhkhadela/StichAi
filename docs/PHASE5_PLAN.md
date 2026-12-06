# Phase 5 implementation plan: proprietary satin stitch generation

Baseline (2026-12-06): commit 918192e, clean tree, Python 3.11.7, 115 tests passed. Existing warnings: Starlette/AnyIO BlockingPortal deprecation and a pytest cache write warning from the read-only workspace session. Python 3.12 remains unverified.

## Ordered work

1. Preserve the Phase 1–4 baseline and common `StitchPoint`, `StitchCommand`, `StitchPath`, and validation vocabulary. Add satin models as validated, JSON-compatible domain types with stable IDs and provenance.
2. Build a deterministic skeleton graph from the existing project-owned Zhang–Suen result. Identify components, endpoints, branches, cycles and ordered chains; estimate tangents/normals and optional bounded smoothing. Never prune source geometry silently.
3. Add per-region satin suitability metrics and explicit statuses. Treat existing width/reliability values as approximations, do not invent confidence scores, and retain unsupported regions with reason codes.
4. Implement explicit two-rail correspondence first: normalize orientations, arc-length sample independently, pair monotonically, and validate degeneracy/crossing. Implement automatic rails only for single, hole-free, unbranched regions where normal cross-sections have exactly two justified polygon-boundary intersections. Reject ambiguity.
5. Generate endpoint-inclusive alternating rail penetrations with separately recorded same-rail spacing and alternating progression. Preserve the source rails; report incompatible length/width/spacing constraints rather than clamping geometry.
6. Independently validate all needle positions and full stitch segments against the intended polygon, including holes, lengths, spacing, direction changes, crossings, limits, and stable serialization. Keep failed outputs marked invalid and reviewable.
7. Add focused fixtures and tests, including the 30 mm × 4 mm analytical rectangle (151 positions, 150 movements, about 4.005 mm diagonal movements), explicit/automatic straight, curved and variable-width columns, and rejection cases.
8. Add `stitchai-satin` with explicit region/rail selection and complexity caps. Generate only computed geometry in JSON/SVG/PNG diagnostics and safely clean only manifest-owned outputs.
9. Run deterministic synthetic benchmarks, record supported and unsupported outcomes, update all Phase 5 documentation and truthful task status, then run the complete suite and diff/license checks.
10. Create the requested local commit only after the acceptance criteria verified by tests pass. Do not push.

## Scope guard

The MVP will not claim universal automatic satin decomposition. Automatic rails are limited to geometries that pass the stated cross-section and containment checks. Branched/closed skeletons, holes, disconnected or concave ambiguous sections, over-wide columns, and other unsupported inputs remain intact and receive structured unsupported results. Tatami, underlay, sequencing, pull compensation, machine encoders, and sew-out qualification remain out of scope.
