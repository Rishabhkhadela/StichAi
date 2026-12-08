# STAI format

Planned, not implemented: a versioned ZIP containing `manifest.json` and `design.json`, with optional allowed source and preview assets. Store schema version, units in millimeters, centered origin/+Y up, hoop, palette, stable object IDs, outer rings and holes, source and derived geometry separately, stitch strategy/settings, needle paths, ordering, jumps/trims/color changes, provenance, and validation. Validate finite coordinates and machine bounds. Unknown optional fields round-trip; unsupported major versions fail. Safe archive paths/size caps, canonical serialization, migrations, and backward-compatibility tests are required.

The Phase 3 `vector_preview.svg` is only a local diagnostic artifact. It contains actual polygon paths, but it is not editable STAI, does not encode stitch strategies, and has no needle paths.


## Phase 4 diagnostic model

Implemented JSON carries strategy, source polyline, open/closed flag, stable path ID, source/color provenance, absolute needle positions, STITCH commands, movement statistics and validation. Shared vocabulary reserves JUMP/TRIM/COLOR_CHANGE/STOP/END for later work, while this phase emits STITCH only. It is diagnostic JSON, not the planned STAI archive; coordinates are not quantized to DST units.

## Phase 5 satin JSON

Implemented deterministic models include `SatinStitchConfig`, `SatinSuitabilityAssessment`, `SatinRail`, `SatinCrossSection`, `RailCorrespondence`, `SatinColumn`, `SatinGenerationWarning`, `SatinStitchStatistics`, `SatinValidationReport`, and `SatinStitchResult`. Satin needle paths use the common `StitchPath` structure with `stitch_type="satin"`, existing STITCH commands, absolute millimeter positions, source/color provenance, and stable IDs. JSON round-trips preserve geometry and validation. Runtime and memory observations stay in the CLI statistics sidecar so domain JSON stays deterministic.

The CLI `stitch_paths.json` and `satin_columns.json` are diagnostics, not editable STAI. Polygon rings and holes are stored in the satin column record when known. Unsupported geometry is represented by structured status and reasons; no fake needle sequence is emitted.

## Tatami diagnostic records

Each fill path wraps a common StitchPath with stitch_type tatami, a source component index, and one interval index per STITCH command. The index -1 identifies a local connector. Needle positions include the entry point. The intervals table contains the local row station, lower and upper along-row coordinates, acceptance flag and reason. Angle and millimeter geometry define the transformation into design coordinates. Timing observations are stored separately from deterministic domain JSON.

## Phase 7 local JSON

`layered_stitch_plan.json` carries GeoJSON-shaped original, compensated, inset and top-footprint geometry in centered millimeters, plus original stitch paths, ordered layers, per-layer permitted geometry, effective settings, metrics and structured issues. Role values are UNDERLAY and TOP_STITCH. Paths keep their geometric strategy and stable path ID. Runtime and traced-memory measurements live in the statistics sidecar.
