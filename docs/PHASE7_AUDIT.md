# Phase 7 audit — local underlay and directional compensation

## Outcome and baseline

The working tree began clean on main at d98edc9, following the Phase 5.1 commit 92af89e. All 192 baseline tests passed in 13.52 s on Linux Python 3.12.16. The implementation plan preceded code changes. Hash verification covered 227 existing Phase 5.1 and Phase 6 files. See `outputs/phase7/prior_output_hashes.sha256`.

## Algorithms and configuration

The planner keeps original artwork, original top paths, compensated geometry, inset geometry and ordered underlay and regenerated top paths. Layer order is local to one source region and thread color. `StitchLayer` groups existing machine-independent StitchPath records. Each path retains its deterministic ID, role context, points, movements and provenance. Running paths use the Phase 4 generator, satin uses Phase 5 correspondence and validation, and sparse tatami calls the existing Phase 6 engine.

- Center walk follows a validated satin centerline at the configured running length. An unrecognized centerline or missing satin result is explicitly rejected.
- Edge walk uses a mitred negative polygon offset. Exteriors and optional hole rings become separate running paths. A lost component blocks generation. Component splits or hole-count changes require review.
- Zigzag insets each paired satin rail along the local cross-section, then generates sparse alternating penetrations using the configured same-side spacing and half-spacing progression.
- Tatami underlay uses an inset polygon, an independent row spacing, cycle-one subdivision and a relative fill angle. It retains all Phase 6 containment and length checks. Its coverage target is zero for sparse foundations. Its local connectors count as underlay movements.
- Automatic selection defaults to no foundation for running, center walk below a 5 mm satin width, zigzag for wider satin, and sparse tatami at 25 mm² and above. Both thresholds can be overridden. Explicit ordered strategies take precedence.
- Profile version 1 supports neutral, woven, knit, denim, piqué, fleece and custom. Defaults are 2.5 mm running length, 2 mm row spacing, 0.5 mm inset, 3 mm same-rail zigzag spacing, 0.5–7 mm validation limits and zero compensation. Presets override only selected defaults, then explicit settings win. Woven uses 2.1 mm spacing, knit 2.4, piqué 2.2, fleece 2.5 and denim a 3 mm length. These values are uncalibrated engineering examples. Each result includes its effective settings.

Satin extends rail A outward by the left allowance and rail B by the right allowance at each original paired station. Re-pairing the expanded rails by normalized arc length caused failures in the first curved and rounded trials. Preserving the validated station correspondence and regenerating the alternating path passed those fixtures. Tatami sweeps polygon exteriors from minus-left to plus-right along the selected axis, defaults to the top fill angle, restores protected holes by subtraction, and regenerates clipped rows. Zero compensation uses the original geometry. An explicit tatami direction uses degrees counterclockwise from positive X. Running compensation remains unsupported.

## Validation and concentration

Full movements are checked against the intersection of layer-specific permitted geometry and compensated artwork. The validator checks region/color provenance, commands, order, lengths, zero-length movements, same-layer duplicate segments, protected holes, topology, design bounds when supplied and neighboring regions. Within-layer duplicates are distinguished from deliberate reinforcement across layers. Neighbor context missing from an API call is recorded as unchecked. Collision area uses intersection with supplied neighboring artwork. CLI runs use other vector regions in the input. The source polygon stays immutable. A source-centered enclosing-disk check avoids mistaking polygonal approximations of a round offset for genuine excess displacement.

The report includes exact duplicate penetrations, a bounded near-duplicate observation count and combined occupancy of design-aligned 0.5 mm cells. The near-duplicate check uses one representative per microcell and neighboring cells within a 0.05 mm radius at default settings. It is a lower bound. Peak cell occupancy near path ends, satin endpoints, sharp polygon corners and tatami direction changes is reported separately. The default advisory threshold is 16 penetrations per cell. These geometric metrics do not predict fabric damage.

## Analytical verification

| Reference | Measured result |
|---|---|
| A — cross-column compensation | 30 × 4 mm to 30 × 4.4 mm, unchanged longitudinal span, 120 to 132 mm², 10% wider |
| B — center walk | 12 movements, 13 positions, 30 mm geometric length |
| C — inset edge | 29 × 19 mm, 551 mm², 96 mm perimeter and actual edge-walk length |
| D — sparse horizontal tatami | 10 rows, 100 row movements, 300 mm of row stitching, plus 9 valid 2 mm local connectors |
| E — protected hole | Underlay and regenerated top stay inside permitted geometry; zero protected-hole intrusion in the hole fixture |
| F — zero compensation | Source and compensated polygons agree; original top paths are retained |

## Synthetic benchmark

23/23 labeled cases matched their expected status. Sixteen were supported, three required review, and four were unsupported. The deliberately overlapping color case reported 2 mm² of collision. No supported case had unauthorized overflow or a protected-hole intrusion. The invalid/unsupported satin case exercises rejection when no validated single column is supplied. Counts below are emitted movement counts. Coverage is the regenerated top envelope or row-band ratio; running outlines have no planar fill target. Full effective configuration, original coverage, statistics, timing and traced Python memory for every row are in `outputs/phase7/benchmark_summary.json`.

| Case | Expected / observed | Top | Underlay movements | Top movements | Top coverage | Peak cell count | Result detail |
|---|---|---|---:|---:|---:|---:|---|
| center | supported / supported | satin | 12 | 150 | 100.000% | 2 | passed |
| zigzag | supported / supported | satin | 20 | 150 | 100.000% | 2 | passed |
| curve | supported / supported | satin | 8 | 104 | 98.229% | 2 | passed |
| rounded | supported / supported | satin | 12 | 153 | 99.632% | 2 | passed |
| taper | supported / supported | satin | 21 | 151 | 100.000% | 2 | passed |
| variable | supported / supported | satin | 21 | 152 | 100.000% | 2 | passed |
| edge | supported / supported | tatami | 40 | 537 | 100.000% | 2 | passed |
| sparse | supported / supported | tatami | 109 | 537 | 100.000% | 3 | passed |
| disk | supported / supported | tatami | 0 | 210 | 99.327% | 2 | passed |
| concave | supported / supported | tatami | 39 | 357 | 100.000% | 2 | passed |
| hole | supported / supported | tatami | 52 | 532 | 100.000% | 2 | passed |
| multiple-holes | supported / supported | tatami | 0 | 507 | 100.000% | 2 | passed |
| islands | supported / supported | tatami | 56 | 630 | 100.000% | 2 | passed |
| corridor | review / review | tatami | 13 | 54 | 99.338% | 2 | original_top, inset_topology |
| tiny | unsupported / unsupported | tatami | 0 | 0 | — | 0 | original_top, generation, validation |
| adjacent | supported / supported | tatami | 0 | 537 | 100.000% | 2 | passed |
| collision | review / review | tatami | 0 | 537 | 100.000% | 2 | validation |
| excessive | unsupported / unsupported | tatami | 0 | 0 | — | 0 | generation, validation |
| branched | unsupported / unsupported | satin | 0 | 0 | — | 0 | generation, validation |
| multiple-layers | supported / supported | tatami | 174 | 537 | 100.000% | 3 | passed |
| complexity | unsupported / unsupported | tatami | 0 | 0 | — | 0 | original_top, generation, validation |
| running | supported / supported | running | 0 | 40 | — | 2 | passed |
| fragmented-jpeg | review / review | tatami | 0 | 4 | 62.625% | 1 | original_top, original_top, original_top, original_top |

Total per-case planning time was 9.567 s. Maximum traced Python allocation was 1.432 MiB. This excludes native GEOS allocation, fixture preparation, original satin construction and rendering. Limits cap source/output vertices, paths, movements, layer count and neighbor complexity. Density analysis uses bounded-neighborhood grids. These are synthetic timing observations.

## Tests, files and commands

All 205 tests passed in 23.19 s with one Starlette test-client deprecation warning. New tests verify analytical geometry, asymmetry and rotation, zero compensation, profile precedence, invalid settings, classification propagation, duplicate movements, layer order, collapse, merging, protected holes, neighbors, concentration, CLI output and stale-layer cleanup. No new runtime dependency or external digitizing engine was added.

New engine modules: `layered.py`, `layered_validation.py`, `layered_debug.py`, `underlay_cli.py`. New fixtures and tests are implemented in `scripts/benchmark_phase7.py` and `tests/test_layered.py`. The package entry points, project instructions, README, architecture, engine specification, design format, testing strategy, research notes, task tracker and roadmap were updated. Prior phases remain available.

Run the following from the repository root with project/test dependencies installed. The commands work with forward-slash paths in Linux shells and Windows PowerShell.

```sh
python -m pip install -e packages/embroidery-engine
python -m pytest -q
python scripts/benchmark_phase7.py
stitchai-underlay --input datasets/synthetic/phase6/rectangle_with_hole.png --width-mm 30 --list-regions
stitchai-underlay --input datasets/synthetic/phase6/rectangle_with_hole.png --width-mm 30 --region-id region-9735c3afaacc-000000-000000-00003840 --top tatami --underlay EDGE_WALK --compensation .2 --output outputs/phase7/raster_hole
```

Use repeated `--underlay` flags for explicit layer order. For saved vector geometry use `--vector-json` and existing millimeter dimensions. For satin use source raster skeleton analysis or supply `--rails-json` with explicit A/B rails. Each output case contains the plan, validation, stitch paths and statistics, actual geometry layers, density, collision and coverage views. Strategy-specific SVG files are emitted only when that layer exists. In vector-only jobs the original preview shows source geometry. CLI exit codes are 0 for supported, 2 for review/unsupported and 1 for input/processing errors.

## Acceptance and Phase 8 readiness

All six analytical references, four foundation strategies, supported curved/variable satin regeneration, directional tatami regeneration, deterministic serialization and output preservation passed on the tested cases. Review remains essential for collisions, narrow corridors, incomplete top coverage and changed inset topology. Coordinate tolerances and density thresholds are provisional. The bounded benchmark is a development suite, not an independent customer-artwork or material calibration study.

Phase 8 can begin consuming validated local plans and explicit breaks between paths. Machine-specific export, inter-region sequencing, travel planning, physical sew-outs and Windows Python 3.12 verification remain open. The earlier raster satin arc, constrained pointed caps, complex lettering, fragmented JPEGs and narrow tatami corridors remain tracked limitations.
