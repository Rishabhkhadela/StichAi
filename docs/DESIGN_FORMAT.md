# STAI format

Planned, not implemented: a versioned ZIP containing `manifest.json` and `design.json`, with optional allowed source and preview assets. Store schema version, units in millimeters, centered origin/+Y up, hoop, palette, stable object IDs, outer rings and holes, source and derived geometry separately, stitch strategy/settings, needle paths, ordering, jumps/trims/color changes, provenance, and validation. Validate finite coordinates and machine bounds. Unknown optional fields round-trip; unsupported major versions fail. Safe archive paths/size caps, canonical serialization, migrations, and backward-compatibility tests are required.

The Phase 3 `vector_preview.svg` is only a local diagnostic artifact. It contains actual polygon paths, but it is not editable STAI, does not encode stitch strategies, and has no needle paths.
