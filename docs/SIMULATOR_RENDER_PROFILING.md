# Simulator measurements

Four paired runs alternated baseline-first and candidate-first order. Software Chromium rendered the same chronological synthetic scenes at 1440 × 1080, followed by pixel readback. Each size used a fresh tab. Other QA sessions shared the host. The 100k runs in ms were 723.5, 906.4, 702.1, 806.7 before and 718.8, 817.8, 808.5, 707.1 after.

| Events | Baseline median ms | Candidate median ms |
|---|---:|---:|
| 1,000 | 68.50 | 77.25 |
| 10,000 | 177.25 | 156.70 |
| 50,000 | 408.90 | 380.55 |
| 100,000 | 765.10 | 763.65 |

The median 0.19% reduction at 100k is inconclusive. The 30% and 50% objectives remain open. Small scenes regressed in this sample. Playback was 61.90 FPS, reverse seek 5.65 ms and cached restore 1.50 ms at 100k. All 105 reference comparisons against 7d8268c passed.

A separate instrumented run measured 81 ms parse time and 2.7 ms for a coordinates-only iteration. The canvas proxy observed 160.6 ms state setting, 119.9 ms path construction, 160.2 ms shadow strokes, 82.2 ms pigment strokes, 444.4 ms highlight strokes and 285.6 ms for four checkpoint transfers. Pixel readback took 0.2 ms. Two animation frames took 77.8 ms. Browser buffering can charge earlier work to a later operation. Timers and the proxy add considerable overhead. These times cannot be added to uninstrumented redraws or interpreted as actual display latency.

The hot loop uses scalar coordinates and hoists fixed widths. Path batching by color would reorder overlapping strokes. The four-canvas cap remains. No worker thread or speculative cross-scene cache was added. Run e2e/profile124.mjs from apps/web for an instrumented baseline. Compare e2e/performance.mjs with the two playback.ts revisions in separate fresh evidence directories. Redirect the older script's output path before use to preserve history.
