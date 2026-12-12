# Browser and API contract

From the repository root run python scripts/openapi12.py, then in apps/web run npm run types. Commit packages/shared-schemas/openapi.json and src/contract.ts together. The generator reads the installed FastAPI application. Keep historical Phase 11 OpenAPI intact.

All paths below use /api/v1 and a bearer session. Read me for server limits and workspaces for verified roles. The workspace filter on projects constrains an existing membership join. Workspace job history requires membership and excludes archived projects. Version source reads verify version access, source project, size and digest before streaming the stored image.

1. Create a project or select one. POST raw File bytes to projects/{id}/uploads with upload progress and abort support. The API validates decoded images.
2. POST source_id and config to projects/{id}/versions. Retain the acknowledged version and idempotency key while retrying the same logical submission.
3. POST version_id and export to jobs with Idempotency-Key. Follow jobs/{id}, events, results and artifacts. Cancel and retry are explicit POST operations.
4. Fetch artifacts/{id}/download with authorization. Compare SHA-256 before file delivery. JSON scenes and private image blobs are read directly. Never insert downloaded markup into the page.

Fetch timeout is 30 seconds and upload timeout is 60 seconds. Reads retry transient network and server failures twice. A 401 clears the session. Errors such as resource caps, rate limits, permission failures and unavailable storage surface in context. The integration report records method, normalized route and observed HTTP status. No browser embeds storage credentials.
