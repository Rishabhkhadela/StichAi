# Local security boundary

Use only on a trusted single-user computer. The controller accepts 127.0.0.1 exclusively and disables proxy header trust. The app rejects unexpected peer, Host, Origin and fetch-site combinations. Public files comprise the HTML shell and named static assets. All job operations and shutdown require a random session bearer. The browser reads the fragment, removes it and stores the authorization in tab session storage. Do not share the browser link, session.json, profile or application directory.

Use a private Windows user profile with appropriate directory permissions. The Unix launcher sets a restrictive umask. Data at rest is local and unencrypted by this tool. Other processes running as the same user are outside its protection. Keep the system account secure. Do not use a proxy or expose the app on a LAN.

The server accepts validated PNG/JPEG bytes, limits input length, pixels and dimensions, and rejects arbitrary path names. Object IDs are generated locally. Downloads require a published row, a known filename, manifest membership and a digest match. DST also requires an exported machine status. Untrusted text uses textContent and the browser CSP prohibits embedding. The app does not serve the raw workspace or an interactive API console.

Run tests/test_local123.py for hostile-origin, header, upload, traversal, worker-stop and corruption checks. The existing production signature and tenant tests remain separate. This is a bounded engineering review. Independent security testing and live hosted verification remain outstanding.

## Phase 12.4 hardening

State publication uses a temporary record and atomic replacement. The reader rejects symlinks, oversized records, malformed sessions, invalid ports and invalid token shapes. Project display names are separate from generated storage keys. Entry checks reject path separators, alternate data stream syntax, dot traversal and trailing dots or spaces. Startup runs SQLite quick_check and fails closed on corruption. Artifact reads check digests and return a conflict for missing or damaged files. Keep the user data directory private and outside the extracted checkout.


## Phase 12.5

Linux checks covered the existing session boundary, foreign hosts, unauthorized shutdown, unsafe roots, corrupt storage, process limits and stale jobs. No hosted authentication path was changed. [Windows ACLs and process behavior](WINDOWS_RUNTIME_VALIDATION.md) remain unverified.
