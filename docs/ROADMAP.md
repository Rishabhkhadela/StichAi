# Roadmap

1. Foundation and safe raster intake: complete for current environment. Python 3.12 remains unverified.
2. Deterministic color segmentation: exact palette, Lab conversion/K-means, perceptual merging, alpha masks, components, hole accounting, warnings and fixtures. Implemented with tests and a local debug CLI/artifact batch; synthetic audit complete. Licensed real-logo evaluation and default tuning remain.
3. Region review and topology-preserving contours; pixel-to-mm transform and geometry validity.
4. Deterministic running/satin/tatami/underlay generators, density, angles and pull compensation; accept only with geometric tests and sew-outs.
5. Object sequencing, jumps, trims, color changes, hoop/machine limits.
6. Editable STAI documents, versioning and accurate stitch previews.
7. DST encoder with independent parser validation and physical sew-outs.
8. SaaS UI, auth, projects, PostgreSQL/Supabase, object storage, Redis/Celery, billing and operational hardening.
9. PES/EXP/JEF and ML strategy recommendations only after a deterministic labeled baseline.

No phase is production-ready without physical sew-outs on representative machines, fabrics, stabilizers and threads.
