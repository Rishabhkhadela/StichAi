# Roadmap

1. Foundation and safe raster intake: implemented and tested on Python 3.11.7. Python 3.12 remains unverified.
2. Deterministic color segmentation: implemented with exact/seeded Lab quantization, CIE76 merging, alpha masks, connected components, holes, warnings, limits, and local debug CLI. Synthetic audit is complete; licensed real-logo validation remains.
3. Vectorization and geometry analysis: implemented with project-owned pixel-boundary tracing, polygon holes/components, centered pixel-to-mm transforms, validity repair, optional guarded simplification, geometry metrics, approximate centerline widths, advisory region-quality analysis, SVG diagnostics, fixtures, tests, and CLI outputs. Synthetic audit is recorded in `docs/PHASE3_AUDIT.md`.
4. Running-stitch generation: implemented with deterministic geometry, selectors, validation, CLI diagnostics, tests and synthetic benchmarks. Licensed artwork evaluation and physical sew-outs remain.
5. Satin: a bounded deterministic column engine is implemented and audited in `docs/PHASE5_AUDIT.md`; automatic pixel-art decomposition, customer-logo evaluation and physical sew-outs remain. Tatami and underlay are still planned.
6. Editable STAI documents, versioning, and stitch-accurate previews.
7. DST encoder with independent parser validation and physical sew-outs.
8. SaaS UI, authentication, projects, PostgreSQL/Supabase, object storage, Redis/Celery, billing, and operational hardening.
9. PES/EXP/JEF and ML strategy recommendations only after a deterministic, labeled baseline.

No phase is production-ready without physical sew-outs on representative machines, fabrics, stabilizers, and threads.

## Phase 5.1 checkpoint

The straight-column coverage regression meets its provisional target. Automatic raster arc handling and tip-width decisions remain bounded. Use the acceptance results in `PHASE5_1_AUDIT.md` when deciding Phase 6 scope. Physical embroidery validation remains open.
