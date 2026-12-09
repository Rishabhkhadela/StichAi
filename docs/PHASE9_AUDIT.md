# Phase 9 audit — native documents and machine export

## Baseline and implementation

The checkout began clean on main at eb3684d. All 231 original tests passed in 15.86 s on Linux Python 3.12.16. SHA-256 comparison covered 625 historical Phase 5.1–8 diagnostic files. Final suite result: **255 passed, 1 warning in 15.19s**. The existing Starlette test client emitted the warning.

New engine modules are stai.py, dst.py, dst_reader.py, machine_export.py, export_views.py and export_cli.py. The engine package registers stitchai-export and stitchai-inspect-dst. New automated cases live in tests/test_machine_export.py and scripts/benchmark_phase9.py. The project includes a native schema, binary format specification, export policy, sew-out test plan, this audit, and updates to README, AGENTS, architecture, design format, engine specification, research, test strategy, tasks, roadmap and dependency notices.

The local geometry and Phase 8 planner remain the source of path, layer and color provenance. STAI carries those inputs and a deterministic copy of the derived stream. Verification regenerates the stream and compares the full canonical payload and its SHA-256. Command-stream imports require their layered sources and matching sequencing configuration. Unsupported, partial or review designs may be kept as native documents and receive an explicit ordinary-export rejection.

## Digital verification

| Reference | Measured result |
|---|---|
| A · Basic | 3 mm to the right, delta (30,0), bytes 00 05 03, one stitch, 0 mm rounding error |
| B · Quantization | Absolute grid points (10,1), (21,1), (30,3). Deltas (10,1), (11,0), (9,2). Endpoint (3,0.3) mm |
| C · Displacement | Exhaustive encode/decode test covers all 59,049 integer X/Y combinations for jumps, including the corners. Zero-length stitches reject |
| D · Long jump | 30 mm became three +100 unit jumps and ended at the exact grid target |
| E · Threads | Red–blue–red preserved two subsequent changes. The sidecar retains both original RGB triples; physical trim behavior remains unverified |
| F · End | Single 00 00 F3 record. Missing, trailing and duplicated terminal data reject |
| G · Asymmetry | Independent pyembroidery reader matched the reconstructed signed coordinates after its screen-axis conversion |
| H · Size | One stitch plus END yields 512 + 2×3 = 518 bytes. Header counts and extents validated from the bytes |
| I · Hole | Original line at y=1.04 mm cleared a hole ending at 1.02 mm. Its rounded y=1.0 mm segment intruded and export rejected |
| J · Native | Canonical save–load–regenerate–save equality verified. Hash, source command, schema, malformed JSON and thread mutations reject |

The generic profile uses half-away-from-zero absolute rounding. Every stitch and every positioning movement must fit the configured usable hoop. The exporter independently reads the completed in-memory binary, checks each record and endpoint, and reassesses decoded needle-down containment and length. During packaging, an additional check decodes each sample read back from disk. Exact colors are optional source metadata. Unknown RGB values are retained as unknown. The strict policy rejects logical trims and STOP. The opt-in three-jump convention adds no penetrations. Diagnostic trim omission can never publish a machine file.

## Benchmark results

**38/42 classifications matched (90.48%).** Seventeen designs exported and 25 cases rejected. All 17 exported designs had deterministic bytes, identical normalized/decoded movements and full external-reader agreement. The four mismatches were expected rejections that passed. The multiple-layer, hole, raster-hole and island fixtures fit the selected hoop and movement limits and their actual rounded segments passed containment. The original labels remain in the denominator. Agreement measures this labeled development suite only.

| Case | Expected | Actual | Records | Bytes | Maximum point error, mm | Reason or external result |
|---|---|---|---:|---:|---:|---|
| basic | exported | exported | 2 | 518 | 0.0 | matched |
| rounding | exported | exported | 4 | 524 | 0.056569 | matched |
| asymmetric | exported | exported | 4 | 524 | 0.0 | matched |
| long-jump | exported | exported | 5 | 527 | 0.0 | matched |
| negative | exported | exported | 3 | 521 | 0.0 | matched |
| closed | exported | exported | 4 | 524 | 0.0 | matched |
| half-grid | exported | exported | 2 | 518 | 0.070711 | matched |
| diagonal | exported | exported | 2 | 518 | 0.0 | matched |
| hoop | rejected | rejected | — | — | — | usable hoop exceeded |
| margin | rejected | rejected | — | — | — | usable hoop exceeded |
| origin | rejected | rejected | — | — | — | usable hoop exceeded |
| short-limit | rejected | rejected | — | — | — | source stitch exceeds profile length limits |
| long-limit | rejected | rejected | — | — | — | source stitch exceeds profile length limits |
| record-limit | rejected | rejected | — | — | — | record limit |
| stop | rejected | rejected | — | — | — | unsupported DST command: STOP |
| tolerance | rejected | rejected | — | — | — | quantization tolerance exceeded |
| near-hole | rejected | rejected | — | — | — | quantized stitch outside authorized geometry or inside hole |
| overflow | rejected | rejected | — | — | — | quantized stitch outside authorized geometry or inside hole |
| red-blue-red | exported | exported | 14 | 554 | 0.0 | matched |
| strict-trim | rejected | rejected | — | — | — | logical trim incompatible with ordinary export |
| tiny-trim-limit | rejected | rejected | — | — | — | trim convention exceeds jump limit |
| diagnostic-trim | rejected | rejected | — | — | — | logical trim incompatible with ordinary export |
| source-review | rejected | rejected | — | — | — | ineligible source: review |
| source-unsupported | rejected | rejected | — | — | — | ineligible source: unsupported |
| partial | rejected | rejected | — | — | — | ineligible source: review |
| dependency | rejected | rejected | — | — | — | ineligible source: invalid |
| center | exported | exported | 169 | 1019 | 0.0 | matched |
| multiple-layers | rejected | exported | 770 | 2822 | 0.05 | matched |
| hole | rejected | exported | 669 | 2519 | 0.05 | matched |
| raster_hole | rejected | exported | 630 | 2402 | 0.05 | matched |
| sparse | exported | exported | 702 | 2618 | 0.045455 | matched |
| zigzag | exported | exported | 178 | 1046 | 0.0 | matched |
| curve | rejected | rejected | — | — | — | quantized stitch outside authorized geometry or inside hole |
| rounded | rejected | rejected | — | — | — | quantized stitch outside authorized geometry or inside hole |
| variable | rejected | rejected | — | — | — | quantized stitch outside authorized geometry or inside hole |
| islands | rejected | exported | 778 | 2846 | 0.05 | matched |
| fragmented-jpeg | rejected | rejected | — | — | — | ineligible source: review |
| large | exported | exported | 1000 | 3512 | 0.0 | matched |
| truncated-header | rejected | rejected | — | — | — | invalid DST length or resource limit |
| missing-end | rejected | rejected | — | — | — | missing END |
| trailing-record | rejected | rejected | — | — | — | invalid control or trailing data |
| reserved-control | rejected | rejected | — | — | — | unsupported control bits |

The complete JSON is in outputs/phase9/benchmark_summary.json. Each design has a directory under outputs/phase9 named for the case. Successful cases include design.dst, design.stai, hashes, thread chart JSON/CSV, source, normalized and decoded movements, extents, rounding-error statistics and true vector/raster previews. The cli-center directory contains a separate export through the installed executable. Rejected designs retain their validation reason. Cases rejected for quantized segment containment or length can include an invalid-movement overlay.

## Performance, limits and reproduction

Median measured case time was 11.39 ms. Maximum traced Python allocation was 5,169,629 bytes. Timed successful cases include replay, decoding, an external read and a repeated export from canonical native data. Measurements exclude initial fixture creation, output rendering and native geometry allocations. The 1,000-point reference and exhaustive record test exercise different resource limits. These measurements do not establish commercial throughput.

The following commands work from the extracted project root in Linux or PowerShell. Install the project's Python dependencies before running the full suite. The optional external reader is installed only in the test environment.

```sh
python -m pip install -e packages/embroidery-engine
python -m pip install pyembroidery==1.5.1
python -m pytest -q
python scripts/benchmark_phase9.py
stitchai-export --stai outputs/phase9/basic/design.stai --output outputs/phase9/reproduction
stitchai-inspect-dst outputs/phase9/reproduction/design.dst
```

See README for the tested command that consumes a saved Phase 8 stream, layered plan and validation report. Consult DST_FORMAT_SPECIFICATION.md for implementation comparisons and conventions. The external parser is MIT-licensed and test-only. No new runtime dependency or external digitizing service was added.

## Acceptance and next phase

Digital acceptance passed on the tested subset, including protected geometry, hoop rejection, supported-only export, strict STOP/trim behavior, atomic publication of validated machine bytes, and removal of a stale binary on failed reruns. The synthetic classification target passed with four disclosed mismatches. The inspector targets the documented header and record conventions. Broader vendor extensions, other machine formats, Windows execution and physical machine compatibility remain unverified.

Digitally validated samples are available for supervised physical trials after the operator records the machine, usable hoop, material, needle, thread and settings in PHYSICAL_SEWOUT_TEST_PLAN.md. Physical approval remains pending. Phase 10 software design may proceed using these fixtures. Machine-specific compatibility and physical quality claims require further evidence. Earlier limits remain for automatic raster arcs, pointed satin caps, complex lettering, fragmented JPEG coverage (62.625% in the earlier benchmark), narrow tatami corridors, direct-only hidden travel and experimental material settings.
