# Phase 11 engineering audit

## Decision

Local backend acceptance passed. The implementation is ready for internal client integration with a disposable environment. Production release remains blocked on hosted-service verification, operational hardening and physical validation. Phase 12 was not started.

## Baseline and changes

The checkout began clean on main at 1303a22, already synchronized with origin/main. The original suite passed 266 tests in 16.28 s. Repeating with the project Pillow constraint gave 266 in 17.03 s. SHA-256 comparison covers 1,458 files in Phase 5.1, 6, 7, 8, 9 and 10, including the Phase 10 simulations. All matched. No engine source or historical diagnostics were changed.

The API package now contains config, auth, db, storage, pipeline, jobs, worker, maintenance and HTTP routes. The initial Alembic revision creates 14 UUID tables with restrict foreign keys. Other additions include the root Dockerfile and Compose stack, CI, Python client, integration harness, benchmark and tests. See the Git diff against 1303a22 for exact file names. Direct version pins and licensing decisions are in services/api/requirements.txt and docs/THIRD_PARTY_NOTICES.md.

## Verification

**309 passed in 45.490 seconds**, including 43 new backend cases and 28 named security regression cases. No skips or failures. The existing Starlette HTTPX test-client deprecation warning remains. Linux Python 3.12.16, SQLAlchemy 2.0.45, Alembic 1.17.2, PostgreSQL 16.2, Redis 6.2.14 and Celery 5.6.2 were used locally. PostgreSQL used a fresh cluster. Upgrade, schema comparison, disposable downgrade and re-upgrade all passed. Redis answered PING. A separate dispatcher and two Linux prefork children processed actual messages. Package installation built the API, schemas and engine. Uvicorn served /docs and /openapi.json. Chromium 138 rendered 24 operations using locally supplied Swagger UI assets. See outputs/phase11/swagger.png.

The initial failure investigation fixed UUID conversion in maintenance, separated signing and verification keys in a negative test and corrected the expected response for a version with a newer cancelled job. The final tests validate tenant isolation, archive access, role permissions, duplicate submissions, bad signatures, key changes, corrupt objects, bounded JSON, malicious input, cancellation during publication and failure recovery. Isolated identity injection is limited to the test harness. Signed HTTP tests used local asymmetric keys. Supabase Storage transport was mocked. No live Supabase project was accessed.

## Acceptance evidence

| Area | Outcome |
|---|---|
| API, identity and authorization | Passed locally. /api/v1 includes 22 private operations. Liveness and readiness are separate. No user-selected identity or role. JWT and membership checks cover download paths. |
| Upload and versioning | Raw PNG/JPEG validated and stored privately with generated names and hashes. Immutable API versions retain config and engine identity. Aspect fixes physical height. |
| Pipeline | Actual Phase 1–10 functions process all regions. Geometry-dependent outline, satin or tatami decisions are logged. No fallback or artificial stitches. |
| Job execution | Independent workers, durable events, polling, idempotency, transaction locks and attempt fencing verified. Execution, design and machine outcomes are distinct. |
| Dispatch fault | An injected broker exception left a durable queued job. A later scan dispatched it. Tests also cover duplicate delivery. No full network partition or failover drill. |
| Interruption and cancellation | Test killed prefork children after RUNNING, advanced the database deadline and verified recovery on attempt two with one DST. Cancellation during a real private write exposed no artifacts. |
| Storage failure | Injected failure during DST write withheld all artifact rows. Tests verified bounded automatic retry, explicit retry and orphan dry run. |
| Native, DST and scene | Native replay and independent binary decoding retained. Protected hole survived as an interior ring. Strict trims blocked that sample’s DST. Rejected designs retained inspection. |
| Quantization | Near-hole fixture used the native integration boundary. Rounded raster exercised HTTP rejection and native retention. No public native upload exists. |
| Determinism | Repeat source produced identical STAI, DST, thread chart, scene, HTML and preview hashes. Timing-bearing validation JSON and its manifest differed as expected. |
| Limits and monitoring | Admission caps, bounded workers, duration checks and request/stage logging implemented. 4,000 square pixels decoded in about 443 ms. 4,096 square exceeded the pixel ceiling. 4,097 by 1 exceeded the dimension limit. 10 MiB plus one byte was rejected. This measures intake only. |
| CI and infrastructure | Docker configuration and test workflow delivered. Docker engine unavailable here. No CI execution, container startup, Windows run or external deployment verified. |

## Benchmark classifications

All 29 labeled synthetic workflow outcomes matched in the final run. Expectations include rejection. The machine labels were finalized following exploratory runs. This is regression coverage of these fixtures, not an independent estimate of conversion accuracy. The 20 image cases produced seven machine exports, seven supported native designs blocked by machine checks, two reviews, three unsupported designs and one resource failure. The repeated case is included. The native and operational cases remain separate. Timing includes local harness work and varies with the number of sample downloads.

| Case | Input | Expected and observed execution / quality | Machine | Stitches | Seconds | Reason |
|---|---|---|---|---:|---:|---|
| single | HTTP PNG | SUCCEEDED / SUPPORTED | EXPORTED | 408 | 1.042 | — |
| multi | HTTP PNG | SUCCEEDED / SUPPORTED | REJECTED | 436 | 0.948 | logical trim incompatible with ordinary export |
| running | HTTP PNG | SUCCEEDED / SUPPORTED | REJECTED | 26 | 0.222 | quantized stitch outside authorized geometry or inside hole |
| straight | HTTP PNG | SUCCEEDED / SUPPORTED | EXPORTED | 148 | 0.469 | — |
| rounded | HTTP PNG | SUCCEEDED / SUPPORTED | REJECTED | 161 | 0.797 | quantized stitch outside authorized geometry or inside hole |
| rectangle | HTTP PNG | SUCCEEDED / SUPPORTED | EXPORTED | 408 | 0.722 | — |
| hole | HTTP PNG | SUCCEEDED / SUPPORTED | REJECTED | 369 | 1.094 | logical trim incompatible with ordinary export |
| islands | HTTP PNG | SUCCEEDED / SUPPORTED | REJECTED | 284 | 0.844 | logical trim incompatible with ordinary export |
| layers | HTTP PNG | SUCCEEDED / SUPPORTED | REJECTED | 548 | 0.736 | logical trim incompatible with ordinary export |
| transparent | HTTP PNG | SUCCEEDED / SUPPORTED | EXPORTED | 322 | 0.637 | — |
| white | HTTP PNG | SUCCEEDED / SUPPORTED | EXPORTED | 408 | 0.774 | — |
| jpeg | HTTP JPEG | SUCCEEDED / SUPPORTED | EXPORTED | 408 | 0.711 | — |
| fragmented | HTTP JPEG | FAILED / PENDING | REJECTED | — | 0.143 | RESOURCE_LIMIT_EXCEEDED |
| corridor | HTTP PNG | SUCCEEDED / REVIEW | REJECTED | 0 | 0.592 | EXPORT_NOT_ELIGIBLE |
| arc | HTTP PNG | SUCCEEDED / UNSUPPORTED | REJECTED | 0 | 1.052 | EXPORT_NOT_ELIGIBLE |
| pointed | HTTP PNG | SUCCEEDED / UNSUPPORTED | REJECTED | 0 | 0.233 | EXPORT_NOT_ELIGIBLE |
| lettering | HTTP PNG | SUCCEEDED / UNSUPPORTED | REJECTED | 0 | 0.363 | EXPORT_NOT_ELIGIBLE |
| hoop | HTTP PNG | SUCCEEDED / SUPPORTED | REJECTED | 408 | 0.988 | usable hoop exceeded |
| review | HTTP PNG | SUCCEEDED / REVIEW | REJECTED | 0 | 0.589 | EXPORT_NOT_ELIGIBLE |
| repeat | HTTP PNG | SUCCEEDED / SUPPORTED | EXPORTED | 408 | 0.786 | — |
| near-hole | native integration | SUCCEEDED / SUPPORTED | REJECTED | 1 | 0.005 | quantized stitch outside authorized geometry or inside hole |
| red-blue-red | native integration | SUCCEEDED / SUPPORTED | REJECTED | 3 | 0.008 | logical trim incompatible with ordinary export |
| invalid | upload | HTTP 422 | — | — | 0.010 | INVALID_IMAGE |
| oversized | upload | HTTP 413 | — | — | 0.006 | UPLOAD_TOO_LARGE |
| cancel | queued | CANCELLED / PENDING | REJECTED | — | 0.022 | — |
| queue interruption | injected broker error | QUEUED / PENDING | PENDING | — | 0.031 | — |
| duplicate | concurrent HTTP | SUCCEEDED / SUPPORTED | EXPORTED | 408 | 0.724 | — |
| cross workspace | authenticated GET | HTTP 404 | — | — | 0.008 | ARTIFACT_NOT_FOUND |
| storage failure | injected write failure | FAILED / PENDING | REJECTED | — | 1.330 | STORAGE_UNAVAILABLE |

The per-case JSON includes artifacts, warnings, boundary timings where applicable and cumulative driver RSS high-water marks. The case harness uses ASGI requests with direct invocation of the same worker function to isolate classification and injected errors. The separate load series uses the real broker and Celery. Native red–blue–red preserves block order. The strict profile refuses its required logical trim.

## Measured load

Linux x86-64 AMD EPYC 9V74 host, approximately 9.7 GiB visible memory. A 120 × 16 synthetic column generated 148 penetrations. Eighteen submitted jobs completed on attempt one. Repeated status queries and health checks remained responsive. TestClient excludes internet latency and external identity lookup. API-side SQL instrumentation counted 2,600 statements in this polling run. No repeated artifact name occurred within a successful attempt. One worker child reached a sampled 116.2 MiB RSS and the driver high-water mark was 135.9 MiB. Sampling can miss transient peaks.

| HTTP operation | Count | p95 ms |
|---|---:|---:|
| Health | 81 | 4.602 |
| Create project | 11 | 13.952 |
| Upload | 11 | 12.199 |
| Submit | 18 | 19.120 |
| Poll | 298 | 9.964 |

Both provisional p95 targets passed for this local workload. Submit target was 500 ms and poll target was 300 ms.

| Submitted | Batch seconds | Mean wait ms | Mean processing ms | Mean rendering ms | Mean publication ms |
|---|---:|---:|---:|---:|---:|
| 1 | 1.090 | 464 | 395 | 105 | 7.7 |
| 2 | 0.995 | 289 | 379 | 102 | 6.6 |
| 5 | 2.798 | 1,034 | 351 | 90 | 5.9 |
| 10 | 5.063 | 2,464 | 329 | 85 | 5.7 |

## Limitations and next decision

The engine remains limited on raster arcs, pointed caps, complex lettering and fragmented JPEGs (62.625% earlier coverage). Narrow corridors may be unfilled. Hidden travel uses direct contained segments. Material and penetration settings remain experimental. Curved, rounded and variable-width satin may fail quantization. Four earlier Phase 9 expectations disagreed with digital output. Strict trim handling limits ordinary multicolor exports. Physical trim behavior, machine compatibility and all sew-outs remain unverified.

Standalone DST cannot reconstruct original artwork, RGB, strategies or underlay. Simulation is approximate for time and appearance. Static and browser shading differ, full redraws exceed the provisional 30 FPS budget and 50k–100k browser playback remains unmeasured. No customer corpus was used.

Live JWKS rotation and private bucket access, hosting and network policy, Windows, container builds and production capacity remain open. No automated hosted purge, public member management, SQL row policies or regulatory claims. Local retention is conservative. No signed URL or force-export route. Legacy STAI engine version 0.4.0 is paired with configuration schema 1. Drain queues across incompatible revisions. Some limits check output after allocation. Larger-image and sustained-load trials still need constrained workers and monitoring.

## Reproduction

Read LOCAL_DEVELOPMENT_GUIDE.md, API_SPECIFICATION.md and TESTING_STRATEGY.md. The design policy is in PIPELINE_ORCHESTRATION.md. See JOB_PROCESSING_SPECIFICATION.md, AUTHORIZATION_POLICY.md, STORAGE_SPECIFICATION.md and API_SECURITY.md for operational contracts. All diagnostics are under outputs/phase11/. Open single/simulator.html offline. Compare review, hole, near-hole and hoop. The example IDs come from a disposable database. Generate new IDs with scripts/client11.py. The package includes Git history. Phase 11 is local only.
