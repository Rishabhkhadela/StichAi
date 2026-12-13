# Studio architecture

Next.js App Router serves one optional catch-all page. The entry renders StudioApp in src/site.tsx. Public pages carry no workspace data. Each authenticated identity owns a separate QueryClient and the workspace provider remounts when its ID changes. The application does not pre-render private records into shared HTML.

| Module under apps/web | Responsibility |
| --- | --- |
| app/layout.tsx and app/style.css | Local fonts, Tailwind layers, responsive controls and panel layout |
| src/site.tsx | Session lifecycle, navigation, identity and membership boundary |
| src/api.ts | Authenticated transport, pagination, image lifetime and verified downloads |
| src/contract.ts and src/domain.ts | Generated schema, form bounds, error translations and export decisions |
| src/ui.tsx | Shared modal, action lock, dirty navigation guard and workspace context |
| src/workspace.tsx | Dashboard, history, artwork wizard, configuration and version submission |
| src/studio.tsx | Active version, polling, inspector, validation and export |
| src/viewer.tsx | Zustand controls, comparison, canvas binding and timeline |

The shared playback component lives in apps/simulator/playback.ts. All digitizing and machine decisions remain in Python. Next rewrites only /api/v1 paths to the configured fixed API origin. A production build uses two build CPUs. The compiled browser uses the two public Supabase variables. Changing those settings requires a rebuild.

Lists use API pages of 100 records and client display pages. Current workspaces load all accessible pages. Move search and slicing to the server before targeting large catalogs. Query freshness is 15 seconds by default. Inactive data expires after 60 seconds and large scenes are released on unmount.


## Phase 12.2

See [Strict machine-grid planning](MACHINE_GRID_PLANNING.md) and [the release audit](PHASE12_2_AUDIT.md). Engine 0.5.0 adds strict grid candidates and traceable diagnostics. Create a new design version to reprocess older artwork. Existing authorization, attempt fencing and physical review requirements remain in force. Training and staging acceptance are pending.

## Phase 12.3

The local shell uses the existing Playback module compiled from apps/simulator/playback.ts. The production Next Studio remains separate. Local requests use one guarded same-origin API.
