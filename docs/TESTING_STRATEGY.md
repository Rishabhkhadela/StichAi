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

## Phase 5 satin coverage

`tests/test_satin_engine.py` covers the exact 30 mm × 4 mm endpoint-inclusive reference; explicit rail reversal and unequal vertex counts; tapered variable width; an automatic S-curve; raster automatic extraction; branch/cycle topology; tangents/normals; bounded smoothing; hole crossing; rail crossing/degeneracy; narrow/wide rejection; full-segment containment; non-adjacent stitch crossings; deterministic JSON/IDs; PNG/JPEG fixtures; vector-JSON CLI input; required SVG/PNG/JSON outputs; and manifest-scoped repeat cleanup. The focused Phase 5 suite has 14 passing tests.

`python scripts\benchmark_phase5.py` reports explicit and automatic cases for the straight reference, taper, hole crossing, exact S-curve, straight/curved raster borders, letter strokes, branched A, O counters, wide shape, and fragmented JPEG. Unsupported cases remain in the report. Python tracemalloc is reset per case; Windows process working set is a process high-water observation and can include earlier cases. Synthetic geometry does not establish machine suitability or sew-out quality.

## Phase 5.1 regression and comparison

Run `python -m pytest -q` from the repository root. The analytical 30 × 4 mm rectangle checks 151 endpoint-inclusive penetrations, 150 movements, and 0.2 mm progression. The separate rounded raster regression measures coverage from its own 30 mm vector polygon. Tests cover endpoint containment, holes, concavities, overlapping cells, constrained tips, incomplete status, local rail spacing, repeatability, high-resolution diagnostics and CLI cleanup. A partial explicit path receives review even when every movement fits. The comparative benchmark retains all 12 Phase 5 cases and adds four. See `PHASE5_1_AUDIT.md` for the labels, procedure, and results.

## Phase 6 verification

Run `python -m pytest -q` and `python scripts/benchmark_phase6.py` with the engine installed. The exact rectangle and rectangular hole use analytical row stations, lengths, movement counts and area. Negative tests modify emitted movements, remove a generated row, and measure raw overflow. Other tests cover finite configuration, safe region selection, serpentine ordering, reversal, deterministic IDs, angle evaluation, complexity limits, independent components and repeat-run cleanup. Expected synthetic labels remain visible alongside actual outcomes.

## Phase 7 tests

Run `python -m pytest -q` and `python scripts/benchmark_phase7.py` from the repository root with the engine installed. Check mathematical references A–F, combined layer containment, provenance, asymmetry, topology and collision cases, deterministic output, raster CLI and stale strategy-view cleanup. Prior output hashes are recorded under outputs/phase7.

## Phase 8 regression checks

Run the complete suite and the labeled benchmark described in PHASE8_AUDIT.md. Tests enumerate the travel reference, verify required color revisits and precedence, replay malformed and mutated streams, and inspect the emitted diagnostics after a repeat run. Compare accepted original path coordinates in their legal orientation and test exposure independently of stitch containment. The benchmark checks repeatability and reports baseline-only and optimized planning time, plus a separate Python allocation trace.

## Phase 9

Run python -m pytest -q followed by python scripts/benchmark_phase9.py with the engine installed. For optional external byte-stream verification install pyembroidery==1.5.1 in a test environment. The benchmark records whether the external reader was available.

## Phase 10 simulation

Run python -m pytest -q and python scripts/benchmark_phase10.py with the engine installed. Optional browser tests use Playwright with a local Chromium executable selected by STITCHAI_CHROMIUM. Run python scripts/check_simulator_browser.py after generating benchmark scenes.

## Phase 11 backend

Use an empty isolated PostgreSQL database and Redis with the environment from LOCAL_DEVELOPMENT_GUIDE.md. Linux integration tests start two prefork children, kill disposable children during the interruption test and advance the lease for prompt reconciliation. Never share this test broker with other workers.

```bash
export STITCHAI_ENV=test STITCHAI_PROVIDER=local
export STITCHAI_ROOT="$(mktemp -d)"
alembic upgrade head
alembic check
python -m pytest -q
python scripts/benchmark_phase11.py
```

Without explicit test mode the service integration cases skip. Benchmarking uses the same test-only injected identity with a separate load workspace. Run the benchmark on a fresh database if unrelated jobs are present. The client uses ASGI TestClient. See PHASE11_AUDIT.md for the actual worker and fault-injection boundaries.

## Phase 12 Studio

Run FRONTEND_TESTING_GUIDE.md against isolated services. The real workflow covers submissions, authority boundaries, retry, cancellation, export and mobile interaction. Component tests isolate state and numeric bounds. Separate renderer checks measure red-blue-red chronology and 1k to 100k scenes.

## Phase 12.1

The active browser runner writes outputs/phase12.1. Run the real full stack first. STUDIO_PERF=1 bash scripts/fullstack12.sh uses a separate isolated database and test-only performance scenes. Run node e2e/pixels.mjs with the full historical archive from apps/web. The release audit includes reproduction instructions.


## Phase 12.2

See [Evaluation protocol](CONVERSION_EVALUATION.md) and [the release audit](PHASE12_2_AUDIT.md). Engine 0.5.0 adds strict grid candidates and traceable diagnostics. Create a new design version to reprocess older artwork. Existing authorization, attempt fencing and physical review requirements remain in force. Training and staging acceptance are pending.

## Phase 12.3

See [the audit](PHASE12_3_AUDIT.md) for tests and frozen evaluation commands. Use a new, empty local application root for scripts/local_browser123.py. Run hosted tests only against disposable migrated PostgreSQL and Redis.

## Phase 12.4

Use a disposable database and broker for the hosted integration suite. Keep local Studio data separate. Run python -m pytest -q with repository and scripts paths configured, then npm run check, npm run lint, npm test and npm run build in apps/web. Use scripts/fullstack12.sh only with a fresh absolute STITCHAI_EVIDENCE directory including the trailing slash. The specialized scripts and partitions are described in [the phase audit](PHASE12_4_AUDIT.md). Existing diagnostic scripts may default to earlier output paths. Use isolated checkouts and new evidence paths.

## Phase 12.5 reproduction

Use a fresh checkout and the test infrastructure above. Set PYTHONPATH to the engine and shared-schema src directories, services/api and scripts. Create a separate baseline checkout at b1d8e2b. Copy only the evaluation driver scripts/evaluate125.py into that checkout and use its --out option to direct the six observed splits to a fresh outputs/phase12.5/baseline folder in the candidate workspace. Keep each named output directory empty before assessment. Source images are hashed on read. Never regenerate locked inputs.

~~~sh
python scripts/evaluate125.py
python scripts/evaluate125.py --split locked
python scripts/report125.py baseline
python scripts/report125.py
python scripts/report125.py combine
python scripts/palette125.py
python scripts/counters125.py
python scripts/samples125.py
~~~

The one-pass locked command is for a frozen release. Once observed it becomes regression data. The full archive already includes these results. Use another checkout for reproduction. Browser performance and pixel harnesses require isolated output locations and the appropriate Git reference. The experimental patch is in render/tested_candidate.patch in verification. Use e2e/heap124.mjs with an absolute, fresh STITCHAI_EVIDENCE folder ending in a slash for each session, seeded with scripts/scene121.py. Never run the hosted test broker against real users.
