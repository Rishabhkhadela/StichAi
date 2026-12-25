# Scalable, semantic digitizing: results

2026-12-26. This is the work under the directive "Advanced Scalable Semantic Digitizing and Professional DST Quality". It started from `a4a09fe`. The benchmark ran at `8f7edef`. Later commits made the engine faster and let it read very crowded pictures. With the final engine, 30 of 30 complete documents are byte-identical, so the results stand for it as well. **Nothing was sewn, and nothing was pushed.**

**These are development results.** All 30 pictures were known during the work, the former reserved ten included. The figures say nothing about new artwork. The one independent result stays in [RESERVED_ARTWORK_RESULTS.md](RESERVED_ARTWORK_RESULTS.md).

## The result in short

| Target, 30 pictures at 100 mm | Before | Now | Wanted |  |
|---|---|---|---|---|
| Converted | 26 | 30 | 29 | reached |
| Complete native design, every sewable object | 25 | 30 | 28 | reached |
| Experimental DST without any answer | 19 | 22 | 27 | missed |
| – and with one confirmation by a person | – | 27 |  | not counted |
| Files with every mark of the picture | 2 | 2 | 15 | missed |
| At least 98 % of the drawn area with thread, second measure | – | 27 | all | missed |
| The same by the fixed measure | 20 | 27 | all | missed |
| At most 2 % in a wrong color | 26 | 30 | all | reached |
| Decorative openings kept | 526 of 550 | 593 of 660 (90%) | 95 % | missed |
| Median time, one design at a time | – | 55 s | under 60 s | reached |
| Longest time of the 30, alone | – | 155 s | 180 s | reached |
| Invalid movements, hoop or shape violations in files | 0 | 0 | 0 | reached |

* **All 30 pictures convert.** Crown, patchwork, r02 and r09 were refused before because of too many shapes.
* **22 of 30 give machine files without help.** Another 5 do so once a person confirms that pale parts are artwork: tulip, cipher, elephant, spray, r04. That confirmation is never given automatically, so these do not count as reached.
* **3 give no file:** pencil, silver, r01. The reasons are below.
* **Gained:** columbine, crown, coral, patchwork, r02, r08, r09. **Lost without a confirmation:** tulip, cipher, spray, r04.
* **Every mark at 100 mm stays far from the target.** 2,013 marks in 28 designs are smaller than one stitch at this size. They are listed, never dropped in silence. A larger design is the honest way to sew them.
* All 66 files of the run were decoded by two independent readers, 66 with equal results, 0 with a violation.

## Every picture

| Design | Kind | Objects before | Objects now | Marks left out | Threads | Missing, fixed measure | Missing, second measure | Extra | Wrong color | Files before | Files now |
|---|---|---|---|---|---|---|---|---|---|---|---|
| boteh | paisley or ornamental motif | 160 | 177 | 21 | 1 | 0.4 % | 0.3 % | 0.1 % | 0.0 % | J5 J8 Melco | J5 J8 Melco |
| columbine | floral or botanical artwork | 399 | 435 | 66 | 8 | 0.8 % | 0.7 % | 0.0 % | 0.6 % | – | J8 Melco |
| tulip | overlapping objects with narrow features | 555 | 751 | 118 | 9 | 0.4 % | 0.7 % | 16.8 % | 1.0 % | J8 Melco | after confirmation: J8 Melco |
| bluebell | floral or botanical artwork | 83 | 103 | 4 | 4 | 0.0 % | 0.2 % | 1.1 % | 0.0 % | J5 J8 Melco | J5 J8 Melco |
| crown | ornamental monogram | refused | 1225 | 73 | 12 | 0.6 % | 0.6 % | 0.0 % | 0.0 % | – | Melco |
| cipher | curved decorative lettering | 125 | 151 | 31 | 1 | 0.4 % | 1.2 % | 2.2 % | 0.0 % | J5 J8 Melco | after confirmation: J5 J8 Melco |
| peacock | photograph of existing embroidery | 505 | 600 | 73 | 7 | 0.0 % | 0.2 % | 0.4 % | 0.1 % | J8 Melco | J8 Melco |
| elephant | traditional Indian embroidery | 388 | 538 | 173 | 8 | 2.3 % | 1.0 % | 0.0 % | 0.2 % | – | after confirmation: J5 J8 Melco |
| towel | photograph of existing embroidery | 541 | 603 | 45 | 8 | 1.0 % | 1.2 % | 0.5 % | 0.0 % | J8 Melco | J8 Melco |
| pencil | hand-drawn sketch | 136 | 113 | 25 | 1 | 0.9 % | 2.2 % | 14.5 % | 0.0 % | – | – |
| cranes | bird, animal or detailed illustration | 130 | 133 | 2 | 1 | 0.2 % | 0.2 % | 0.0 % | 0.0 % | J5 J8 Melco | J5 J8 Melco |
| knotwork | multicolor geometric artwork | 512 | 628 | 64 | 7 | 1.3 % | 1.3 % | 0.0 % | 0.3 % | J5 J8 Melco | J8 Melco |
| silver | floral or botanical artwork | 587 | 443 | 135 | 1 | 2.5 % | 2.8 % | 0.0 % | 0.1 % | – | – |
| coral | overlapping objects with narrow features | 313 | 1996 | 190 | 3 | 0.4 % | – | 0.0 % | 0.0 % | – | J5 J8 Melco |
| spray | low-resolution or antialiased artwork | 402 | 441 | 56 | 7 | 0.5 % | 1.8 % | 11.8 % | 0.0 % | Melco | after confirmation: J8 Melco |
| patchwork | traditional Indian embroidery | refused | 1860 | 191 | 9 | 0.6 % | 0.5 % | 0.5 % | 0.7 % | – | J5 J8 Melco |
| mandala | mandala or lattice | 48 | 48 | 67 | 1 | 2.0 % | – | 0.0 % | 0.0 % | J5 J8 Melco | J5 J8 Melco |
| initial-f | ornamental monogram | 119 | 119 | 0 | 5 | 0.0 % | – | 0.0 % | 1.3 % | J8 Melco | J8 Melco |
| initial-y | curved decorative lettering | 267 | 286 | 16 | 3 | 0.2 % | 0.2 % | 0.0 % | 0.6 % | J8 Melco | J8 Melco |
| celtic | mandala or lattice | 52 | 52 | 0 | 2 | 0.0 % | – | 0.0 % | 0.5 % | J5 J8 Melco | J5 J8 Melco |
| r01 | overlapping objects with narrow features | 608 | 631 | 230 | 1 | 3.1 % | 2.5 % | 0.0 % | 0.0 % | – | – |
| r02 | mandala or lattice | refused | 1225 | 60 | 8 | 1.1 % | 1.1 % | 0.3 % | 0.0 % | – | J8 Melco |
| r03 | photograph of existing embroidery | 430 | 584 | 80 | 12 | 0.8 % | 0.6 % | 0.0 % | 0.1 % | J5 J8 Melco | J8 Melco |
| r04 | floral or botanical artwork | 253 | 111 | 35 | 6 | 0.2 % | 0.8 % | 13.4 % | 0.0 % | J5 J8 Melco | after confirmation: J5 J8 Melco |
| r05 | multicolor geometric artwork | 342 | 379 | 17 | 8 | 0.1 % | 0.1 % | 0.1 % | 0.1 % | J8 Melco | J8 Melco |
| r06 | curved decorative lettering | 15 | 15 | 1 | 1 | 0.0 % | – | 0.0 % | 0.0 % | J5 J8 Melco | J5 J8 Melco |
| r07 | paisley or ornamental motif | 607 | 858 | 52 | 8 | 0.4 % | 0.2 % | 0.8 % | 0.4 % | J5 J8 Melco | J8 Melco |
| r08 | hand-drawn sketch | 207 | 180 | 40 | 1 | 0.6 % | 0.9 % | 1.4 % | 0.0 % | – | J5 J8 Melco |
| r09 | ornamental monogram | refused | 1397 | 91 | 10 | 0.5 % | 0.5 % | 0.0 % | 0.0 % | – | J8 Melco |
| r10 | traditional Indian embroidery | 415 | 488 | 57 | 6 | 0.4 % | 0.6 % | 0.0 % | 0.1 % | J5 J8 Melco | J5 J8 Melco |

"Refused" means more shapes than the limit allowed then. "Files" are experimental machine profiles. Strict DST stays blocked for all of them, because every design needs cuts.

### Without files

| Design | Why |
|---|---|
| pencil | 14.5% thread on bare ground, mostly lines of low contrast |
| silver | 35 mm² without thread; 19 mm² without thread; 17 mm² without thread |
| r01 | 37 mm² without thread; 27 mm² without thread; 1 marks not recognized; 0.3% of the picture hardly differs from the ground and is not sewn |

### How large every design would have to be

A mark is left out when one stitch is longer or thicker than the mark. The width at which each one fits is known. At 100 mm only two designs can hold every mark, so the target of 15 cannot be reached at this size without inventing larger marks. Each width is that of the whole design.

| Design | Marks left out at 100 mm | Half of them fit at | 80 % fit at | All fit at |
|---|---|---|---|---|
| boteh | 21 | 154 mm | 192 mm | 349 mm |
| columbine | 66 | 198 mm | 277 mm | 828 mm |
| tulip | 118 | 366 mm | 613 mm | 774 mm |
| bluebell | 4 | 205 mm | 241 mm | 241 mm |
| crown | 73 | 402 mm | 672 mm | 830 mm |
| cipher | 31 | 266 mm | 266 mm | 337 mm |
| peacock | 73 | 315 mm | 490 mm | 777 mm |
| elephant | 173 | 181 mm | 318 mm | 1010 mm |
| towel | 45 | 215 mm | 384 mm | 710 mm |
| pencil | 25 | 132 mm | 226 mm | 670 mm |
| cranes | 2 | 138 mm | 138 mm | 138 mm |
| knotwork | 64 | 263 mm | 526 mm | 787 mm |
| silver | 135 | 207 mm | 304 mm | 641 mm |
| coral | 190 | 215 mm | 230 mm | 817 mm |
| spray | 56 | 186 mm | 301 mm | 533 mm |
| patchwork | 191 | 175 mm | 512 mm | 921 mm |
| mandala | 67 | 395 mm | 496 mm | 997 mm |
| initial-f | 0 | – | – | – |
| initial-y | 16 | 171 mm | 196 mm | 283 mm |
| celtic | 0 | – | – | – |
| r01 | 230 | 232 mm | 274 mm | 747 mm |
| r02 | 60 | 233 mm | 298 mm | 496 mm |
| r03 | 80 | 215 mm | 564 mm | 1276 mm |
| r04 | 35 | 186 mm | 509 mm | 827 mm |
| r05 | 17 | 230 mm | 461 mm | 965 mm |
| r06 | 1 | 433 mm | 433 mm | 433 mm |
| r07 | 52 | 225 mm | 521 mm | 793 mm |
| r08 | 40 | 147 mm | 168 mm | 274 mm |
| r09 | 91 | 339 mm | 599 mm | 838 mm |
| r10 | 57 | 183 mm | 456 mm | 1024 mm |

The largest values belong to specks of a few hundredths of a square millimeter. Many of them are dust or grain, and a person can discard them. The review images in `marks_left_out` show each one. Nothing is enlarged or dropped without approval.

### Openings

593 of 660 openings stay open, 90%. The target was 95 %. Three pictures cause nearly all of the difference:

* **patchwork**: 38 of 74. This is a real fault. In the triangles, dark cloth between the small flowers is sewn in dark red. The dark cloth and the shaded red thread are almost one color there. The picture was refused before, so it had no openings to compare. Look at it before sewing.
* **boteh**: 5 of 16, as before. The 11 spots are worn paint inside the shapes, not openings of the ornament. The fixed count cannot tell them apart.
* **tulip**: 11 small diamonds of cream paint. The old version left them bare. Now they are sewn in cream, which is right. The fixed count compares only with the paper color and still calls them openings.
* **r08**: one softly shaded spot under a flower is sewn now.

### What got worse, and what did not come back

* **4 designs with files before now wait for a confirmation or have none:** tulip, cipher, spray, r04. Their pale parts used to be left out in silence. Now they are sewn, and the fixed measure cannot see them. The limits did not change.
* **Single files lost:** knotwork (J5); r03 (J5); r07 (J5). The cause is a small thread that lies far apart. A Brother machine can only tell a cut from a move up to 36 mm (J5) or 73 mm (J8). Sewing such a thread in two visits would help, but it needs another thread change, so it stays open.
* **crown** has only the Melco file. After one thread change the way is longer than the Brother files allow.
* **r01 and peacock:** naming the cloth color by hand is possible. For r01 it gives the right birds, but still no file. Its plaid stripes are one pixel wide, and their mixed color fits no thread. For peacock it makes things worse, and the automatic reading is better.
* **peacock's teal bands** are still read as black.

## What was built

| Part | What it does |
|---|---|
| Large designs | 2,000 objects instead of 600. Neighbors come from a spatial index. Plans, routes and contacts are kept while the order is searched. The search is bounded, and each step can be cancelled |
| Crowded pictures | Tracing has a fixed budget of pixels, so thin shapes fell apart in large designs and were counted several times. A picture with more than 1,600 shapes is now read again from up to two million pixels. The tracing budget did not change |
| Dots of one color | A color of round dots alone was taken for a line drawing. A dot has no middle line, so many vanished. Now they stay |
| Document | Shared form: repeated geometry and plans are stored once. A third of the size, the same content after reading. Old files stay readable. The 32 MB limit did not change |
| Pale parts | A second measure, `source-semantic-1`, sees pale parts with a clear edge. `source-pixels-5` keeps its definition and is always reported. If only the fixed one fails, the design waits for a person |
| Uneven paper | The ground tone follows the light across the whole sheet. Before, a pale flower could pass for paper, as in tulip |
| Shadow, wear, blur | A gray shadow, a worn spot and the blurred rim of thin lines no longer get a thread of their own |
| Small colors | Areas with a color of their own keep a thread, up to four more. The flower centers of r04 are gold again |
| Memory | Color planes and stitch pairs are looked at in blocks. The largest needs fell by up to half |
| Dots | A dot that one stitch covers is sewn as three passes of that stitch. Smaller ones are listed |
| Marking | In both Studios a person names the cloth and the surroundings, and marks areas as artwork or cloth. A file with proposed areas can be loaded and corrected |
| Direction | `source-direction-1` compares the rows with the thread seen in a photograph, shows both as a map and offers to turn a fill. Nothing turns without an answer |
| First stitch | A thread order that starts more than 36 mm away is searched again. Before, that blocked all files of peacock |

## What counts as artwork

Two readers labeled 40 points in each of 12 difficult pictures. They saw only the picture and numbered rings, no result and no name of a method. Both are AI agents that worked apart from each other, not people. They agreed on 457 of 480 points, and only points with the same label count. Half of the points lie anywhere, half where the methods disagree. Each counts by the share of the picture that it stands for.

| Method | Precision | Recall | Overlap (IoU) | Points right |
|---|---|---|---|---|
| Engine before | 0.86 | 0.70 | 0.66 | 0.81 |
| Engine now | 0.86 | 0.78 | 0.73 | 0.84 |
| BiRefNet | 0.95 | 0.83 | 0.79 | 0.91 |
| SAM 2 | 0.76 | 0.34 | 0.31 | 0.69 |

The averages use the 11 pictures for which every method has a result. Overlap for each picture:

| Picture | Engine before | Engine now | BiRefNet | SAM 2 |
|---|---|---|---|---|
| tulip | 0.64 | 0.95 | 1.00 | 0.56 |
| peacock | 0.45 | 0.47 | 0.60 | 0.25 |
| elephant | 0.94 | 0.94 | 0.97 | 0.40 |
| pencil | 0.41 | 0.53 | 0.65 | 0.14 |
| columbine | 1.00 | 1.00 | 0.90 | 0.36 |
| towel | 0.81 | 0.81 | 0.73 | 0.39 |
| spray | 0.55 | 0.68 | 0.91 | 0.17 |
| r01 | 0.00 | 0.00 | 0.40 | 0.20 |
| r02 | – | 0.94 | 0.37 | 0.77 |
| r04 | 0.44 | 0.72 | 0.61 | 0.24 |
| r07 | 1.00 | 0.98 | 0.95 | 0.39 |
| r10 | 1.00 | 1.00 | 0.93 | 0.35 |

The engine improved from 0.66 to 0.73. Its two weak spots are clear: r01, where it takes the birds for cloth, and peacock, where it sews part of the cloth. An owner's check of the labels is still useful. The sheets lie in the evidence.

## Is optional AI worth it?

Tested on this computer, without a graphics card: BiRefNet (MIT) and SAM 2 hiera-tiny (Apache 2.0). No picture left the computer. BiRefNet took 22 to 140 s for a picture, SAM 2 42 to 92 s, both beside other work, with a peak of 6.2 GB. With the default settings of the runtime it was about 12 GB, more than this computer can spare.

* **SAM 2** finds only a part of the artwork. It was dropped.
* **BiRefNet** is better than the engine on average, but not everywhere. It wins on r01, peacock, spray and pencil, and loses on r02, r04, towel, columbine and r10.

So its mask was not used as the answer, but as proposed areas, as a person would mark them. Then six pictures were converted again:

| Picture | Overlap, engine now | Overlap with proposals | Files, engine now | Files with proposals |
|---|---|---|---|---|
| peacock | 0.47 | 0.60 | 2 | 2 |
| pencil | 0.53 | 0.53 | 0 | 0 |
| r01 | 0.00 | 0.25 | 0 | 0 |
| spray | 0.68 | 0.91 | 2 | 1 |
| towel | 0.81 | 0.73 | 2 | 2 |
| tulip | 0.95 | 1.00 | 2 | 1 |

The reading came closer to the labels in 4 of 6 pictures (peacock, r01, spray, tulip), on average from 0.57 to 0.67. **It gave no additional file.** Fewer files: spray, tulip. Further from the labels: towel.

**Decision:** no model becomes a part of the engine, and none is needed. `scripts/foreground_study.py areas` writes the proposals into a file. Both Studios can load it, and a person accepts or removes each area. `notebooks/FOREGROUND_T4.ipynb` does the same on a free graphics card. That notebook has **not** been run on a T4 yet.

## Time and memory

Measured one design at a time with nothing else of this work running. The computer itself is not always equally fast. The column "corrected" divides both times by a fixed test load measured before and after each run. "Before" is `a4a09fe`, measured again under the same conditions.

| Design@mm | Before | Now | Processor | Change, corrected for the load | Peak MB | Objects | Stitches | File MB | Writing it | Checking it |
|---|---|---|---|---|---|---|---|---|---|---|
| cipher@100 | – | 25 s | 24 s | – | 201 | 182 | 14124 | 6.0 | 0.1 s | 1.3 s |
| celtic@100 | – | 28 s | 27 s | – | 430 | 52 | 21397 | 7.1 | 0.1 s | 1.3 s |
| bluebell@100 | – | 28 s | 28 s | – | 314 | 107 | 8783 | 3.7 | 0.1 s | 0.8 s |
| r01@100 | 128 s | 28 s | 28 s | -77% | 298 | 861 | 9644 | 8.3 | 0.2 s | 1.9 s |
| boteh@100 | – | 33 s | 33 s | – | 449 | 198 | 11590 | 5.0 | 0.1 s | 1.0 s |
| r06@100 | – | 39 s | 39 s | – | 349 | 16 | 11133 | 3.9 | 0.1 s | 0.8 s |
| r08@100 | – | 44 s | 44 s | – | 390 | 220 | 27895 | 10.6 | 0.2 s | 2.2 s |
| spray@100 | – | 44 s | 44 s | – | 334 | 497 | 19073 | 9.8 | 0.2 s | 2.2 s |
| silver@100 | – | 46 s | 46 s | – | 348 | 578 | 18984 | 11.3 | 0.3 s | 2.6 s |
| initial-f@100 | – | 47 s | 47 s | – | 489 | 119 | 26387 | 9.6 | 0.2 s | 2.2 s |
| initial-y@100 | – | 53 s | 52 s | – | 500 | 302 | 26756 | 11.1 | 0.3 s | 2.4 s |
| pencil@100 | – | 53 s | 53 s | – | 557 | 138 | 8839 | 7.0 | 0.2 s | 2.9 s |
| r04@100 | – | 54 s | 54 s | – | 432 | 146 | 13480 | 8.4 | 0.2 s | 1.9 s |
| mandala@100 | – | 54 s | 54 s | – | 401 | 115 | 7875 | 7.8 | 0.2 s | 3.2 s |
| coral@100 | – | 55 s | 55 s | – | 452 | 2186 | 23416 | 21.6 | 0.6 s | 6.0 s |
| r03@100 | 116 s | 56 s | 56 s | -52% | 399 | 664 | 15319 | 10.8 | 0.3 s | 3.2 s |
| knotwork@100 | – | 59 s | 59 s | – | 417 | 692 | 24005 | 13.9 | 0.3 s | 3.4 s |
| columbine@100 | – | 59 s | 59 s | – | 493 | 501 | 29344 | 13.4 | 0.3 s | 3.2 s |
| elephant@100 | – | 65 s | 64 s | – | 491 | 711 | 16347 | 10.7 | 0.3 s | 3.1 s |
| towel@100 | – | 68 s | 68 s | – | 349 | 648 | 30049 | 16.6 | 0.4 s | 4.5 s |
| cranes@100 | – | 69 s | 69 s | – | 350 | 135 | 18186 | 8.2 | 0.2 s | 1.9 s |
| r05@100 | – | 72 s | 72 s | – | 592 | 396 | 34692 | 15.1 | 0.4 s | 3.9 s |
| r02@100 | – | 78 s | 78 s | – | 399 | 1285 | 39300 | 20.4 | 0.5 s | 5.7 s |
| r10@100 | 135 s | 79 s | 79 s | -41% | 486 | 545 | 23908 | 13.7 | 0.3 s | 3.7 s |
| tulip@100 | 134 s | 82 s | 82 s | -38% | 620 | 869 | 27629 | 16.0 | 0.4 s | 4.7 s |
| peacock@100 | 154 s | 100 s | 99 s | -33% | 653 | 673 | 39888 | 18.3 | 0.5 s | 5.2 s |
| r10@150 | 152 s | 102 s | 101 s | -33% | 514 | 638 | 43742 | 20.3 | 0.5 s | 5.2 s |
| crown@100 | – | 106 s | 106 s | – | 671 | 1298 | 32492 | 21.7 | 0.6 s | 6.5 s |
| r07@100 | 170 s | 111 s | 110 s | -34% | 606 | 910 | 56595 | 26.9 | 0.7 s | 7.3 s |
| stress-1500@192 | – | 111 s | 110 s | – | 634 | 1505 | 20445 | 19.6 | 0.5 s | 5.7 s |
| r09@100 | – | 125 s | 124 s | – | 558 | 1488 | 39469 | 25.5 | 0.7 s | 8.1 s |
| r10@50 | 273 s | 137 s | 136 s | -50% | 481 | 292 | 7075 | 6.8 | 0.2 s | 2.0 s |
| stress-2000@221 | – | 143 s | 142 s | – | 657 | 2021 | 27954 | 26.3 | 0.7 s | 7.7 s |
| patchwork@100 | – | 155 s | 154 s | – | 645 | 2051 | 49092 | 12.9 | 5.3 s | 12.8 s |

| Stage | Share of all time |
|---|---|
| reading artwork | 73% |
| sewing mark | 8% |
| joining line | 6% |
| comparing with source | 5% |
| joining column | 2% |
| sewing line | 2% |
| ordering threads | 2% |
| rejoining column | 1% |

* Median of all 30 designs at 100 mm: **55 s**. The target was under 60 s.
* Above 180 s, where the service stops a job: none. The limit was not raised.
* r10 at 50 mm took 273 s and now takes 137 s. The search for tiny dots no longer goes on where nothing comes close.
* The largest peak is 671 MB. A worker may use 768 MB. The final series first showed 783 MB for mandala, above that line. The search for stitches along a line now works in blocks, and mandala needs 401 MB.
* The timings are from commit `d630019`. 11 of them were measured again with the final engine: those that the directive names, and those that needed the most memory.
* Several jobs at once take longer. With up to five at once, patchwork, r09, crown and r07 went over 180 s. One worker handles one job at a time by default, and a computer like this one should not run more than two.
* One more idea was tested and dropped: a directed search for hidden travel found the same routes in 12,006 cases but took longer.

### Many objects

Pictures with a known number of drawn objects, made by `scripts/stress_objects.py`. The first try of this test failed: both were refused, because the engine saw them too coarsely and counted 2,245 shapes instead of 1,500. That led to the two repairs above for crowded pictures and for dots.

* 1,500: 1,505 objects from 1,500 drawn ones, 20,445 stitches, 111 s, 634 MB, native file 19.6 MB.
* 2,000: 2,021 objects from 2,000 drawn ones, 27,954 stitches, 143 s, 657 MB, native file 26.3 MB.

The largest real designs are coral, patchwork, r09 with 1,996, 1,860, 1,397 sewn objects.

## Direction of the thread

Only a part of each picture shows a clear direction, mostly photographs of embroidery. There the rows follow the visible thread only in part. The offers in *Open questions* help with straight fills, one angle for each fill. A bent direction inside one fill is not followed yet.

| Design | Area with a clear direction | Rows within 25° |
|---|---|---|
| peacock | 47 % | 43 % |
| r04 | 22 % | 19 % |
| spray | 19 % | 36 % |
| knotwork | 18 % | 2 % |
| r07 | 15 % | 23 % |
| r03 | 14 % | 21 % |
| silver | 13 % | 16 % |
| pencil | 13 % | 35 % |
| crown | 12 % | 22 % |
| r09 | 12 % | 23 % |
| towel | 11 % | 34 % |
| cipher | 10 % | 16 % |

## How large does the picture have to be?

Seven pictures were converted at 100 mm from the original, from half and from a quarter of its pixels. "Found again" compares with the reading of the original picture, not with a sewn result.

| Picture | Kind | Pixels per mm | Objects | Marks left out | Area found again | – in the same color |
|---|---|---|---|---|---|---|
| bluebell | floral or botanical artwork | 5.25 | 103 | 4 | 100.0 % | 100.0 % |
|  |  | 2.62 | 40 | 3 | 99.0 % | 98.6 % |
|  |  | 1.31 | 15 | 0 | 98.3 % | 96.8 % |
| boteh | paisley or ornamental motif | 7.85 | 177 | 21 | 100.0 % | 100.0 % |
|  |  | 3.92 | 160 | 17 | 98.7 % | 98.7 % |
|  |  | 1.96 | 133 | 3 | 97.2 % | 97.2 % |
| cranes | bird, animal or detailed illustration | 14.1 | 133 | 2 | 100.0 % | 100.0 % |
|  |  | 7.05 | 129 | 5 | 99.9 % | 99.9 % |
|  |  | 3.52 | 64 | 1 | 99.9 % | 99.9 % |
| initial-f | ornamental monogram | 12.8 | 119 | 0 | 100.0 % | 100.0 % |
|  |  | 6.4 | 120 | 4 | 100.0 % | 100.0 % |
|  |  | 3.2 | 156 | 10 | 99.9 % | 98.2 % |
| initial-y | curved decorative lettering | 12.8 | 286 | 16 | 100.0 % | 100.0 % |
|  |  | 6.4 | 271 | 18 | 100.0 % | 99.9 % |
|  |  | 3.2 | 169 | 10 | 98.6 % | 97.8 % |
| r03 | photograph of existing embroidery | 8.18 | 584 | 80 | 100.0 % | 100.0 % |
|  |  | 4.09 | 453 | 26 | 99.5 % | 95.9 % |
|  |  | 2.05 | 157 | 1 | 96.1 % | 84.8 % |
| r08 | hand-drawn sketch | 6.4 | 180 | 40 | 100.0 % | 100.0 % |
|  |  | 3.2 | 183 | 17 | 98.8 % | 98.8 % |
|  |  | 1.6 | 85 | 11 | 95.0 % | 95.0 % |

| Kind | Practical least, pixels per mm of the sewn width | At 100 mm |
|---|---|---|
| Clean vector, lettering | 6, and a drawing with thin hatching more | 640 px |
| Flat illustration | 7. At half of that, half of the fine objects are gone | 700 px |
| Sketch | 3 for the lines, 6 for faint marks | 320 to 640 px |
| Traditional ornament | 4 | 400 px |
| Photograph of embroidery | 8. At half of that, 4 % of the area gets another color | 800 px |
| Low-resolution picture | below 3 only the large shapes are reliable | a better source is needed |

These are starting points from one or two pictures of each kind. The width counts for the cropped artwork, not for the whole photo. Enlarging a small picture adds no detail, and an AI enlargement invents some, so neither was used.

## Results by kind of artwork

| Kind | Pictures | With files | After a confirmation | Without |
|---|---|---|---|---|
| bird, animal or detailed illustration | 1 | 1 | 0 | none |
| curved decorative lettering | 3 | 2 | 1 | none |
| floral or botanical artwork | 4 | 2 | 1 | silver |
| hand-drawn sketch | 2 | 1 | 0 | pencil |
| low-resolution or antialiased artwork | 1 | 0 | 1 | none |
| mandala or lattice | 3 | 3 | 0 | none |
| multicolor geometric artwork | 2 | 2 | 0 | none |
| ornamental monogram | 3 | 3 | 0 | none |
| overlapping objects with narrow features | 3 | 1 | 1 | r01 |
| paisley or ornamental motif | 2 | 2 | 0 | none |
| photograph of existing embroidery | 3 | 3 | 0 | none |
| traditional Indian embroidery | 3 | 2 | 1 | none |

## Checked against earlier work

* All 142 historical files, the 26 earlier object designs and the references A, B and C are byte-identical in every machine file, native design and preview.
* All 26 earlier sew-out packets are identical. Two files for celtic at 50 mm are new.
* Tests: 1,108 pass without services, 52 are skipped because they need services or private files. All 74 hosted tests pass on a private database and queue. All 84 tests of the web Studio pass. Two older tests were adjusted because small dots are sewn now, and one because the order search reports one more number.
* The local Studio was used in a real browser: marking, loading proposals, converting, direction map. This showed one fault. The picture for marking was squeezed, so clicks landed beside the spot. It is repaired. The hosted Studio was checked by its tests only.

## Release class

**StitchAI stays an engineering preview**, as [RELEASE_CLASSIFICATION.md](RELEASE_CLASSIFICATION.md) defines it. Nothing here moves it to a higher class: no sample was sewn, no machine has read a file, and no unseen picture was tested.

| Item | State |
|---|---|
| Native design (`design.stai`) | Checked digitally. For viewing, editing and simulation |
| Strict DST without cuts | Ready for a supervised first sew-out |
| DST for Brother PR1050X and Melco SUMMIT | Experimental. No machine has read one yet |
| Files after a confirmation | Experimental, and a person must have looked at the pale parts first |
| Direction, marked areas, proposals | Work in the local Studio. The hosted Studio still needs its private host |

### Order for the sew-outs

1. The strict single-color samples, then lettering and filled area. They need no machine setting.
2. The experimental samples with several threads.
3. celtic at 50 mm (39 cuts), only if the operator agrees after the first groups.

The packets are in `sewout`. A qualified operator has to watch every one.

## What is open

1. A first sewn sample. Nothing else reduces the uncertainty as much.
2. The next claim needs unseen pictures. [UNSEEN_ARTWORK_PROTOCOL.md](UNSEEN_ARTWORK_PROTOCOL.md) says how, and `scripts/unseen_set.py` seals them outside the development.
3. A small thread that lies far apart, for the lost Brother files.
4. Time when several large designs run at once. Alone, all of them stay under 180 s.
5. A direction that bends inside one fill.
6. The T4 notebook has to be run once by somebody with a Kaggle account.
7. Fine detail in large designs. Tracing works on about 600 by 600 pixels, whatever the size. Reading six wide or tall pictures from more pixels found 8 to 101 % more objects. But r08 lost all its files, because pencil grain was read as drawing. boteh lost one file, and in tulip one thread no longer matched its color. So only crowded pictures get the finer reading for now.
8. **Reference B lacks two black dots** of 1.5 and 0.5 mm². It always did. The repair for dots would sew them, but it would also change the exact stitches of this reference. The owner decides.

## Where everything is

| What | Where |
|---|---|
| Each design with maps, files and `row.json` | `evidence/complex/advanced` |
| Zoomable comparison of all designs | `evidence/complex/advanced/index.html` |
| Designs that wait for a confirmation | `if_confirmed` in each folder |
| Points, labels and scores | `evidence/complex/advanced_study/foreground` |
| Single timings and stress tests | `evidence/complex/advanced_study/timing` |
| Smaller source pictures | `evidence/complex/advanced_study/resolution` |
| Sew-out packets | `evidence/complex/advanced_study/sewout` |

Commits, all local: `1e897fb` Plan large designs faster and with less memory; `8f7edef` feat: scale to 2,000 objects, read pale and small parts, mark areas; `e86e1d5` feat: let a person review areas that another program proposed; `fcb60cd` feat: maps for the review page and rules for unseen artwork; `4f2830c` perf: cheaper masks, thread strips, order search and dot search; `d630019` feat: read crowded pictures finely, keep dots of a color, less memory; `f106138` perf: half the peak memory for long line drawings.
