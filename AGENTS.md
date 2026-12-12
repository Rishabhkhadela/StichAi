# StitchAI instructions

- Build the proprietary deterministic embroidery engine. Never use another embroidery engine or paid digitizing API as its core.
- AI may recommend stitch strategies; deterministic geometry generates needle paths.
- Keep the engine independent of FastAPI and the frontend.
- Geometry uses millimeters, centered origin, positive Y up; preserve polygon holes and topology.
- Never emit fake outputs or claim planned features work. Never claim production readiness without physical sew-outs.
- Keep secrets out of source control. Do not push to GitHub without explicit owner approval.
- Review and record third-party licenses before introducing dependencies.
- Maintain Windows PowerShell compatibility. Python 3.12 is the target. Phase 5.1 passed on Linux with Python 3.12.16. Phase 5 used Python 3.11.7 on Windows.
- Unit-test every implemented algorithm. Do not train ML before a deterministic baseline exists.
- Keep docs/TASKS.md truthful and distinguish implemented from planned features.
- Implemented engine scope: image preprocessing, deterministic raster color segmentation, exact pixel-boundary vectorization, millimeter geometry diagnostics, explicit single/double/bean running-stitch generation, and a bounded satin-column engine with suitability analysis, project-owned skeleton graphs, explicit/automatic rails, deterministic satin needle paths, full-segment validation, CLI, and debug artifacts.
- Shapely/GEOS may support planar geometry validity, repair, simplification, spatial queries, and measurements; pixel-boundary tracing, mask reconstruction, coordinate conventions, quality policy, stitch planning, and needle paths remain project-owned.
- The vectorizer never removes/merges regions as a quality cleanup action. Estimated widths and JPEG-artifact labels are advisory only.
- Running paths are geometry diagnostics only. Satin paths are generated only for explicitly selected, validated columns; automatic decomposition is limited and unsupported geometry must remain explicitly unsupported. Neither path class is machine-encoded or sew-out-validated.
- Automatic satin rails require a single simple polygon and an ordered unbranched centerline. Cross-sections are selected only when one connected polygon interval contains the centerline. Endpoint trims and failed constraints are reported. Explicit rails still require full polygon-segment containment, including holes.
- Earlier phase notes are historical. Billing, ML and physical sew-out validation remain outside Phase 12.
- Provisional running defaults: target/min/max 2.5/0.5/4.0 mm, simplification 0.2 mm, deviation 0.25 mm. Failed constraints remain failed.
- Require explicit path/region selection and complexity caps; never connect disconnected paths with stitches.

- For tatami, keep the source geometry and all candidate intervals, including short intervals that need review. Label local connectors separately from row movements. Any accepted connector must remain inside one component and satisfy the same length constraints. Measure raw row-band overflow before clipping. Physical thread coverage requires separate validation.

- Layered plans are local to one region. Keep the source immutable, preserve protected holes, record missing neighbor context, and propagate failed top or underlay validation. Fabric profiles are engineering presets pending physical calibration.

- Phase 8 implements bounded global path sequencing. Preserve the verified baseline, dependency order, source segments and explicit status when changing routing. Machine encoders remain planned.

- Phase 9 supports native STAI 1.0.0 and digitally validated generic DST. Keep the independent reader separate from the encoder, preserve status gates and source guards, and require separate physical verification.

## Phase 10 simulation

- Phase 10 simulation is read-only. Keep chronological order and explicit source availability in every renderer; actual DST previews must decode actual binary bytes.

## Phase 11 backend

Earlier planned-feature notes are historical. Preserve the standalone engine, authenticated tenant traversal, immutable versions, attempt fencing and strict machine eligibility. Run database and worker tests only with isolated test infrastructure. Never send credentials or customer artifacts to logs or commit private objects. See docs/PHASE11_AUDIT.md.

## Phase 12 Studio

Keep apps/web isolated from storage and engine internals. Regenerate the shared contract after API changes. Verify npm run check, npm run lint, npm test and npm run build. Use the disposable browser harness only with test infrastructure. Never publish test sessions, bypass export validation or replace historical evidence.

## Phase 12.1

Preserve Phase 12 evidence and every earlier historical hash. Work in disposable test environments. Never use production secrets or real customer data in browser, recovery or artwork harnesses. Do not enable staging until the release checklist passes.
