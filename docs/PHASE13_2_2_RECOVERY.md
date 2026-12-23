# Phase 13.2.2 • Local digitizing recovery

Started from 8c71eff on main in D:/Stich. The 18 input digests and prior job outcomes matched the 13.2.1 repeat. All output paths are under outputs/phase13.2.2. The original manifests remain unchanged. The standalone worker enables recovery after normal planning. Direct legacy callers retain the historical path unless they pass recovery=True. The comparison uses the same source bytes and settings with the new worker option. No change to hosted defaults, the encoder, trim semantics or independent decoding.

## A • First blockers at baseline

|First failure|Jobs|Count|
|---|---|---:|
|No suitable strategy, often with additional failures|vine, four-color, version6|3|
|Incomplete satin and fill|fish|1|
|Tatami review|peak, buta, toran|3|
|Grid geometry, with additional mandatory trims|monogram, blossom|2|
|Required trim|leaf, ribbon|2|

No first failures from segmentation, reconstruction, compensation, underlay or an engine crash. Nine of these eleven have two or more thread colors. sequencing.transition mandates a trim on color change. machine_export.normalize rejects every logical trim for the ordinary profile. Thus the fixed colors and trim rules cap strict single-file success at 9/18. Changing thread assignments, dropping trims or counting experimental files would invalidate this comparison.

The new row search uses four possible origins per principal axis, unchanged 0.4 mm pitch, full-source intersection, inward chords on the 0.1 mm grid and fresh independent interval and coverage checks. It rejects a proposal on any lost interval. It retains earlier successful files, respects deliberate settings and trials only uncompensated automatic top layers without underlay on unchanged, unmerged sources. It scores full coverage, boundary overflow, density and travel. Single-region replacements must also compile, decode, cover at least 97.47% in the thread model and pass exact segment tests.

Cycle A returned 13 supported native designs and nine strict outputs. Peak and leaf now export. Toran reached native support with required trims. Four-color reached 10 supported regions, Version 6 reached five. One direct Version 6 trial took 186.17 s, including 139.24 s in rendering. That exceeds the local watchdog. Direct process timings include no worker supervision.

Concepts reviewed include [Ink/Stitch automatic routing, rungs and column splitting](https://inkstitch.org/docs/satin-tools/) and [Wilcom long satin splitting](https://docs.wilcom.com/embroiderystudio/26/en/OnlineHelp/Quality/quality/Optimizing_long_satin_stitches.htm). This implementation uses existing project dependencies Shapely/GEOS and NumPy under the existing license review. No external digitizer code, new library or learned model was introduced.

## B • Branch and rail recovery

A sweep joins neighboring slabs only on one-to-one interval links. Forks, joins and counters define separate cells. The source must equal their disjoint union. Slender chains trial grid-safe rails or an ordered midpoint centerline with local width checks. Junctions receive full fill if a column is unsuitable. Each cell must meet coverage and full containment, carry the original color and region, and own each path exactly once. Sequencing reconstructs the cells and confines machine guards to them. Six focused tests passed including a fork with satin arms, counter topology, variable-width rails, subminimum rejection and tampered ownership.

Cycle B repeated both botanical jobs, monogram, vine, fish and toran. All six native hashes matched A. The new decomposition works on controlled branches but could not rescue these real narrow junctions. Version 6 completed in 30.89 seconds on retry. The long rendering delay did not repeat.

## C • Fill partition and evidence

The continuation uses the source at GitHub 590e0db (commit caption “13.3.2 half work done”). The phase identifier in the task and code is 13.2.2. The separate local source snapshot is e07e54b. The preceding A and B owner results are historical. Only the 16 public-to-this-checkout development drawings were available for a fresh comparison.

A two-core inward offset at half a row pitch can indicate a small terminal feature. If the smaller core is below one pitch squared, trial two principal cuts through its centroid. Each piece must have a single core, preserve the exact partition and support complete clipped rows. Require full tiny-core and seam coverage, valid whole segments inside the assigned cell and at least 95% coverage per cell and overall. Pitch remains 0.4 mm within each section. The new join permits separation from 0.36 to 0.4 mm with overlap bounded by 0.5% of the region. This is an engineering bound pending sew-out. Two large lobes connected by an unfillable neck still fail.

Fish now has four supported regions. The body retains its counter and reaches 99.21% native band coverage with 0.37 mm between neighboring section rows. This does not establish decoded or physical coverage.

## D • Sequencing and strict export

The new contour-6 search ranks endpoint visibility inside reversible fill runs. It tests both directions against the preceding exit. Full replay checks the commands, constraints, travel and mandatory cuts. Only automatic, trim-blocked multicolor jobs with at most eight regions and 3,000 commands enter this search. At most 48 additional scan trials may propose unchanged-pitch, grid-aligned fills. Each replacement needs at least 97.47% modeled coverage and the area-weighted loss among replacements cannot exceed one percentage point. Preserve color order and reject extra cuts. A geometry-only grid check cannot produce machine coordinates or override the final compiler. No hosted default, thread policy or encoder changed.

|Design|13.2.1|Partial|Current|Current outcome|
|---|---|---|---|---|
|panel|DST|DST|DST|232 stitches, 100% modeled fill|
|rule|DST|DST|DST|18 stitches, outline|
|rib|DST|DST|DST|73 stitches, 98.67%|
|disc|DST|DST|DST|279 stitches, 99.41%|
|peak|Review|DST|DST|216 stitches, 98.78%|
|capital|DST|DST|DST|200 stitches, 97.47%|
|counter|DST|DST|DST|294 stitches, 98.95%|
|monogram|Native|Native|Native|Grid feasible, 7 trims reduced to 1. Jump distance increased from 196.4 to 238.8 mm|
|bracket|DST|DST|DST|227 stitches, 100%|
|leaf|Native|DST|DST|216 stitches, 98.21%|
|ribbon|Native|Native|Native|2 mandatory trims. Retained original order because the shorter candidate changed the color sequence|
|vine|Unsupported|Unsupported|Unsupported|3 of 4 supported. Ambiguous narrow region has no valid decomposition|
|buta|Review|Review|Review|1 of 2 supported. A detached component is narrower than one pitch and below minimum stitch length|
|blossom|Native|Native|Native|Grid feasible, 7 trims reduced to 5. Jump distance fell from 498.0 to 403.1 mm|
|fish|Unsupported|Review|Native|Grid infeasible at command 9, 29 trims|
|toran|Review|Native|Native|22 trims reduced to 6 from partial. Jump distance rose from 427.3 to 460.8 mm. Diagnostic grid failed at command 402|
|four-color|Unsupported|Unsupported per B|Unavailable|Historical 5 of 36 supported initially, then 10. Private PNG missing here|
|version6|Unsupported|Unsupported per B|Unavailable|Historical 2 of 69 supported initially, then 5. Private PNG missing here|

“Native” means a supported STAI with strict DST rejected. The nine eligible outputs independently decoded to 1,755 stitches. All seven legacy DSTs and both partial gains retained exact bytes. Reconstruction IoU was 1.0 on all 16 drawings. Zero invalid movements, protected-hole violations, hoop violations or full-segment misses on the integer source grid. The disc retained 50 binary floating-point boundary discrepancies per [the metric definition](DST_ACCURACY_METRICS.md). No buffer was added. The provisional 0.4 mm flat strip model applies to decoded top stitches. It cannot predict fabric results.

Fresh runs from 8c71eff and the continuation measured 11 to 14 native designs and 7 to 9 strict outputs across 16 available inputs. Processing time summed to 18.27 and 31.64 seconds on Linux with other tests running. Maximum observed end-of-process RSS was 89.74 and 91.86 MiB respectively. Peak working set was unavailable. A fresh repeat matched all 16 STAI files, nine DSTs and technical previews. Elapsed times vary.

The fixed cohort has 9 confirmed exports of 18 slots. Neither 12 nor 15 is met. Of the seven observed rejections, five are native plans with required trims, one is unsupported and one requires review. Two approved inputs were unavailable. Their 105 regions have no fresh result. No held-out run, substitute artwork, new commercial reference, trained model, physical test or Windows release. The reported Windows WORKER INTERRUPTED incident stays open. A verified machine profile for trim handling and actual machine trials are necessary before reconsidering export policy.

## Reproduction

Run scripts/dst1321.py once per development manifest ID in a fresh process with the manifest path, ID and a new destination. Use the baseline checkout without flags and the continuation with --recovery. With the repository, scripts, services/api and engine source on PYTHONPATH, run scripts/recovery_report1322.py with both directories and a new report directory. It compares the locked 16 drawings. The sample and diagnostic folders remain separate.

For private inputs, scripts/collect_botanicals.py accepts the local tree and writes only the two hash-matched PNGs. scripts/compare_botanicals.py accepts that ZIP and a new folder. Run it with the private Studio runtime. It compares recovery off and on at 90 mm, records each region, and writes no DST or approval. This direct comparison is separate from the original approval-manifest benchmark and from the supervised Studio smoke test.
