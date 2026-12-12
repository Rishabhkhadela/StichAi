# Studio behavior

| Route | Purpose |
| --- | --- |
| / and /help | Product walkthrough, supported inputs and limitations |
| /login, /signup, /forgot-password, /auth/callback | Password login, registration, email recovery and fixed PKCE callback |
| /dashboard | Active workspace, recent projects, execution history and new design |
| /projects, /projects/new, /projects/[id] | Find projects, upload, rename, confirm archive, inspect and compare versions |
| /studio/[id] | Open a project, optionally select its saved version with the v query parameter |
| /jobs, /jobs/[id], /exports | History, exact run and machine requests |
| /settings/workspace, /settings/account | Membership context, workspace creation, password recovery and sign-out |

The toolbar operates on the named project and selected version. The left inspector lists source, region decisions, layer counts and ordered thread blocks. The center offers original, technical, realistic, transparent, comparison and interactive views when data permits. The right panel controls design settings and shows independent validation. A completed job can still have REVIEW or UNSUPPORTED quality or a REJECTED machine result.

The wizard moves from artwork through size and colors, stitches and final review. Configuration maps directly to Design schema version 1. Width uses millimetres and artwork or canvas bounds. Maximum colors and merge delta govern reduction. Auto thresholds select strategies. Explicit running, satin and tatami settings affect the entire design. Running length, same-rail spacing, fill angle, underlay list, compensation, optimized sequencing, strict DST hoop width and height, preview size and fabric are stored with each version. The browser caps previews at 1024 px or the lower advertised limit. Server validation remains authoritative.

Regions are inspectable. This build does not provide manual digitizing, lettering decomposition, membership administration, additional machine formats or physical approval. Comparisons are visual. Source and preview padding can differ and the viewport grid has no physical calibration.
