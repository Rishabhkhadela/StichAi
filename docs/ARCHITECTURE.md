# Architecture

## Monorepo modules

- `apps/web`: planned Next.js, TypeScript, Tailwind and shadcn user interface.
- `services/api`: private FastAPI v1 routes, worker, dispatch and persistence.
- `packages/embroidery-engine`: framework-independent PNG/JPEG preprocessing, deterministic color segmentation, pixel-boundary vectorization, geometry analysis, and local CLI tools implemented.
- `packages/shared-schemas`: health transport schema implemented; product schemas planned.
- `infrastructure`: see root Compose stack and backend guides.
- `datasets/synthetic`: deterministic non-customer raster fixtures for Phases 1–3.
- `docs` and `tests`: product specifications, audits, and regression suite.

## Data flow

Raster flow: upload/read -> signature and decoder validation -> EXIF/RGBA normalization -> alpha foreground -> exact colors or seeded Lab K-means -> configured CIE76 merging -> mutually exclusive color masks -> 8-connected regions / 4-connected background holes -> exact pixel-cell boundary tracing -> valid Polygon/MultiPolygon -> centered millimeter coordinates with positive Y up -> metrics, skeleton widths, advisory warnings -> explicit path selection -> bounded arc-length resampling -> local running commands -> independent validation and coordinate-accurate diagnostics.

Phase 3 contours are traced by project-owned directed grid-edge traversal. Shapely/GEOS supplies planar validity checks, optional repair when self-touching grid contours arise, topology-preserving Douglas–Peucker simplification, and spatial measurements. The source masks remain the raster reference. Repairs and simplification decisions are recorded; simplification is disabled by default. Local width values come from project-owned Euclidean distance-transform and Zhang–Suen algorithms and are marked approximate.

The quality layer estimates possible compression artifacts, narrow details, and regions needing review. It never filters or merges source regions. The vectorization CLI defaults to zero CIE76 color merging so nearby exact colors remain separate.

## Boundaries and dependencies

The engine has no FastAPI, database, cloud SDK, or frontend dependency. Pillow and NumPy handle raster operations; Shapely is the declared planar-geometry dependency and uses GEOS. Review and include relevant third-party notices when distributing the package. See `docs/THIRD_PARTY_NOTICES.md`.

Geometry stays in pixel coordinates until an explicit `CoordinateTransform` maps pixel-cell boundaries to millimeters. Artwork bounds or canvas bounds are centered at the origin; physical Y points upward. The default 1 mm per pixel is an uncalibrated fallback when no target dimension is provided.

## Complexity and limitations

The vectorizer enforces image pixel, region, total boundary-edge, and vertex limits. It supports up to 1,000 regions by default because hierarchy and quality diagnostics compare regions pairwise. Inputs beyond limits fail with structured complexity errors. Width estimates, JPEG suspicion scores, and SVG previews are engineering diagnostics, not stitchability or machine-ready results. Physical sew-out, thread/material calibration, and machine-specific validation remain unimplemented.

## Implemented versus planned

Implemented: Phase 1 through 3 preprocessing, segmentation, vectorization and analysis; Phase 4 local running-stitch generation; and Phase 5 bounded satin columns, suitability, skeleton graphs, explicit/automatic rail correspondence, satin paths, validation, CLI diagnostics and tests. Planned: underlay, global sequencing, product routes, STAI editing, stitch preview, machine encoding, SaaS flows, billing and ML.


## Phase 4 boundary

`path_geometry`, `stitch_models`, `stitch_generation`, `path_selection`, and `stitch_validation` are engine-only modules. The CLI composes the existing image pipeline or loads existing Phase 3 vector-result JSON with explicit selections, then writes diagnostics. No automatic region assignment or inter-path travel occurs. JSON/SVG/PNG outputs are not an editable STAI or machine file.

## Phase 5 boundary

`satin_centerline`, `satin_analysis`, `satin_geometry`, `satin_generation`, `satin_validation`, and `satin_models` remain framework-independent. Shapely performs polygon clipping/containment and STRtree crossing candidates; project-owned code builds the skeleton graph, correspondence policy, alternating needle sequence, stable IDs, quality limits, and validation report. Automatic rails require an ordered single centerline and uniquely justified cross-section intervals. CLI selection is explicit; one run processes a selected region or authored rail pair. Unsupported geometry remains intact and is reported. No sequencing or machine commands beyond shared STITCH exist.

## Satin endpoint and coverage flow

Generation preserves the original ordered centerline, the candidate line extended to the exterior, and the line retained after terminal trimming. For raster columns, the normal-estimation window spans at least half the estimated median width, rounded up to a multiple of the configured window. Polygon clipping and the existing suitability gate constrain every candidate. Adaptive station refinement and bounded inward movement of chord endpoints reduce rail jumps and cell overflow. Final validation checks the resulting geometry independently. The coverage and diagnostic modules operate on the existing column and stitch path models. Phase 5 result JSON loads with defaults for newly recorded fields.

Generation, geometric measurement and preview rendering remain independent of the web service. SVG and raster views use common millimeter coordinates. The CLI manifest owns generated output names.

## Phase 6 engine boundary

`tatami_models` holds configuration, rows, interval provenance and results. `tatami` plans and routes movements. `tatami_validation` checks the emitted common stitch commands independently and constructs coverage bands. `tatami_cli` supplies selected Phase 3 polygons and color IDs. `tatami_debug` renders diagnostic layers from those geometries. Raster preprocessing, vectorization and the running and satin engines retain their existing entry points.

## Phase 7 layered planning

The layered module accepts one polygonal region, provenance, a versioned profile, optional neighboring geometry and an optional design boundary. Satin uses a previously validated column. Existing generators produce common StitchPath records. Layered validation checks final segments, component topology, protected holes, provenance, local ordering and combined penetration counts. Rendering and CLI input processing remain separate from the engine.

## Phase 8 global planning

The sequencing module reads Phase 7 records through the existing common path fields and leaves the source records intact. Each node holds the authorized movement geometry, local layer index, exact thread identity and original needle sequence. The graph combines local layer precedence with explicit dependencies. Geometry overlap never establishes artistic ordering. Candidates use permitted entry points in deterministic order. A stable topological baseline and a bounded optimizer share the transition emitter. An independent parser replays absolute movement, thread state, ordering and source geometry before objective comparison. The CLI handles visualization separately. Underlay remains owned by the local planner.

## Phase 9

Native documents retain the complete local plans. Source regeneration verifies global command provenance. Export normalizes absolute coordinates and checks source guards before encoding. A separate binary reader reconstructs the emitted movement stream. Production code imports no embroidery parser.

## Phase 10 simulation

Simulation consumes verified native sources or decoded records into chronological events. A Pillow reference renderer and a standalone TypeScript Canvas viewer consume the same scene. See SIMULATION_ENGINE_SPECIFICATION.md.

## Phase 11 backend

The current service boundary is described in BACKEND_ARCHITECTURE.md. PostgreSQL owns attempts and artifact visibility. The engine remains independent. Earlier planned-feature notes above describe their original checkpoints.

## Phase 12 Studio

The browser connects through a same-origin Next.js rewrite. Supabase authenticates users and FastAPI enforces membership. React Query owns remote records. Zustand holds transient view controls. See FRONTEND_ARCHITECTURE.md and EDITOR_STATE_SPECIFICATION.md.

## Phase 12.1

The web server now relays a bounded subset of requests through an App Router route with a fixed API origin. Nonces protect application scripts. Studio keeps at most four bounded timeline checkpoints. Migration 002 adds project, workspace history and dispatch indexes. Private operational monitoring runs through the operations CLI.


## Phase 12.2

See [Geometry schema 1](GEOMETRY_FEATURE_SCHEMA.md) and [the release audit](PHASE12_2_AUDIT.md). Engine 0.5.0 adds strict grid candidates and traceable diagnostics. Create a new design version to reprocess older artwork. Existing authorization, attempt fencing and physical review requirements remain in force. Training and staging acceptance are pending.

## Phase 12.3

The local launcher hosts the lightweight shell and SQLite adapter on one loopback port. Both workers use the same pipeline. See [Standalone architecture](STANDALONE_ARCHITECTURE.md).

## Phase 12.4

The shared pipeline owns segmentation recovery and candidate selection. Engine modules topology.py, mixed.py and row_planning.py do not depend on the service. Both application modes consume identical native plans through STAI replay. The contour-2 policy identifies 0.7.0 documents while historical policies retain their old replay semantics. See [topology](TOPOLOGY_AWARE_SEGMENTATION.md) and [mixed paths](MIXED_STITCH_STRATEGY.md).


## Phase 12.5

Contour-3 is versioned through the sequencing configuration. Both runtimes call the same validated pipeline. The feasibility module is read-only. Its diagnostic search can return aggregate costs across cuts but cannot encode a machine file. See [the audit](PHASE12_5_AUDIT.md).
