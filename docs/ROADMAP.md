# Roadmap

1. Foundation and safe raster intake: implemented and tested on Python 3.11.7. Python 3.12 remains unverified.
2. Deterministic color segmentation: implemented with exact/seeded Lab quantization, CIE76 merging, alpha masks, connected components, holes, warnings, limits, and local debug CLI. Synthetic audit is complete; licensed real-logo validation remains.
3. Vectorization and geometry analysis: implemented with project-owned pixel-boundary tracing, polygon holes/components, centered pixel-to-mm transforms, validity repair, optional guarded simplification, geometry metrics, approximate centerline widths, advisory region-quality analysis, SVG diagnostics, fixtures, tests, and CLI outputs. Synthetic audit is recorded in `docs/PHASE3_AUDIT.md`.
4. Running-stitch generation: implemented with deterministic geometry, selectors, validation, CLI diagnostics, tests and synthetic benchmarks. Licensed artwork evaluation and physical sew-outs remain.
5. Satin: a bounded deterministic column engine is implemented and audited in `docs/PHASE5_AUDIT.md`; automatic pixel-art decomposition, customer-logo evaluation and physical sew-outs remain. Underlay remains planned.
6. Proprietary tatami fill with bounded local routing and independent coverage validation. See `PHASE6_AUDIT.md`.

Later milestones include editable STAI documents, versioning, and stitch-accurate previews.
- DST encoder with independent parser validation and physical sew-outs.
- SaaS UI, authentication, projects, PostgreSQL/Supabase, object storage, Redis/Celery, billing, and operational hardening.
- PES/EXP/JEF and ML strategy recommendations only after a deterministic, labeled baseline.

No phase is production-ready without physical sew-outs on representative machines, fabrics, stabilizers, and threads.

## Phase 5.1 checkpoint

The straight-column coverage regression meets its provisional target. Automatic raster arc handling and tip-width decisions remain bounded. Use the acceptance results in `PHASE5_1_AUDIT.md` when deciding Phase 6 scope. Physical embroidery validation remains open.

Phase 7 design can consume local tatami paths and their explicit review states. Physical fabric behavior, global routing and machine encoding require separate validation.

## Phase 7 checkpoint

Local underlay, directional compensation and ordered region plans are implemented. Phase 8 design can consume separate paths and review states. Global routing, machine export, physical sew-outs and the earlier satin, lettering and JPEG limitations remain open.

## Phase 8 checkpoint

Global sequencing and independent replay are available for bounded, explicitly supplied layered plans. Phase 9 can begin designing machine-specific export against validated supported streams. Quantization, machine limits, physical trim behavior, fabric calibration and licensed artwork evaluation remain separate gates.

## Phase 9

Phase 9 provides a digital machine export baseline. Physical machine trials, broader reader compatibility, licensed artwork and material calibration remain separate milestones.

## Phase 10 simulation

Phase 10 adds digital stitch inspection and offline playback. Physical appearance calibration, vendor-specific behavior and licensed artwork evaluation remain open.

## Phase 11 backend

Phase 11 adds the first private backend workflow. Validate hosted authentication and storage, Compose and operational recovery before customer use. Phase 12 has a locally verified browser build.

## Phase 12 Studio

Complete hosted authentication, private storage, container, recovery and security verification before external trials. Improve large reverse seeks and test real devices. Phase 13 remains deferred.

## Phase 12.1

Use PHASE13_READINESS.md for the hold decision. Collect independent reference data only with appropriate rights. No Phase 13 training has begun.


## Phase 12.2

See [Training remains on hold](PHASE13_DATASET_READINESS.md) and [the release audit](PHASE12_2_AUDIT.md). Engine 0.5.0 adds strict grid candidates and traceable diagnostics. Create a new design version to reprocess older artwork. Existing authorization, attempt fencing and physical review requirements remain in force. Training and staging acceptance are pending.

## Phase 12.3

Keep Phase 13 on hold. Complete topology-safe segmentation, closed outlines, diverse permissioned references and real sew-outs first. See [readiness](PHASE13_READINESS.md).

## After 12.4

Target closed-curve grid feasibility and legal travel first. Add independent annotated art and expert trials. Repeat sustained browser sessions on native Windows, verify hosted operations independently and require operator review. Phase 13 remains on hold.


## Phase 12.5

Next gates are Windows execution, machine trials, evaluation on licensed real artwork, performance and independent labels. [Training and release remain on hold](PHASE13_READINESS.md).
