# StitchAI Studio | Phase 12 engineering audit

**Decision** — The local private Studio workflow passed. Keep hosted rollout and Phase 13 on hold. This is a digital engineering assessment with isolated test identities and synthetic artwork. No public deployment, machine trial or sew-out took place.

## Baseline and files

The starting checkout on main was clean at 298090b, one local commit beyond the stored origin/main at 1303a22. Phase 11 already included the private FastAPI pipeline. The web folder held a placeholder. The baseline run passed 309 tests in 51.06 seconds. The final Python run passed 310 in 50.07 seconds, including a new access regression for history and source. There was one FastAPI test client deprecation warning. These individual runs are not a speed comparison. All 1,599 Phase 5.1–11 files match the saved SHA-256 baseline. No engine code changed.

| Location | Change |
| --- | --- |
| apps/web | Next.js application, responsive design system, fonts, artwork, package lock, configuration, unit, component and browser tests, container recipe |
| apps/simulator/playback.ts | Incremental renderer, movement visibility, prefix counts and needle index |
| services/api/stitchai_api/main.py and tests/test_backend.py | Role and limit metadata, membership-scoped history, project filter and authorized source stream with tests |
| packages/shared-schemas/openapi.json and apps/web/src/contract.ts | Generated API contract and types |
| scripts | Browser identity adapter, service launcher, schema generator, artwork generation and evidence aggregation |
| Root, workflow and docs | Environment examples, ignore rules, Compose web service, CI, setup, security, design, operator and test guides |
| outputs/phase12 | 25 real screenshots, verified downloads, timing, access, contract, browser and integrity reports in the archives |

Run git diff --name-status 298090b HEAD for the exact source list. Generated outputs are excluded from Git by the existing project policy. The delivery commit remains local. No remote refresh or push was performed in this phase.

## Implementation and controls

See [architecture](FRONTEND_ARCHITECTURE.md), [routes and settings](STITCHAI_STUDIO_SPECIFICATION.md), [design system](DESIGN_SYSTEM.md), [API mapping](FRONTEND_API_INTEGRATION.md), [security](FRONTEND_SECURITY.md), [state](EDITOR_STATE_SPECIFICATION.md) and [playback](SIMULATOR_FRONTEND_INTEGRATION.md). The [operator guide](STITCHAI_USER_GUIDE.md) follows one conversion through export.

Next 16.5.1 and React 19.3.1 run the strict TypeScript app. TanStack Query holds private data per identity. Zustand holds the interactive view. Native controls, Tailwind, Lucide, local fonts, React Hook Form and Zod support the UI. The client uses a fixed same-origin API proxy. Regenerating types produced identical bytes. The 21-path OpenAPI document matched FastAPI and all 22 observed method, route and status combinations mapped to declared method paths. Dependency notices are in THIRD_PARTY_NOTICES.md.

The three independent states are worker execution, design quality and machine eligibility. Physical approval remains unverified. A supported native design can have no valid DST. Only published files appear, with a further strict eligibility guard for DST. Browser downloads check SHA-256. The clean sample passed native parsing and verification, independent DST decoding through END, and byte comparison against compilation of the verified native document.

## Test and acceptance evidence

The production build, type check, ESLint and 36 Vitest tests passed. One Playwright workflow passed in 41.1 seconds including runner overhead. It exercised the production Next server, actual FastAPI, PostgreSQL 16.2, Redis, dispatcher, Celery with one worker and local private storage. Supabase JS used a loopback identity adapter with ephemeral ES256 tokens. FastAPI validated signatures. No pipeline result came from a mock. The connection outage was a browser transport abort. The storage outage temporarily moved the disposable workspace directory. Independent canvas checks supplement scenario N.

| Case and expectation | Observed result |
| --- | --- |
| A · Clean conversion | Lagoon reached Exported. Preview and simulation opened. STAI and DST passed engine checks. |
| B · Multicolor trim rejection | Summit retained a 957-stitch native design and disabled DST. |
| C · Narrow corridor | Review appeared with no ordinary DST. |
| D · Unsupported lettering | Unsupported status and no ordinary DST. |
| E · Corrupt file | Server returned 422 and Studio requested an intact image. |
| F · Small hoop | Hoop restriction appeared and blocked DST. |
| G · Rounded geometry | Machine rounding rejection appeared alongside the native preview. |
| H · Cancel running work | Observed CANCEL_REQUESTED, then CANCELLED and disabled export. |
| I · Eligible retry | Restored storage and obtained a successful third attempt on the same job. |
| J · Duplicate requests | Two replays returned the original job identifier. |
| K · Isolation | Switching hid the previous project's data. Another signed identity could not open the job. API tests also checked source and history permissions. |
| L · Expired token | API returned 401. The protected route returned to sign-in. |
| M · Immutable settings | Preserved 48 mm version and compared a new 40 mm version. Draft edits disabled export. |
| N · Chronology | Partial playback advanced in Studio. Isolated renderer checked pixels after all 14 events. Only three stitches deposited thread in red, blue, red order. |
| O · Mobile | JPEG upload, processing, preview, DST download and confirmed archive passed. No document overflow at 360×800, 390×844, 768×1024, 1280×800, 1440×900 or 1920×1080. |
| P · Private storage unavailable | Real read failed. User saw an actionable error and no partial export. |
| Q · Lost connection | A forced transport refusal surfaced Reconnect. Restoring transport recovered live data. |
| R · Reload | Reloading during processing recovered the actual job and its completed result. |

Axe WCAG A/AA checks for 2.0 and 2.1 reported zero violations on landing, login, dashboard and Studio. The respective passing rule counts were 20, 23, 22 and 26. This does not establish conformance across every dialog, browser, keyboard path or assistive device. The six viewport checks were browser emulation. No physical phone was tested.

## Local measurements

Headless Chromium 138.0.7204.0 on Linux 6.18.64, AMD EPYC 9V74 with nine available logical processors, Node 24.24.0 and Python 3.12.16. GPU acceleration disabled. Single local run with no WAN latency. No Lighthouse score or GPU memory estimate.

| Production browser operation | Milliseconds |
| --- | ---: |
| Landing through visible hero | 204 |
| Dashboard through first thumbnail / observed LCP | 290 / 176 |
| Project list | 102 |
| Reopen completed Studio through preview and simulation control | 191 |
| Processing reload through preview, including remaining worker time | 3,415 |
| Source / scene fetch | 25.9 / 39.5 |
| Job GET / cancel action to visible terminal state | 18.8 / 1,358 |
| Switch to technical preview | 69 |
| STAI / DST download initiation | 68 / 100 |

The dashboard met the provisional 2.5 second local LCP target. Poll intervals influence time to visible completion. The catch-all page chunk was 52,510 bytes or 17,806 gzip. All emitted static JavaScript, including framework and fallback routes, totaled 1,396,084 bytes or 420,237 gzip per-file combined. That total exceeds the initial route payload.

| Events | Load ms | Incremental FPS | Reverse seek ms | Redraw ms | Pan / zoom ms | JS heap MB |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1,000 | 3.2 | 61.1 | 31.2 | 64.4 | 16.7 / 16.6 | 1.47 |
| 10,000 | 16.3 | 61.8 | 87.4 | 147.6 | 16.4 / 16.7 | 3.32 |
| 50,000 | 72.3 | 61.6 | 285.5 | 411.5 | 16.5 / 16.6 | 11.55 |
| 100,000 | 113.6 | 62.1 | 436.4 | 910.9 | 16.6 / 16.6 | 21.79 |

These are isolated Studio renderer measurements from the same playback source, separate from the full application run. Each fresh tab parsed a synthetic scene. Timing covered 45 animation frames adding 20 movements each, reverse seek to halfway with pixel readback, and CSS transforms through the next frame. Heap was sampled after garbage collection with the renderer retained. Both 30 FPS incremental targets passed. Full redraws exceeded the frame budget. The 100k run completed without crashing. Linear scene memory and a single fixed canvas limit allocations. Long-duration memory stability and end-to-end 100k production playback remain unverified.

## Limits and next decision

All local critical acceptance groups passed. The frontend presents reported validation and coverage. It cannot reconstruct missing protected-hole diagnostics, trims or source roles. Machine-grid rejection remains possible on curved and variable-width satin. Strict trims, raster arcs, pointed caps, fragmented JPEG, complex lettering, narrow corridors, direct-only hidden travel and experimental fabric presets limit results. Browser thread shading and timing are approximations. Synthetic agreement cannot estimate customer conversion success.

Docker and Windows were not executed. GitHub Actions were updated but not run remotely. Live Supabase signup, recovery, refresh, hosted storage, independent security testing, production load and machine compatibility remain unverified. Follow [local and Windows setup](LOCAL_DEVELOPMENT_GUIDE.md) and [test reproduction](FRONTEND_TESTING_GUIDE.md). Verify hosted identity, tenant isolation, storage, recovery and container startup before customer trials. Address reverse seeking and real device testing before expanding scope. No Phase 13 work has begun.
