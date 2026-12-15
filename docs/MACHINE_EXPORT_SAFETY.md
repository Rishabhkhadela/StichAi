# Machine export checks

The generic profile is an engineering preset. Defaults are 100 × 100 mm centered travel, zero margin, 0.1–12.1 mm needle-down movements, 121 units per jump axis, and 200,000 records. The origin offsets locate the design inside the usable hoop. All positioning, trims and needle travel must fit. Source constraints still apply. Select verified travel dimensions, margin and origin for the specific hoop and machine.

Coordinates round independently to tenths using decimal half-away-from-zero. Differences are calculated after absolute rounding. The default 0.070711 mm displacement tolerance covers the diagonal half-cell. Full segment containment uses the existing 1e-8 mm geometry tolerance. Stitches entering a hole, losing containment, collapsing or violating length limits cause rejection. Long needle-up movement splits evenly in integer coordinates. Oversized needle-down movement is rejected. The source needle count is preserved.

Strict export rejects required trims and STOP. Optional three-jump behavior is experimental. Diagnostic trim omission writes an explicitly unfaithful diagnostic stream on rejection. A failed or validation-only run publishes no machine binary. Use a dedicated output directory for each concurrent job. Exports are staged and the complete binary is published last. Digitally validated samples require operator review before use. Thread tension, material behavior, trim execution and machine recognition require physical testing.


## Phase 12.2

See [Strict machine-grid planning](MACHINE_GRID_PLANNING.md) and [the release audit](PHASE12_2_AUDIT.md). Engine 0.5.0 adds strict grid candidates and traceable diagnostics. Create a new design version to reprocess older artwork. Existing authorization, attempt fencing and physical review requirements remain in force. Training and staging acceptance are pending.

## Phase 12.3

See [grid planning](ADVANCED_MACHINE_GRID_PLANNING.md). Generic strict DST remains the sole ordinary profile. Experimental three-jump files are isolated operator controls.

## Phase 12.6 · Digital machine export safeguards

Strict output requires a supported complete native design, replayable provenance, accepted generic profile, bounded grid placement, encoding and independent decode. A cut, unresolved review or failed segment check prevents ordinary export. An ordinary jump makes no promise that the machine cuts thread.

The 0.9 runtime retains deterministic STAI 1.0.0 regeneration. The native engine_version identifies the selected planner. Legacy contour-3 documents stay at 0.8.0 and new contour-4 plans use 0.9.0. The application report and simulation identify the running engine. Only identical canonical bytes already successfully regenerated in the same conversion can reuse that proof. Independent decoding, segment guards and the cross-file counter audit remain separate.

An alternative search starts only for auto designs with cuts and no underlay or compensation. It keeps source region and color identity. For chain reversal, every path must be reversible tatami sharing one travel guard. Groups, dependency edges, explicit trims, direct connectors and reinforcement exclude that search. Every proposed sequence passes the normal replay. Connectors retain existing containment, density, movement, overlap and length budgets. Independent grid checks enforce shared vertices, closure, the 0.1 mm lattice, hoop and movement limits. A cut-free alternate must compile before selection. Bounds on the search mean rejection is evidence about the recorded plan, never proof that no path exists.

rejection_matrix_144.json distinguishes primary compiler messages from separate grid diagnostics. A feasible lattice under hypothetical detached travel still needs all recorded cuts. trim_feasibility_report.json identifies each transfer, exposure, distance, layer and color. counter_integrity.json independently checks decoded stitches and attached jump segments against the source and bounded complement. Unattached positioning is checked under machine travel rules.

Operator packs include source geometry or raster, thread chart, dimensions, settings, STAI, DST, decoded records and checksums. Keep the experimental three-jump control isolated. Before sewing confirm firmware, hoop and all jump clearances with a qualified operator. Record needle, fabric, stabilizer, thread, dimensions, registration, gaps, distortion, breaks, readability, photos and approval. Nothing in this release is physically approved.
