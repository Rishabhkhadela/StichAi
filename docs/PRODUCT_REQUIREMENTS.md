# Product requirements

StitchAI is planned as a commercial AI-first digitizing SaaS for hobbyists and professional embroidery shops. Raster logos should become editable, accurate, machine-valid stitch designs through an in-house engine; no Wilcom dependency or paid digitizing service is part of the design.

Planned user workflow: import PNG/JPEG; inspect and edit colors, shapes, contours, and regions; choose running, satin, tatami, and underlay strategies; set density, angle, and pull compensation; sequence objects and travel; preview stitches; revise an editable STAI document; export DST first, with PES/EXP/JEF later. Projects, background jobs, storage, collaboration, and billing are later platform work.

The engine preserves topology and treats AI as a strategy recommender. Deterministic geometry creates needle paths. Acceptance for each algorithm requires tests, explicit warnings, and traceable exclusions. Machine export requires independent validation and physical sew-outs before production claims.

Implemented: bounded PNG/JPEG preprocessing, deterministic color segmentation, exact pixel-boundary polygon vectorization, pixel-to-millimeter transforms, geometry metrics, approximate skeleton/width analysis, advisory region-quality diagnostics, SVG debug previews, and local artifact generation. The SVG contains polygon paths but is not an STAI design or stitch preview. Needle paths, stitch strategy generation, STAI, machine exports, UI, persistence, billing, and ML remain planned.
