# Machine export checks

The generic profile is an engineering preset. Defaults are 100 × 100 mm centered travel, zero margin, 0.1–12.1 mm needle-down movements, 121 units per jump axis, and 200,000 records. The origin offsets locate the design inside the usable hoop. All positioning, trims and needle travel must fit. Source constraints still apply. Select verified travel dimensions, margin and origin for the specific hoop and machine.

Coordinates round independently to tenths using decimal half-away-from-zero. Differences are calculated after absolute rounding. The default 0.070711 mm displacement tolerance covers the diagonal half-cell. Full segment containment uses the existing 1e-8 mm geometry tolerance. Stitches entering a hole, losing containment, collapsing or violating length limits cause rejection. Long needle-up movement splits evenly in integer coordinates. Oversized needle-down movement is rejected. The source needle count is preserved.

Strict export rejects required trims and STOP. Optional three-jump behavior is experimental. Diagnostic trim omission writes an explicitly unfaithful diagnostic stream on rejection. A failed or validation-only run publishes no machine binary. Use a dedicated output directory for each concurrent job. Exports are staged and the complete binary is published last. Digitally validated samples require operator review before use. Thread tension, material behavior, trim execution and machine recognition require physical testing.


## Phase 12.2

See [Strict machine-grid planning](MACHINE_GRID_PLANNING.md) and [the release audit](PHASE12_2_AUDIT.md). Engine 0.5.0 adds strict grid candidates and traceable diagnostics. Create a new design version to reprocess older artwork. Existing authorization, attempt fencing and physical review requirements remain in force. Training and staging acceptance are pending.

## Phase 12.3

See [grid planning](ADVANCED_MACHINE_GRID_PLANNING.md). Generic strict DST remains the sole ordinary profile. Experimental three-jump files are isolated operator controls.
