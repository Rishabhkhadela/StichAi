# Real-world complex artwork challenge

2026-12-25. Twenty real pictures, none of them made for this project, were converted at four sizes. The engine before this work was commit `695d3b8`. **Nothing here has been sewn.** Every number is a comparison between the picture and simulated thread.

## The result in short

**StitchAI converts most of this artwork now, but it does not reach every target.** At 100 mm, as drawn:

* 18 of 20 pictures convert completely, all within 180 seconds. The median is 79 seconds, the longest 156. The other two have too many shapes and are refused with a reason.
* 14 of 20 give experimental machine files. **Only 2 of them hold every mark of the picture** (initial-f, celtic). The other 12 are proposals without tiny marks or pale parts.
* 15 of 20 give files when small visible changes are allowed. 5 of these leave nothing out: boteh, bluebell, initial-f, initial-y, celtic. Every change waits for approval.
* None gives a strict DST, because every design needs cuts.
* 14 of 20 have thread on at least 98% of the drawn area. 409 of 425 decorative openings stay open.
* All 149 files of all sizes and modes were decoded by two independent readers with equal results (149 of 149), with 0 invalid movements, hoop violations or shape violations.

Before this work, 4 of the same 20 pictures converted at all at 100 mm, and one of them kept the limits.

**What would help most:** larger or cleaner pictures, a decision whether small marks may be enlarged or left out, and a first sewn sample. More tuning on these 20 pictures would help less.

## What was tested

Twenty pictures from museum collections and Wikimedia Commons, 16 under CC0 and 4 in the public domain. They were chosen before any of them was converted. Sources, licenses, sizes and hashes are in [RIGHTS.md](../datasets/complex_artwork/RIGHTS.md) and `development.json`. The rules, limits and definitions are in [COMPLEX_ARTWORK_PROTOCOL.md](COMPLEX_ARTWORK_PROTOCOL.md).

| Picture | Title | Kind | Class |
|---|---|---|---|
| boteh | Design for Woven Paisley | paisley or ornamental motif | complex |
| columbine | Woodblock Trial Proof for a Printed Textile | floral or botanical artwork | complex |
| tulip | Design for a Printed Fabric | overlapping objects with narrow features | very complex |
| bluebell | Floral design for printed textile | floral or botanical artwork | complex |
| crown | Decorative Monogram Design | ornamental monogram | very complex |
| cipher | Decorative Monogram Designs | curved decorative lettering | complex |
| peacock | Fragment | photograph of existing embroidery | very complex |
| elephant | Fragment | traditional Indian embroidery | very complex |
| towel | Embroidered Sash (Uckur) | photograph of existing embroidery | very complex |
| pencil | Oxalis, Zinnia, and Potato Blossom, East Hampton | hand-drawn sketch | complex |
| cranes | Animals, plants, and other abstract motifs | bird, animal or detailed illustration | very complex |
| knotwork | Drawing | multicolor geometric artwork | very complex |
| silver | Design for a Woven Horizontal Border of the "Fabrique de St. Ruf," Unfinished | floral or botanical artwork | very complex |
| coral | Design for Printed Textile | overlapping objects with narrow features | very complex |
| spray | Design for an Embroidery Motif | low-resolution or antialiased artwork | complex |
| patchwork | Chakla: Cloth used to Wrap Articles of Bride's Dowry, or as a Hanging | traditional Indian embroidery | very complex |
| mandala | Nepalese Mhapuja Mandala | mandala or lattice | very complex |
| initial-f | Celtic fairy tale initial F | ornamental monogram | complex |
| initial-y | Y Zeese 1890 | curved decorative lettering | very complex |
| celtic | Celtic-knot-insquare-39crossings | mandala or lattice | complex |

Another ten pictures were reserved. A separate agent chose them, and nobody who works on the engine had seen them before their one run. Their results are in [RESERVED_ARTWORK_RESULTS.md](RESERVED_ARTWORK_RESULTS.md) and are not part of the numbers here.

## Targets

The targets of the directive, for the artwork as drawn, at maximum fidelity. Every one of the 20 designs counts in every column.

| Target | 50 mm | 100 mm | 150 mm | 200 mm | Wanted |
|---|---|---|---|---|---|
| Converted at all | 19 of 20 (95 %) | 18 of 20 (90 %) | 15 of 20 (75 %) | 13 of 20 (65 %) | 100 % |
| Converted within 180 s | 19 of 20 (95 %) | 18 of 20 (90 %) | 15 of 20 (75 %) | 13 of 20 (65 %) | 100 % |
| Complete native design | 14 of 20 (70 %) | 18 of 20 (90 %) | 15 of 20 (75 %) | 12 of 20 (60 %) | 95 % |
| At least one experimental DST | 9 of 20 (45 %) | 14 of 20 (70 %) | 8 of 20 (40 %) | 6 of 20 (30 %) | 90 % |
| – of these with every mark of the picture | 2 | 2 | 1 | 1 |  |
| – of these without tiny marks or pale parts, needs approval | 7 | 12 | 7 | 5 |  |
| Strict DST | 0 of 20 (0 %) | 0 of 20 (0 %) | 0 of 20 (0 %) | 0 of 20 (0 %) | – |
| Area with thread at least 98 % | 12 of 20 (60 %) | 14 of 20 (70 %) | 13 of 20 (65 %) | 13 of 20 (65 %) | all |
| Wrong color at most 2 % | 18 of 20 (90 %) | 18 of 20 (90 %) | 15 of 20 (75 %) | 13 of 20 (65 %) | all |
| Decorative openings kept | 177 of 182 (97 %) | 409 of 425 (96 %) | 482 of 511 (94 %) | 515 of 563 (91 %) | 95 % |
| Files with an invalid movement, hoop or shape violation | 0 | 0 | 0 | 0 | 0 |
| Files decoded by two independent readers with equal result | 27 of 27 (100 %) | 35 of 35 (100 %) | 17 of 17 (100 %) | 13 of 13 (100 %) | all |
| Median time | 72 s | 79 s | 85 s | 83 s | under 60 s |
| Longest time | 150 s | 156 s | 180 s | 161 s | 180 s |

How to read this:

* **A file is not the same as a complete design.** Most machine files exist only after leaving out marks that are smaller than one stitch, or after leaving pale parts as cloth. These files are proposals. They need the owner's approval, and none has been given.
* **Strict DST is zero by design.** Every one of these pictures needs cuts between its shapes. An ordinary DST has no confirmed way to order a cut. The limit of the format was not bypassed.
* **Experimental files** are for three machine profiles that nobody has confirmed on a machine.

## Before and after, at 100 mm

| Picture | Before | Now |
|---|---|---|
| boteh | Error after 172 s: more than 600 objects | 154 of 154 objects, 0.4 % missing, 37 s, files as a proposal |
| columbine | Error after 162 s: invalid geometry | 402 of 402 objects, 1.0 % missing, 108 s, files as a proposal |
| tulip | Error after 162 s: more than 600 objects | 560 of 560 objects, 1.1 % missing, 142 s, files as a proposal |
| bluebell | Error after 46 s: more than 600 objects | 83 of 83 objects, 0.1 % missing, 30 s, files as a proposal |
| crown | Error after 142 s: invalid geometry | Refused: more than 600 objects |
| cipher | Held, 6.6 % missing, 157 s | 125 of 125 objects, 0.8 % missing, 32 s, files as a proposal |
| peacock | Error after 123 s: invalid geometry | 437 of 437 objects, 0.4 % missing, 156 s, files as a proposal |
| elephant | Error after 10 s: connected component budget | 385 of 385 objects, 2.8 % missing, 117 s, held, no file |
| towel | Stopped after 420 s | 507 of 507 objects, 1.1 % missing, 135 s, files as a proposal |
| pencil | Stopped after 420 s | 136 of 136 objects, 2.0 % missing, 79 s, held, no file |
| cranes | Held, 10.0 % missing, 127 s | 130 of 130 objects, 0.2 % missing, 88 s, files as a proposal |
| knotwork | Error after 53 s: stroke graph budget | 484 of 484 objects, 0.7 % missing, 87 s, files as a proposal |
| silver | Stopped after 420 s | 565 of 565 objects, 2.5 % missing, 108 s, held, no file |
| coral | Error after 110 s: more than 600 objects | 310 of 310 objects, 6.5 % missing, 64 s, held, no file |
| spray | Error after 120 s: invalid geometry | 401 of 401 objects, 1.4 % missing, 52 s, files as a proposal |
| patchwork | Error after 32 s: stroke graph budget | Refused: more than 600 objects |
| mandala | Error after 44 s: invalid geometry | 48 of 48 objects, 2.0 % missing, 67 s, files as a proposal |
| initial-f | Held, 10.3 % missing, 198 s | 119 of 119 objects, 0.0 % missing, 65 s, files with every mark |
| initial-y | Stopped after 420 s | 267 of 267 objects, 0.2 % missing, 78 s, files as a proposal |
| celtic | Complete, 0.0 % missing, 72 s | 52 of 52 objects, 0.0 % missing, 38 s, files with every mark |

Before this work the engine read a scan as exact flat colors or as pale cloth with thread. Paper grain, uneven light and brush shades broke it into thousands of pieces, and most runs ended in an error. The old engine ran five designs at once and was stopped after 420 seconds, so its times are longer than they would be alone. What it could convert does not depend on that, except for the four designs that were stopped.

## Every design at 100 mm

Times were measured one design after the other, with no other conversion running. "Objects" counts those large enough to sew. "Missing", "Extra" and "Wrong color" are the fixed measures with a limit of 2% each. "Color shift" is the stricter look at color, without a limit.

| Design | Time | Objects | Missing | Extra | Wrong color | Color shift | Stitches / cuts | Files | Largest open causes |
|---|---|---|---|---|---|---|---|---|---|
| boteh | 37 s | 154 / 154 | 0.4 % | 0.1 % | 0.0 % | 0.0 % | 11397 / 153 | 3 experimental, 20 tiny marks left out | – |
| columbine | 108 s | 402 / 402 | 1.0 % | 0.3 % | 0.4 % | 5.8 % | 25764 / 388 | 2 experimental, 100 tiny marks left out, pale parts left as cloth | color too close to the ground: 1.2% of the picture hardly differs from the ground and is not sewn; controller limit: brother-pr1050x-j5: insufficient marker capacity before long travel |
| tulip | 142 s | 560 / 560 | 1.1 % | 0.0 % | 0.9 % | 4.9 % | 19167 / 554 | 2 experimental, 82 tiny marks left out, pale parts left as cloth | color too close to the ground: 8.8% of the picture hardly differs from the ground and is not sewn; controller limit: brother-pr1050x-j5: insufficient marker capacity before long travel |
| bluebell | 30 s | 83 / 83 | 0.1 % | 0.1 % | 0.0 % | 0.1 % | 8048 / 82 | 3 experimental, 5 tiny marks left out | – |
| crown | no | – | – | – | – | – | – | – | more than 600 objects: this picture has 991 separate shapes that are large enough to sew at this size. A smallest area of 1.95 mm² would keep about 510 of them |
| cipher | 32 s | 125 / 125 | 0.8 % | 2.0 % | 0.0 % | 0.1 % | 13523 / 121 | 3 experimental, 28 tiny marks left out | – |
| peacock | 156 s | 437 / 437 | 0.4 % | 0.0 % | 0.0 % | 4.0 % | 40485 / 425 | 2 experimental, 67 tiny marks left out, pale parts left as cloth | color too close to the ground: 0.4% of the picture hardly differs from the ground and is not sewn; controller limit: brother-pr1050x-j5: insufficient marker capacity before long travel |
| elephant | 117 s | 385 / 385 | 2.8 % | 0.0 % | 0.2 % | 2.4 % | 15812 / 376 | no | segmentation: 75 mm² without thread; physically unsewable detail: 35 mm² without thread |
| towel | 135 s | 507 / 507 | 1.1 % | 1.2 % | 0.0 % | 2.4 % | 29848 / 490 | 2 experimental, 49 tiny marks left out | controller limit: brother-pr1050x-j5: insufficient marker capacity before long travel |
| pencil | 79 s | 136 / 136 | 2.0 % | 10.0 % | 0.0 % | 0.9 % | 7003 / 132 | no | color reading: 10.0% thread on bare ground, mostly lines of low contrast; fine detail at edges: 6 mm² without thread |
| cranes | 88 s | 130 / 130 | 0.2 % | 0.0 % | 0.0 % | 0.0 % | 18279 / 121 | 3 experimental, 2 tiny marks left out, pale parts left as cloth | color too close to the ground: 0.5% of the picture hardly differs from the ground and is not sewn |
| knotwork | 87 s | 484 / 484 | 0.7 % | 0.0 % | 0.0 % | 3.2 % | 23601 / 476 | 3 experimental, 50 tiny marks left out | – |
| silver | 108 s | 565 / 565 | 2.5 % | 0.3 % | 0.0 % | 0.2 % | 18391 / 557 | no | physically unsewable detail: 28 mm² without thread; fine detail at edges: 25 mm² without thread |
| coral | 64 s | 310 / 310 | 6.5 % | 0.0 % | 0.0 % | 3.8 % | 17280 / 307 | no | physically unsewable detail: 344 mm² without thread |
| spray | 52 s | 401 / 401 | 1.4 % | 1.5 % | 0.0 % | 2.0 % | 13461 / 396 | 2 experimental, 74 tiny marks left out | controller limit: brother-pr1050x-j5: insufficient marker capacity before long travel |
| patchwork | no | – | – | – | – | – | – | – | more than 600 objects: this picture has 1491 separate shapes that are large enough to sew at this size. A smallest area of 2.65 mm² would keep about 510 of them |
| mandala | 67 s | 48 / 48 | 2.0 % | 0.0 % | 0.0 % | 3.1 % | 7875 / 40 | 3 experimental, 67 tiny marks left out | – |
| initial-f | 65 s | 119 / 119 | 0.0 % | 0.0 % | 1.3 % | 0.3 % | 26387 / 118 | 2 experimental | controller limit: brother-pr1050x-j5: insufficient marker capacity before long travel |
| initial-y | 78 s | 267 / 267 | 0.2 % | 0.0 % | 0.5 % | 0.6 % | 26280 / 266 | 2 experimental, 34 tiny marks left out | controller limit: brother-pr1050x-j5: insufficient marker capacity before long travel |
| celtic | 38 s | 52 / 52 | 0.0 % | 0.0 % | 0.5 % | 0.3 % | 21397 / 51 | 3 experimental | – |

| Design | Cloth color it needs | Objects sewn, of all named | Wrong color with edges | Pale parts not sewn, of the picture | Openings kept | Center line off, median / 95 % (mm) | Boundary off, median / 95 % (mm) | Rows along the visible thread | Overlap | Most landings in 0.5 mm | Stitch length (mm) | Jumps | Needle-up travel | Memory |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| boteh | #a26a33 | 154 / 174, 0 not recognized | 0.0 % | 0.2 % | 5 / 17 | 0.01 / 0.21 | 0.15 / 1.60 | 27.3 % | 0.0 % | 8 | 0.50 – 5.98 | 154 | 0.6 m | 539 MB |
| columbine | #d8c87a | 402 / 502, 0 not recognized | 1.3 % | 1.2 % | 1 / 1 | 0.01 / 0.29 | 0.15 / 1.62 | 26.2 % | 0.5 % | 10 | 0.50 – 5.99 | 389 | 2.7 m | 634 MB |
| tulip | #ced5b3 | 560 / 642, 0 not recognized | 1.6 % | 8.8 % | 22 / 22 | 0.03 / 0.22 | 0.13 / 1.62 | 18.7 % | 1.7 % | 14 | 0.50 – 5.98 | 555 | 2.5 m | 855 MB |
| bluebell | #5e5a58 | 83 / 88, 0 not recognized | 0.0 % | 0.2 % | 2 / 2 | 0.00 / 0.13 | 0.15 / 0.79 | 20.1 % | 2.7 % | 11 | 0.50 – 5.69 | 83 | 0.6 m | 314 MB |
| cipher | #ddd4cc | 125 / 153, 0 not recognized | 0.0 % | 0.0 % | 0 / 0 | 0.00 / 0.11 | 0.34 / 1.44 | – | 1.3 % | 10 | 0.50 – 5.49 | 122 | 0.6 m | 222 MB |
| peacock | #bcc0bc | 437 / 504, 0 not recognized | 0.2 % | 0.4 % | 0 / 0 | 0.00 / 0.27 | 0.12 / 0.90 | 18.3 % | 4.4 % | 13 | 0.50 – 6.01 | 426 | 2.4 m | 701 MB |
| elephant | #d6b366 | 385 / 656, 0 not recognized | 0.5 % | 0.1 % | 3 / 3 | 0.04 / 1.50 | 0.11 / 1.55 | 38.9 % | 1.9 % | 10 | 0.50 – 5.99 | 377 | 2.2 m | 489 MB |
| towel | #d5ccbe | 507 / 556, 0 not recognized | 0.0 % | 0.2 % | 16 / 16 | 0.00 / 0.12 | 0.77 / 1.60 | 42.6 % | 1.3 % | 13 | 0.50 – 5.99 | 491 | 3.1 m | 384 MB |
| pencil | #e0d1ba | 136 / 158, 0 not recognized | 0.0 % | 0.0 % | 1 / 1 | 0.04 / 0.26 | 0.39 / 0.99 | – | 1.5 % | 12 | 0.50 – 4.00 | 133 | 0.6 m | 410 MB |
| cranes | #b4b6b3 | 130 / 132, 0 not recognized | 0.0 % | 0.5 % | 127 / 128 | 0.00 / 0.11 | 0.18 / 0.92 | 25.8 % | 2.2 % | 13 | 0.50 – 5.19 | 122 | 0.6 m | 544 MB |
| knotwork | #282124 | 484 / 534, 0 not recognized | 0.4 % | 0.1 % | 0 / 0 | 0.00 / 0.20 | 0.07 / 0.63 | 66.2 % | 4.5 % | 10 | 0.50 – 3.70 | 477 | 3.3 m | 486 MB |
| silver | #825a34 | 565 / 750, 0 not recognized | 0.0 % | 0.1 % | 15 / 18 | 0.01 / 0.31 | 0.11 / 1.31 | 32.6 % | 0.9 % | 11 | 0.50 – 5.82 | 558 | 2.3 m | 499 MB |
| coral | #c3b9a6 | 310 / 2152, 0 not recognized | 0.1 % | 0.2 % | 16 / 16 | 0.00 / 1.31 | 0.15 / 0.47 | 46.2 % | 2.4 % | 10 | 0.50 – 5.96 | 308 | 1.6 m | 353 MB |
| spray | #c5bba8 | 401 / 475, 0 not recognized | 0.0 % | 0.2 % | 1 / 1 | 0.00 / 0.23 | 0.16 / 1.57 | 46.7 % | 1.8 % | 10 | 0.50 – 5.97 | 397 | 2.3 m | 327 MB |
| mandala | #ffffff | 48 / 115, 0 not recognized | 0.0 % | 0.0 % | 118 / 118 | 0.03 / 0.15 | 0.06 / 0.30 | – | 0.0 % | 10 | 0.50 – 3.45 | 41 | 0.3 m | 447 MB |
| initial-f | #ffffff | 119 / 119, 0 not recognized | 2.0 % | 0.0 % | 36 / 36 | 0.03 / 0.15 | 0.04 / 0.20 | – | 0.6 % | 9 | 0.50 – 5.96 | 119 | 1.3 m | 745 MB |
| initial-y | #b74613 | 267 / 301, 0 not recognized | 0.8 % | 0.1 % | 6 / 6 | 0.00 / 0.13 | 0.04 / 0.24 | 68.1 % | 1.8 % | 13 | 0.50 – 5.99 | 267 | 0.9 m | 750 MB |
| celtic | #ffffff | 52 / 52, 0 not recognized | 1.3 % | 0.0 % | 40 / 40 | – | 0.04 / 0.12 | – | 0.0 % | 6 | 0.50 – 3.98 | 52 | 0.4 m | 710 MB |

## Other sizes

A larger design is not automatically an easier one. More shapes are large enough to sew, so the plan gets larger. One picture pixel also gets wider: with a pixel wider than the tolerance of 0.25 mm, thread that follows the pixels exactly can count as extra. That is so for 0 of the converted designs at 50 mm, 2 of the converted designs at 100 mm, 4 of the converted designs at 150 mm, 7 of the converted designs at 200 mm.

| Design | 50 mm | 100 mm | 150 mm | 200 mm | Smallest size with a file | Width that every detail needs |
|---|---|---|---|---|---|---|
| boteh | 1.1 %, 53 too small, files | 0.4 %, 20 too small, files | 0.4 %, 75 too small, files | 0.8 %, 144 too small, files | 50 mm | 513 mm |
| columbine | 1.9 %, 63 too small, no file | 1.0 %, 100 too small, files | 0.9 %, 126 too small, files | 0.8 %, 184 too small, files | 100 mm | 851 mm |
| tulip | 2.2 %, 153 too small, no file | 1.1 %, 82 too small, files | not converted | not converted | 100 mm | 6000 mm |
| bluebell | 0.2 %, 8 too small, files | 0.1 %, 5 too small, files | 0.0 %, 7 too small, files | 0.0 %, 8 too small, files | 50 mm | 511 mm |
| crown | 1.9 %, 74 too small, files | not converted | not converted | not converted | 50 mm | 773 mm |
| cipher | 2.6 %, 17 too small, no file | 0.8 %, 28 too small, files | 0.2 %, 18 too small, no file | 0.2 %, 23 too small, no file | 100 mm | 3000 mm |
| peacock | 0.3 %, 78 too small, files | 0.4 %, 67 too small, files | 0.4 %, 56 too small, files | not converted | 50 mm | 3000 mm |
| elephant | 3.7 %, 60 too small, no file | 2.8 %, 271 too small, no file | 2.7 %, 296 too small, no file | not converted | none tested | 3898 mm |
| towel | 1.7 %, 65 too small, no file | 1.1 %, 49 too small, files | 0.4 %, 79 too small, no file | 0.3 %, 62 too small, no file | 100 mm | 3021 mm |
| pencil | 3.4 %, 6 too small, no file | 2.0 %, 22 too small, no file | 1.7 %, 27 too small, no file | 1.5 %, 58 too small, no file | none tested | 874 mm |
| cranes | 0.6 %, 3 too small, files | 0.2 %, 2 too small, files | 0.1 %, 2 too small, files | 0.1 %, 6 too small, files | 50 mm | 6000 mm |
| knotwork | 0.6 %, 25 too small, files | 0.7 %, 50 too small, files | 0.3 %, 70 too small, files | 0.2 %, 91 too small, no file | 50 mm | 787 mm |
| silver | 4.8 %, 159 too small, no file | 2.5 %, 185 too small, no file | not converted | not converted | none tested | 6000 mm |
| coral | 6.6 %, 53 too small, no file | 6.5 %, 1842 too small, no file | not converted | not converted | none tested | 3000 mm |
| spray | 3.2 %, 149 too small, no file | 1.4 %, 74 too small, files | 0.8 %, 50 too small, no file | 0.6 %, 53 too small, no file | 100 mm | 556 mm |
| patchwork | not converted | not converted | not converted | not converted | none tested | – |
| mandala | 1.9 %, 30 too small, files | 2.0 %, 67 too small, files | 2.6 %, 68 too small, no file | 1.9 %, 72 too small, files | 50 mm | 997 mm |
| initial-f | 0.1 %, 0 too small, files | 0.0 %, 0 too small, files | 0.0 %, 0 too small, no file | 0.0 %, 0 too small, no file | 50 mm | 150 mm |
| initial-y | 1.3 %, 120 too small, no file | 0.2 %, 34 too small, files | 0.3 %, 12 too small, files | 0.2 %, 13 too small, no file | 100 mm | 634 mm |
| celtic | 0.0 %, 0 too small, files | 0.0 %, 0 too small, files | 0.0 %, 0 too small, files | 0.0 %, 0 too small, files | 50 mm | 50 mm |

"Too small" counts marks below one stitch. The last column is the width at which the smallest listed mark could be sewn. It is a lower bound for that mark, not advice for the design.

* **15 of 20 designs have a machine file for the artwork as drawn at one or more sizes.** Without one at any size: elephant, pencil, silver, coral, patchwork.
* 100 mm works best for this set. At 50 mm more marks fall below one stitch. At 150 and 200 mm more designs exceed the limit of shapes, or their pictures have too few pixels.
* Files at 50 mm exist for 9 designs: boteh, bluebell, crown, peacock, cranes, knotwork, mandala, initial-f, celtic.
* No design was enlarged silently, and no smaller hoop was chosen by leaving something out.

<details><summary>All designs at 50, 150 and 200 mm</summary>

**50 mm**

| Design | Time | Objects | Missing | Extra | Wrong color | Color shift | Stitches / cuts | Files | Largest open causes |
|---|---|---|---|---|---|---|---|---|---|
| boteh | 20 s | 95 / 95 | 1.1 % | 0.0 % | 0.0 % | 0.0 % | 5348 / 94 | 3 experimental, 53 tiny marks left out | – |
| columbine | 137 s | 213 / 213 | 1.9 % | 0.1 % | 1.5 % | 7.1 % | 5815 / 206 | no | color separation: thread ink-08 does not match its color in the picture, rgb [63, 59, 47]; color too close to the ground: 1.2% of the picture hardly differs from the ground and is not sewn |
| tulip | 70 s | 220 / 220 | 2.2 % | 0.0 % | 3.5 % | 8.6 % | 6446 / 218 | no | color too close to the ground: 8.9% of the picture hardly differs from the ground and is not sewn; color separation: 3.5% wrong color |
| bluebell | 15 s | 26 / 26 | 0.2 % | 0.0 % | 0.0 % | 0.2 % | 2925 / 25 | 3 experimental, 8 tiny marks left out | – |
| crown | 140 s | 616 / 616 | 1.9 % | 0.0 % | 0.2 % | 2.6 % | 6868 / 607 | 3 experimental, 74 tiny marks left out | – |
| cipher | 76 s | 92 / 92 | 2.6 % | 0.2 % | 0.0 % | 0.1 % | 4106 / 85 | no | fine detail at edges: 5 mm² without thread; physically unsewable detail: 2 mm² without thread |
| peacock | 105 s | 210 / 210 | 0.3 % | 0.0 % | 0.2 % | 4.8 % | 15401 / 205 | 3 experimental, 78 tiny marks left out, pale parts left as cloth | color too close to the ground: 0.4% of the picture hardly differs from the ground and is not sewn |
| elephant | 87 s | 185 / 187 | 3.7 % | 0.0 % | 0.9 % | 3.2 % | 5105 / 179 | no | segmentation: 30 mm² without thread; object detail: 1 × 1.02 mm of line not reached |
| towel | 150 s | 286 / 288 | 1.7 % | 0.0 % | 0.1 % | 4.1 % | 8501 / 282 | no | object detail: 1 × penetration concentration advisory; object detail: 1 × 0.79 mm of line not reached |
| pencil | 80 s | 38 / 40 | 3.4 % | 5.8 % | 0.0 % | 1.5 % | 2487 / 39 | no | color reading: 5.8% thread on bare ground, mostly lines of low contrast; segmentation: 2 mm² without thread |
| cranes | 61 s | 31 / 31 | 0.6 % | 0.0 % | 0.0 % | 0.0 % | 2868 / 30 | 3 experimental, 3 tiny marks left out, pale parts left as cloth | color too close to the ground: 0.5% of the picture hardly differs from the ground and is not sewn |
| knotwork | 44 s | 172 / 172 | 0.6 % | 0.0 % | 0.4 % | 2.3 % | 3176 / 171 | 3 experimental, 25 tiny marks left out | – |
| silver | 72 s | 223 / 223 | 4.8 % | 0.0 % | 0.0 % | 0.2 % | 5999 / 214 | no | fine detail at edges: 14 mm² without thread; physically unsewable detail: 14 mm² without thread |
| coral | 90 s | 283 / 284 | 6.6 % | 0.0 % | 0.0 % | 4.5 % | 8796 / 282 | no | segmentation: 74 mm² without thread; object detail: 1 × penetration concentration advisory |
| spray | 32 s | 225 / 225 | 3.2 % | 0.5 % | 0.0 % | 2.2 % | 4669 / 219 | no | physically unsewable detail: 16 mm² without thread; fine detail at edges: 4 mm² without thread |
| patchwork | no | – | – | – | – | – | – | – | more than 600 objects: this picture has 699 separate shapes that are large enough to sew at this size. A smallest area of 0.65 mm² would keep about 510 of them |
| mandala | 48 s | 21 / 21 | 1.9 % | 0.0 % | 0.0 % | 3.4 % | 3355 / 20 | 3 experimental, 30 tiny marks left out | – |
| initial-f | 39 s | 71 / 71 | 0.1 % | 0.0 % | 1.7 % | 0.5 % | 5970 / 70 | 3 experimental | – |
| initial-y | 137 s | 178 / 179 | 1.3 % | 0.0 % | 1.0 % | 0.9 % | 7960 / 168 | no | satin or fill construction: 1 × coverage below target |
| celtic | 27 s | 40 / 40 | 0.0 % | 0.0 % | 1.6 % | 0.7 % | 6169 / 39 | 3 experimental | – |

**150 mm**

| Design | Time | Objects | Missing | Extra | Wrong color | Color shift | Stitches / cuts | Files | Largest open causes |
|---|---|---|---|---|---|---|---|---|---|
| boteh | 42 s | 171 / 171 | 0.4 % | 0.7 % | 0.0 % | 0.0 % | 19138 / 170 | 3 experimental, 75 tiny marks left out | – |
| columbine | 114 s | 455 / 455 | 0.9 % | 0.5 % | 0.2 % | 4.7 % | 47254 / 453 | 1 experimental, 126 tiny marks left out, pale parts left as cloth | color too close to the ground: 1.2% of the picture hardly differs from the ground and is not sewn; controller limit: brother-pr1050x-j5: insufficient marker capacity before long travel |
| tulip | no | – | – | – | – | – | – | – | more than 600 objects: this picture has 642 separate shapes that are large enough to sew at this size. A smallest area of 0.85 mm² would keep about 510 of them |
| bluebell | 42 s | 89 / 89 | 0.0 % | 0.2 % | 0.0 % | 0.0 % | 12630 / 88 | 2 experimental, 7 tiny marks left out | controller limit: brother-pr1050x-j5: insufficient marker capacity before long travel |
| crown | no | – | – | – | – | – | – | – | more than 600 objects: this picture has 1135 separate shapes that are large enough to sew at this size. A smallest area of 4.3 mm² would keep about 510 of them |
| cipher | 40 s | 128 / 128 | 0.2 % | 2.4 % | 0.0 % | 0.1 % | 24636 / 126 | no | insufficient source resolution: 2.4% thread on bare ground, one picture pixel is 0.56 mm |
| peacock | 180 s | 538 / 538 | 0.4 % | 0.0 % | 0.0 % | 3.8 % | 73456 / 530 | 2 experimental, 56 tiny marks left out, pale parts left as cloth | color too close to the ground: 0.4% of the picture hardly differs from the ground and is not sewn; controller limit: brother-pr1050x-j5: insufficient marker capacity before long travel |
| elephant | 130 s | 626 / 626 | 2.7 % | 0.1 % | 0.1 % | 2.5 % | 30380 / 621 | no | segmentation: 165 mm² without thread; physically unsewable detail: 68 mm² without thread |
| towel | 174 s | 566 / 566 | 0.4 % | 2.9 % | 0.0 % | 2.2 % | 61063 / 560 | no | insufficient source resolution: 2.9% thread on bare ground, one picture pixel is 0.36 mm |
| pencil | 75 s | 199 / 199 | 1.7 % | 13.4 % | 0.0 % | 0.9 % | 14262 / 193 | no | color reading: 13.4% thread on bare ground, mostly lines of low contrast |
| cranes | 85 s | 88 / 88 | 0.1 % | 0.0 % | 0.0 % | 0.0 % | 35488 / 87 | 3 experimental, 2 tiny marks left out, pale parts left as cloth | color too close to the ground: 0.5% of the picture hardly differs from the ground and is not sewn |
| knotwork | 104 s | 624 / 624 | 0.3 % | 0.1 % | 0.0 % | 3.3 % | 37853 / 620 | 2 experimental, 70 tiny marks left out | controller limit: brother-pr1050x-j5: insufficient marker capacity before long travel |
| silver | no | – | – | – | – | – | – | – | more than 750 objects: touching shapes had to be divided. A smallest area of 0.7 mm² would keep about 480 of 621 shapes |
| coral | no | – | – | – | – | – | – | – | more than 600 objects: this picture has 2047 separate shapes that are large enough to sew at this size. A smallest area of 0.75 mm² would keep about 510 of them |
| spray | 62 s | 463 / 463 | 0.8 % | 2.9 % | 0.0 % | 2.2 % | 23113 / 462 | no | insufficient source resolution: 2.9% thread on bare ground, one picture pixel is 0.40 mm |
| patchwork | no | – | – | – | – | – | – | – | more than 600 objects: this picture has 1828 separate shapes that are large enough to sew at this size. A smallest area of 5.55 mm² would keep about 510 of them |
| mandala | 126 s | 105 / 105 | 2.6 % | 0.0 % | 0.0 % | 2.8 % | 13739 / 100 | no | fine detail at edges: 75 mm² without thread |
| initial-f | 73 s | 110 / 110 | 0.0 % | 0.0 % | 0.6 % | 0.1 % | 41838 / 109 | no | controller limit: brother-pr1050x-j5: insufficient marker capacity before long travel; controller limit: melco-summit-j4: missing or unintended controller cut or color change |
| initial-y | 100 s | 314 / 314 | 0.3 % | 0.1 % | 0.3 % | 0.5 % | 40528 / 313 | 1 experimental, 12 tiny marks left out | controller limit: brother-pr1050x-j5: insufficient marker capacity before long travel; controller limit: brother-pr1050x-j8: insufficient marker capacity before long travel |
| celtic | 46 s | 52 / 52 | 0.0 % | 0.0 % | 0.2 % | 0.5 % | 31735 / 51 | 3 experimental | – |

**200 mm**

| Design | Time | Objects | Missing | Extra | Wrong color | Color shift | Stitches / cuts | Files | Largest open causes |
|---|---|---|---|---|---|---|---|---|---|
| boteh | 47 s | 200 / 200 | 0.8 % | 1.5 % | 0.0 % | 0.0 % | 29184 / 199 | 1 experimental, 144 tiny marks left out | controller limit: brother-pr1050x-j5: insufficient marker capacity before long travel; controller limit: brother-pr1050x-j8: insufficient marker capacity before long travel |
| columbine | 122 s | 493 / 493 | 0.8 % | 1.6 % | 0.2 % | 5.1 % | 60991 / 492 | 1 experimental, 184 tiny marks left out, pale parts left as cloth | color too close to the ground: 1.2% of the picture hardly differs from the ground and is not sewn; controller limit: brother-pr1050x-j5: insufficient marker capacity before long travel |
| tulip | no | – | – | – | – | – | – | – | more than 600 objects: this picture has 642 separate shapes that are large enough to sew at this size. A smallest area of 1.5 mm² would keep about 510 of them |
| bluebell | 39 s | 81 / 81 | 0.0 % | 0.2 % | 0.0 % | 0.0 % | 19034 / 80 | 2 experimental, 8 tiny marks left out | controller limit: brother-pr1050x-j5: insufficient marker capacity before long travel |
| crown | no | – | – | – | – | – | – | – | more than 600 objects: this picture has 1183 separate shapes that are large enough to sew at this size. A smallest area of 7.55 mm² would keep about 510 of them |
| cipher | 49 s | 177 / 177 | 0.2 % | 2.5 % | 0.0 % | 0.1 % | 29765 / 175 | no | insufficient source resolution: 2.5% thread on bare ground, one picture pixel is 0.75 mm |
| peacock | no | – | – | – | – | – | – | – | document of 38.2 MB, allowed are 32 MB |
| elephant | no | – | – | – | – | – | – | – | more than 600 objects: this picture has 727 separate shapes that are large enough to sew at this size. A smallest area of 0.75 mm² would keep about 510 of them |
| towel | 161 s | 587 / 587 | 0.3 % | 3.8 % | 0.0 % | 2.2 % | 84999 / 584 | no | insufficient source resolution: 3.8% thread on bare ground, one picture pixel is 0.48 mm |
| pencil | 89 s | 274 / 274 | 1.5 % | 21.7 % | 0.0 % | 0.9 % | 31235 / 259 | no | color reading: 21.7% thread on bare ground, mostly lines of low contrast |
| cranes | 78 s | 97 / 97 | 0.1 % | 0.0 % | 0.0 % | 0.0 % | 46081 / 96 | 3 experimental, 6 tiny marks left out, pale parts left as cloth | color too close to the ground: 0.5% of the picture hardly differs from the ground and is not sewn |
| knotwork | 120 s | 653 / 654 | 0.2 % | 0.3 % | 0.0 % | 3.4 % | 54269 / 651 | no | object detail: 1 × penetration concentration advisory |
| silver | no | – | – | – | – | – | – | – | more than 750 objects: touching shapes had to be divided. A smallest area of 1.9 mm² would keep about 396 of 621 shapes |
| coral | no | – | – | – | – | – | – | – | more than 600 objects: this picture has 2047 separate shapes that are large enough to sew at this size. A smallest area of 1.25 mm² would keep about 510 of them |
| spray | 83 s | 508 / 508 | 0.6 % | 4.4 % | 0.0 % | 2.0 % | 34179 / 506 | no | insufficient source resolution: 4.4% thread on bare ground, one picture pixel is 0.54 mm |
| patchwork | no | – | – | – | – | – | – | – | more than 600 objects: this picture has 1920 separate shapes that are large enough to sew at this size. A smallest area of 9.85 mm² would keep about 510 of them |
| mandala | 95 s | 263 / 263 | 1.9 % | 0.0 % | 0.0 % | 3.0 % | 29356 / 230 | 3 experimental, 72 tiny marks left out | – |
| initial-f | 79 s | 91 / 91 | 0.0 % | 0.0 % | 0.9 % | 0.2 % | 55316 / 90 | no | controller limit: brother-pr1050x-j5: insufficient marker capacity before long travel; controller limit: melco-summit-j4: missing or unintended controller cut or color change |
| initial-y | 128 s | 345 / 345 | 0.2 % | 0.0 % | 0.6 % | 0.6 % | 57527 / 344 | no | controller limit: brother-pr1050x-j5: insufficient marker capacity before long travel; controller limit: melco-summit-j4: missing or unintended controller cut or color change |
| celtic | 54 s | 52 / 52 | 0.0 % | 0.0 % | 1.1 % | 0.5 % | 42177 / 51 | 3 experimental | – |

</details>

## Three modes

| Mode | What it does | What it may change |
|---|---|---|
| Maximum fidelity | The artwork as read | Nothing. Marks that are too small stay listed |
| Optimized at the same size | Offers changes such as a slightly larger dot or a wider gap | Every change is visible and waits for approval |
| Enlarged | Reads the picture again at 200 mm, then offers changes there | The size, and the offered changes |

| Picture | As drawn, 100 mm | Optimized, 100 mm | Enlarged and optimized, 200 mm |
|---|---|---|---|
| boteh | 154 sewn, 20 too small, 0.4 % missing, 3 files | 174 sewn, 0 too small, 0.6 % missing, 3 files | 343 sewn, 1 too small, 0.8 % missing, 1 files |
| columbine | 402 sewn, 100 too small, 1.0 % missing, 2 files | 488 sewn, 14 too small, 0.9 % missing, 2 files | – |
| tulip | 560 sewn, 82 too small, 1.1 % missing, 2 files | 629 sewn, 13 too small, 1.0 % missing, 2 files | – |
| bluebell | 83 sewn, 5 too small, 0.1 % missing, 3 files | 88 sewn, 0 too small, 0.0 % missing, 3 files | 89 sewn, 0 too small, 0.0 % missing, 1 files |
| crown | not converted | – | – |
| cipher | 125 sewn, 28 too small, 0.8 % missing, 3 files | 152 sewn, 1 too small, 0.5 % missing, 3 files | 200 sewn, 0 too small, 0.1 % missing, 0 files |
| peacock | 437 sewn, 67 too small, 0.4 % missing, 2 files | 474 sewn, 30 too small, 0.4 % missing, 2 files | – |
| elephant | 385 sewn, 271 too small, 2.8 % missing, 0 files | 620 sewn, 36 too small, 2.1 % missing, 0 files | – |
| towel | 507 sewn, 49 too small, 1.1 % missing, 2 files | 547 sewn, 9 too small, 1.3 % missing, 2 files | – |
| pencil | 136 sewn, 22 too small, 2.0 % missing, 0 files | 155 sewn, 3 too small, 1.7 % missing, 0 files | – |
| cranes | 130 sewn, 2 too small, 0.2 % missing, 3 files | 132 sewn, 0 too small, 0.2 % missing, 3 files | 103 sewn, 0 too small, 0.1 % missing, 3 files |
| knotwork | 484 sewn, 50 too small, 0.7 % missing, 3 files | 527 sewn, 7 too small, 0.7 % missing, 3 files | – |
| silver | 565 sewn, 185 too small, 2.5 % missing, 0 files | 729 sewn, 21 too small, 1.7 % missing, 3 files | – |
| coral | 310 sewn, 1842 too small, 6.5 % missing, 0 files | not converted | – |
| spray | 401 sewn, 74 too small, 1.4 % missing, 2 files | 467 sewn, 8 too small, 1.2 % missing, 2 files | – |
| patchwork | not converted | – | – |
| mandala | 48 sewn, 67 too small, 2.0 % missing, 3 files | 61 sewn, 54 too small, 1.9 % missing, 3 files | – |
| initial-f | 119 sewn, 0 too small, 0.0 % missing, 2 files | 119 sewn, 0 too small, 0.0 % missing, 2 files | 91 sewn, 0 too small, 0.0 % missing, 0 files |
| initial-y | 267 sewn, 34 too small, 0.2 % missing, 2 files | 301 sewn, 0 too small, 0.1 % missing, 2 files | 356 sewn, 2 too small, 0.2 % missing, 0 files |
| celtic | 52 sewn, 0 too small, 0.0 % missing, 3 files | 52 sewn, 0 too small, 0.0 % missing, 3 files | 52 sewn, 0 too small, 0.0 % missing, 3 files |

The last column was run only for designs whose optimized run at 100 mm stayed within 180 seconds. This rule was set before the run. "–" means not run. Files count machine profiles, three at most.

### Simplified pictures

When a picture has more than 600 shapes, the engine refuses it and names a smallest area. These runs used that area. Shapes below it are joined to their surroundings, so the result is a simplified picture and needs approval.

| Design | Time | Objects | Missing | Extra | Wrong color | Color shift | Stitches / cuts | Files | Largest open causes |
|---|---|---|---|---|---|---|---|---|---|
| tulip, 150 mm | 164 s | 652 / 652 | 1.1 % | 0.2 % | 0.7 % | 5.2 % | 41406 / 642 | 2 experimental, 79 tiny marks left out, pale parts left as cloth | color too close to the ground: 8.8% of the picture hardly differs from the ground and is not sewn; controller limit: brother-pr1050x-j5: insufficient marker capacity before long travel |
| tulip, 200 mm | 158 s | 661 / 661 | 0.4 % | 0.9 % | 0.5 % | 5.3 % | 58399 / 660 | 1 experimental, 113 tiny marks left out, pale parts left as cloth | color too close to the ground: 8.8% of the picture hardly differs from the ground and is not sewn; controller limit: brother-pr1050x-j5: insufficient marker capacity before long travel |
| crown, 100 mm | 187 s | 668 / 668 | 1.1 % | 0.0 % | 0.2 % | 2.2 % | 30239 / 641 | 2 experimental, 52 tiny marks left out | controller limit: brother-pr1050x-j5: insufficient marker capacity before long travel |
| crown, 150 mm | 144 s | 635 / 635 | 1.0 % | 0.3 % | 0.1 % | 1.9 % | 57093 / 629 | 2 experimental, 72 tiny marks left out | controller limit: brother-pr1050x-j5: insufficient marker capacity before long travel |
| crown, 200 mm | 150 s | 654 / 654 | 1.5 % | 1.0 % | 0.1 % | 1.8 % | 78732 / 653 | 1 experimental, 87 tiny marks left out | controller limit: brother-pr1050x-j5: insufficient marker capacity before long travel; controller limit: brother-pr1050x-j8: insufficient marker capacity before long travel |
| elephant, 200 mm | 134 s | 678 / 678 | 2.7 % | 0.3 % | 0.1 % | 2.4 % | 43272 / 674 | no | segmentation: 256 mm² without thread; physically unsewable detail: 167 mm² without thread |
| silver, 150 mm | 135 s | 672 / 672 | 1.7 % | 1.6 % | 0.0 % | 0.2 % | 34422 / 663 | 3 experimental, 304 tiny marks left out | – |
| silver, 200 mm | 129 s | 702 / 702 | 1.8 % | 3.1 % | 0.0 % | 0.2 % | 50059 / 691 | no | insufficient source resolution: 3.1% thread on bare ground, one picture pixel is 0.30 mm |
| coral, 150 mm | 71 s | 328 / 328 | 6.7 % | 0.1 % | 0.0 % | 3.8 % | 30168 / 320 | no | physically unsewable detail: 796 mm² without thread |
| coral, 200 mm | no | – | – | – | – | – | – | – | more than 750 objects: touching shapes had to be divided. A smallest area of 2.95 mm² would keep about 505 of 2050 shapes |
| patchwork, 50 mm | 132 s | 487 / 488 | 1.0 % | 0.0 % | 5.4 % | 12.7 % | 12144 / 483 | no | color separation: 5.4% wrong color; color too close to the ground: 1.5% of the picture hardly differs from the ground and is not sewn |
| patchwork, 100 mm | 179 s | 678 / 678 | 0.8 % | 1.3 % | 5.2 % | 11.4 % | 41259 / 654 | no | color separation: 5.2% wrong color; color too close to the ground: 1.5% of the picture hardly differs from the ground and is not sewn |
| patchwork, 150 mm | no | – | – | – | – | – | – | – | document of 32.3 MB, allowed are 32 MB |
| patchwork, 200 mm | no | – | – | – | – | – | – | – | document of 44.2 MB, allowed are 32 MB |

## Why designs fail

| Largest open cause | 50 mm | 100 mm | 150 mm | 200 mm |
|---|---|---|---|---|
| none: every limit kept, all three profiles | 7 | 6 | 2 | 2 |
| too many separate shapes | 1 | 2 | 5 | 6 |
| color too close to the ground | 3 | 4 | 3 | 2 |
| controller limit | – | 4 | 4 | 4 |
| insufficient source resolution | – | – | 3 | 3 |
| segmentation | 2 | 1 | 1 | – |
| color reading | 1 | 1 | 1 | 1 |
| fine detail at edges | 2 | – | 1 | – |
| physically unsewable detail | 1 | 2 | – | – |
| object detail | 1 | – | – | 1 |
| color separation | 1 | – | – | – |
| satin or fill construction | 1 | – | – | – |
| resource limit | – | – | – | 1 |

What each cause means here:

* **Physically unsewable detail.** The coral flower has about 1,800 dots and hatch lines below one stitch at 100 mm. In the silver spray it is the fine netting inside the leaves. No setting can sew them at this size. A larger design or an approved simplification can.
* **Source resolution.** The cipher is only 300 pixels wide. At 150 and 200 mm one of its pixels is wider than the tolerance of 0.25 mm, so thread that follows the pixels exactly still counts as extra. A better scan is the only honest fix.
* **Color reading.** The pencil sheet has faint lines that are less than 45 of 255 darker than the paper. The engine sews them, and the fixed measure counts them as thread on bare paper. The definition was not changed to hide this.
* **Segmentation.** The elephant is a photograph of woven cloth. The missing thread is weave grain and the shadow beside gold thread.
* **Color separation.** The patchwork has 1,491 shapes at 100 mm. Joining the small ones moves some of them to a neighbor's color.
* **Controller limits.** Ordinary DST has no confirmed way to order a cut, so strict DST stays blocked. The profile `brother-pr1050x-j5` also refuses long moves that its marker count cannot carry.
* **Resource limits.** Above 600 shapes, or 750 after a painting was divided, the engine stops and names a smallest area. A native document may have 32 MB, which is about 90,000 stitches.

## What the pictures show and the numbers do not

Every result was also looked at. These faults do not appear in the fixed measures, or only as a small number:

* **The design needs the right cloth.** The background of a picture is read as cloth and gets no thread. The initial Y is white, lilac and black thread on orange cloth, and on white cloth it would nearly vanish. The cloth color of every design is in the second table and in the comparison page.
* **Pale parts are missing.** The white petals of the tulip, the tan stems of the columbine and the pale petals of the rose spray hardly differ from the paper. They are named, but not sewn.
* **The peacock is sewn on the wrong cloth.** The gray wall of the photograph was read as cloth, so the gold cloth itself became a large sewn area.
* **The elephant loses gold on gold.** Gold thread on gold cloth has almost no contrast.
* **Flowers of the towel turn gray.** Its blue bells come out as dark gray, and thin stems have gaps.
* **Navy ground of the patchwork is open.** It was read as cloth. The small mirrors and dots inside it are mostly gone.
* **Painted shading becomes flat.** Petals of the coral flower and the leaves of the rose spray lose their fine hatching or brush strokes.
* **Stitch direction does not follow the picture.** In the four photographs of real embroidery, 18 to 43% of the rows lie within 25 degrees of the visible thread. Chance alone would give about 28%. The engine chooses directions for a stable sewing path, not to copy the original.
* **Specks and scratches can be sewn.** The columbine has a few small green marks that are specks of the paper. The paisley has two thin lines on the right that are scratches in the sheet.
* **Small sizes show fine gaps.** At 50 mm the celtic design has light slivers between green and black. They are narrower than the tolerance of 0.25 mm, so the measure reports 0.0% missing.

## What was improved

None of these changes knows the name of a picture. No limit was changed.

| Problem in real artwork | Change |
|---|---|
| Paper grain, uneven light and brush shades split shapes | A new reading reduces scans and photographs to solid thread colors. It follows the ground, evens out slow changes of light and drops blends of two neighbors (`painted.py`) |
| Shapes that only touch became one shape without a stitch path | They are divided at their narrow necks (`necks.py`) |
| Small marks got lost when a large picture was reduced | The full picture is searched again, with the same rule that the comparison uses |
| Dots of about 1 mm stayed half open | A dot tries more stitch directions, from every start |
| Thin lines ended before their tip, and tight curls had no first stitch | Paths get landings at the open places, or start from another end |
| Two threads of one hue were merged. Olive leaves became gold | Colors that are equally light and differ in hue stay separate |
| Touching edges of one thread contradicted each other and stopped the conversion | Only such edges are turned around. A loop between different threads is still an error |
| Ordering several hundred objects took minutes | The search looks at many moves at once, with the same result |
| A dot beside a listed dot was neither sewn nor listed | Every dot gets a line of its own |
| Enlarging marks could hide another mark, or leave no possible order of the threads | Such a change is taken back, and the mark stays listed. The optimized mode also works with more than 500 changes and needs about 29% less time in the median |
| Pale parts vanished without a word | They are named with color and share. They are still not sewn |

## Artificial intelligence

The directive asks for vision models only if reading the picture is the main bottleneck. It no longer is. The largest open causes are detail below stitch size, picture resolution, colors close to the ground, and the limits of the controllers. A model that outlines objects cannot add picture pixels, make a 0.2 mm line sewable or let an ordinary DST order a cut. No model was therefore tested or added. The engine still needs no model, no GPU and no network.

One case could justify such a test later: telling the cloth of a photographed textile from the wall behind it, as in the peacock.

## Safety and regression

| Check | Result |
|---|---|
| Unit, engine and Studio tests | 921 passed, 0 failed, 52 skipped. Most of the skipped ones need the hosted services and ran in the next line. The others need a POSIX system or private files of the owner |
| Hosted tests with private PostgreSQL and Redis | 74 passed |
| Historical DST files | 142 of 142 byte-identical |
| Known native conversions | 23 of 23 supported, and every DST is byte-identical to the run before the last changes |
| Earlier 26 designs and sizes against `695d3b8` | 0 stitches different. One changed only in the advised widths of its list |
| Private references A, B and C | 0 stitches different. The open proposals for A are the same |
| Machine files of this challenge | 149 files, 149 equal in two independent readers, 0 violations |

No limit for stitch length, density, movement, hoop or coverage was changed. A file is only written when its decoded movements match the plan. In this run the controller check refused 52 experimental files, almost all because a long move does not fit the marker count of that machine. A refused file is not repaired and not written.

## Physical samples to sew first

Nothing was sewn. If a qualified operator is available, this order gives the most information for the least effort. All files are experimental. The operator has to confirm cuts and color changes on the machine first, with the earlier packets of single shapes.

| Design | What it shows | Stitches | Cuts | Threads | Files for | Cloth | Approval needed for |
|---|---|---|---|---|---|---|---|
| celtic, 50 mm | Smallest complete file. Bands that cross, open gaps, cuts | 6169 | 39 | 2 | pr1050x-j5, summit-j4, pr1050x-j8 | #ffffff | nothing |
| celtic, 100 mm | The same at full size. Shows what the size changes | 21397 | 51 | 2 | pr1050x-j5, summit-j4, pr1050x-j8 | #ffffff | nothing |
| bluebell, 100 mm, optimized | Few parts, satin and thin stems | 8262 | 87 | 4 | pr1050x-j5, summit-j4, pr1050x-j8 | #5e5a58 | the proposed changes |
| initial-f, 100 mm | Lettering with every mark, dense layers | 26387 | 118 | 5 | summit-j4, pr1050x-j8 | #ffffff | nothing |
| boteh, 100 mm, optimized | Paisley, one thread, many small shapes | 12604 | 173 | 1 | pr1050x-j5, summit-j4, pr1050x-j8 | #a26a33 | the proposed changes |
| cranes, 100 mm, optimized | Animals with many small openings | 17982 | 123 | 1 | pr1050x-j5, summit-j4, pr1050x-j8 | #b4b6b3 | the proposed changes, pale parts left as cloth |
| mandala, 100 mm | Long thin lines and rings | 7875 | 40 | 1 | pr1050x-j5, summit-j4, pr1050x-j8 | #ffffff | leaving out 67 tiny marks |

## The ten reserved pictures

The owner allowed their one run at the frozen commit `118c265`. It took place on 2026-12-25. At 100 mm, 8 of 10 convert and 4 give experimental files, against 18 and 14 of 20 here. All results are in [RESERVED_ARTWORK_RESULTS.md](RESERVED_ARTWORK_RESULTS.md). The hash of the list is `6717cd686589fa49388892ab68d697494d07b34e5618c32d471f5d14011872bb`.

**One disclosed slip.** On 2026-12-24 a command printed the names of the five top fields of the reserved list: `schema`, `set`, `selected_by`, `date`, `cases`. No picture, title or category was shown.

The numbers above are development results. The engine was improved while looking at these 20 pictures. The ten reserved ones confirmed that new artwork does worse.

## Open items, the most useful first

For the owner:

1. **Sew a first sample.** Start with the celtic design at 50 mm. Everything about real thread is still a model.
2. **Supply new customer artwork with confirmed rights.** The ten reserved pictures have had their run, so the next claim about unseen artwork needs a new set.
3. **Decide about small marks:** enlarge them, leave them out, or sew a larger design. Each proposal is listed with its reason in `row.json` of the optimized run, and Studio shows the same list for any design that is opened there.
4. **Supply better pictures** where they exist. The cipher, the towel and the rose spray gain most.

For development:

1. Offer to sew pale parts that lie inside the artwork, as in the tulip. Today they are only named.
2. Let the user choose the smallest area in Studio. The engine already names it when it refuses a picture, but Studio has no field for it.
3. Tell the cloth in a photograph from the wall behind it. The peacock needs this.
4. Shorten the optimized mode. It needs up to ten minutes on the largest designs, and the coral flower with 1,842 tiny marks reached the limit of 15 minutes.
5. Follow the direction of visible thread in photographs of embroidery.
6. Store large native designs in less space. Above about 90,000 stitches a document exceeds 32 MB, as in the peacock at 200 mm.
7. Find out why the Melco check refuses the initial F at 150 mm. It reports a cut or color change that is not in the plan. No file is written, so this is safe, but the design should convert.

## Where everything is

| What | Where |
|---|---|
| Interactive comparison with zoom, all views and overlays | `index.html` in the evidence folder `evidence/complex/run` |
| Native design, files and measurements of each run | One folder per design and size, with `row.json` |
| Tables of this report | `python scripts/complex_summary.py RUN` |
| Run again | `python scripts/complex_challenge.py run OUTPUT --sizes 50,100,150,200 --optimized 100,200` |
