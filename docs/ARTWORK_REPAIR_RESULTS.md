# Repairs after the reserved run: results

2026-12-25. The reserved run showed three groups of faults: the wrong cloth color, parts missing because they are as bright as the cloth, and two crashes. The owner allowed one limited repair round for these. This report compares all 30 pictures before and after it. Rules and limits are in [COMPLEX_ARTWORK_PROTOCOL.md](COMPLEX_ARTWORK_PROTOCOL.md). **Nothing was sewn.**

**These are development results.** All 30 pictures were known during the repairs. The figures say nothing about new artwork. For that, the reserved run in [RESERVED_ARTWORK_RESULTS.md](RESERVED_ARTWORK_RESULTS.md) stays the only evidence.

## The result in short

| 100 mm, as drawn | Before | Now |
|---|---|---|
| Converted, first 20 | 18 | 18 |
| Converted, the ten | 8 | 8 |
| With experimental files, first 20 | 14 | 13 |
| With experimental files, the ten | 4 | 6 |

* **Gained files:** r04, r07. **Lost files:** columbine. So the number of designs with files hardly moves. The gain lies in what the designs show.
* **Missing parts are sewn now.** r04 goes from 17.6 % missing to 1.6 %, r07 from 16.0 % to 0.4 %. Both columns use the new, stricter measure.
* **r10 no longer sews its red velvet.** By the new measure, 27.7 % of its old thread lay on bare cloth. Now it is 0.0 %.
* **Both crashes are gone.** r10 converts at 150 mm with three files. At 50 mm it converts too, but takes 382 s and has no file. The limit is 180 s, so the service would stop it.
* 11 of the 30 designs did not change at all. 4 are still refused for too many shapes.
* All 52 files of this round were decoded by two independent readers with equal results (52 of 52), with 0 invalid movements, hoop violations or shape violations.

## What was changed

1. **Color of its own.** An area as bright as the cloth counts as drawn when its hue differs clearly. Soft edges and narrow gaps do not count.
2. **Edge of a photo.** A border color that covers less than 3% of the picture is not taken for cloth. A strip on some sides is left out, named, and needs approval. A line around most of the picture is read as a drawn frame and sewn.
3. **Named cloth.** A person can name the color of the cloth, and of a wall or table beside it, in the API and the web Studio. When the cloth color is doubtful, a note names the other likely color.
4. **Two crashes.** A cut that its own overlap heals no longer repeats forever. A crumb of up to 0.05 mm² that splits off at storage precision is dropped, and a larger part still stops the design.
5. **The measure.** It follows rules 1 to 3 and is now called `source-pixels-5`. No limit changed. The old reports keep their old values.

## Every picture, 100 mm as drawn

| Design | Missing, old measure | Missing, old design by the new measure | Missing now | Extra, old design by the new measure | Extra now | Wrong color now | Files before | Files now | Design |
|---|---|---|---|---|---|---|---|---|---|
| boteh | 0.4 % | 0.6 % | 0.5 % | 0.1 % | 0.1 % | 0.0 % | 3 | 3 | 154 → 160 objects |
| columbine | 1.0 % | 1.3 % | 1.1 % | 0.1 % | 0.1 % | 0.6 % | 2 | no | 402 → 399 objects |
| tulip | 1.1 % | 1.3 % | 1.2 % | 0.0 % | 0.0 % | 1.0 % | 2 | 2 | 560 → 555 objects |
| bluebell | 0.1 % | 0.1 % | 0.1 % | 0.1 % | 0.1 % | 0.0 % | 3 | 3 | same design |
| crown | – | – | – | – | – | – | – | – | more than 600 objects: this picture has 999 separate shapes that are large enough to sew at this size |
| cipher | 0.8 % | 0.8 % | 0.8 % | 2.0 % | 2.0 % | 0.0 % | 3 | 3 | same design |
| peacock | 0.4 % | 0.7 % | 0.2 % | 0.0 % | 0.0 % | 0.1 % | 2 | 2 | 437 → 505 objects |
| elephant | 2.8 % | 2.8 % | 2.7 % | 0.0 % | 0.0 % | 0.2 % | no | no | 385 → 388 objects |
| towel | 1.1 % | 1.0 % | 1.1 % | 1.0 % | 1.0 % | 0.0 % | 2 | 2 | 507 → 541 objects |
| pencil | 2.0 % | 2.0 % | 2.0 % | 10.0 % | 10.0 % | 0.0 % | no | no | same design |
| cranes | 0.2 % | 0.2 % | 0.2 % | 0.0 % | 0.0 % | 0.0 % | 3 | 3 | same design |
| knotwork | 0.7 % | 1.3 % | 1.4 % | 0.0 % | 0.0 % | 0.4 % | 3 | 3 | 484 → 512 objects |
| silver | 2.5 % | 2.5 % | 2.5 % | 0.2 % | 0.2 % | 0.0 % | no | no | 565 → 587 objects |
| coral | 6.5 % | 6.5 % | 6.5 % | 0.0 % | 0.0 % | 0.0 % | no | no | 310 → 313 objects |
| spray | 1.4 % | 2.1 % | 1.5 % | 1.4 % | 1.4 % | 0.0 % | 2 | 1 | 401 → 402 objects |
| patchwork | – | – | – | – | – | – | – | – | more than 600 objects: this picture has 1571 separate shapes that are large enough to sew at this size |
| mandala | 2.0 % | 2.0 % | 2.0 % | 0.0 % | 0.0 % | 0.0 % | 3 | 3 | same design |
| initial-f | 0.0 % | 0.0 % | 0.0 % | 0.0 % | 0.0 % | 1.3 % | 2 | 2 | same design |
| initial-y | 0.2 % | 0.2 % | 0.2 % | 0.0 % | 0.0 % | 0.5 % | 2 | 2 | same design |
| celtic | 0.0 % | 0.0 % | 0.0 % | 0.0 % | 0.0 % | 0.5 % | 3 | 3 | same design |
| r01 | 3.5 % | 3.5 % | 3.5 % | 0.0 % | 0.0 % | 0.0 % | no | no | same design |
| r02 | – | – | – | – | – | – | – | – | more than 600 objects: this picture has 889 separate shapes that are large enough to sew at this size |
| r03 | 1.0 % | 1.0 % | 1.0 % | 0.0 % | 0.0 % | 0.2 % | 3 | 3 | 430 → 430 objects |
| r04 | 2.0 % | 17.6 % | 1.6 % | 1.9 % | 1.6 % | 0.2 % | no | 3 | 251 → 253 objects |
| r05 | 0.1 % | 0.2 % | 0.1 % | 0.0 % | 0.0 % | 0.1 % | 2 | 2 | 345 → 342 objects |
| r06 | 0.0 % | 0.0 % | 0.0 % | 0.0 % | 0.0 % | 0.0 % | 3 | 3 | same design |
| r07 | 0.8 % | 16.0 % | 0.4 % | 0.4 % | 0.4 % | 0.4 % | no | 3 | 675 → 607 objects |
| r08 | 2.3 % | 2.3 % | 2.3 % | 0.1 % | 0.1 % | 0.0 % | no | no | same design |
| r09 | – | – | – | – | – | – | – | – | more than 600 objects: this picture has 1057 separate shapes that are large enough to sew at this size |
| r10 | 0.0 % | 0.0 % | 0.7 % | 27.7 % | 0.0 % | 0.1 % | 3 | 3 | 594 → 415 objects |

A dash means that the design was not converted. "Extra" is thread on bare cloth.

## Against the targets

### The first 20

| Target | Before | Now | Wanted |
|---|---|---|---|
| Converted at all | 18 of 20 (90 %) | 18 of 20 (90 %) | 100 % |
| Converted within 180 s | 18 of 20 (90 %) | 16 of 20 (80 %) | 100 % |
| Complete native design | 18 of 20 (90 %) | 18 of 20 (90 %) | 95 % |
| At least one experimental DST | 14 of 20 (70 %) | 13 of 20 (65 %) | 90 % |
| – of these with every mark of the picture | 2 | 2 |  |
| – of these without tiny marks or pale parts, needs approval | 12 | 11 |  |
| Strict DST | 0 of 20 (0 %) | 0 of 20 (0 %) | – |
| Area with thread at least 98 % | 14 of 20 (70 %) | 14 of 20 (70 %) | all |
| Wrong color at most 2 % | 18 of 20 (90 %) | 18 of 20 (90 %) | all |
| Decorative openings kept | 409 of 425 (96 %) | 441 of 458 (96 %) | 95 % |
| Files with an invalid movement, hoop or shape violation | 0 | 0 | 0 |
| Files decoded by two independent readers with equal result | 35 of 35 (100 %) | 32 of 32 (100 %) | all |
| Median time | 79 s | 96 s | under 60 s |
| Longest time | 156 s | 195 s | 180 s |

### The ten that were reserved before

| Target | Before | Now | Wanted |
|---|---|---|---|
| Converted at all | 8 of 10 (80 %) | 8 of 10 (80 %) | 100 % |
| Converted within 180 s | 6 of 10 (60 %) | 4 of 10 (40 %) | 100 % |
| Complete native design | 6 of 10 (60 %) | 7 of 10 (70 %) | 95 % |
| At least one experimental DST | 4 of 10 (40 %) | 6 of 10 (60 %) | 90 % |
| – of these with every mark of the picture | 0 | 0 |  |
| – of these without tiny marks or pale parts, needs approval | 4 | 6 |  |
| Strict DST | 0 of 10 (0 %) | 0 of 10 (0 %) | – |
| Area with thread at least 98 % | 5 of 10 (50 %) | 6 of 10 (60 %) | all |
| Wrong color at most 2 % | 8 of 10 (80 %) | 8 of 10 (80 %) | all |
| Decorative openings kept | 62 of 63 (98 %) | 85 of 92 (92 %) | 95 % |
| Files with an invalid movement, hoop or shape violation | 0 | 0 | 0 |
| Files decoded by two independent readers with equal result | 11 of 11 (100 %) | 17 of 17 (100 %) | all |
| Median time | 115 s | 159 s | under 60 s |
| Longest time | 233 s | 256 s | 180 s |

* **Different measure.** The rows for area and wrong color use the old measure before and the stricter one now.
* **Openings of the ten.** No opening that was kept before is closed now. More parts count as drawn, so more openings inside them are measured at all: 92 instead of 63. Of the additional ones, r04 closes 2 of 2, r05 1 of 1, r07 2 of 6 and r10 1 of 20.
* **Times.** The first 20 ran mostly alone before. Now up to three designs ran at once beside other programs, so the new times are too high. r07 took 256 s that way and 180 s alone. The 11 unchanged designs used 14% more processor time than before, part of it for the new measure. The other designs were not timed alone, so it is open how many stay within the limit then. Above the limit of 180 s: tulip (195 s), peacock (181 s), r01 (240 s), r03 (246 s), r07 (256 s), r10 (199 s).

## r10 at other sizes, and named cloth colors

| Design | Time | Objects | Missing | Extra | Wrong color | Color shift | Stitches / cuts | Files | Largest open causes |
|---|---|---|---|---|---|---|---|---|---|
| peacock, 100 mm | no | – | – | – | – | – | – | – | more than 750 objects |
| r01, 100 mm | 254 s | 191 / 194 | 0.3 % | 0.0 % | 0.0 % | 0.1 % | 22980 / 189 | no | color too close to the ground: 2.2% of the picture hardly differs from the ground and is not sewn; object detail: 2 × penetration concentration advisory |
| r10, 50 mm | 382 s | 238 / 239 | 2.1 % | 0.0 % | 0.7 % | 8.9 % | 6752 / 228 | no | fine detail at edges: 9 mm² without thread; color too close to the ground: 0.4% of the picture hardly differs from the ground and is not sewn |
| r10, 150 mm | 224 s | 522 / 522 | 0.7 % | 0.0 % | 0.1 % | 5.0 % | 43063 / 513 | 3 experimental, 68 tiny marks left out, pale parts left as cloth, photo edge left out | color too close to the ground: 0.4% of the picture hardly differs from the ground and is not sewn |

* **r01** was read the wrong way round. Nothing in the picture says whether the birds or the gaps are cloth. With the gray named as cloth, the brown birds and the lattice are sewn. It is over the time limit, and 3 objects are not complete, so it gives no file.
* **peacock** with its yellow cloth and the gray wall named is refused, because the cloth weave breaks into too many shapes.

## What the eye sees

| Picture | Compared with the original |
|---|---|
| r04 | The green leaves are there. The fine stems are still broken. **The gold flower centers became olive.** They are so small that they never had a thread of their own. Before, they got gold only because the leaves were missing |
| r07 | Recognizable for the first time: red, purple and green parts are there. The dark red flowers on the right became almost black, and small gaps remain in the yellow |
| r10 | Gold embroidery on bare cloth, as in the photograph. Some small red flecks of brighter velvet are sewn |
| r05 | Most small holes inside the hexagons are closed |
| towel | The pale pink between the red stitches is there |
| columbine | The pale highlights of the petals are fuller |
| knotwork, peacock, tulip | About the same |

## What got worse

* **columbine lost its two files.** One pale thread of about 1 mm² differs by 15.7 from the picture, and the limit is 15. The thread existed before, but was too small to be measured. The limit was not changed for one picture.
* **spray lost one of its two files.** The check for brother-pr1050x-j8 refuses it now.
* **r04** has olive flower centers, see above.

## Checked against earlier work

* All 142 historical files of the older region path are identical.
* The 26 earlier object designs and the three private references keep exactly their stitches. Only the measurement files differ, because the measure has a new name.
* The whole test suite passes with 942 tests, 21 of them new. 52 are skipped, mostly because they need the hosted services. All 74 hosted tests pass on a private database and queue, and the 73 tests of the web Studio pass.

## What stays open

1. Small accents need a thread of their own, as the flower centers of r04.
2. More than 600 shapes: crown, patchwork, r02 and r09, and peacock with its cloth named.
3. Doubtful designs such as r02, where many colors are lost, are not named as such.
4. The time limit for the largest designs.
5. The local Studio has no field for the cloth color yet.
6. The other sizes were not run again, apart from r10 at 50 and 150 mm.

Any claim about new artwork needs a new, unseen set.

## Where everything is

| What | Where |
|---|---|
| Each run, with `row.json` | `evidence/complex/repair` |
| Old designs measured again | `evidence/complex/repair/old_designs_new_measure.json` |
| All tables | `python scripts/complex_summary.py RUN` |
