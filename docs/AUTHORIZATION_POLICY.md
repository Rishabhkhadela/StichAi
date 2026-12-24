# Authorization

The signed Supabase subject maps to a local profile. Personal and business workspaces assign ownership to their creator. Roles come only from the membership table. Provision additional members administratively after verifying both identifiers. There is no public invitation, transfer or role-edit endpoint.

| Action | Owner | Admin | Member | Viewer |
|---|---|---|---|---|
| Read workspace projects, versions, jobs, events, reports and private downloads | Yes | Yes | Yes | Yes |
| Create and rename projects, upload, version, submit, cancel, retry and request exports | Yes | Yes | Yes | No |
| Edit objects, accept an offered change, prepare a candidate | Yes | Yes | Yes | No |
| Approve the artwork of a version, or withdraw it | Yes | Yes | No | No |
| Archive a project without active jobs | Yes | Yes | No | No |
| Change membership over HTTP | No | No | No | No |

Unknown or inaccessible project resources return 404. Members without mutation rights receive 403. The version must reference an upload from that exact project. Download access traverses attempt, job, version and active project before reading bytes. The version scene follows its newest submission and returns 409 if that result is unavailable. Historical successful artifacts remain attached to their original job. No direct browser SQL access or RLS claims. Keep PostgreSQL private and revoke any hosted anonymous table grants.
