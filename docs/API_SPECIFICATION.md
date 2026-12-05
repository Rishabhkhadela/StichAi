# API specification

## Implemented

`GET /health` returns service status and version. The standalone engine package exposes Python APIs for preprocessing, color segmentation, pixel-boundary geometry, coordinate transforms, and region analysis. Local commands are `stitchai-segment` and `stitchai-vectorize`. No network API accepts designs or emits vector results today.

## Planned

- `POST /v1/uploads`: bounded multipart upload -> validated asset metadata.
- `POST /v1/digitizations`: async job -> job ID and settings.
- `GET /v1/jobs/{id}`: state, progress, warnings, and result references.
- `GET/PATCH /v1/designs/{id}`: versioned design review and editing.
- `GET /v1/designs/{id}/preview`: stitch-accurate preview.
- `POST /v1/designs/{id}/exports`: machine export job, DST initially.
- `GET /v1/exports/{id}`: export status and temporary download link.

Later project/account routes. Pydantic validation, authentication/tenant scope, request IDs, consistent errors, pagination, idempotency, and temporary download links are required. No product routes exist today.
