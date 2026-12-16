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
