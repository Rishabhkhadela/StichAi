# Product requirements

StitchAI is planned as a commercial AI-first digitizing SaaS for hobbyists and professional embroidery shops. Raster logos should become editable, accurate, machine-valid stitch designs through an in-house engine; no Wilcom dependency or paid digitizing service is part of the design.

Planned user workflow: import PNG/JPEG; inspect and edit colors, shapes, contours and regions; choose running, satin, tatami and underlay strategies; set density, angle and pull compensation; sequence objects and travel; preview stitches; revise an editable STAI document; export DST first, with PES/EXP/JEF later. Projects, background jobs, storage, collaboration and billing are later platform work.

The engine preserves topology and treats AI as a strategy recommender. Deterministic geometry creates needle paths. Acceptance for each algorithm requires tests, explicit warnings and traceable exclusions. Machine export requires independent validation and physical sew-outs before production claims.

Implemented: bounded PNG/JPEG preprocessing and deterministic color segmentation, including Lab, seeded K-means, binary masks, connected regions and hole counts. Vector contours, stitch generation, STAI, preview, exports, UI, persistence and ML remain planned.
