# StitchAI 13.2.2 multicolor qualification

Engineering checkpoint from 718a3b4, based on GitHub 590e0db. Studio and the generic profile retain strict trim rejection. No new production profile is approved. No Windows machine, embroidery controller or sew-out was available for testing.

## Results on the fixed 18 slots

Sixteen drawings were available. Original files, hashes, settings and native outputs matched the recovery run. Four-color and Version 6 remain unavailable. No substitutions or held-out runs. The nine existing strict files matched byte for byte, including after the two profile checks. Count these nine once. The five extra designs remain controller import experiments.

|Path|Native|Strict default|Extra experimental designs|DST records|Stitches|Jumps|Color changes|END|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|Generic|14|9|0|2112|1755|348|0|9|
|Brother PR1050X, count 5|14|9|5|4520|3506|991|9|14|
|Melco SUMMIT, count 4|14|9|5|4493|3506|964|9|14|

All successful streams matched the independent StitchAI decoder and pyembroidery 1.5.1 with inferred trim clipping disabled. Every stitch passed the full raw-pixel segment check in an integer frame. No invalid movements, hoop violations or protected-hole crossings were detected. The raw comparisons check the files, not controller firmware. Tests used centered 100 × 100 mm bounds without extra margin. Recheck any physical hoop and its usable field. Files use no underlay or compensation. The 12 and 15 strict export goals remain unmet.

|Design|Strict result and first obstacle|Original cuts → experimental cuts|Stitch records|Brother / Melco records|Minimum modeled region coverage|
|---|---|---:|---:|---:|---:|
|Monogram|Required trim|1 → 1|287|430 / 429|97.161%|
|Ribbon|Required trims|2 → 2|258|304 / 302|98.333%|
|Blossom|Required trims|5 → 5|388|541 / 536|97.532%|
|Fish|Quantized geometry and required trims|29 → 13|334|489 / 476|95.933%|
|Toran|Required trims, also infeasible grid|6 → 6|484|644 / 638|95.102%|

The five new files per profile encode 27 intended cuts across nine color transitions and 18 same-color transfers. The additional 27 Brother jumps relative to SUMMIT follow from the respective thresholds. All cut indices, transfer ranges, thread charts, coordinates, record maps and actual movement diagrams are in the respective profile folders. Band coverage uses the intersection of the source and the union of 0.4 mm flat-ended strips around decoded original stitches, divided by source area. Running outlines have no fill score. This does not measure physical thread coverage.

The retained strict cases are panel, rule, rib, disc, peak, capital, counter, bracket and leaf. Disc has known floating-point boundary discrepancies, resolved by checking the integer pixel grid as in DST_ACCURACY_METRICS.md. The default run took 30.12 s summed over 16 jobs, compared with 26.81 s for the recovery baseline. Additional profile compilation and replan times totaled 11.25 s and 9.70 s respectively, excluding secondary reader checks. These are individual Linux observations under concurrent test load. The second profile benefited from cached STAI verification. No speed comparison is implied.

## Why the profile matters

A logical TRIM requires a cut at a specific native position. A DST JUMP moves the frame without needle penetration. A stationary COLOR_CHANGE advances the thread block and carries no RGB data. Neither is a generic standalone trim opcode. A machine may automatically cut depending on its settings. An operator cut requires separately verified intervention and has no place in an unattended qualification count.

- [Brother PR1050X jump-code settings](https://support.brother.com/g/b/faqend.aspx?c=ca&faqid=faqh00100561_000&lang=en&pfs=1&prod=hf_pr1050xeus) document a selectable count of 1 through 8 and the risk of missed or extra cuts. The experiment requires trimming on and count 5, different from the factory count. Follow [Brother's color guidance](https://support.brother.com/g/b/faqend.aspx?c=us&faqid=faqh00100206_001&lang=en&pfs=1&prod=hf_pr1050xeus) to assign physical spools from the thread chart.
- [Melco SUMMIT manual, Ties and Trims](https://www.melco-service.com/docs/summit/summit-en.pdf#page=137) describes conversion of consecutive jumps at or above the chosen count. Turn on Convert Jumps to Trim, select 4 if available, disable Optimize Ties and reload the file. Stop if the exact settings are unavailable. This count is an engineering choice, not a stated factory default.

Only the dedicated experimental CLI selects these profiles. The compiler counts the following transfer records inside each maximal run. It prefixes travel with bounded needle-up steps returning exactly to the original cut site. It rejects a run if it cannot represent that return, if ordinary travel would accidentally reach the threshold, or if decoded cut positions, operations, physical bounds or thread changes disagree. Ordinary Studio output never enters this path. The reader recognizes raw commands independently of the controller hypothesis. Before running machinery, verify that the target import preserves every feed displacement, interprets the cut before travel, does not collapse short jump loops, and does not insert redundant cuts at color changes. Otherwise reject the import. No claim of universal support, physical tie security or release readiness.

## Geometric changes

The earlier contour-6 engine version 0.11.0 missed the newer shared-position grid and decoded-travel audit lists. Both now apply. The controller grid search can cross recorded cut boundaries while preserving command identity. Existing diagnostics cannot return encoder coordinates. A separate, explicitly enabled replan may change top-stitch directions and texture. Its output STAI is supplied for review. Source polygons, colors, region identities and the input STAI are preserved.

- Monogram's narrow satin band measured only 94.35% on the decoded grid. The separate variant uses lengthwise fill and passed at 97.16%. Ribbon and blossom keep their native plans.
- Fish and toran originally failed at commands 9 and 402. For small monotone lobes, a bounded dynamic program selects ordered chords from paired boundary samples, quantizes subdivisions and tests containment, spacing, density, overflow and coverage. These variable rows have nominal 0.4 mm pitch, rail progression of 0.3–0.5 mm and a 0.28 mm minimum segment separation. Total modeled row length times pitch must fall within 95–110% of the region area. Fish's smallest separation was about 0.289 mm. These experimental density choices require physical evaluation.
- On fish the tiny eroded lobe must be fully covered in a connected band reaching the main core. Every scan interval must remain valid and both geometric sections independently meet 95%. The counter remains open. Grid units remove artificial floating seam gaps. Full replay preserved color order and reduced exposed cuts by changing the route. Toran retains six cuts and has only a 0.102 percentage point coverage margin. Inspect its three dots and their differing fill directions closely.
- Vine has a 0.25 mm square counter. Both branching axes created six cells. One axis produced two 0.25 mm square cells that cannot individually accommodate a 0.5 mm stitch. Other lobes had unfillable intervals, overflow or narrow corridors. No complete supported rail or fill partition was found. This is a planner limitation, not proof the entire shape is impossible.
- Buta retains a detached 0.2927 mm square. Even its diagonal is only 0.4139 mm. A 0.5 mm minimum contained stitch is impossible at this size. Both profiles reject the complete design. No artwork revision, resizing, edit or deletion was made.

## Reproduction and evidence

Python 3.12.16 passed 607 tests with three private-input skips and one dependency deprecation warning. Frontend type checking, linting, 61 tests and production build passed. The isolated Linux Studio smoke test uploaded and approved a generated rectangle, checked native data and previews, recompiled the downloaded DST, decoded 448 records, restarted Studio, verified 14 persisted files and completed two shutdowns. Windows remains outstanding. See WINDOWS_VERIFY_1322.md.

With the engine installed, use a fresh output directory and actual verified hoop constraints. This command is a digital comparison example only.

```powershell
python -m stitchai_engine.controller_cli --stai .\design.stai --profile brother-pr1050x-j5 --width 100 --height 100 --margin 0 --allow-replan --output .\new-import-test
```

The other exact identifier is melco-summit-j4. Omit --allow-replan to forbid replacement paths. To repeat qualification, run scripts/dst1321.py once per locked development ID in separate processes with --recovery, first from 718a3b4 and then from this source. Supply the manifest path, case ID and destination root before the flag. Run scripts/qualify_controllers.py with the former job root, new job root and a fresh comparison directory. Include the repository, engine source, shared schema source, services/api and scripts on PYTHONPATH. Install the optional MIT-licensed pyembroidery 1.5.1 only in the benchmark environment. No external engine code is shipped. Keep botanical approval data private. The exact-hash comparison remains in scripts/compare_botanicals.py.
