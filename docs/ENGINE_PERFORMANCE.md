# Engine performance in 12.8

## Controlled conversion

Use a separate clean 7b34b67 checkout as the first argument to scripts/control128.py and an evidence directory containing before/ as the second. Use the same Python 3.12 environment on both sides. Only one conversion runs at a time. The four workloads are a wide rectangle, a branched letter, a leaf and a mountain. Three pairs run AB, BA, AB. Each process imports dependencies before the cold conversion, then converts the same bytes warm. A fourth, separately instrumented pass counts calls. The 10 ms RSS sampler can miss short peaks. The experiment does not measure a cold OS page cache, Windows or customer workload performance.

| Pooled median across 24 observations per arm | 12.7 | 12.8 |
|---|---:|---:|
| Sequencing stage, ms | 2199.98 | 1613.13 |
| Conversion stages, ms | 2532.18 | 1875.13 |
| Validation, ms | 112.12 | 117.97 |
| Rendering, ms | 106.91 | 100.18 |
| CPU, ms | 2810.83 | 2158.84 |
| Wall time, ms | 2783.66 | 2137.38 |
| Peak sampled process RSS, MB | 74.17 | 74.49 |

Sequencing decreased 26.68%. Cold medians were 2162.74 and 1613.13 ms. Warm medians were 2216.01 and 1599.90 ms. The provisional 30% goal remains unmet. Studio overhead, full dataset times under concurrent test load and older ten-case totals are separate measurements. See controlled_performance_report.json for preprocessing and per-stage rows, and the pooled wall p95. The number of distinct shapes is too small for population percentiles.

## Where time went

In the four instrumented runs transition calls fell from 141,658 to 59,313. Calls to the Shapely covers predicate fell from 278,864 to 107,735. A vectorized call may check many lines. These are API call counts, not counts of GEOS segment operations. Sequence searches rose from 17 to 19, order evaluations from 126 to 134, replays from 146 to 151, native verification calls from 15 to 17 and decoder calls from 6 to 8. Native calls include existing exact-byte verification hits. Profiling adds overhead and is excluded from the timing medians.

The ready set still obeys dependencies and locked groups. Rank orientations by distance times the lower of the two nonnegative movement weights plus forced trim and color costs. Extra exposure can add cost. Stop only when the sorted lower bound and original tie rank cannot improve the winner. Keep a bounded symmetric visibility cache per layer and up to 12 identical-order results per search for streams of at most 4000 commands. Source validation checks the covered polyline and individual command lengths and provenance. Replay batches actual original segments by guard. It still checks all commands, orientations, jumps, bridges, attachments and coverage. No estimated route is accepted directly.

Only after prior candidates leave cuts on a bounded simple automatic fill can a perpendicular 90° grid fit be tested. Rotate station coordinates back for containment and assessment. Keep the requested physical row pitch. Require a supported issue-free plan, 95% modeled area, at most 180 paths, replay, and the normal grid and machine gates. A cut-bearing trial must improve the count and pass grid diagnostics. It still cannot export. The original remains available. See the recorded reasons and superseded proposals in candidate_planning_report.json.
