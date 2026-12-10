# Research and decisions

## Phases 1 and 2

- Pillow handles raster decoding, EXIF, and median filtering. NumPy provides array math. Existing dependency licenses and transitive notices still need deployment review.
- CIELAB uses the sRGB transfer curve, D65 reference white, and 2-degree observer. Perceptual merging uses CIE76 Euclidean Delta E; it is not thread/fabric color calibration.
- Phase 2's default merge threshold is 10. Phase 3 vectorization defaults to zero merging so exact nearby colors stay separate. Merge policy is configurable and an audit compares 5, 10, and 15.
- Color regions use 8-connectivity; enclosed background uses 4-connectivity. No morphology or default filtering is applied.
- Phase 2 K-means uses deterministic seeded weighted K-means++ and deterministic Lloyd updates.

## Phase 3 geometry choices

- Pixel-cell edge tracing and image-to-mm transforms are project-owned. Shapely and its GEOS dependency provide planar validity/repair, guarded simplification, spatial indexing, and metric operations; they are not an embroidery engine.
- Invalid self-touching raster rings are repaired by default and report area/boundary change. For digital corner contacts, polygon interior-ring counts may differ from 4-connected raster hole counts; validation reconstructs the raster and compares the source and result under the same connectivity convention.
- Simplification is disabled by default. When enabled, it must pass topology, area, boundary, and raster-reconstruction tolerances or the unsimplified geometry is restored.
- Skeleton-derived width estimates and geometry-based compression suspicion are heuristic. They do not prove sewability or identify JPEG provenance, and they never delete or merge a region.
- Shapely is declared as `shapely>=2.0,<3`; the audited development environment has Shapely 2.1.2 with GEOS 3.13.1.

## Dependency license review

- Shapely is BSD 3-Clause licensed. Its documentation describes the package license: https://shapely.readthedocs.io/en/latest/.
- GEOS is licensed under the GNU Lesser General Public License (LGPL): https://libgeos.org/.
- See `docs/THIRD_PARTY_NOTICES.md` for the dependency record and distribution follow-up.

## Open research

Validate all thresholds on licensed logos with JPEG artifacts, antialiasing, transparency, white details, narrow counters, and tiny islands. Determine when to present review choices instead of automatic color merging. Later evaluate physical thread calibration, material-specific pull, robust polygon offsets, stitch-length constraints, and DST semantics with independent tools and sew-outs.

The Phase 3 two-color fixture has CIE76 Delta E 8.576. Threshold 5 keeps both colors; thresholds 10 and 15 merge them. Therefore the vectorization CLI defaults to threshold zero. The separate Phase 2 `synthetic_logo.jpg` audit reproduces 81 regions at the Phase 2 default settings; Phase 3 quality warnings preserve all 81.


## Phase 4 running paths

- Arc-length resampling chooses integer stitch counts near target; maximum length takes precedence when minimum length cannot be met. Geometry is not silently distorted.
- Raster boundaries can have dense vertices. Douglas-Peucker simplification is configurable (0.2 mm default), then compared to source geometry with a sampled Shapely Hausdorff estimate (0.25 mm default). Zero disables simplification but can leave short pixel-scale movements. Small details within tolerance may be approximated; licensed artwork review is required.
- The 45-degree corner threshold anchors remaining corners. Defaults are engineering test values, not universal machine standards.
- Double running is one forward/reverse traversal; bean bounces on every base segment. No inter-region travel is emitted.
- Existing Pillow, NumPy and Shapely dependencies suffice; no dependency or paid service was added. Workspace Shapely is 2.1.2. Deviation code samples geometry directly instead of relying on a version-specific optional method argument.
- Phase 2 profile remains 8 colors/CIE76 10; Phase 3 remains 16 colors/CIE76 0. The Phase 4 CLI exposes and records the profile.

Open research includes licensed logo evaluation, thread/material stitch settings, small counters/details, and physical machine sew-outs.

## Phase 5 satin geometry

- Satin columns require a one-dimensional ordered progression. The MVP automatic extractor rejects branched/cyclic skeletons and holes; it does not infer a global decomposition of glyphs or logos.
- Opposing rails are paired monotonically by normalized arc length. Automatic cross-sections are clipped against the polygon and selected only when the centerline belongs to exactly one connected interior interval. This avoids arbitrary nearest-boundary pairing, but raster stair-steps can still cause discontinuities and explicit unsupported results.
- Same-rail penetration spacing is measured between every second needle point; alternating progression is the longitudinal interval between adjacent penetrations. Curvature can lengthen the outer rail, so automatic station count adapts to observed rail distances and validates the result.
- End caps may not yield stable normal cross-sections. The extractor trims only ambiguous terminal stations, records the distance, and leaves interior ambiguity unsupported.
- Provisional 0.4 mm same-rail, 0.2 mm alternating, 0.5–7 mm stitch length, and 1–7 mm width values are test defaults, not universal machine, thread, or fabric settings.
- Raster width/reliability and compression-artifact labels are heuristics; no calibrated confidence is produced. Automatic output remains subject to explicit validation and physical sew-outs.

## Phase 5.1 observations

On the 30 mm rounded raster fixture the skeleton domain ends inside both caps. Same-rail spacing close to 0.4 mm and contained stitches can coexist with substantial uncovered artwork. Measuring the union of ordered section cells exposes this failure. Actual inner/outer penetration spacing varies with curvature. A large direction change between alternating satin movements is expected. The spacing profile classifies local curvature from successive section midpoints and reports same-side return distances. The area envelope describes a planar geometry construction. Physical thread coverage depends on material, thread and a sew-out. See the audit for synthetic measurements.

## Phase 6 observations

A good total area ratio can conceal an unfilled narrow connection. The engine checks whether an inward offset of half the row spacing splits a source component and flags such cases for review. A circular or sloping boundary can have a small positive raw band overflow even if every stitch lies inside. Coverage therefore reports raw overflow separately from stitch containment. The analytical rectangle isolates the effects of stagger, and the rectangular hole isolates clipping and routing. See the audit for timings and measured outcomes.

## Phase 7 engineering assumptions

Cross-column expansion uses each satin station’s validated pairing. Re-pairing curved rails by normalized arc length can move terminal sections. A directional sweep with protected-hole subtraction gives an explicit planar model for tatami compensation. An inscribed polygonal buffer can flag valid offsets near round corners; a residual fully contained in a disk centered on the source satisfies the displacement bound. No measured material coefficients or physical performance claims are used.

## Phase 8 measurements

Distance and thread changes favor different routes. The six-path two-color reference exposes this trade-off. Exact enumeration on the three-path distance fixture provides a check on the bounded heuristic. Concealment uses the authorized future top footprint as a geometric proxy. Experimental reinforcement and concentration limits require physical evaluation. See PHASE8_AUDIT.md for the scope of these measurements.

## Phase 9

DST encodes relative balanced-ternary displacements. Absolute rounding, hole containment and comparison with an independent reader are evaluated in PHASE9_AUDIT.md. Format references and implementation differences are in DST_FORMAT_SPECIFICATION.md.

## Phase 10 simulation

Compare reference capsule shading and Canvas deposition using the analytical simulator fixtures. See THREAD_RENDERING_SPECIFICATION.md. Digital measurements do not establish physical thread coverage.
