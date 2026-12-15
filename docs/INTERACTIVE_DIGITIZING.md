# Local interactive digitizing

The existing loopback Studio now hosts the region inspector. The separate Next.js application retains its API, tenant checks and version history. It does not expose this local-only endpoint.

## Edit boundary

The loopback server requires the existing bearer token and request origin checks. POST /api/jobs/{id}/edit accepts at most 4096 bytes. The caller submits a region ID, expected parent STAI SHA-256 and typed options. The server loads the immutable source, configuration and editing record under the store lock, checks parent bytes, source, version and region membership, and derives a new revision. Clients cannot supply a parent chain, artifact locations or computed commands. Different tabs can intentionally branch from the same immutable version. The inspector locks navigation during save and uses the active view generation to discard late responses.

The new job owns its own source, settings, staging directory and publication manifest. A new worker rebuilds the whole design. editing.json binds parent ID and digest, prior and requested settings, source and settings hashes, engine, planner, thread ownership, command counts, outcome, native digest and optional DST digest. The original segmented RGB is retained. The parent link is local metadata. Portable STAI stays at schema 1.0.0. A global re-conversion is a separate workflow and does not inherit local overrides. Existing versions without the new inspector record remain readable.

## Invalidation

Segmentation can affect region IDs. Changes to width, neighboring masks or compensation can invalidate shared boundaries. Even a color-only change can change path ownership, attachment order, cuts, connectors and machine coordinates. Therefore there is no cross-version geometry or machine cache. Within one sequence call, identical node-order and orientation tuples may reuse the already replayed result. Symmetric containment is cached only for the identical layer guard in that call. Verification and final compilation keep their own independent checks. A future region cache would require canonical source geometry and topology, effective settings and adjacent regions, layer and dependency signatures, thread identities, engine, planner and profile revisions. It must still rerun final sequencing and machine checks.

## Scope

The inspector uses the actual selected planning polygons and native chronological preview. The segmented view and original reflect the input palette. The thread view uses assigned colors. Fitted source boundaries can differ from raw pixel edges. Explicit choices go through the original geometry planner. A rejected region stays in the inspection record with its failure reason. Global auto-only alternative search is disabled for edited documents to protect explicit choices. This can change export eligibility even on a color-only edit. No direct needle movement, general shape editor, manufacturer matching or partial export is provided.
