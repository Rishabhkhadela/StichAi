# Botanical failure analysis

The evidence folder outputs/phase13.2.1 holds approved.json and baseline/{four-color,version6}. Index numbers refer to regions.png and regions.json, which contain exact IDs, color keys, pixel bounds, strategy features, candidate errors and issue lists. forensics.json maps the actual original geometry to short row coordinates and strict segment exceptions. Candidate coordinates are preserved in design.stai. Audit counters are derived from the layers including the entry position, excluding inter-path moves.

|Input and SHA-256|Size mm|Seconds|Process peak bytes|Native / DST|
|---|---|---:|---:|---|
|Four-color c69616939ca2e4c2fcb3a5788654ca667b48ce2c1d7b6972571e4f84f7403409|90 × 74.3312|58.79828|150421504|Unsupported diagnostic / rejected|
|Version 6 6eda24761c286551e6dc35245b339aa35f268de9a5aa80a4082566f8c979f36d|90 × 74.3644|2.19054|81010688|Neither stage reached|

Both emitted zero stitches. For Version 6 segmentation.segment_image raised region_complexity_exceeded inside pipeline._process. The separate non-exporting segmentation counted 69 regions, five inks, 184080 pixels, 388946 bounding-mask cells and 24240 exposed edges. All 69 have the same upstream blocker. No strategy was assigned. Four-color took 1.239 s to segment, 6.480 s to vectorize, 18.189 s in selection, 4.519 s in generation, 0.180 s sequencing and 24.070 s rendering. Individual plan calls are timed separately. The owner’s prior Studio times used a different execution context.

## Four-color trace

The API’s choose test takes the shorter side of the rotated rectangle. Automatic running needs a simple thin, packed, elongated contour between 0.5 and 0.9 mm. Satin requires a simple polygon without holes and width 1 to 6 mm, then a certified column. Ordinary wide fill requires width over 6 mm, area at least 25 mm² and packing at least 40%. The extra partition search was capped at 16 regions and the single-region fill search did not apply.

* 1, 3, 4, 8, 9, 17 and 31 failed with ambiguous branch points. 16, 19, 27, 28, 30 and 32 had narrow sections requiring explicit rail review. No eligible rail pair reached layered.plan. A branch requires proven subdivision or complete fill. Narrow tips cannot be trimmed off for convenience.
* 2, 5, 6 and 7 have packing fractions 0.253, 0.198, 0.099 and 0.153. Widths are 8.30, 8.37, 49.42 and 18.70 mm. Number 6 has two polygon components. A clipped fill trial must keep every interval on every component. Running around the envelope would change the motif.
* 10, 25, 29, 33, 34, 35 and 36 measure only 0.19 to 0.38 mm across. None can meet the current outline or column policy. Dividing them further cannot establish the missing width. They remain real source regions even if they look like noise.
* The table lists every fill rejected by tatami.scan feasibility and propagated through layered.plan. The 0.5 mm minimum is binding. Numbers 14, 23 and 26 include counters.

|Index|11|12|13|14|15|18|20|21|22|23|24|26|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|Short intervals|1|3|3|1|5|5|3|3|10|1|5|20|

Of 1074 candidate paths, 3694 positions and 2620 within-path segments, one connector failed exact covers. Region 26, path 18, zero-based leg 8, crossed the boundary by 2.5121479338940403e-15 mm. Its Y change of 0.4 mm connects adjacent horizontal rows. The 1e-9 buffered connector test in tatami.route admitted it. There is no DST grid at this stage. The old tolerance-based validator did not flag it. This is distinct from the 60 short rows. All 36 plans were excluded, so no sequence, tie, jump, trim, machine preview or file can be inferred from these paths.

A second pass counted the entry position on every path. The historical 3694 positions are destinations, so 2620 adjacent destination pairs exclude the first leg on each path. There are 4768 total needle positions including entries and 3694 actual within-path legs. Checking every leg found the same single exception. Subsequent full-path measurements include the entry.

## After bounded recovery

|Revision|Seconds|Peak bytes|Supported regions|Review|Unsupported|Whole design|
|---|---:|---:|---:|---:|---:|---|
|Four-color|24.74357|148279296|5|7|24|No commands or DST|
|Version 6|34.88173|157237248|2|14|53|No commands or DST|

Four-color 11, 12, 13, 15 and 18 passed whole-source fill at 90 degrees. The remaining seven still contain short intervals. No other column or tiny-region policy was waived. The first affected connector in 26 now ends a path. All 3585 full provisional legs on 977 paths pass unbuffered source containment. Version 6 regions 26 and 27 passed at 90 degrees, including a declined satin converted to a validated whole fill. The other 34 column attempts lacked valid rails, 18 had no suitable strategy, 14 fills had short intervals and the one running attempt contained four short movements. All 3370 legs on 1112 retained candidate paths pass exact containment. These are local checks, never an authorization to sew partial geometry.

See improved/{four-color,version6}/regions.json for the complete candidate and rejected alternative record, forensics.json for the historical adjacent-destination test and candidate-measures.json for entry-inclusive results. Combined and per-layer PNGs are diagnostic. Outlines alone mean no candidate for that layer. The simulator has no playable final sequence. No additional simplification was made. The next problem is certified subdivision of tapered branching shapes while preserving every shared junction, followed by the subminimum details that cannot be sewn at this scale under current rules.
