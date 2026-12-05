# Testing strategy

## Implemented

pytest covers PNG/JPEG decoding, alpha, opaque white preservation, explicit composite, size limits, corrupt/signature-mismatched data, EXIF orientation, denoising, decompression bomb normalization, API health and shared schema. Segmentation tests cover Lab reference values, transparent RGB exclusion, configurable alpha threshold, exact palette, preprocess integration, stable IDs, disconnected objects, holes, CIE76 merges, seeded K-means repeatability, minimum coverage accounting, explicit component noise filtering, complexity errors and invalid configuration. Fixtures are deterministic synthetic logo files, not customer artwork. Phase 2 also covers similar colors at CIE76 thresholds 5/10/15, JPEG artifact quantization, CLI artifact completeness, transparent artwork, disconnected same-color regions and multiple letter counters.

## Planned

Evaluate segmentation against a licensed and diverse logo corpus; inspect antialias boundaries, small details, transparent edges, white artwork and JPEG artifacts. Add property tests for mask partitioning and topology, randomized repeatability, malformed raster fuzzing, and runtime/memory profiling near configured limits. Later geometry needs invariants for finite mm coordinates, holes, positive stitch lengths and hoop bounds. Export requires independent parser checks and physical sew-outs across machines and materials. Software tests alone do not establish production readiness.
