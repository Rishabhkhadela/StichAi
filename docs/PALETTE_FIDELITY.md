# Color fidelity and small images

The local palette tool compares deterministic Lab clustering at the current limit, four colors and two colors where distinct. Rank thread suggestions by assigned pixel count and break ties by RGB. Compare mean, 95th percentile and maximum CIE76 error, changed and high-error pixels, separate per-color components and holes, and alpha preservation.

The advisory gate requires mean error at most 8 and within 1 of the starting mean, p95 at most 15, unchanged alpha hole count and no more than 64 regions. This tool measures candidate masks under a separate diagnostic budget. It cannot submit a job or publish machine bytes. The operator selects a limit and submits a new immutable version. Inspect color counters even when alpha is unchanged.

The original fragmented JPEG produced 708, 189 and 50 components. At 8, 4 and 2 colors mean errors were 6.57, 10.19 and 20.29. The 95th percentiles were 15.81, 24.32 and 50.95. None passed this screen. A simpler mask can sacrifice real detail. No alternate palette was substituted in the benchmark.
