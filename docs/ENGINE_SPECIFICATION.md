# Engine specification

## Implemented: raster preprocessing

The standalone Pillow-based package validates PNG/JPEG signatures and decoded format, encoded byte and pixel limits, corruption, and Pillow decompression safety errors. It applies EXIF orientation, RGBA normalization, alpha preservation, explicit compositing, and optional median denoising. Opaque white is never removed implicitly.

## Implemented: deterministic color segmentation

Foreground is alpha greater than a configurable threshold; transparent pixels never enter clustering. Opaque white is ordinary foreground. Small clean palettes can use exact RGB classes; otherwise a seeded weighted K-means implementation quantizes in CIELAB. Color merging uses CIE76 Euclidean Delta E (D65/2-degree observer). Phase 2 defaults are 8 colors and threshold 10; filters default to no removal, and exclusions are explicitly counted. Connected components use 8-connectivity and holes use 4-connected background. No morphology is applied.

The separate `stitchai-vectorize` CLI defaults to 16 maximum colors and merge threshold 0 so exact nearby intentional colors remain distinct. The default geometry region cap is 1,000. All settings are configurable.

## Implemented: vector geometry and coordinate model

`vector_geometry.py` traces directed pixel-cell edges in project-owned code. Pixel `(x,y)` occupies `[x,x+1] × [y,y+1]`; contours follow cell boundaries rather than pixel centers. Exterior rings, interior rings, disconnected components, and diagonal contacts are represented as polygonal geometry. Self-touching contours are repaired by default through Shapely/GEOS; the repair flag, area delta, boundary deviation, and discarded non-polygon parts are recorded. Disabling repair makes unsupported invalid boundaries explicit errors.

`CoordinateTransform` maps coordinates to millimeters using artwork bounds or the full canvas, preserves aspect ratio, centers the selected bounds at the origin, and flips raster Y so physical Y is positive upward. Explicit target width/height can be supplied. With neither value, the recorded fallback is 1 mm per pixel; this is not physical calibration.

`VectorizationConfig` bounds pixels, regions, total boundary edges, vertices, skeleton iterations, simplification deviation, and width-quality thresholds. Simplification uses topology-preserving Douglas–Peucker and is off by default. A simplified output is accepted only if validity, component/hole counts, area change, boundary displacement, and raster reconstruction meet configured limits; otherwise the original polygon is kept and a warning records why.

## Implemented: geometry analysis and quality

Per-region metrics include source pixel and polygon area, area in mm², perimeter, centered bounding box, centroid, representative point, minimum rotated rectangle, covariance principal orientation, aspect ratio, compactness, polygon interior-ring count, component count, vertex count, and approximate local width min/mean/median/max. Width analysis uses a project-owned Euclidean distance transform and Zhang–Suen thinning. Centerline endpoints, branch points, iterations, and reliability level are recorded. Width and centerline estimates are explicitly approximate, especially for branched, diagonal, or very small regions.

Quality diagnostics use region area, physical area, width, compactness, color-boundary adjacency, distance to a larger region, and nearest palette Delta E. They emit geometry-only warnings such as possible compression artifact, potentially unsewable width, or review. They do not identify JPEG provenance and never remove or merge a region. Cleanup is not implemented.

The raster validation report independently reconstructs pixel centers and compares IoU, source/reconstructed raster hole counts, area and boundary deviations, transform round-trip error, repair changes, geometry validity, and cross-color overlap. `GeometryMetrics.hole_count` is the number of polygon interior rings. `RegionValidation.expected_holes` and `actual_holes` compare the source and reconstructed raster under the Phase 2 4-connected-background convention. A self-touching digital corner can change the count of OGC interior rings after repair while preserving the raster hole topology; that case remains measurable in the audit rather than being hidden.

## CLI and generated outputs

Run `stitchai-vectorize --input datasets\synthetic --output outputs\phase3 --width-mm 80`. Per-image outputs include the exact input copy, preprocessed RGBA image, segmentation visualization and per-color masks, raw and output contours, polygon/hole rendering, actual vector `vector_preview.svg` path elements, skeleton and width views, quality view, geometry metrics, complete vector-region JSON, segmentation statistics, validation report, and performance metrics. Similar-color fixtures also receive threshold comparisons. The documented 81-region Phase 2 JPEG fixture receives a compatibility quality report.

Outputs are local, repeatable, and excluded from Git. The SVG contains geometry paths and no embedded raster; it is a diagnostic preview, not an STAI document and not an embroidery file.

## Implemented milestone status

Phases 1–5 implement raster preprocessing, segmentation, vectorization, geometry analysis, running paths, and bounded satin-column paths. Underlay, stitch ordering, density, pull compensation, jumps, trims, color changes, STAI editing, stitch-accurate preview, DST/PES/EXP/JEF encoders, ML, database, billing, and the full web application are not implemented. Physical sew-outs and machine validation have not occurred.


## Implemented: running-stitch generation (Phase 4)

Reusable validated stitch models carry finite absolute millimeter coordinates, +Y up, source region/color provenance, stable path IDs, entry plus movement destinations, and deterministic JSON. Continuous arc-length resampling anchors endpoints and retained corners. Configurable Douglas-Peucker simplification and sampled Hausdorff deviation are bounded and reported. Minimum/maximum conflicts retain geometry and fail validation.

Single running traverses each segment once. Double running traverses forward then back; open paths exit at entry. Bean expands each base segment A-B, B-A, A-B. A 40 mm straight path at 2.5 mm yields 16/32/48 movements and 40/80/120 mm geometric travel. This excludes tie-in/out and travel between paths.

Callers explicitly select polygon exteriors, hole boundaries, all boundaries, user polylines, or supported unbranched skeletons. Holes/disconnected components remain separate; branched skeletons are rejected. Validation checks coordinates, commands/continuity, movement limits, endpoints/closure, corners, deviation, bounds and complexity. The CLI `stitchai-running` accepts raster artwork, existing Phase 3 vector-result JSON plus its source image, or an authored polyline; it writes actual-coordinate review SVG/PNG/JSON. Existing vector JSON already stores physical scale and cannot select skeletons without raster masks. Its geometric length is not thread consumption; no machine or production validation is claimed.

## Still planned after Phase 5

Underlay, pull compensation, global sequencing, travel/jumps/trims/color changes, STAI editing, stitch-accurate preview, DST/PES/EXP/JEF, ML, persistence, billing and UI.

## Implemented: Phase 5 satin columns

`satin_models.py` adds validated millimeter configuration, suitability assessment, rails, cross-sections, correspondence, columns, warnings, statistics, and validation/result models. Generated paths reuse the common `StitchPath`, `StitchPoint`, and `STITCH` command vocabulary with `stitch_type="satin"`; running strategies remain restricted to running/double/bean.

The project-owned skeleton graph maps Zhang–Suen pixels into centered +Y-up millimeters, builds deterministic 8-neighbor connectivity with diagonal shortcut suppression, and reports components, endpoints, branches and cycles. Only a single ordered unbranched centerline is eligible for automatic rails. Tangents use a bounded local window. Optional Gaussian arc-length smoothing is applied only when sampled deviation and polygon containment pass; otherwise the source centerline is retained and warned.

Automatic rail extraction clips normal cross-sections against the source polygon. It accepts the unique connected interior interval containing the validated centerline; multiple intervals containing it, missing intervals in the interior, rail swaps, discontinuities, crossing rails, holes, and unsupported topology are rejected. End sections may be trimmed inward when cap geometry creates ambiguous cross-sections; the trim distance is explicit in warnings. This does not decompose arbitrary concave designs.

Explicit rail correspondence normalizes opposing-rail direction by endpoint cost, samples both rails by normalized arc length, constructs a monotonic midpoint station, and supports unequal vertex counts and lengths. Adaptive station count accounts for centerline progression and observed rail length. Widths and movements are measured from computed coordinates; incompatible limits fail validation rather than changing the rails.

Needle penetrations are endpoint-inclusive and alternate rail sides. Same-rail spacing is measured every two penetrations; alternating progression is the centerline station spacing. A 30 mm by 4 mm straight reference at 0.4/0.2 mm yields 151 positions, 150 movements, and `sqrt(4^2 + 0.2^2) = 4.0049969 mm` diagonal movements. The validator checks full stitch segments and points against the selected polygon, including holes, plus widths, movement limits, same-rail spacing, rail/stitch crossings and complexity. Geometric path length is not thread consumption.

`stitchai-satin` consumes PNG/JPEG artwork, existing vector JSON plus source raster, or explicit millimeter rails. It generates actual SVG paths and coordinate-mapped PNG diagnostics. Outputs are review artifacts, not a machine file. Supported automatic scope is narrow; broad raster lettering and curved pixel boundaries may return review/unsupported results. See `docs/PHASE5_AUDIT.md`.

## Phase 5.1 coverage semantics

Widths, lengths, rail spacing, and terminal gaps use millimeters. Adjacent cross-sections define ordered quadrilateral cells. The validator unions valid cells, measures intersection and both directional differences against the full source polygon, and checks overlaps separately. Area ratios use the source polygon area, excluding holes. Invalid cells, positive-area overlaps above 1e-9 mm², or overflow above 1e-8 mm² invalidate the envelope. Component counts ignore components at or below 1e-9 mm². The area and gap values retain numerical residuals.

For collinear section midpoints, longitudinal coverage divides the generated midpoint span by the projection span of the original exterior. Other paths omit this ratio and report first-exit distances on the terminal midpoint tangents. The provisional 95% target applies to area and, when defined, axial span. A terminal gap above the configured geometry tolerance also triggers review. `complete` means numerical agreement, `meets_target` retains a measured residual, `incomplete` requires review, and `invalid` indicates envelope errors. Check `stitch_path_valid` independently. Unresolved artwork, sewability, and physical thread coverage require their own assessment.

## Phase 6 fill policy

Tatami uses centered design coordinates in millimeters. Rotate each component by minus the selected angle about the design origin. Use the ceiling of component height divided by spacing as the row count, with numerical tolerance for exact multiples. Center the equally spaced rows between the two extrema. Intersect each line with the full component and retain the positive-length intervals. Default spacing is 0.4 mm, target length 3 mm, allowed range 0.5–4 mm, stagger cycle four rows.

Explicit angles are reduced modulo 180°. Automatic selection evaluates angles from 0° through 165° in 15° steps. Minimize the lexicographic tuple of short intervals, excess intervals beyond one per occupied row, total intervals, lower bound on movements, and angle. A bounded search and configured resource limits can reject a candidate.

The validator measures actual fill movements with flat-ended bands of half the row spacing on either side. Connectors contribute to path length only. Report raw band area, source intersection, both directional differences, hole overlap and component coverage. A component below 95% coverage requires review at the default settings. Raw boundary overflow, short intervals and narrow corridors remain visible in the result.

## Phase 7 generation and acceptance

Center walk runs along a validated satin centerline. Edge walk follows inset exterior rings and optionally hole rings. Zigzag uses inward-adjusted satin cross-sections with independent sparse spacing. Tatami foundations use inset polygons and the Phase 6 generator with independent spacing and an angle relative to the top fill. Sparse band coverage has no dense top-coverage threshold. Existing movement constraints still apply.

Satin compensation expands opposing ends of each station in its local cross-column direction. Tatami compensation sweeps each outer polygon along a directed segment in design coordinates and subtracts the original holes. The maximum per-side setting bounds expansion. Topology changes, collisions and bounds violations require review. Missing neighbor context is recorded. Optional automatic running-path compensation remains unsupported.

## Global sequence policy

The starting position is (0, 0) mm with the first thread selected and detached. The first point is an entry location. All other original points are destinations of visible or foundation STITCH movements. Distinct entries require explicit positioning. Every layer within a region must finish before its successor. Running and tatami top paths can reverse when open and unlocked. Satin and foundation paths retain their original direction. Explicitly closed running loops can start at an existing needle vertex while preserving the closure segment.

The default objective sums jump millimeters, added connector or hidden-travel millimeters, four units per logical trim, thirty per subsequent color change and one per reinforcement movement. Weights are configurable preferences. The default considers the first 24 ready paths by source rank per step. Small plans of up to eight paths and 1,000 commands also receive a bounded adjacent-swap pass. The lower-cost verified stream wins, with ties favoring the baseline.

Hidden travel uses a single contained segment inside the current underlay layer and the recorded future top footprint. Both endpoints' path guards, neighboring regions, the configured length range and local penetration budget restrict stitched travel. No multi-segment detour is searched. Conservative trim policy detaches for exposure or a jump over 8 mm. Distance policy uses the threshold. Explicit-only policy uses requested breaks and color changes. Reinforcement optionally follows up to 1 mm of an original segment out and back at attachment and detachment. If the anchor is unsuitable, the plan records a warning. Concentration uses 0.5 mm grid cells, with 0.05 mm near-duplicate observations. These are experimental engineering settings.

## Phase 9

Phase 9 applies machine profile constraints after local and global validation. Every accepted needle segment survives absolute rounding, length checks and independent replay. See MACHINE_EXPORT_SAFETY.md and DST_FORMAT_SPECIFICATION.md.

## Phase 10 simulation

Simulation preserves the distinction between deposition, needle-up motion and logical controls. Native, quantized and decoded geometry are inspectable in the frame of the design. Simulation adds no export permission.

## Phase 11 backend

The adapter in services/api/stitchai_api/pipeline.py uses the existing public generation functions and raster skeleton helpers. See PIPELINE_ORCHESTRATION.md for width rules, completeness gates and validation. The service never enables relaxed trims or partial output.


## Phase 12.2

See [Strategy and candidate selection](STITCH_STRATEGY_SELECTION.md) and [the release audit](PHASE12_2_AUDIT.md). Engine 0.5.0 adds strict grid candidates and traceable diagnostics. Create a new design version to reprocess older artwork. Existing authorization, attempt fencing and physical review requirements remain in force. Training and staging acceptance are pending.

## Phase 12.3

Engine 0.6.0 adds [exact partitions](GEOMETRY_DECOMPOSITION.md), [grid-aware columns](ADVANCED_MACHINE_GRID_PLANNING.md) and [oriented paths](MULTICOLOR_SEQUENCING.md). Existing strict gates remain mandatory.

## Engine 0.7.0

Read [segmentation](TOPOLOGY_AWARE_SEGMENTATION.md), [contours](COMPLEX_ARTWORK_DECOMPOSITION.md), [ownership](MIXED_STITCH_STRATEGY.md) and [fidelity](PALETTE_FIDELITY.md). All candidate plans undergo existing containment, hole, density and physical-width gates. The profile stays generic DST at 0.1 mm with a 0.070711 mm maximum point error. The default tatami spacing is 0.4 mm with 0.5–4 mm movements. Default same-rail satin spacing is 0.4 mm with 0.5–7 mm movements and automatic width 1–6 mm. No automatic fabric approval or jump-to-trim assumption is allowed.


## Phase 12.5

Engine 0.8.0 uses [shared machine-grid planning](GLOBAL_MACHINE_GRID_PLANNING.md), [visible top connectors](CUT_AWARE_SEQUENCING.md) and source-owned mixed slabs. Numeric limits and the independent reader are retained.
