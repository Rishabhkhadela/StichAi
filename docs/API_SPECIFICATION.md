# StitchAI HTTP v1

Open /docs for Swagger UI or /openapi.json for the machine schema. The public /health response preserves the original service version. /ready returns 503 on database, Redis or dispatcher failure. Application routes require a Bearer access token. Lists use offset and limit (1–100, default 50).

| Prefix /api/v1 | Method and purpose |
|---|---|
| /me | GET profile and known limitations |
| /workspaces | GET list, POST personal or business workspace |
| /projects | GET list, POST create |
| /projects/{pid} | GET, PATCH name, DELETE archive |
| /projects/{pid}/uploads | POST raw PNG or JPEG bytes |
| /projects/{pid}/versions | POST immutable settings, GET list |
| /versions/{vid} | GET settings and source checksum |
| /jobs | POST work, optional export flag |
| /jobs/{jid} | GET latest execution, quality and machine status |
| /jobs/{jid}/events | GET transitions and elapsed milliseconds |
| /jobs/{jid}/cancel and /retry | POST cancellation or eligible retry |
| /jobs/{jid}/results and /artifacts | GET validation or artifact metadata |
| /artifacts/{aid}/download | GET verified private attachment |
| /versions/{vid}/exports | POST strict export through a new job |
| /versions/{vid}/simulation | GET newest job's native scene attachment |

Creates return 201. Job, cancel, retry and export acceptance return 202. Reads, rename and archive return 200. Require Idempotency-Key for jobs and exports. Reuse the original key after an uncertain network response. Use distinct keys for intentional reruns. Poll toward SUCCEEDED, FAILED or CANCELLED. A successful inspection may have no stitches or machine file. Review the regions and machine decision before offering downloads.

Error codes distinguish AUTHENTICATION_REQUIRED or INVALID_TOKEN (401), ACCESS_DENIED (403), unavailable resources (404), IDEMPOTENCY_CONFLICT, INVALID_TRANSITION, ARTIFACT_INTEGRITY or RESULTS_UNAVAILABLE (409), byte and dimension caps (413), INVALID_IMAGE or INVALID_CONFIGURATION (422), RATE_LIMITED or QUEUE_FULL (429), SERVICE_BUSY (503, with Retry-After) when the whole service has too many waiting jobs, and dependency failures (503). The error body contains code and retryable. Async failures are reported on the job and its events.

## Example session

Use scripts/client11.py for a complete example. Export STITCHAI_TOKEN as the authenticated user's short-lived access token through your local secret manager. Never use the server's storage key. The following Bash example needs jq.

```bash
api=http://127.0.0.1:8000/api/v1
request() { curl -fsS -H "Authorization: Bearer $STITCHAI_TOKEN" "$@"; }
wid=$(request "$api/workspaces" --json '{"name":"Studio","kind":"business"}' | jq -r .id)
pid=$(request "$api/projects" --json "{\"name\":\"Logo\",\"workspace_id\":\"$wid\"}" | jq -r .id)
src=$(request "$api/projects/$pid/uploads" -H 'Content-Type: image/png' --data-binary @logo.png | jq -r .id)
vid=$(request "$api/projects/$pid/versions" --json "{\"source_id\":\"$src\",\"config\":{\"width_mm\":30}}" | jq -r .id)
jid=$(request "$api/jobs" -H "Idempotency-Key: logo-$vid" --json "{\"version_id\":\"$vid\",\"export\":true}" | jq -r .id)
request "$api/jobs/$jid"
request "$api/jobs/$jid/events"
# Once SUCCEEDED
request "$api/jobs/$jid/results"
request "$api/versions/$vid/simulation" -o scene.json
for filename in design.stai design.dst; do
  aid=$(request "$api/jobs/$jid/artifacts" | jq -r --arg n "$filename" '.[]|select(.name==$n)|.id')
  if [ -n "$aid" ]; then request "$api/artifacts/$aid/download" -o "$filename"; fi
done
# Separate alternatives for an active job or a retryable failed job
# request -X POST "$api/jobs/$jid/cancel"
# request -X POST "$api/jobs/$jid/retry"
# request -X POST -H "Idempotency-Key: export-$vid" "$api/versions/$vid/exports"
```

PowerShell can run the whole flow after setting the token in the current process.

```powershell
$api = 'http://127.0.0.1:8000/api/v1'
$headers = @{Authorization="Bearer $env:STITCHAI_TOKEN"}
Invoke-RestMethod "$api/me" -Headers $headers
py -3.12 -m pip install httpx==0.28.1
py -3.12 scripts/client11.py .\logo.png
$job = Read-Host 'Job UUID printed by client'
Invoke-RestMethod "$api/jobs/$job/events" -Headers $headers
Invoke-RestMethod "$api/jobs/$job/results" -Headers $headers
```

## Phase 12 Studio

GET /api/v1/workspaces includes membership role. GET /api/v1/projects accepts an optional workspace_id filter. GET /api/v1/workspaces/{wid}/jobs returns paginated newest-first job history with project_id. GET /api/v1/versions/{vid}/source streams the verified private original. See FRONTEND_API_INTEGRATION.md and packages/shared-schemas/openapi.json.

## Object versions

`config.interpretation` chooses how a version reads its artwork: `regions` (default), `objects`, or `auto`. Auto keeps a complete region result and tries objects only otherwise. A picture with several artworks needs `config.artwork` (0 = first from the left) or `config.crop` in source pixels.

`config.cloth_rgb` names the color of bare cloth as `[red, green, blue]`, and `config.surroundings_rgb` the color of a wall or table around a photographed cloth. Both are optional, and StitchAI finds the cloth itself without them. A named color always leads to the object reading unless `interpretation` is `regions`. If the picture has no area near the color, the job fails with CLOTH_COLOR_NOT_FOUND.

A finished object job also publishes `object_graph.json`, `review.json` and `source_audit.json`. Results list every machine profile under `machines`.

| Prefix /api/v1 | Method and purpose |
|---|---|
| /jobs/{jid}/objects | POST edits of named objects, saved as a new version |
| /jobs/{jid}/proposals/{key} | POST one offered change with `accepted: true`, for all or some `places` |
| /jobs/{jid}/candidates | POST `optimized`, `production` or `enlarged`, saved as a new version to compare. `visits` with a `profile` searches a sewing order with more stops for one Brother setting |
| /jobs/{jid}/places | POST `answers`, for example `{"place-01": "cloth"}`, saved as a new version. Places without an answer stay open |
| /jobs/{jid}/approval | GET the current decision, POST a new one |

Every request names the stitches it was made for: `expected` is the SHA-256 of `design.stai`. A different value gives VERSION_CHANGED (409). The finished version never changes. The new one records `parent_id` and `change`.

* Edits are checked against the published objects. A page can't send its own `object_revisions` (EDITS_NEED_PARENT).
* `keep_edits_from` in POST /projects/{pid}/versions copies the edits of a version into new settings. Size, crop, artwork, exclusions and named colors must stay the same (EDITS_NEED_SAME_READING), because object names belong to one reading.
* A version with edits needs an approval before its DST or test package opens (APPROVAL_REQUIRED). An approval covers one version with exactly these stitches. A later decision can withdraw it. All decisions stay in the table.
* `config.controller` adds a test package for one experimental profile. It needs STITCHAI_EXPERIMENTAL on the server (EXPERIMENTAL_DISABLED). The file is named `experimental-<profile>.zip`, is marked EXPERIMENTAL, and downloads only with `?acknowledge=unverified-machine-test`. It never changes the strict machine result.

Versions saved before this change keep their exact settings and hash.
