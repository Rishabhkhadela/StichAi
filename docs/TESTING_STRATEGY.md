# Testing strategy

## Executed coverage

The pre-Phase-4 full suite contained 73 passing cases on Python 3.11.7, with one pre-existing Starlette/AnyIO deprecation warning. Phase 4 adds strategy, geometry, selector, validation, serialization and CLI tests; the latest full result is in the Phase 4 audit. Tests cover image decoding and safety, alpha/background behavior, deterministic segmentation, Lab references, merge thresholds, masks/regions, Phase 3 geometry and diagnostics, API health, and shared schemas.

Phase 3 geometry checks cover centered pixel-boundary transforms and round trips, artwork/canvas bounds and aspect ratio, exact pixel area, disconnected components, diagonal contacts, holes, single pixels, deterministic random binary masks, validity repair and measured change, Euclidean distance, Zhang–Suen thinning, region widths, letter counters, nested regions, nearby intentional colors, JPEG fragmentation, explicit exclusions, simplification fallback, stable JSON, and complexity errors. The CLI test parses SVG XML and checks actual path elements, no embedded image, required artifacts, report values, and repeat-run manifest behavior.

The suite uses committed synthetic fixtures under `datasets/synthetic/phase3`; it does not establish performance or quality on customer artwork. `docs/PHASE3_AUDIT.md` records CLI batch results and limits.

## Limits and further validation

The vectorizer caps images at 40 million pixels, regions at 1,000, total boundary edges at 250,000, and output vertices at 2 million by default. Memory and runtime should be profiled at those upper limits before deployment. The Windows CLI records process peak working set; optional `--trace-python-memory` reports Python-traced allocations with extra overhead and excludes native buffers.

Python 3.12 remains unverified. No embroidery stitch paths, encoder parser checks, or physical sew-outs exist. Later machine-format acceptance requires independent parser validation and sew-outs on representative machines, fabric, stabilizer, and threads.


## Phase 4 executed coverage

Tests cover the 40 mm single/double/bean numerical contract; horizontal, vertical, diagonal, multi-segment, acute-corner, circle and closed-rectangle paths; short/long/zero/invalid/complex paths; endpoint, corner, deviation and bounds checks; simplification; deterministic IDs/JSON; polygon holes, concavity, disconnected shapes, unbranched and branched skeletons; user paths; existing vector JSON input, actual CLI artifacts, and manifest-scoped cleanup.

Benchmarks use synthetic L-shape, lettering with counters, circular outline, disconnected objects and largest-region-only JPEG. Windows working set is a whole-process high-water observation; tracemalloc covers generation-only Python allocations and excludes native buffers. Shapely deviation is estimated by quarter-segment sampling. Neither performance nor synthetic geometry establishes customer quality. Python 3.12 and sew-outs remain unverified.
