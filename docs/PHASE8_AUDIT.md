# Phase 8 audit — global stitch sequencing

## Verification and scope

The clean Phase 7 source baseline was `c5203e5`, following `d98edc9` and `92af89e`. Before implementing sequencing, the full suite passed 205 tests in 18.27 s on Linux Python 3.12.16. The final run reported **231 passed, 1 warning in 14.59s**. The warning comes from the existing Starlette test client. SHA-256 verification covered 453 Phase 5.1, 6 and 7 output files. The input, baseline tests and historical outputs accompany the downloadable checkout.

## Architecture and command semantics

The unit of scheduling is one source path. The global planner independently checks each accepted source segment, provenance, local command count, permitted geometry, protected holes, bounded compensation and local layer order. Input review and unsupported decisions survive selection. Unsupported input blocks a complete design. An explicit partial run lists exclusions and retains review status. The original local coverage record stays associated with its region. Added travel and ties never increase reported coverage.

Kahn topological sorting uses stable source order for the reference route. The optimizer evaluates ready paths, exact thread identities and legal endpoints. Ties use source rank and orientation order. An optional adjacent-swap pass evaluates small jobs by replayed cost. Ordered underlays precede the top. Path edges, region edges, region order, locked consecutive groups and color order are supported. Unordered overlapping compensation requires review. Missing nodes, duplicates, cycles and resource-limit violations produce an invalid result. Different RGB lookalikes have distinct blocks when their source thread IDs differ.

Open unlocked running and tatami paths may reverse. Satin and underlay retain their direction. Closed running paths can rotate at sampled existing vertices with explicit closure. Replay compares full directed source sequences in each legal orientation, protecting multiplicity, local ordering, layer, color and path identity. It separately checks generated stitching, state transitions, stops, termination, ordering and length bounds.

Absolute millimeter movements start at (0, 0) with the initial thread selected and detached. JUMP moves the needle up, STITCH attaches the thread, TRIM detaches it and COLOR_CHANGE selects the next thread. Logical STOP is optional. Every complete stream ends once. Nonmovement commands have a null destination.

## Transitions and optimization

The reference and optimizer share the transition policy. Conservative trim considers region/guard crossings and jumps longer than 8 mm. An explicit-only policy supports named path-entry trims. Distance-based policy uses a configurable threshold. A same-color direct connector requires valid length and full containment in both local guards. Hidden travel additionally requires an unfinished same-layer underlay and a future top footprint covering the segment. Other-region overlaps are excluded from the stitched-travel guard. Failure falls back to needle-up travel. Potential exposure and hole crossings are recorded separately. Local ties follow a validated source segment out and back at thread attachment or detachment. Added penetrations are checked against a grid budget.

Default preference units are 1 per jump mm, 1 per added travel stitch mm, 4 per logical trim, 30 per subsequent color change and 1 per added reinforcement movement. The comparison selects the lower objective among valid candidates; source order wins ties. The default candidate window is 24 ready paths. The adjacent-swap pass is restricted to eight paths and 1,000 commands. Limits default to 2,000 paths, 100,000 edges and 200,000 commands. Limit rejection retains a reason. Large jobs may miss better routes outside the candidate window. Timing and optimization units have different meanings.

## Analytical references

| Reference | Measurement |
|---|---|
| A · same color | A–B–C, 48 mm; A–C–B, 10 mm. Reduction 79.1667%. An exhaustive small-fixture check enumerated the legal routes with A first. Initial positioning was zero. |
| B · alternating threads | Five subsequent changes fell to one, an 80% reduction. Jump travel increased from 5 to 14 mm. With the fixture's color weight of 100, objective fell from 525 to 134. |
| C · ordered foundations | The saved multi-layer input executed all 52 paths and 711 source movements. Both underlay layers preceded the top. |
| D · hole | The protected-hole case emitted zero stitched transitions and one trim. A separate future-covered case emitted a validated hidden segment. |
| E · 30 × 20 mm tatami | All 50 paths and 500 original row movements survived. Row length was 1,500 mm. There were 49 untrimmed 0.4 mm inter-row jumps and one initial positioning jump of 17.917589 mm. Total jump travel was 37.517589 mm, with no trims, added stitches or changes in penetration concentration. Order and costs appear in the JSON. |
| F · dependency cycle | A→B→C→A returned dependency-cycle and emitted no commands. |
| G · color revisit | The red–blue–red dependency chain retained both subsequent changes. |

## Per-case results

33 labeled synthetic cases matched their expected status. Status counts were {'supported': 22, 'invalid': 5, 'review': 4, 'unsupported': 2}. All repeat executions matched, ignoring external timing measurements. All executed streams preserved the required input segments for their included regions and passed geometry and dependency replay. The designated friendly set was the same-color routing and alternating-colors references. Its median objective reduction was 76.82%. This small designated set does not characterize general artwork.

Distances include initial positioning. A dash indicates the engine emitted no stream. The table gives baseline → selected values. The accompanying JSON records path order, detailed separate measurements, concentration, errors, exclusions, runtime and memory.

| Fixture | Expected / actual | Input / executed paths | Original movements | Jump mm | Color changes | Trims | Objective |
|---|---|---:|---:|---:|---:|---:|---:|
| same-color-routing | supported / supported | 3 / 3 | 3 | 48.00 → 10.00 | 0 → 0 | 0 → 0 | 48.00 → 10.00 |
| alternating-colors | supported / supported | 6 / 6 | 6 | 5.00 → 14.00 | 5 → 1 | 5 → 5 | 525.00 → 134.00 |
| required-revisit | supported / supported | 3 / 3 | 3 | 2.00 → 2.00 | 2 → 2 | 2 → 2 | 70.00 → 70.00 |
| locked-group | supported / supported | 3 / 3 | 3 | 48.00 → 38.00 | 0 → 0 | 2 → 2 | 56.00 → 46.00 |
| cycle | invalid / invalid | 3 / 0 | — | — | — | — | — |
| missing-node | invalid / invalid | 3 / 0 | — | — | — | — | — |
| complexity-limit | invalid / invalid | 3 / 0 | — | — | — | — | — |
| duplicate-path | invalid / invalid | 3 / 0 | — | — | — | — | — |
| reinforcement | supported / supported | 3 / 3 | 3 | 48.00 → 10.00 | 0 → 0 | 2 → 0 | 68.00 → 14.00 |
| short-long-distance-trims | supported / supported | 3 / 3 | 3 | 48.00 → 10.00 | 0 → 0 | 2 → 1 | 56.00 → 14.00 |
| explicit-color-order | supported / supported | 6 / 6 | 6 | 25.00 → 16.00 | 1 → 1 | 5 → 5 | 75.00 → 66.00 |
| protected-hole | supported / supported | 2 / 2 | 2 | 8.12 → 8.12 | 0 → 0 | 1 → 1 | 12.12 → 12.12 |
| unsafe-hidden | supported / supported | 4 / 4 | 4 | 20.12 → 12.12 | 0 → 0 | 3 → 2 | 32.12 → 20.12 |
| future-covered-travel | supported / supported | 4 / 4 | 4 | 13.03 → 10.58 | 0 → 0 | 2 → 1 | 23.03 → 16.58 |
| visible-connector | supported / supported | 3 / 3 | 3 | 48.00 → 0.00 | 0 → 0 | 2 → 0 | 56.00 → 10.00 |
| center | supported / supported | 2 / 2 | 162 | 30.08 → 30.08 | 0 → 0 | 1 → 1 | 34.08 → 34.08 |
| multiple-layers | supported / supported | 52 / 52 | 711 | 68.93 → 68.93 | 0 → 0 | 1 → 1 | 72.93 → 72.93 |
| hole | supported / supported | 72 / 72 | 584 | 128.69 → 66.10 | 0 → 0 | 22 → 4 | 216.69 → 82.10 |
| raster_hole | supported / supported | 61 / 61 | 564 | 97.69 → 46.01 | 0 → 0 | 11 → 1 | 141.69 → 50.01 |
| collision | review / review | 50 / 50 | 537 | 19.80 → 19.80 | 0 → 0 | 0 → 0 | 19.80 → 19.80 |
| curve | supported / supported | 2 / 2 | 112 | 39.62 → 39.62 | 0 → 0 | 1 → 1 | 43.62 → 43.62 |
| concave | supported / supported | 51 / 51 | 396 | 78.61 → 67.62 | 0 → 0 | 1 → 2 | 82.61 → 75.62 |
| islands | supported / supported | 77 / 77 | 686 | 140.40 → 91.55 | 0 → 0 | 3 → 4 | 152.40 → 107.55 |
| tiny | unsupported / unsupported | 0 / 0 | — | — | — | — | — |
| fragmented-jpeg | review / review | 2 / 0 | — | — | — | — | — |
| tatami-rectangle | supported / supported | 50 / 50 | 500 | 37.52 → 37.52 | 0 → 0 | 0 → 0 | 37.52 → 37.52 |
| mixed-strategies | supported / supported | 53 / 53 | 663 | 89.24 → 89.24 | 1 → 1 | 9 → 9 | 155.24 → 155.24 |
| overlap | review / review | 2 / 2 | 2 | 1.00 → 1.00 | 1 → 1 | 1 → 1 | 35.00 → 35.00 |
| partial-unsupported | review / review | 2 / 1 | 1 | 0.00 → 0.00 | 0 → 0 | 0 → 0 | 0.00 → 0.00 |
| complete-unsupported | unsupported / unsupported | 2 / 0 | — | — | — | — | — |
| 200-paths | supported / supported | 200 / 200 | 200 | 99.50 → 99.50 | 0 → 0 | 0 → 0 | 99.50 → 99.50 |
| 64-threads | supported / supported | 64 / 64 | 64 | 63.00 → 63.00 | 63 → 63 | 63 → 63 | 2205.00 → 2205.00 |
| edge-budget | invalid / invalid | 6 / 0 | — | — | — | — | — |

## Performance and outputs

Median baseline-only planning was 3.42 ms. Median complete baseline-plus-optimizer planning was 4.30 ms without allocation tracing. The separate traced runs totaled 2.020 s. The largest traced Python allocation peak was 932,457 bytes. Native GEOS/Pillow allocations, fixture construction, rendering, serialization and machine execution are outside these timings. Independent runs also exercised 200 paths and 64 distinct threads.

Source additions are `sequencing.py`, `sequencing_validation.py` and `sequence_cli.py` under the engine package, `scripts/benchmark_phase8.py`, `tests/test_sequencing.py` and this audit. The engine package configuration registers the executable. README, AGENTS, architecture, design format, engine specification, testing strategy, research, tasks and roadmap were updated. The engine uses existing Shapely and Pillow dependencies. No external digitizing service or embroidery engine is involved.

The benchmark writes `outputs/phase8/benchmark_summary.json`. Per-design directories include command streams, graph, color blocks, transition decisions, validation, statistics and vector/raster diagnostics. See `future-covered-travel/` for hidden travel, `reinforcement/` for ties, `multiple-layers/` for precedence, `tatami-rectangle/` for all 50 rows, and `cli-center/` for installed CLI output. A clean checkout needs the prior benchmark outputs, included in the archive, for the benchmark script. The unit tests build their own analytical fixtures.

## Reproduction

From the archive root on Linux or Windows PowerShell with workspace dependencies installed:

```sh
python -m pip install -e packages/embroidery-engine
python -m pytest -q
python scripts/benchmark_phase8.py
stitchai-sequence --input outputs/phase7/center/layered_stitch_plan.json --output outputs/phase8/cli-center
stitchai-sequence --help
```

Repeat `--input` to add regions. Supply `--constraints constraints.json` for explicit edges, and `--hidden` or `--reinforce` for experimental additions. A supported run exits zero. Partial, review and rejected results require inspection.

## Acceptance and readiness

The measured baseline, source preservation, safe-command replay, analytical references, deterministic results, prior-output integrity and synthetic benchmark targets passed. The 20% median target applies only to the two designated fixtures. The 90% classification target applies to this labeled synthetic suite. Some cases gain little or increase travel or trims when another part of the objective improves. The audit does not imply global optimality.

Phase 9 machine-format development can begin against supported streams. Machine-specific trim behavior, quantization, physical sew-outs and Windows 3.12 remain unverified. Hidden routing considers direct segments only. Footprint concealment, thread exposure and penetration-grid measurements require material calibration. Near-duplicate counts are lower bounds and track movement destinations. Earlier limits remain for automatic raster arcs, pointed satin caps, complex lettering, fragmented JPEG selection (62.625% prior measured coverage), and narrow tatami corridors.
