# Professional quality and final digital qualification

2026-12-27. This is the work under the directive "Professional Embroidery Quality, Adaptive Detail Recovery and Final Digital Qualification". It started from `fd4a6d7`, two commits after the `beeb947` that the directive names. The working tree had one difference then, a missing line break at the end of an older report, which is still untouched. **Nothing was sewn, nothing was pushed, and no change of artwork was approved by the engine.**

The Maximum Fidelity results come from the engine of commit `1dacace`. The two changed ways, the search for more thread stops and the timings come from `f428f84` and later commits, because checking them found faults (see "Faults found in the Studio itself"). All tests ran on the last code commit, `13a9f3d`. The stitches of the first way are the same in both: all 30 pictures went through the customer path once more with the final code, and every stitch agrees.

**Runs that did not count.** r09 as drawn was cut off by the runner after 900 s, while it searched for more stops with an old, slow search. Its conversion had already succeeded. It was repeated, and the first try is kept in `evidence/complex/professional_extra`. All 60 changed versions were made twice. The first round used faulty offers: patchwork was cut off at 900 s and both versions of coral failed. Only the second round, with the corrected Studio functions, is reported here.

The page of the evidence colored one picture wrongly, r02 as drawn: it used the thread order of another version. The machine file was right. This is fixed.

**These are development results.** All 30 pictures were known during the work. They say nothing about new artwork. The one independent result stays in [RESERVED_ARTWORK_RESULTS.md](RESERVED_ARTWORK_RESULTS.md).

## The result in short

| 30 pictures at 100 mm | Before | Now | Wanted |  |
| --- | --- | --- | --- | --- |
| Converted | 30 | 30 | 30 | reached |
| Native design with every sewable object | 30 | 30 | 30 | reached |
| Experimental DST without any answer | 22 | 22 | more than 22 | missed |
| Experimental DST after a person confirms the pale parts | 27 | 29 | 27 or more | reached |
| The same, and with single places answered | – | 30 |  | not counted |
| Every mark of the picture (original measure) | 2 | 2 | – | reported only |
| Meaningful details sewn, of those found | – | 17,357 of 17,754 (97.8%) | fewer omissions | see below |
| Openings kept, fixed measure | 593 of 660 (90%) | 617 of 660 (93%) | – | reported only |
| Openings kept, reviewed measure | – | 616 of 645 (95.5%) | 95 % | reached |
| At least 98 % covered, second measure | 27 | 29 | all feasible | missed |
| The same by the fixed measure | 27 | 28 | – | reported only |
| At most 2 % in a wrong color | 30 | 30 | all | reached |
| Median time of the conversion, nothing else running | 55 s | 59.7 s | under 60 s | reached |
| Longest conversion, nothing else running | 155 s | 145 s (patchwork) | 180 s | reached |
| Median time of a complete customer job | not measured | 85 s | – | reported only |
| Jobs as drawn above 180 s | patchwork (343 s), r07 (204 s), crown (192 s), others not measured | patchwork (197 s) | none | missed |
| Highest memory, as drawn | 803 MB (patchwork), three measured | 732 MB (r07) | 768 MB | reached |
| Highest memory of 15 changed versions and searches of large designs | – | 797 MB (r07, search for more stops) | 768 MB | missed |
| Invalid movements, hoop or shape violations in files | 0 | 0 | 0 | reached |

* **22 of 30 give machine files without any answer.** The target was more than 22. It is missed: the same number as before. 7 more need a person who confirms what is pale artwork: tulip, cipher, elephant, pencil, spray, r01, r04. That is never done automatically, so it is counted apart.
* **The three designs without files moved.** Pencil and r01 now give files after a confirmation. Silver gives none until a person has answered 6 places and approved small changes.
* **Some large jobs are still too slow.** The service stops a job after 180 s. On this computer that would stop patchwork (as drawn 197 s, Professional 205 s, Production 211 s) and r07 (Production 190 s, search for more stops 220 s). Before, I had measured only the conversion. The complete job also checks details, reads the design back and draws the previews.
* **Good numbers are not yet a good picture.** r02 passes every measure, but its star is mostly brown. See "What the eye sees and the numbers do not".
* **The median time rose from 55 s to 59.7 s**, just below the target. Pictures with thin or pale parts are read a second time in finer detail.
* **All files are experimental.** Strict DST stays blocked for all 30, because every design needs cuts. J5, J8 and the Melco setting still need a test on the real machine.
* 74 files of this run were read back by two independent readers: 74 with equal results, 0 with a violation.

## Every picture, Maximum Fidelity, 100 mm

| Design | Objects | Marks not sewn | Threads | Stitches | Cuts | No thread, fixed | No thread, second | Extra | Wrong color | Openings, fixed | Openings, reviewed | Files before | Files now | With more stops |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| boteh | 176 | 21 | 1 | 12,004 | 175 | 0.4 % | 0.3 % | 0.1 % | 0.0 % | 6/16 | 5/5 | J5 J8 Melco | J5 J8 Melco | – |
| columbine | 445 | 66 | 8 | 29,684 | 431 | 0.8 % | 0.7 % | 0.0 % | 0.6 % | 2/2 | 2/2 | J8 Melco | J8 Melco | J5 |
| tulip | 809 | 130 | 9 | 28,726 | 802 | 0.4 % | 0.6 % | 16.7 % | 0.9 % | 11/23 | 11/22 | after confirmation: J8 Melco | after confirmation: J8 Melco | J5 |
| bluebell | 105 | 4 | 4 | 8,902 | 104 | 0.0 % | 0.1 % | 1.1 % | 0.0 % | 2/2 | 2/2 | J5 J8 Melco | J5 J8 Melco | – |
| crown | 1249 | 73 | 12 | 34,066 | 1214 | 0.4 % | 0.4 % | 0.0 % | 0.0 % | 17/17 | 17/17 | Melco | J5 J8 Melco | – |
| cipher | 151 | 29 | 1 | 14,544 | 145 | 0.3 % | 1.1 % | 2.2 % | 0.0 % | 0/0 | 0/0 | after confirmation: J5 J8 Melco | after confirmation: J5 J8 Melco | – |
| peacock | 618 | 73 | 7 | 40,885 | 609 | 0.0 % | 0.1 % | 0.4 % | 0.1 % | 0/0 | 0/0 | J8 Melco | J8 Melco | J5 |
| elephant | 550 | 172 | 8 | 17,199 | 539 | 2.2 % | 0.9 % | 0.0 % | 0.2 % | 4/5 | 4/5 | after confirmation: J5 J8 Melco | after confirmation: J5 J8 Melco | – |
| towel | 698 | 42 | 8 | 32,169 | 665 | 0.6 % | 0.7 % | 0.4 % | 0.0 % | 16/16 | 16/16 | J8 Melco | J8 Melco | – |
| pencil | 158 | 16 | 1 | 9,797 | 151 | 0.5 % | 1.6 % | 14.4 % | 0.0 % | 1/1 | 1/1 | – | after confirmation: J5 J8 Melco | – |
| cranes | 135 | 3 | 1 | 18,871 | 127 | 0.1 % | 0.1 % | 0.0 % | 0.0 % | 127/128 | 127/128 | J5 J8 Melco | J5 J8 Melco | – |
| knotwork | 659 | 63 | 7 | 24,754 | 649 | 1.1 % | 1.2 % | 0.0 % | 0.3 % | 8/8 | 8/8 | J8 Melco | J8 Melco | J5 |
| silver | 490 | 135 | 1 | 20,715 | 477 | 2.0 % | 2.3 % | 0.0 % | 0.1 % | 37/37 | 37/37 | – | – | – |
| coral | 1998 | 190 | 3 | 23,463 | 1996 | 0.4 % | – | 0.0 % | 0.0 % | 19/19 | 19/19 | J5 J8 Melco | J5 J8 Melco | – |
| spray | 457 | 56 | 7 | 19,593 | 450 | 0.4 % | 1.7 % | 11.8 % | 0.0 % | 1/1 | 1/1 | after confirmation: J8 Melco | after confirmation: J8 Melco | – |
| patchwork | 1899 | 201 | 9 | 47,110 | 1842 | 0.6 % | 0.6 % | 0.3 % | 0.6 % | 63/74 | 63/74 | J5 J8 Melco | J5 J8 Melco | – |
| mandala | 48 | 67 | 1 | 7,875 | 40 | 2.0 % | – | 0.0 % | 0.0 % | 118/118 | 118/118 | J5 J8 Melco | J5 J8 Melco | – |
| initial-f | 119 | 0 | 5 | 26,387 | 118 | 0.0 % | – | 0.0 % | 1.3 % | 36/36 | 36/36 | J8 Melco | J8 Melco | – |
| initial-y | 288 | 16 | 3 | 26,853 | 287 | 0.2 % | 0.2 % | 0.0 % | 0.6 % | 6/6 | 6/6 | J8 Melco | J8 Melco | J5 |
| celtic | 52 | 0 | 2 | 21,397 | 51 | 0.0 % | – | 0.0 % | 0.5 % | 40/40 | 40/40 | J5 J8 Melco | J5 J8 Melco | – |
| r01 | 670 | 187 | 2 | 9,359 | 669 | 2.5 % | 1.9 % | 0.0 % | 0.0 % | 0/0 | 0/0 | – | after confirmation: J5 J8 Melco | – |
| r02 | 1247 | 65 | 8 | 37,821 | 1244 | 0.9 % | 0.9 % | 0.3 % | 0.0 % | 0/0 | 0/0 | J8 Melco | J8 Melco | J5 |
| r03 | 597 | 80 | 12 | 15,935 | 589 | 0.7 % | 0.5 % | 0.0 % | 0.1 % | 12/13 | 12/13 | J8 Melco | J8 Melco | J5 |
| r04 | 113 | 35 | 6 | 13,754 | 112 | 0.1 % | 0.7 % | 13.4 % | 0.0 % | 0/2 | 0/2 | after confirmation: J5 J8 Melco | after confirmation: J5 J8 Melco | – |
| r05 | 381 | 17 | 8 | 34,762 | 369 | 0.1 % | 0.1 % | 0.1 % | 0.1 % | 0/1 | 0/0 | J8 Melco | J8 Melco | J5 |
| r06 | 15 | 1 | 1 | 11,133 | 13 | 0.0 % | – | 0.0 % | 0.0 % | 44/44 | 44/44 | J5 J8 Melco | J5 J8 Melco | – |
| r07 | 956 | 52 | 8 | 59,076 | 928 | 0.3 % | 0.2 % | 0.8 % | 0.4 % | 4/6 | 4/5 | J8 Melco | J8 Melco | J5 |
| r08 | 193 | 39 | 1 | 28,192 | 189 | 0.5 % | 0.7 % | 1.4 % | 0.0 % | 5/6 | 5/5 | J5 J8 Melco | J5 J8 Melco | – |
| r09 | 1425 | 91 | 10 | 41,233 | 1387 | 0.4 % | 0.4 % | 0.0 % | 0.0 % | 19/19 | 19/19 | J8 Melco | J8 Melco | J5 |
| r10 | 510 | 57 | 6 | 24,388 | 497 | 0.3 % | 0.5 % | 0.0 % | 0.1 % | 19/20 | 19/20 | J5 J8 Melco | J5 J8 Melco | – |

"No thread" is the share of the drawn area without thread. The fixed measure is `source-pixels-5`, the second one `source-semantic-1`. Neither changed. "With more stops" names a setting that works when one thread is sewn in several visits.

## What the eye sees and the numbers do not

I looked at all 30 machine files beside their originals. Most look like them. These differ visibly, although the measures pass them:

| Design | What is different |
|---|---|
| r02 | **The star is mostly one brown.** Its fine green, white and dark parts are lost, and so are the green leaves of the small sprigs. "Wrong color" still says 0.0 % |
| towel | The blue leaves are sewn in nearly black. A thread of their own is offered |
| peacock | The teal bands are sewn in dark thread. A thread of their own is offered |
| spray | The palest petals are only outlined. A person has to answer whether they are artwork |
| r10 | The colored center is mostly beige, and the relief of the gold ornaments is gone |
| cipher, r08, coral | Fine hatching and shading become solid areas or disappear |

**So "at most 2 % in a wrong color" is weaker than it sounds.** It compares with a smoothed picture. Where fine colors lie closer together than thread, it accepts their mixture. The engine should call such a design doubtful, as r02. It does not do so yet. The definition of the measure was not changed for this report.

## The three designs without files

### Pencil

The sketch has soft gray shading between fine lines. In the reduced picture these gray areas became a thread of their own and were sewn as background, 14.5 % of the area. That was a wrong reading. The areas are cells of a drawn lattice, lit by the lines around them. The engine now tests this: lines run through the area, and no part of it is far from one. Such an area belongs to the cloth. No faint line was removed: 158 objects are sewn, 113 before.

The fixed measure still reports 14.4 % extra, because it does not see the faint pencil lines at all. The second measure sees them and is satisfied. So the design waits for a person. After that it gives J5 J8 Melco.

### Silver

Three causes, taken apart:

| Cause | What was done |
|---|---|
| **Stitch family.** Small buds and flower caps, about 1 mm wide, were sewn as one thin line through their middle | A line that swells to more than its thread gets a filled spot there |
| **Geometry.** One place without room for a legal stitch stopped the path in a net of hundreds of lines, and everything behind it stayed bare | The lines that were not reached start again from an end of their own |
| **Interpretation.** A stamp, a stain and scratches of the old cloth are as faint as some drawn lines | The engine cannot know this. The Studio shows each place, and a person says artwork or cloth |

The share without thread fell from 2.5 % to 2.0 % in the fixed measure and from 2.8 % to 2.3 % in the second one. The limit of 2 % did not change, so silver stays blocked as drawn. With places 1 to 3 answered as cloth, places 4 to 6 as artwork, and the proposed small changes, 1.8 % is left and it gives J5 J8 Melco. I gave these answers only to test the way. They are no approval.

### r01

A navy print with white birds, a narrow lattice and a plaid.

* **Birds.** The engine takes them for cloth. Naming the cloth color by hand gives the right birds. This is offered in both Studios.
* **Lattice.** Its lines are one or two pixels wide. A finer second reading of the picture keeps them as single running lines.
* **Plaid.** Its stripes mix two colors within one pixel. The thread now gets the tone that the full picture shows where the same lines are wide. Nothing was added that the picture does not show.

Without a named cloth the open share fell from 3.1 % to 2.5 %, and it gives J5 J8 Melco after a confirmation. With the named cloth it is 0.2 %, and it gives J5 J8 Melco.

## Openings

| Design | Fixed, before | Fixed, now | Reviewed, now | Left out of the reviewed count |
| --- | --- | --- | --- | --- |
| boteh | 5/16 | 6/16 | 5/5 | 11 worn |
| tulip | 12/23 | 11/23 | 11/22 | 1 pale |
| elephant | 5/5 | 4/5 | 4/5 | – |
| cranes | 127/128 | 127/128 | 127/128 | – |
| patchwork | 38/74 | 63/74 | 63/74 | – |
| r03 | 12/13 | 12/13 | 12/13 | – |
| r04 | 0/2 | 0/2 | 0/2 | – |
| r05 | 0/1 | 0/1 | 0/0 | 1 pale |
| r07 | 4/6 | 4/6 | 4/5 | 1 worn |
| r08 | 5/6 | 5/6 | 5/5 | 1 pale |
| r10 | 19/20 | 19/20 | 19/20 | – |

* **Fixed measure: 617 of 660**, 593 of 660 before. Its definition did not change. Patchwork and boteh gained. **Tulip and elephant lost one each.**
* **Reviewed measure `openings-reviewed-1`: 616 of 645, 95.5%.** I looked at all 67 openings that were lost and at 45 kept ones. A second AI agent did the same without knowing my answers. Only a spot for which both named the same other cause is left out. Where we disagreed, it stays a loss.
* **This is not yet a review by a person.** Both readers are AI models. The file `datasets/complex_artwork/opening_review.json` has a field `person` for each spot. It overrules both readers.
* **Patchwork: 63 of 74**, 38 before. The dark cloth between small dark red flowers was sewn, because smoothing joined two nearly equal tones. Now an area goes back to the cloth when it has a middle of its own in the color of the cloth. What is still lost lies between shapes that touch in the picture.
* **Professional Embroidery** keeps 621 of 645 by moving stitches back. That is a visible change and needs an approval. In boteh the same change closes one of five openings.

## Fine detail

1,981 marks are smaller than one stitch at 100 mm, 2,013 before. Each one was sorted by what the picture shows: contrast, sharpness, evenness of the ground, size and neighbors.

| What the mark most likely is | Not sewn at 100 mm | Can be sewn after a small, approved enlargement |
| --- | --- | --- |
| Meaningful decoration | 496 | 425 |
| Intentional fine stroke | 47 | 46 |
| Small color accent | 0 | 0 |
| Uncertain artwork | 183 | 161 |
| Texture or grain | 428 | 416 |
| Noise of the picture | 827 | 329 |
| All | 1,981 | 1,377 |

* **543 marks are meaningful**, about 27%. They stay listed one by one, with the width at which they fit.
* **A dot that one stitch covers is sewn** without a question. Larger marks become a short satin bar, a small fill, or a line sewn there and back, whatever fits first.
* **Marks that need growth are only offered.** More than three times the drawn size is refused, because that would be a new detail. In Professional Embroidery 1,574 marks remain, all listed.
* The rules were checked against 130 marks drawn at random and judged without seeing the result.

## Three ways to sew one artwork

| Design | Marks not sewn | Details shown | Openings kept | Threads | Cuts | Stitches | No thread, second | Files |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| boteh | 21 / 16 / 0 | 100% / 100% / 100% | 5 / 4 / 4 | 1 / 1 / 1 | 175 / 180 / 169 | 12,004 / 12,413 / 12,413 | 0.3 % / 0.3 % / 0.4 % | 3 / 3 / 3 |
| columbine | 66 / 56 / 1 | 100% / 100% / 100% | 2 / 2 / 2 | 8 / 8 / 7 | 431 / 441 / 404 | 29,684 / 28,967 / 28,887 | 0.7 % / 0.7 % / 0.9 % | 2 / 2 / 2 |
| tulip | 130 / 102 / 14 | 95% / 97% / 96% | 11 / 11 / 11 | 9 / 9 / 9 | 802 / 828 / 777 | 28,726 / 28,709 / 28,593 | 0.6 % / 0.6 % / 0.6 % | c / c / c |
| bluebell | 4 / 3 / 0 | 100% / 100% / 100% | 2 / 2 / 2 | 4 / 4 / 3 | 104 / 105 / 100 | 8,902 / 8,721 / 8,694 | 0.1 % / 0.1 % / 0.2 % | 3 / 3 / 3 |
| crown | 73 / 56 / 0 | 100% / 100% / 100% | 17 / 17 / 17 | 12 / 12 / 10 | 1214 / 1230 / 1213 | 34,066 / 34,092 / 34,028 | 0.4 % / 0.4 % / 0.4 % | 3 / 1 / 3 |
| cipher | 29 / 28 / 0 | 100% / 100% / 100% | 0 / 0 / 0 | 1 / 1 / 1 | 145 / 146 / 125 | 14,544 / 14,397 / 14,343 | 1.1 % / 1.0 % / 1.4 % | c / c / c |
| peacock | 73 / 73 / 0 | 100% / 100% / 100% | 0 / 0 / 0 | 7 / 7 / 5 | 609 / 608 / 580 | 40,885 / 40,918 / 40,781 | 0.1 % / 0.2 % / 0.2 % | 2 / 2 / 3 |
| elephant | 172 / 167 / 0 | 100% / 100% / 100% | 4 / 4 / 4 | 8 / 8 / 7 | 539 / 544 / 451 | 17,199 / 17,173 / 16,864 | 0.9 % / 0.9 % / 1.2 % | c / c / c |
| towel | 42 / 41 / 0 | 100% / 100% / 100% | 16 / 16 / 16 | 8 / 8 / 7 | 665 / 665 / 655 | 32,169 / 31,699 / 31,626 | 0.7 % / 0.8 % / 0.9 % | 2 / 2 / 3 |
| pencil | 16 / 13 / 1 | 100% / 100% / 100% | 1 / 1 / 1 | 1 / 1 / 1 | 151 / 153 / 150 | 9,797 / 9,799 / 9,776 | 1.6 % / 1.7 % / 1.8 % | c / c / c |
| cranes | 3 / 2 / 0 | 100% / 100% / 100% | 127 / 127 / 127 | 1 / 1 / 1 | 127 / 128 / 128 | 18,871 / 18,425 / 18,425 | 0.1 % / 0.2 % / 0.2 % | 3 / 3 / 3 |
| knotwork | 63 / 51 / 0 | 100% / 100% / 100% | 8 / 8 / 8 | 7 / 7 / 6 | 649 / 661 / 654 | 24,754 / 24,724 / 24,733 | 1.2 % / 1.1 % / 1.2 % | 2 / 2 / 3 |
| silver | 135 / 74 / 1 | 95% / 100% / 100% | 37 / 37 / 37 | 1 / 1 / 1 | 477 / 540 / 508 | 20,715 / 20,671 / 20,578 | 2.3 % / 2.0 % / 2.3 % | 0 / 0 / 0 |
| coral | 190 / 188 / 167 | 94% / 94% / 94% | 19 / 19 / 19 | 3 / 3 / 2 | 1996 / 1998 / 1998 | 23,463 / 23,234 / 23,238 | 0.4 % / 0.5 % / 0.5 % | 3 / 3 / 3 |
| spray | 56 / 55 / 0 | 100% / 100% / 100% | 1 / 1 / 1 | 7 / 7 / 5 | 450 / 451 / 428 | 19,593 / 19,727 / 19,666 | 1.7 % / 1.7 % / 1.9 % | c / c / c |
| patchwork | 201 / 159 / 18 | 100% / 100% / 100% | 63 / 66 / 66 | 9 / 9 / 9 | 1842 / 1884 / 1859 | 47,110 / 47,123 / 47,048 | 0.6 % / 0.5 % / 0.6 % | 3 / 3 / 3 |
| mandala | 67 / 55 / 0 | 48% / 64% / 64% | 118 / 118 / 118 | 1 / 1 / 1 | 40 / 53 / 53 | 7,875 / 7,835 / 7,835 | 2.0 % / 1.9 % / 1.9 % | 3 / 3 / 3 |
| initial-f | 0 / 0 / 0 | 100% / 100% / 100% | 36 / 36 / 36 | 5 / 5 / 5 | 118 / 118 / 118 | 26,387 / 26,385 / 26,385 | 0.0 % / 0.0 % / 0.0 % | 2 / 2 / 2 |
| initial-y | 16 / 0 / 0 | 98% / 100% / 100% | 6 / 6 / 6 | 3 / 3 / 3 | 287 / 303 / 303 | 26,853 / 26,448 / 26,448 | 0.2 % / 0.1 % / 0.1 % | 2 / 2 / 2 |
| celtic | 0 / 0 / 0 | 100% / 100% / 100% | 40 / 40 / 40 | 2 / 2 / 2 | 51 / 51 / 51 | 21,397 / 21,397 / 21,397 | 0.0 % / 0.0 % / 0.0 % | 3 / 3 / 3 |
| r01 | 187 / 61 / 13 | 86% / 99% / 98% | 0 / 0 / 0 | 2 / 2 / 1 | 669 / 795 / 795 | 9,359 / 9,620 / 9,606 | 1.9 % / 1.2 % / 1.2 % | c / 3 / 3 |
| r02 | 65 / 62 / 0 | 100% / 100% / 100% | 0 / 0 / 0 | 8 / 8 / 5 | 1244 / 1247 / 1178 | 37,821 / 37,728 / 37,532 | 0.9 % / 0.9 % / 1.2 % | 2 / 2 / 3 |
| r03 | 80 / 69 / 4 | 99% / 100% / 100% | 12 / 13 / 13 | 12 / 12 / 8 | 589 / 601 / 572 | 15,935 / 15,745 / 15,649 | 0.5 % / 0.7 % / 0.8 % | 2 / 2 / 2 |
| r04 | 35 / 28 / 1 | 100% / 100% / 100% | 0 / 2 / 2 | 6 / 6 / 5 | 112 / 119 / 115 | 13,754 / 12,885 / 12,888 | 0.7 % / 1.0 % / 1.0 % | c / c / c |
| r05 | 17 / 12 / 0 | 100% / 100% / 100% | 0 / 0 / 0 | 8 / 8 / 6 | 369 / 376 / 357 | 34,762 / 34,212 / 34,177 | 0.1 % / 0.2 % / 0.2 % | 2 / 2 / 2 |
| r06 | 1 / 1 / 0 | 100% / 100% / 100% | 44 / 44 / 44 | 1 / 1 / 1 | 13 / 13 / 13 | 11,133 / 11,133 / 11,133 | 0.0 % / 0.0 % / 0.0 % | 3 / 3 / 3 |
| r07 | 52 / 48 / 1 | 100% / 100% / 100% | 4 / 4 / 4 | 8 / 8 / 6 | 928 / 932 / 902 | 59,076 / 59,103 / 58,982 | 0.2 % / 0.2 % / 0.2 % | 2 / 2 / 3 |
| r08 | 39 / 31 / 0 | 100% / 100% / 100% | 5 / 5 / 5 | 1 / 1 / 1 | 189 / 197 / 187 | 28,192 / 28,131 / 28,111 | 0.7 % / 1.1 % / 1.2 % | 3 / 3 / 3 |
| r09 | 91 / 82 / 2 | 100% / 100% / 100% | 19 / 19 / 19 | 10 / 10 / 8 | 1387 / 1396 / 1374 | 41,233 / 41,213 / 41,160 | 0.4 % / 0.4 % / 0.4 % | 2 / 2 / 3 |
| r10 | 57 / 41 / 0 | 99% / 100% / 100% | 19 / 19 / 19 | 6 / 6 / 5 | 497 / 513 / 494 | 24,388 / 24,466 / 24,342 | 0.5 % / 0.8 % / 0.9 % | 3 / 3 / 3 |

Each cell shows Maximum Fidelity / Professional Embroidery / Production Optimized. "c" means files only after a confirmation.

* **Maximum Fidelity** sews what the picture shows. What thread cannot show is listed with its reason.
* **Professional Embroidery** enlarges small marks to one stitch, keeps narrow openings, and lets rows follow bent shapes. Only what could be sewn in a trial is offered. 23 of 30 give files without confirming pale parts, once a person has approved the version. As drawn it is 22: r01 needs no confirmation any more.
* **Production Optimized** does the same and also offers to join threads that look alike, and to leave out loose specks. Two threads are joined only as a whole, so that a spool is really saved. All 30 together: 16,869 cuts as drawn, 16,711 in production, so the cuts hardly change. The gain is in spools: 160 as drawn and 132 in production. In 6 designs the changed order also brings a J5 file without any extra stop: peacock, towel, knotwork, r02, r07, r09.

Each way is a new version. The original artwork and the first version stay. A version with changes is called complete only after a person approved exactly that version, and its machine files stay closed until then.

## Faults found in the Studio itself

The runner had tested changed versions in several rounds and taken back what did harm. The Studio did not. So good numbers of the runner hid faults that a customer would have met. The runner now calls the same functions as the Studio.

| Fault | Effect | Now |
|---|---|---|
| Openings were offered without a try | Accepting all of them left 49 shapes of patchwork, 32 of r09 and 29 of r07 incomplete, so there was no machine file | Every shape around an opening is tried first. At most 40 openings are offered, the largest first. In 16 designs no offered one did harm |
| A thread that had taken over another one was joined again | Bluebell, r09 and spray had a thread too far from the picture and no file | A merge is predicted from the picture with the limits of the comparison. The larger solid area keeps its thread |
| Enlarged marks could pass the limit of 2,000 shapes | The Professional version of coral failed | Only as many are offered as the design can hold |
| An opening with a drawn mark inside was offered | The mark lost its thread in r07 | Such an opening is not offered |
| The first move of an order with more stops was not looked at | r07 got an order that its own machine setting refused | The rule follows the export exactly. In 114 comparisons on finished designs both agreed |
| Two copies of a large design in memory, and five of its simulation | r07 needed 791 MB, patchwork 803 MB | One copy each. 732 MB and 683 MB |
| The search for more stops held the first move to 36 mm for every machine | Orders that J5 can carry were missed | It uses the limit of the chosen machine |
| Merges were tried in thousands of parts, previews drawn whole | Checking details took more than two minutes | See the times below. All pictures are identical |

A complete customer job, in seconds:

| Design | Before | As drawn | Professional | Production | Search for more stops | Memory before | Most memory now |
| --- | --- | --- | --- | --- | --- | --- | --- |
| tulip | – | 126 | 133 | 134 | – | – | 688 MB |
| crown | 192 | 148 | 149 | 152 | 146 | 704 MB | 768 MB |
| peacock | – | 167 | – | – | – | – | 694 MB |
| elephant | – | 156 | 156 | 158 | – | – | 634 MB |
| towel | – | 113 | – | – | – | – | 447 MB |
| silver | – | 129 | – | – | – | – | 507 MB |
| patchwork | 343 | 197 | 205 | 211 | – | 803 MB | 762 MB |
| r02 | – | 118 | – | – | 159 | – | 572 MB |
| r05 | – | 106 | – | – | – | – | 630 MB |
| r07 | 204 | 159 | 166 | 190 | 220 | 791 MB | 797 MB |
| r09 | – | 152 | 164 | 179 | – | – | 664 MB |
| r10 | – | 112 | – | – | – | – | 506 MB |

"Before" is the engine before this work, with one other program running. The later times were taken with two jobs at once. **Reading the picture takes up to 130 s of a job, and every new version reads it again.** Keeping that result between versions would save the most time. This is not done yet.

## Which size

| Design | Smallest practical width | Advised width | Details at 50 mm | Details at 75 mm | Details at 100 mm | Details at 125 mm | Details at 150 mm | Details at 200 mm | Picture is coarse from |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| boteh | 70 mm | 80 mm | 80% | 98% | 100% | 100% | 100% | 100% | 192 mm |
| columbine | 70 mm | 70 mm | 77% | 99% | 100% | 100% | 100% | 100% | 248 mm |
| tulip | 100 mm | 100 mm | 73% | 94% | 95% | 96% | 97% | 99% | 286 mm |
| bluebell | 65 mm | 70 mm | 83% | 100% | 100% | 100% | 100% | 100% | 128 mm |
| crown | 65 mm | 70 mm | 88% | 100% | 100% | 100% | 100% | 100% | 184 mm |
| cipher | 70 mm | 70 mm | 79% | 100% | 100% | 100% | 100% | 100% | 67 mm |
| peacock | 65 mm | 65 mm | 85% | 100% | 100% | 100% | 100% | 100% | 162 mm |
| elephant | 70 mm | 75 mm | 65% | 99% | 100% | 100% | 100% | 100% | 205 mm |
| towel | 55 mm | 65 mm | 93% | 100% | 100% | 100% | 100% | 100% | 107 mm |
| pencil | 60 mm | 65 mm | 93% | 99% | 100% | 100% | 100% | 100% | 198 mm |
| cranes | 60 mm | 65 mm | 97% | 100% | 100% | 100% | 100% | 100% | 354 mm |
| knotwork | 65 mm | 75 mm | 82% | 99% | 100% | 100% | 100% | 100% | 161 mm |
| silver | 100 mm | 100 mm | 68% | 91% | 95% | 98% | 99% | 100% | 168 mm |
| coral | 110 mm | 115 mm | 15% | 93% | 94% | 100% | 100% | 100% | 123 mm |
| spray | 65 mm | 70 mm | 84% | 100% | 100% | 100% | 100% | 100% | 93 mm |
| patchwork | 65 mm | 80 mm | 87% | 98% | 100% | 100% | 100% | 100% | 131 mm |
| mandala | – | – | 41% | 48% | 48% | 48% | 48% | 50% | 210 mm |
| initial-f | 65 mm | 65 mm | 88% | 100% | 100% | 100% | 100% | 100% | 311 mm |
| initial-y | 85 mm | 110 mm | 83% | 95% | 98% | 100% | 100% | 100% | 321 mm |
| celtic | 50 mm | 50 mm | 100% | 100% | 100% | 100% | 100% | 100% | 310 mm |
| r01 | 130 mm | 145 mm | 68% | 81% | 86% | 93% | 99% | 100% | 366 mm |
| r02 | 65 mm | 70 mm | 91% | 100% | 100% | 100% | 100% | 100% | 78 mm |
| r03 | 70 mm | 70 mm | 74% | 99% | 99% | 100% | 100% | 100% | 205 mm |
| r04 | 70 mm | 85 mm | 82% | 98% | 100% | 100% | 100% | 100% | 223 mm |
| r05 | 65 mm | 70 mm | 85% | 99% | 100% | 100% | 100% | 100% | 203 mm |
| r06 | 60 mm | 70 mm | 73% | 100% | 100% | 100% | 100% | 100% | 151 mm |
| r07 | 65 mm | 65 mm | 89% | 99% | 100% | 100% | 100% | 100% | 281 mm |
| r08 | 70 mm | 90 mm | 84% | 97% | 100% | 100% | 100% | 100% | 147 mm |
| r09 | 65 mm | 70 mm | 87% | 100% | 100% | 100% | 100% | 100% | 176 mm |
| r10 | 70 mm | 100 mm | 75% | 97% | 99% | 100% | 100% | 100% | 204 mm |

Details are the sewn shapes and the meaningful marks, without noise and grain. "Picture is coarse from" is the width at which one pixel grows beyond 0.25 mm. A larger design then shows the pixels. It does not win back information.

The table is an estimate from the design at 100 mm. To test it, every picture was converted at the other sizes as well. Each cell shows details, stitches and cuts:

| Design | 50 mm | 75 mm | 100 mm | 125 mm | 150 mm | 200 mm | Color changes | Hoop at the advised width |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| boteh | 99%, 6k, 133 | 98%, 9k, 149 | 100%, 12k, 175 | 99%, 16k, 187 | 100%, 19k, 218 | 100%, 30k, 277 | 0 | fits Brother PR1050X, Melco SUMMIT |
| columbine | 98%, 6k, 253 | 98%, 15k, 387 | 100%, 30k, 431 | 100%, 40k, 501 | 100%, 49k, 579 | 100%, 62k, 615 | 7 | fits Brother PR1050X, Melco SUMMIT |
| tulip | 76%, 10k, 368 | 87%, 19k, 596 | 95%, 29k, 802 | 97%, 40k, 918 | 99%, 55k, 988 | 100%, 80k, 1045 | 8 | fits Brother PR1050X, Melco SUMMIT |
| bluebell | 94%, 3k, 31 | 100%, 7k, 81 | 100%, 9k, 104 | 100%, 9k, 78 | 100%, 14k, 117 | 100%, 21k, 117 | 3 | fits Brother PR1050X, Melco SUMMIT |
| crown | 99%, 9k, 679 | 99%, 20k, 995 | 100%, 34k, 1214 | 100%, 50k, 1332 | 100%, 67k, 1368 | 100%, 99k, 1412 | 11 | fits Brother PR1050X, Melco SUMMIT |
| cipher | 99%, 4k, 99 | 100%, 9k, 125 | 100%, 15k, 145 | 100%, 20k, 177 | 100%, 25k, 145 | 100%, 31k, 190 | 0 | fits Brother PR1050X, Melco SUMMIT |
| peacock | 100%, 16k, 286 | 100%, 27k, 465 | 100%, 41k, 609 | 100%, 53k, 655 | 100%, 69k, 701 | 100%, 100k, 770 | 6 | fits Brother PR1050X, Melco SUMMIT |
| elephant | 100%, 6k, 209 | 100%, 11k, 319 | 100%, 17k, 539 | 100%, 25k, 702 | 100%, 33k, 875 | 100%, 48k, 1118 | 7 | fits Brother PR1050X, Melco SUMMIT |
| towel | 97%, 9k, 338 | 100%, 17k, 448 | 100%, 32k, 665 | 100%, 46k, 771 | 100%, 64k, 712 | 100%, 91k, 707 | 7 | fits Brother PR1050X, Melco SUMMIT |
| pencil | 99%, 3k, 62 | 100%, 6k, 99 | 100%, 10k, 151 | 100%, 15k, 242 | 99%, 19k, 275 | 100%, 42k, 355 | 0 | fits Brother PR1050X, Melco SUMMIT |
| cranes | 96%, 4k, 42 | 99%, 9k, 162 | 100%, 19k, 127 | 100%, 30k, 91 | 100%, 35k, 92 | 100%, 46k, 98 | 0 | fits Brother PR1050X, Melco SUMMIT |
| knotwork | 97%, 3k, 320 | 98%, 15k, 516 | 100%, 25k, 649 | 100%, 32k, 772 | 100%, 40k, 782 | 100%, 57k, 815 | 6 | fits Brother PR1050X, Melco SUMMIT |
| silver | 83%, 6k, 213 | 88%, 12k, 343 | 95%, 21k, 477 | 97%, 27k, 583 | 97%, 35k, 977 | 100%, 48k, 895 | 0 | fits Brother PR1050X, Melco SUMMIT |
| coral | 92%, 9k, 326 | 19%, 14k, 409 | 94%, 23k, 1996 | 100%, 29k, 1812 | refused | refused | 2 | fits Brother PR1050X, Melco SUMMIT |
| spray | 97%, 6k, 307 | 100%, 13k, 419 | 100%, 20k, 450 | 100%, 27k, 460 | 100%, 34k, 482 | 100%, 47k, 491 | 6 | fits Brother PR1050X, Melco SUMMIT |
| patchwork | 98%, 16k, 1128 | 99%, 28k, 1547 | 100%, 47k, 1842 | refused | refused | refused | 8 | fits Brother PR1050X, Melco SUMMIT |
| mandala | 48%, 3k, 20 | 43%, 6k, 38 | 48%, 8k, 40 | 59%, 11k, 65 | 70%, 14k, 100 | 87%, 29k, 232 | 0 | – |
| initial-f | 100%, 6k, 70 | 100%, 10k, 75 | 100%, 26k, 118 | 100%, 34k, 105 | 100%, 42k, 108 | 100%, 55k, 90 | 4 | fits Brother PR1050X, Melco SUMMIT |
| initial-y | 86%, 8k, 253 | 93%, 19k, 274 | 98%, 27k, 287 | 100%, 33k, 322 | 100%, 43k, 331 | 99%, 59k, 348 | 2 | fits Brother PR1050X, Melco SUMMIT |
| celtic | 100%, 6k, 39 | 100%, 19k, 51 | 100%, 21k, 51 | 100%, 26k, 51 | 100%, 32k, 51 | 100%, 42k, 51 | 1 | fits Brother PR1050X, Melco SUMMIT |
| r01 | 90%, 2k, 292 | 92%, 7k, 549 | 86%, 9k, 669 | 91%, 12k, 791 | 97%, 15k, 947 | 100%, 17k, 1120 | 1 | fits Brother PR1050X, Melco SUMMIT |
| r02 | 95%, 13k, 903 | 100%, 23k, 1131 | 100%, 38k, 1244 | 100%, 53k, 1264 | 100%, 67k, 1309 | 100%, 81k, 1343 | 7 | fits Brother PR1050X, Melco SUMMIT |
| r03 | 96%, 4k, 292 | 99%, 9k, 446 | 99%, 16k, 589 | 100%, 23k, 704 | 100%, 30k, 783 | 100%, 42k, 937 | 11 | fits Brother PR1050X, Melco SUMMIT |
| r04 | 92%, 5k, 116 | 96%, 10k, 112 | 100%, 14k, 112 | 100%, 17k, 121 | 100%, 27k, 323 | 100%, 51k, 238 | 5 | fits Brother PR1050X, Melco SUMMIT |
| r05 | 100%, 15k, 272 | 100%, 26k, 317 | 100%, 35k, 369 | 100%, 46k, 380 | 100%, 59k, 444 | 100%, 85k, 550 | 7 | fits Brother PR1050X, Melco SUMMIT |
| r06 | 85%, 2k, 9 | 100%, 6k, 17 | 100%, 11k, 13 | 100%, 15k, 24 | 100%, 19k, 20 | 100%, 23k, 20 | 0 | fits Brother PR1050X, Melco SUMMIT |
| r07 | 100%, 20k, 609 | 100%, 39k, 787 | 100%, 59k, 928 | 100%, 79k, 947 | 100%, 101k, 981 | 100%, 146k, 1145 | 7 | fits Brother PR1050X, Melco SUMMIT |
| r08 | 93%, 10k, 164 | 99%, 18k, 169 | 100%, 28k, 189 | 100%, 36k, 237 | 100%, 44k, 256 | 100%, 58k, 383 | 0 | fits Brother PR1050X, Melco SUMMIT |
| r09 | 97%, 11k, 767 | 97%, 24k, 1117 | 100%, 41k, 1387 | 100%, 62k, 1450 | 100%, 82k, 1561 | 100%, 121k, 1577 | 9 | fits Brother PR1050X, Melco SUMMIT |
| r10 | 95%, 8k, 257 | 98%, 15k, 409 | 99%, 24k, 497 | 100%, 34k, 529 | 100%, 45k, 617 | 100%, 66k, 758 | 5 | fits Brother PR1050X, Melco SUMMIT |

150 real conversions, 5 refused (coral at 150 mm, coral at 200 mm, patchwork at 125 mm, patchwork at 150 mm, patchwork at 200 mm). All five passed 2,000 shapes: a larger design shows more small parts one by one. The message names a smallest area that would keep it below. **The size table does not warn of this yet**, so it promises sizes for patchwork and coral that are refused at the moment.

How good is the estimate? At 75 mm and more it was off by 0.0% in the middle. Off by more than 5 points: coral at 75 mm (93% estimated, 19% real), mandala at 75 mm (48% estimated, 43% real), mandala at 125 mm (48% estimated, 59% real), mandala at 150 mm (48% estimated, 70% real), mandala at 200 mm (50% estimated, 87% real), r01 at 75 mm (81% estimated, 92% real), tulip at 75 mm (94% estimated, 87% real). Coral at 75 mm keeps far fewer details than estimated. Mandala keeps more at larger sizes than estimated. At 50 mm the two numbers cannot be compared: the reader joins small parts before it counts them, so the real share looks better than the estimate.

A width beyond the hoop of the chosen machine is never advised.

## Rows that follow a shape

A guide line is taken from the middle of a bent fill, smoothed, and the rows run along it at a constant distance. The rows are divided where they would get too long. Shapes with holes, sharp bends or a guide that comes too close to itself are refused. All 549 fills of the 30 designs were sewn both ways:

* **Only 4 are better with curved rows**, all in boteh. In this collection most bent shapes are narrow and sewn as satin, which follows them already.
* The others keep straight rows: 472 too small to show a direction; 47 the shape has no long axis; 8 the shape bends too much for one guide; 8 the shape is almost straight; 4 curved rows leave a larger gap; 3 the middle of the shape is not one smooth line; 2 curved rows cover less; 1 the rows already follow the shape.

| Median of these fills | Straight rows | Curved rows |
| --- | --- | --- |
| Degrees away from the shape | 22.6 | 1.8 |
| Covered | 96.4% | 95.7% |
| Largest gap | 0.13 mm² | 0.20 mm² |
| Thread per mm² | 2.84 mm | 2.81 mm |
| Median stitch | 2.26 mm | 2.04 mm |
| Shortest stitch | 0.50 mm | 0.50 mm |
| Longest stitch | 3.73 mm | 3.17 mm |
| Most needle points in half a millimeter | 2 | 2 |
| Cuts inside the fill | 0 | 0 |

Curved rows are a proposal and never replace straight ones without an answer. The direction of thread in a photograph is only shown beside it. It is not copied.

## Machines that lost a file

A Brother machine can tell a cut from a move up to 36 mm (J5) or 73 mm (J8). A small thread whose parts lie further apart blocks the file. Other entries, exits and thread orders were already searched. New is **one thread in several visits**: other threads are sewn in between, so the long way falls on a color change.

| Design | Setting | Moves too long | Longest | More stops | Cuts | Result |
| --- | --- | --- | --- | --- | --- | --- |
| columbine | J5 | 3 | 69 mm | +3 | 431 → 431 | file |
| tulip | J5 | 2 | 50 mm | +1 | 802 → 802 | file |
| peacock | J5 | 2 | 42 mm | +1 | 609 → 609 | file |
| towel | J5 | 1 | 37 mm | no order found | – | blocked |
| knotwork | J5 | 2 | 43 mm | +2 | 649 → 649 | file |
| spray | J5 | 7 | 64 mm | no order found | – | blocked |
| initial-f | J5 | 8 | 66 mm | no order found | – | blocked |
| initial-y | J5 | 1 | 57 mm | +2 | 287 → 287 | file |
| r02 | J5 | 3 | 48 mm | +3 | 1244 → 1244 | file |
| r03 | J5 | 2 | 39 mm | +2 | 589 → 589 | file |
| r05 | J5 | 1 | 39 mm | +3 | 369 → 369 | file |
| r07 | J5 | 2 | 51 mm | +3 | 928 → 930 | file |
| r09 | J5 | 1 | 46 mm | +1 | 1387 → 1387 | file |

A changed version has a sewing order of its own. That order can lose a machine file that the first version has. The same search was run for every Brother setting that was lost this way:

| Design | Version | Setting lost | Moves too long | With more stops |
| --- | --- | --- | --- | --- |
| tulip | Professional | J8 | 1, up to 89 mm | +1 stop |
| crown | Professional | J5 | 1, up to 120 mm | no order found |
| crown | Professional | J8 | 1, up to 120 mm | +1 stop |
| pencil | Professional | J5 | 1, up to 43 mm | no order found |
| r04 | Professional | J5 | 1, up to 42 mm | +1 stop |
| tulip | Production | J8 | 1, up to 89 mm | +1 stop |

A design with one thread has nothing that could be sewn in between, so the search cannot help there. The Studio names the machine files of each version before it is approved.

No cut is removed and no undocumented command is used. The price is a stop: the operator loads the same spool again, or gives both color numbers the same needle. The Studio says so before the choice. **Knotwork, r03 and r07 have a J5 file this way. Crown has its Brother files without extra stops.** For towel, spray and initial-f no order was found.

The search is a job of its own. For r07 it takes 220 s and 797 MB on this computer. **The service would stop it**, so a customer does not get the J5 file of r07 there yet. The files above come from the test runner, which has no such limit.

## Pale parts and colors

Two comparisons look at each picture. The fixed one calls everything cloth that differs by less than 45 of 255. The second one takes its limit from the cloth itself. Pale paint on pale paper lies between them.

| Design | Places | Area | Extra, fixed | Extra, second | No thread, fixed | No thread, second | Files |
| --- | --- | --- | --- | --- | --- | --- | --- |
| tulip | 30 | 1218 mm² | 16.7 % | 0.1 % | 0.4 % | 0.6 % | after confirmation: J8 Melco |
| cipher | 25 | 110 mm² | 2.2 % | 1.5 % | 0.3 % | 1.1 % | after confirmation: J5 J8 Melco |
| elephant | 3 | 65 mm² | 0.0 % | 0.0 % | 2.2 % | 0.9 % | after confirmation: J5 J8 Melco |
| pencil | 44 | 539 mm² | 14.4 % | 0.4 % | 0.5 % | 1.6 % | after confirmation: J5 J8 Melco |
| spray | 61 | 781 mm² | 11.8 % | 0.5 % | 0.4 % | 1.7 % | after confirmation: J8 Melco |
| r01 | 1 | 16 mm² | 0.0 % | 0.0 % | 2.5 % | 1.9 % | after confirmation: J5 J8 Melco |
| r04 | 29 | 648 mm² | 13.4 % | 0.2 % | 0.1 % | 0.7 % | after confirmation: J5 J8 Melco |
| silver | 7 | 49 mm² | 0.0 % | 0.0 % | 2.0 % | 2.3 % | – |

The Studio outlines each place on the artwork, up to 60 single ones and the small rest together. It says how much it differs from the cloth, and offers two answers: artwork or cloth. Nothing is chosen beforehand. The answers make a new version, which is sewn, measured and validated again.

* **Peacock's teal bands** are read as black because they are thin and lie next to black. The engine now finds such parts and offers a thread of their own. It is offered in 7 designs: crown, peacock, r03, r07, r09, spray, towel. It does not change the first version, because the picture leaves room for doubt.
* **The gold flower centers of r04** still have their own thread.

## Reference B

The directive asked for a candidate with the two missing black dots. **They are not dots.** Looking closely, both spots are places where black lines cross. This corrects what I wrote before.

* The larger one, 1.5 mm², is the center of the star on the red disc. Two black lines stop at the disc and should run through it.
* The smaller one, 0.5 mm², already has a black line across it.

So there are two candidates. The approved original and all its files are unchanged.

| Reference B, 96 mm | Approved original | Candidate 1: two dots | Candidate 2: three line pieces |
| --- | --- | --- | --- |
| Stitches | 9,659 | 9,694 | 9,709 |
| Cuts | 59 | 61 | 62 |
| Color changes | 8 | 8 | 8 |
| Most needle points in one half-millimeter square | 8 | 7 | 7 |
| Artwork without thread | 1.64 % | 1.63 % | 1.62 % |
| Wrong color | 0.46 % | 0.43 % | 0.43 % |
| Findings of the comparison | 0 | 0 | 0 |
| Files | J8 Melco | J8 Melco | J8 Melco |

**Candidate 2 is closer to the artwork.** It continues both star lines through the disc and closes the gap in the diagonal of the grid. 52 objects keep exactly their stitches. 8 black line objects get other entry points. The thread order is the same. Both lie with pictures in `evidence/complex/professional_private/reference_b`. The owner decides.

## Optional AI, hosted jobs, first sample

* **AI:** nothing in the engine needs it. `notebooks/FOREGROUND_T4.ipynb` is ready, with fixed versions, see [FOREGROUND_T4_KAGGLE.md](FOREGROUND_T4_KAGGLE.md). **It has not run on a T4.**
* **Hosted jobs:** workers are started by memory and processors, see [HOSTED_SCHEDULING.md](HOSTED_SCHEDULING.md). Steps for a private Linux host are in [PRIVATE_LINUX_DEPLOYMENT_CHECKLIST.md](PRIVATE_LINUX_DEPLOYMENT_CHECKLIST.md). **Not tested here:** containers, hard limits on Linux, several worker containers, the gateway, certificates and a real Supabase project.
* **Physical qualification: BLOCKED.** Forms and a checker are ready, see [SEWOUT_RECORDS.md](SEWOUT_RECORDS.md). No real record exists.
* **New independent set:** prepared, see [UNSEEN_ARTWORK_PROTOCOL.md](UNSEEN_ARTWORK_PROTOCOL.md). It waits for the owner.

## Regressions

| Check | Result |
|---|---|
| Historical files | 142 of 142 byte-identical |
| 26 earlier object designs | All files identical, except the list of offers in `review.json`, which changed on purpose |
| References A, B and C, also A at 193 mm and B at 212.5 mm | The same: all stitches and machine files identical |
| Software tests | 1,263 passed, none failed. 65 need the hosted services and ran there |
| Hosted tests with real workers | 93 passed, on private PostgreSQL and Redis |
| Studio tests | 91 passed, type check and lint clean |
| Browser tests | 3 passed with the final code |

## What stays open

1. **A first sewn sample.** Everything above is digital. Density, pull and small dots can only be judged on cloth.
2. **Files without an answer: 22, wanted more than 22.** The rest needs a person, because the picture itself is unclear.
3. **Mandala** shows 48% of its details at 100 mm, and 87% at 200 mm in a real conversion. Its lines lie closer together than thread. It needs a large size or has to be divided.
4. **Tulip** keeps 11 of 23 openings. The two readers disagreed on most of the others, so a person should look.
5. **Time of large jobs.** patchwork (as drawn 197 s, Professional 205 s, Production 211 s) and r07 (Production 190 s, search for more stops 220 s) pass 180 s on this computer. With more jobs at once, other large designs pass it as well. The first thing to do is to read a picture only once for all of its versions.
6. **Sizes that are refused.** The size table should say when a larger design would pass 2,000 shapes.
7. **One warning in GitHub's package check** (Pillow, no fixed version yet) and unreviewed checksums in the secret scan keep GitHub red. Both wait for the owner.
8. **Lost fine colors**, as in r02, are not reported to the customer.
9. **No tool yet for drawing a missed line** in the Studio. The engine accepts such an edit, as used for reference B.

## Where everything is

| What | Where |
|---|---|
| Each design in three ways, with maps, native file, machine files and `row.json` | `evidence/complex/professional` |
| Zoomable comparison | `evidence/complex/professional/index.html` |
| Candidates for reference B, private | `evidence/complex/professional_private/reference_b` |
| Sizes, directions, times, tests | `evidence/complex/professional_study` |
| Source, commits and evidence as archives | `delivery` |
