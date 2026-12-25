# Digital DST metrics • Phase 13.2.1

## Counting and interpretation

The denominator is the entire development manifest plus both authorized revisions. The latter are two jobs on one artwork. A technical return includes a verified diagnostic STAI. Native success requires supported status, a nonempty sequence and no exclusions. Strict success requires actual DST bytes through the ordinary gate and independent decoding. Physical and visual ratings remain unmeasured. No combined accuracy score is defined.

|Measure|Baseline|New run|
|---|---:|---:|
|Technical return|17/18|18/18|
|Supported native|9/18|11/18|
|Strict DST|6/18|7/18|
|Independently decoded|6/6|7/7|
|Invalid decoded movements, hoop excursions, protected-hole intrusions|0, 0, 0|0, 0, 0|
|Minimum measured reconstruction IoU|1.000|1.000|
|Maximum measured boundary deviation in pixels|0|0|
|Minimum modeled exported area fill|97.47%|97.47%|
|Median elapsed time, seconds|0.965|1.380|
|Peak process working set, bytes|150421504|157237248|

The baseline harness saved full vector reports for 16 drawings. The baseline four-color job predates that capture option and Version 6 stopped before geometry. The new run saved all 18. Compare times as single runs under variable system load. The improved four-color selection stage dropped from 18.19 to 1.04 seconds, while alternate planning increased generation from 4.52 to 9.56 seconds.

## Measurement detail

* scripts/dst1321.py checks the pinned input, times process and individual plan calls, verifies STAI and compares exported bytes and decoded records with a recompilation. The external process peak includes interpreter and libraries. Full per-stage timings include validation, sequencing, rendering and publishing. Tests use the existing Python environment with psutil for Windows counters.
* scripts/dst1321_metrics.py compares every source command to its decoded record interval and cumulative endpoint. The independent reader checks the 512-byte header, extents, relative movements, counts, final coordinates and END. The strict compiler checks source, length, split jumps, control operations, travel guards and 0.1 mm absolute position rounding. Additional counters measure motion over 121 units per axis, zero-length stitches, hole penetration and hoop bounds. Maximum position error observed was about 0.05 mm.
* To distinguish arithmetic artifacts from spatial excursions the script also maps the raw rings and actual DST endpoints to one integer coordinate frame. For a reduced millimeters-per-pixel ratio N/D it uses 20D units per mm. One pixel is 20N units, its half is 10N and a machine step is 2D. Each complete stitch must be covered by its source polygon with holes, without buffering. This measurement applies to the uncompensated, width-scaled cohort. No source or endpoint snapping is used. The disc had 59 baseline and 50 new unbuffered floating-point predicate misses. Its scale was represented as 0.19999999999999998. Exact source-grid checks found zero outside legs in both runs. No engine tolerance changed.
* Intended fill uses the union of flat-ended 0.4 mm wide strips around every decoded top stitch in its own region. Ratio is intersection area divided by source area. Report gap, raw overflow, and overlap as summed strip area less union area. Running outlines have no intended areal fill. This engineering approximation excludes fabric, penetration spread, tension and thread loft. It differs from the native satin rail envelope and tatami row-band gates. For tatami the density proxy is top length divided by area, with signed relative deviation from reciprocal pitch. Coverage is reported on exported fills only, never on missing regions as though they were successful.
* Per-case decoded.json contains header, movement rows, absolute positions, stitch count, length range, mean and median, travel, hoop, holes, modeled coverage and rounding. candidate-measures.json contains per-region provisional diagnostics, including available rail coverage and longitudinal loss. simulation_scene.json and the local standalone simulator preserve native order, needle positions, color changes, jumps and logical trims. decoded.png uses actual independent reader output. A green opening mark on a botanical diagnostic denotes local entry only.

## Current export review

|Drawing|Stitch records|Jump records|Jump mm|Modeled area|
|---|---:|---:|---:|---:|
|Panel|232|30|23.16|100.00%|
|Rule|18|1|0.40|Outline|
|Rib|73|1|7.45|98.67%|
|Disc|279|34|65.74|99.41%|
|Capital|200|49|29.34|97.47%|
|Counter|294|107|360.44|98.95%|
|Bracket|227|45|32.84|100.00%|

All seven are single-color, without logical trims. The letter counter is open in the decoded view, but repeated long jumps are a visual and physical concern. The disc uses ten more jumps than before and modeled area fell from 99.59% to 99.41%. The contour split is a tradeoff for exact local connector containment. No inference about production quality follows from these measurements.

## Measurements against the picture

|Name|Since|What it says|
|---|---|---|
|`source-pixels-5`|2026-12-25|One fixed contrast of 45 of 255 decides what is drawn. It stays as it is, so results from different versions can be compared.|
|`source-semantic-1`|2026-12-25|The same shares and marks, but the limit comes from the calmness of the bare cloth. It sees pale paint and does not count a coarse weave. Only for pictures that are read as solid colors.|
|`source-direction-1`|2026-12-25|Share of the clearly visible lines in the picture that the thread follows within 25 degrees. A report, no gate.|

A design passes when both source measurements agree. If only `source-pixels-5` objects, a person has to confirm the reading. Reports name files that need no answer and files that need this confirmation separately. Neither measurement was changed to let a design pass.

The semantic measurement shares its idea of the cloth with the reading. So it can not prove that the reading is right. That is why the fixed measurement stays, and why the foreground was also compared with labels that were made without seeing any result. See ADVANCED_SCALABLE_SEMANTIC_DIGITIZING.md.
