# Phase 10 audit — embroidery simulation and playback

## Delivery and baseline

Started with clean main at 66a953f. All 255 baseline tests passed in 14.97 s on Linux Python 3.12.16. The completed suite reported **266 passed, 1 warning in 16.05s**. The warning comes from the existing Starlette test client. SHA-256 verification covered 1,137 prior Phase 5.1–9 files. No Phase 9 design, command stream or binary was rewritten.

Added simulation.py, simulation_render.py, simulation_cli.py, viewer HTML and compiled JavaScript in the engine package. TypeScript and its build script are in apps/simulator/. Added tests/test_simulation.py, scripts/benchmark_phase10.py and scripts/check_simulator_browser.py. The wheel includes the viewer assets and registers stitchai-simulate. The installed executable generated an offline viewer from the 3 mm reference. Updated project instructions, README, architecture, engine, design format, testing, research, notices, tasks and roadmap. Four supporting documents cover rendering, scene semantics, the simulation engine and operation.

## Verified behavior

The scene stores chronological events, thread block boundaries, needle positions and available source attribution. Native STAI is verified by regeneration. Phase 8 streams require associated source layers. Paired DST scenes decode the binary and independently check companion identity by byte reproduction. Standalone records keep unknown thread colors, layers and logical trims explicit. Appearance uses actual needle-down capsules, directional highlights and optional deterministic fabric. The CPU renderer antialiases realistic output at twice the requested resolution. Technical SVG retains vector movement coordinates. Canvas caches the executed prefix, redraws on a backwards seek and uses spatial buckets for hit testing. Forward playback renders newly executed events. The browser needs no server or external services.

| Analytical fixture | Result |
|---|---|
| Single stitch | One 3 mm segment; correct endpoints, width within two raster pixels, and no thread at zero commands |
| Long jump | All three decoded 10 mm jumps retained. A transparent preview at that boundary had zero deposited pixels |
| Repeated thread | Red–blue–red yielded three ordered blocks. Browser navigation reached the third block and preserved the return to red |
| Asymmetric design | Original and decoded coordinates coincide on the grid. The positive Y axis goes up and X goes right |
| Hole | The valid hole case retained actual path segments and source rings. Near-hole quantization separately triggered invalid-segment highlighting |
| Ordered layers | Real multi-layer source and machine plan loaded. Partial rendering used the actual event prefix and the crossing-color pixel test confirmed later deposition on top |
| Playback | Empty, first, intermediate, block boundary and final prefixes verified. Chromium exercised play/pause, forward and backward steps, file loading and scrubbing |
| Rejection | Native near-hole geometry remained inspectable. Its source stitch clears the hole while its rounded counterpart intrudes. Rejection remains visible |
| Standalone machine file | Thread block order and machine movements survived; original geometry, original color identity and layer classification were unavailable |
| Determinism | Every inspectable case rendered identical CPU technical and appearance pixels twice with fixed settings. Repeat CLI output also passed a PNG byte comparison |

## Benchmark classifications

**42/42 expected simulation statuses matched.** All 17 distinct Phase 9 machine exports were loaded with their companions. One additional standalone DST case tests provenance loss. Machine rejection is distinct from successful diagnostic inspection. Each inspectable case was measured at 256 × 256. Technical and realistic CPU timings below were collected with Python allocation tracing enabled. The resource-limit rejection produced no scene.

| Case | Input | Expected / actual | Commands | Needle-down / jump | Blocks | CPU technical / realistic, ms |
|---|---|---|---:|---:|---:|---:|
| asymmetric | decoded DST | inspectable / inspectable | 4 | 2 / 1 | 1 | 1.7 / 8.7 |
| basic | decoded DST | inspectable / inspectable | 2 | 1 / 0 | 1 | 1.2 / 9.5 |
| center | decoded DST | inspectable / inspectable | 169 | 162 / 6 | 1 | 3.4 / 55.0 |
| closed | decoded DST | inspectable / inspectable | 4 | 3 / 0 | 1 | 1.1 / 7.9 |
| curve | native STAI | inspectable / inspectable | 116 | 112 / 2 | 1 | 3.1 / 40.6 |
| dependency | native STAI | inspectable / inspectable | 0 | 0 / 0 | 0 | 1.1 / 7.1 |
| diagnostic-trim | native STAI | inspectable / inspectable | 10 | 3 / 2 | 3 | 1.2 / 8.2 |
| diagonal | decoded DST | inspectable / inspectable | 2 | 1 / 0 | 1 | 1.1 / 7.3 |
| fragmented-jpeg | native STAI | inspectable / inspectable | 0 | 0 / 0 | 0 | 1.4 / 7.8 |
| half-grid | decoded DST | inspectable / inspectable | 2 | 1 / 0 | 1 | 1.1 / 7.3 |
| hole | decoded DST | inspectable / inspectable | 669 | 584 / 84 | 1 | 7.6 / 297.3 |
| hoop | native STAI | inspectable / inspectable | 2 | 1 / 0 | 1 | 1.3 / 7.8 |
| islands | decoded DST | inspectable / inspectable | 778 | 686 / 91 | 1 | 10.4 / 222.9 |
| large | decoded DST | inspectable / inspectable | 1000 | 999 / 0 | 1 | 10.2 / 301.3 |
| long-jump | decoded DST | inspectable / inspectable | 5 | 1 / 3 | 1 | 1.2 / 7.5 |
| long-limit | native STAI | inspectable / inspectable | 2 | 1 / 0 | 1 | 1.2 / 8.0 |
| margin | native STAI | inspectable / inspectable | 2 | 1 / 0 | 1 | 1.5 / 9.4 |
| multiple-layers | decoded DST | inspectable / inspectable | 770 | 711 / 58 | 1 | 9.1 / 229.7 |
| near-hole | native STAI | inspectable / inspectable | 3 | 1 / 1 | 1 | 1.2 / 7.8 |
| negative | decoded DST | inspectable / inspectable | 3 | 1 / 1 | 1 | 1.3 / 7.9 |
| origin | native STAI | inspectable / inspectable | 2 | 1 / 0 | 1 | 1.1 / 7.7 |
| overflow | native STAI | inspectable / inspectable | 3 | 1 / 1 | 1 | 1.1 / 7.9 |
| partial | native STAI | inspectable / inspectable | 2 | 1 / 0 | 1 | 1.1 / 7.8 |
| raster_hole | decoded DST | inspectable / inspectable | 630 | 564 / 65 | 1 | 9.0 / 182.6 |
| record-limit | native STAI | inspectable / inspectable | 2 | 1 / 0 | 1 | 1.1 / 7.4 |
| red-blue-red | decoded DST | inspectable / inspectable | 14 | 3 / 8 | 3 | 1.5 / 8.7 |
| rounded | native STAI | inspectable / inspectable | 169 | 165 / 2 | 1 | 3.0 / 67.9 |
| rounding | decoded DST | inspectable / inspectable | 4 | 3 / 0 | 1 | 1.3 / 8.1 |
| short-limit | native STAI | inspectable / inspectable | 2 | 1 / 0 | 1 | 1.2 / 8.6 |
| source-review | native STAI | inspectable / inspectable | 0 | 0 / 0 | 0 | 1.1 / 7.5 |
| source-unsupported | native STAI | inspectable / inspectable | 0 | 0 / 0 | 0 | 1.2 / 7.4 |
| sparse | decoded DST | inspectable / inspectable | 702 | 646 / 55 | 1 | 8.7 / 222.7 |
| stop | native STAI | inspectable / inspectable | 3 | 1 / 0 | 1 | 1.2 / 7.9 |
| strict-trim | native STAI | inspectable / inspectable | 10 | 3 / 2 | 3 | 1.5 / 8.1 |
| tiny-trim-limit | native STAI | inspectable / inspectable | 10 | 3 / 2 | 3 | 1.2 / 7.8 |
| tolerance | native STAI | inspectable / inspectable | 2 | 1 / 0 | 1 | 1.1 / 8.5 |
| variable | native STAI | inspectable / inspectable | 177 | 173 / 2 | 1 | 3.1 / 56.8 |
| zigzag | decoded DST | inspectable / inspectable | 178 | 170 / 7 | 1 | 4.2 / 61.6 |
| standalone | decoded DST | inspectable / inspectable | 14 | 3 / 8 | 3 | 1.4 / 10.3 |
| resource-limit | DST | rejected / rejected | — | 0 / 0 | — | — |
| reinforcement | native STAI | inspectable / inspectable | 10 | 7 / 2 | 1 | 1.6 / 9.4 |
| hidden | native STAI | inspectable / inspectable | 10 | 5 / 3 | 1 | 1.4 / 9.4 |

Per-case timings, statuses, quality availability, warnings and traced Python memory observations are in outputs/phase10/benchmark_summary.json. Peak traced case memory was 37,796,239 bytes. This includes adapter and repeated render work and excludes native raster allocations.

## Performance

Environment: Linux x86_64, AMD EPYC 9V74 80-Core Processor. Measurements are single-run synthetic observations, taken in this cloud environment. Synthetic construction memory and CPU rendering were measured separately. Increasing the resolution changes thread width in pixels while preserving its design-space width.

| Movements | Scene build, ms | Scene bytes | Traced build peak, MiB | 1024 technical / realistic, ms | 2048 technical / realistic, ms |
|---:|---:|---:|---:|---:|---:|
| 1,000 | 28.5 | 178,642 | 0.42 | 9.9 / 281.9 | 17.3 / 1142.1 |
| 10,000 | 315.5 | 1,850,259 | 4.80 | 28.0 / 354.7 | 42.4 / 856.8 |
| 50,000 | 1486.1 | 9,343,259 | 24.22 | 109.3 / 957.1 | 157.1 / 1829.9 |
| 100,000 | 3398.2 | 18,722,405 | 48.34 | 262.1 / 1751.8 | 260.3 / 3003.3 |

Headless Chromium 158.0.8127.0, 1280 × 800, successfully exercised the controls and captured browser-thread.png, browser-density.png and browser-rejection.png. On the 10,000-stitch fixture, navigation load completed at 280.8 ms. Median incremental frame interval was 16.70 ms (59.9 FPS), advancing ten commands per animation frame. Median alternating seek took 51.1 ms. Median pan redraw took 98.1 ms and zoom redraw took 95.6 ms. These actions used pixel readback to include Canvas work. The 30 FPS playback target passed for this fixture. Full redraws took longer than a 30 FPS frame budget. GPU memory was unmeasured. Canvas 2D was sufficient for the incremental playback target.

## Reproduction and artifacts

Use README and SIMULATOR_USER_GUIDE.md for installed CLI and browser startup commands. Run python -m pytest -q, python scripts/benchmark_phase10.py, then python scripts/check_simulator_browser.py with the engine installed, Playwright available and STITCHAI_CHROMIUM pointing to a working Chromium binary. Node 24 rebuilds the packaged JavaScript with apps/simulator/build.mjs. The TypeScript source passed a no-emit type check. Node and Playwright are development tools. End users can open an exported HTML file directly.

outputs/phase10 contains complete measured case summaries, performance.json, browser_benchmark.json, screenshots, manifest checksums and representative per-design directories. The samples archive contains the interactive viewers and their inputs. Each representative scene includes applicable technical, thread appearance, layer, timeline, density, comparison and invalid geometry outputs. Playback PNGs record 0%, 25%, 50%, 75% and 100% of the event stream.

## Acceptance, limitations and readiness

The digital scene, rendering, browser playback, source preservation, sample inspection, deterministic output and benchmark acceptance checks passed on the tested inputs. The 10k browser measurement applies to incremental playback. Seek, pan and zoom can require replay of the entire visible prefix. The 50k and 100k cases have CPU measurements only. Static and browser shading differ. Standalone DST cannot recover artwork polygons, RGB, strategy, underlay or logical trim intent. Source bitmaps and rejected hoop settings cannot be shown when absent from the input. The coverage diagnostic uses existing geometric footprints. Material appearance, time estimates, penetration heatmaps and visible overlap have no sew-out calibration.

Ready for Phase 11 software development using the verified scenes. Physical trials, Windows verification, broader browser/device testing and licensed customer artwork remain open. Earlier limitations remain for raster arcs, pointed satin ends, complex lettering, fragmented JPEG coverage, narrow tatami corridors and direct-only hidden routing. Quantization can reject curved, rounded and variable-width satin. Four Phase 9 labels disagreed with their actual digital exports. Physical trim behavior remains unverified.
