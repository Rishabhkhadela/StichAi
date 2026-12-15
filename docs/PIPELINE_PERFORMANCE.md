# Conversion and renderer measurements

The 144 frozen designs use the same input digests and settings on Linux Python 3.12.16. Seven splits ran in separate Python processes in each phase, five contributing to the 144 and two additional observed sets. Summed evaluation time was 243.89 s before and 185.50 s after, a 23.94% decrease. This includes independent assessment, with concurrent work and varying host load. It is a single paired benchmark, neither a latency guarantee nor wall time. Maximum sampled per-process RSS was 101.39 and 104.80 MB. Sampling may miss peaks.

The separate ten-design cProfile run in pipeline_profile.json records segmentation, vectorization, strategy choice, generation, sequencing, validation, canonical serialization, compilation and rendering. Function times are inclusive. Total profiled process calls took 33.75 s and 26.46 s. Sequence calls fell from 48 to 30, even with a second bounded search on unresolved routes. A per-conversion context stores up to two independently regenerated canonical byte strings, each at most 4 MiB, and resets in finally. It stores no mutable plans, export decisions or shared user state. Bridge proposals are sorted by exact legacy length and vertex tie-break, so the first feasible non-overlapping proposal can stop the search.

## Canvas

An instrumented 100,000-event redraw measured scene parse 82.3 ms, path calls 107.3 ms, state changes 144.8 ms, shadow 144.1 ms, color 70.2 ms, highlight 387.0 ms and bitmap compositing 266.8 ms. Two animation frames took 10.9 ms after submission. Instrumentation overhead is substantial. These are CPU-side measurements in headless Chromium, with no direct GPU timings.

The candidate reduced checkpoint count to two while preserving draw order. All 105 pixel observations matched the original. Four alternating paired trials at 1440 × 1080 gave medians of 631.05 and 606.05 ms for cold redraw, and 4.05 and 4.20 ms for half seek. Two additional pairs exposed a quarter-seek regression from 9.50 to 149.55 ms. The four-checkpoint implementation remains. A new test checks restoration without redrawing the prefix. No occlusion experiment was repeated.

## Browser retention

Two concurrent production UI sessions ran for 919.7 and 919.4 seconds, 52 cycles each, with forced garbage collection after scene close. The UI renderer was unchanged. Snapshots after cycle four and at the end show closed heap growth of 481,304 and 488,760 bytes. The harness intentionally sets the resource timing buffer to 3,000. Native resource timing objects grew by 1,203 and 1,200, contributing 163,864 and 163,392 shallow bytes. Long frame, task and layout records also grew.

Each comparison retained one document, 257 nodes, 352 listeners and zero detached DOM candidates. No workers were observed. HTMLCanvasElement wrappers stayed at two, Blob and URL wrappers at one each. Wrapper counts do not measure GPU buffers or outstanding object URLs. The query cache could not be reliably attributed by minified class name. Heap summaries contain class deltas and selected references. Raw heaps are excluded for privacy. Long-duration device behavior remains open.
