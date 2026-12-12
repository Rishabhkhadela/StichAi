# Private objects

Use STITCHAI_PROVIDER=local with a service-owned STITCHAI_ROOT shared by API and worker. Never mount it as static web content or permit other users to write there. The local adapter checks each path component for links, verifies root containment and creates objects exclusively. It assumes a trusted directory owner, not an adversarial process racing filesystem operations.

For Supabase select supabase and supply STITCHAI_ENDPOINT (project HTTPS origin), STITCHAI_BUCKET (existing private bucket) and STITCHAI_SERVICE_KEY server-side. Configure bucket policies denying public reads. Test permissions and deletion in staging before use. The adapter uses the object REST API. Live hosted behavior remains unverified.

Keys use workspaces/W/projects/P/source/random or workspaces/W/jobs/J/attempts/A/generated-name. The original stays private. A source can back several versions. New writes are read back and hashed. The worker inserts public-to-members metadata only after every object passes. Downloads authenticate on each request, verify the bounded payload before sending chunks and force attachment with sandbox CSP. No reusable signed URLs are issued, so download_expiry is reserved. Failed object cleanup may need maintenance. See DATA_RETENTION_POLICY.md.
