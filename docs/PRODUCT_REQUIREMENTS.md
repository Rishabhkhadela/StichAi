# Product requirements

StitchAI is planned as a commercial AI-first digitizing SaaS for hobbyists and professional embroidery shops. Raster logos should become editable, accurate, machine-valid stitch designs through an in-house engine; no Wilcom dependency or paid digitizing service is part of the design.

Planned user workflow: import PNG/JPEG; inspect and edit colors, shapes, contours, and regions; choose running, satin, tatami, and underlay strategies; set density, angle, and pull compensation; sequence objects and travel; preview stitches; revise an editable STAI document; export DST first, with PES/EXP/JEF later. Phase 11 delivers projects, background jobs and private objects. Collaboration UI and billing are deferred.

The engine preserves topology and treats AI as a strategy recommender. Deterministic geometry creates needle paths. Acceptance for each algorithm requires tests, explicit warnings, and traceable exclusions. Machine export requires independent validation and physical sew-outs before production claims.

Implemented: bounded PNG/JPEG preprocessing, deterministic color segmentation, exact pixel-boundary polygon vectorization, pixel-to-millimeter transforms, geometry metrics, approximate skeleton/width analysis, advisory region-quality diagnostics, SVG debug previews, and local artifact generation. The SVG contains polygon paths but is not an STAI design or stitch preview. The later engine supports layered needle paths, STAI, digital DST and simulation.

## Phase 11 backend

Members can submit bounded logos, select strategy, retain old versions and download authorized results. Always separate execution, quality, machine decision and physical approval. Unsupported regions must remain visible. See PHASE11_AUDIT.md for product limitations.

## Phase 12 Studio

An authorized operator can turn a PNG or JPEG into an immutable version, follow a background job, inspect comparisons and playback, and download eligible artifacts. A successful job can have a rejected machine result. Each decision must be visible. See STITCHAI_STUDIO_SPECIFICATION.md.
