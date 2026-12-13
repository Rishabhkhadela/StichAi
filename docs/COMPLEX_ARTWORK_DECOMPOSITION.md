# Closed contours and row planning

An automatic closed-contour trial requires one polygon with 1–8 holes, area at least 25 mm² and envelope occupancy at least 15%. The full source, including every counter, goes through ordinary tatami validation. Slab partitioning remains bounded. A failed partition can still have a valid whole-region fill.

A second native row plan is available only for an already supported, automatic, optimized, single-region horizontal fill with no compensation or foundations and at most 3,000 commands. It retains the number, height and order of every original validated interval. At most 180 intervals are considered. Each grid chord must fit entirely inside the source. Native endpoints can be set inward by up to 0.052 mm to favor the first interior grid point. This changes the proposed native artwork coverage, so it is measured again against the whole original polygon. The 0.070711 mm machine tolerance remains separate and unchanged.

For two-bank contours, split wide bridge rows at an existing interior needle position. The resulting pieces preserve the original fill segments. Alternative bank traversal orders and legal directions minimize cuts, then travel. Exposure tests still classify unsafe transitions as required cuts. Crossing checks omitted during scoring run during actual emission and replay. A better cut count alone cannot authorize export.

The second plan won nine comparisons. Circular seal and Diamond reached zero trims and decoded safely. Their modeled area ratios were 97.51% and 97.69%. Closed shapes with more complex or asymmetric counters still fail. See the per-case machine_grid_report.json and trim_sequencing_report.json. Rejected cases retain their first error. A later gate is not certified if execution stopped earlier.
