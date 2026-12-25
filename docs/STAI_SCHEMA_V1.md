# STAI 1.0.0

The native document is UTF-8 JSON. Required fields are format, version, engine_version, name, units, axes, source_bounds_mm, plans, threads, settings, constraints, status, commands, validation, reasons, excluded and sha256. Optional artwork contains a relative portable reference and a SHA-256 digest. Reading a document never opens its artwork reference. Original image pixel dimensions are available only when supplied by upstream metadata. The bounds field describes the union of original region bounds in physical millimeters.

The authoritative inputs are the Phase 7 region plans, sequencing settings, constraints and thread table. Each plan retains its original and compensated geometry including holes, profile, layer roles, strategies, path IDs, source coordinates and upstream issues. Thread table values are RGB triples or null when the upstream identity lacks a known RGB. Derived Phase 8 commands and validation must match regeneration. Review and unsupported records may be stored. Only complete supported records can enter ordinary export.

Canonical serialization sorts object keys, preserves arrays, emits literal Unicode, disallows nonfinite values, and uses compact separators. Hash the canonical object without its sha256 field. The digest gives revision identity and detects changes; it authenticates no author. This version requires exact 1.0.0 compatibility. Future minor or major versions need an explicit reader update or migration. Loading rejects duplicate keys, data over 32 MiB and nesting deeper than 64. Geometry validation and graph replay provide the semantic checks beyond JSON field types. Local paths are unnecessary for export.

## Phase 12.3

The engine_version field permits 0.4.0, 0.5.0 and 0.6.0. The serialized orientation-1 search selects 0.6.0 semantics. The verifier regenerates the stream before trusting a document. Never silently upgrade older stored plans.

## Shared form for large documents

A plain document above 32 MiB is stored as `STAI-SHARED` 1.0.0. Smaller documents keep their plain bytes, so every older file is unchanged. The shared form writes equal parts once and refers to them, turns a list of equal records into one list per field, and writes a repeated value with its count. Numbers are not rounded. `parse` returns the plain document, and everything is verified in that form, including its SHA-256. The unpacked size is limited as well, so a small file cannot grow without bound. The code is in `stai_shared.py`.
