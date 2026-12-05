# Architecture

## Monorepo modules

- apps/web: planned Next.js, TypeScript, Tailwind and shadcn user interface.
- services/api: FastAPI health route implemented; product routes planned.
- packages/embroidery-engine: framework-independent Pillow preprocessing and NumPy color segmentation implemented; stitch geometry planned.
- packages/shared-schemas: health transport schema implemented; product schemas planned.
- infrastructure: planned PostgreSQL/Supabase, object storage, Redis/Celery and deployment.
- datasets/synthetic: non-customer synthetic logo fixtures.
- docs and tests: product specifications and regression suite.

## Boundaries and flow

Raster flow: upload -> signature/decode and limits -> EXIF/RGBA normalization -> alpha foreground -> exact palette or seeded Lab K-means -> perceptual merge -> binary masks -> connected regions and hole accounting -> CLI debug artifacts (implemented) -> user review (planned) -> deterministic stitch planning (planned) -> preview/export (planned).

The engine has no FastAPI, database, cloud SDK or frontend dependency. Shared schemas are transport-only. Image coordinates remain pixels in this phase; future geometry maps pixels explicitly to millimeters, centers bounds and flips raster Y to positive-up. Polygon outer rings and holes must survive future operations. AI may suggest settings but cannot bypass deterministic path generation.

## Implemented versus planned

Preprocessing, segmentation, engine models, synthetic fixtures, CLI/debug artifact writer, tests and health endpoint exist. SaaS accounts, jobs, storage, database, UI and embroidery outputs remain planned.
