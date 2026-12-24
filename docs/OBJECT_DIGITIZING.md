# Object digitizing

StitchAI can read a picture as embroidery objects before it plans stitches. An object is a line drawing, a column, a fill, a ring, a lattice or a small mark. The older color region path is unchanged and stays the default for hosted jobs. No result here has been sewn.

## From picture to stitches

| Step | Module | What it does |
|---|---|---|
| Read colors | `imaging` | Keeps exact colors in flat artwork. In photographs, light and shadow of one hue become one thread. |
| Find objects | `interpret`, `stroke_graph`, `ruling`, `mesh` | Splits each color into lines, columns and broad areas, straightens ruled lines, sets an embroidery hoop aside. |
| Find structure | `folds`, `rings`, `grids` | Divides scrolls along the dark grooves between their columns. Reads ring systems and small colored grids whole. |
| Order layers | `layer_order` | Uses interrupted outlines as evidence. Hidden edges are marked as inferred. |
| Store | `object_graph` | A typed, versioned document with evidence, intent, review state and edits. |
| Sew | `linework`, `column_satin`, `direction_fill`, `travel` | Plans each object. Every full segment is checked against its own shape. |
| Join | `hidden_travel` | Joins pieces of one thread below stitches that are sewn later. Nothing visible is added. |
| Sequence | `object_order` | Shortens moves after cuts. Thread blocks and layers are never traded for that. |
| Compare | `source_audit`, `fidelity` | Measures the finished stitches against the raw source pixels. |
| Explain | `size_limits`, `design_modes` | Says why a detail cannot be sewn as drawn, and builds the three modes. |
| Prepare | `fabric` | Optional. Widens objects and adds foundation as a new version. |

The graph never stores stitches. Equal input gives an equal graph and equal native bytes. A saved edit names the exact graph it was made for and is refused for any other. STAI 1.0.0 is unchanged, and the same verifier rebuilds and compares every native file.

The planner uses NumPy, Pillow and Shapely, which were already required. It needs no GPU, no model weights and no network.

## When a design is held

A design stays in review when any of these is true. The limits describe a comparison with the picture. They are not an accuracy score.

* More than 2% of the drawn area has no thread, or more than 2% of the thread lies on bare ground. The position tolerance is 0.75 source pixel, at least 0.25 mm.
* More than 2% of the drawn area has another color (CIE76 above 30), or a thread differs by more than 15 from the usual solid color below it.
* A separate source mark has no thread and is not listed.
* An object is less than 95% covered.
* A mark is smaller than one stitch. Studio lists it with the design width it needs. The user enlarges the design, accepts a proposal, or accepts leaving it out. Nothing drops it silently.

A picture blends a thin line with the cloth, and two threads where they meet. There, any blend of the two counts as the right color. The report also keeps the number without this allowance.

## Three modes

| Mode | What it does |
|---|---|
| Maximum fidelity | The artwork as read, at the given size. Details below one stitch stay listed. |
| Optimized at this size | Proposes visible changes one by one. Examples are enlarging a tiny mark or keeping a narrow opening visible. Each accepted change is a version of its own. |
| Enlarged | Reads the picture again at a larger width and plans every physical value anew. |

A mark is enlarged by up to three times. If it needs more, the only proposal is to leave it out, and that is never applied by itself. Two similar threads are never merged without a decision. A machine file made from proposed changes goes to an `experimental` folder.

`size_limits` names one cause for each detail: too small for thread, too coarse in the picture, solved by another stitch type, waiting for a decision, or an engine fault. Widths come from trial plans.

## Results

Development and challenge designs come from the disclosed manifests. The independent cohort stays locked. J5 and J8 are experimental Brother PR1050X profiles with a jump count of five and eight. J4 is the experimental Melco SUMMIT profile. Every file was decoded by the project's reader and by pyembroidery. No decoded stitch left its shape.

| Set | Native | Strict DST | J5 | J4 | J8 |
|---|---:|---:|---:|---:|---:|
| Challenge, 7 designs | 7 | 0 | 6 | 7 | 7 |
| Development, 16 designs | 16 | 9 | 16 | 16 | 16 |
| Own ornaments, 3 designs | 2 | 0 | 1 | 2 | 2 |

Before this work J5 carried 22 of the 23 disclosed designs and J4 carried 21. Strict DST counts the object path alone. Automatic mode keeps the region result where that is complete, so all nine earlier strict files remain. A replay of the region path gave 142 of 142 identical files.

Diya still has no J5 file, because two red parts lie 40.7 mm apart. The lattice monogram waits for a decision on six very small marks and one speck.

### References

The owner supplied three designs as screenshots. The picture files are private and not in the repository. `datasets/object_references/manifest.json` holds their hashes. Files of commit `2d77a1e` and new files, both measured with today's comparison:

| At the original size | A before | A now | B before | B now | C before | C now |
|---|---:|---:|---:|---:|---:|---:|
| Marks without thread | 6 | 4 | 28 | 0 | 0 | 0 |
| Openings kept | 177 of 184 | 178 of 184 | 136 of 149 | 148 of 148 | 47 of 52 | 48 of 52 |
| Open area kept | 87.6% | 91.8% | 95.8% | 98.4% | 78.0% | 78.2% |
| Without thread | 0.19% | 0.06% | 1.21% | 1.59% | 1.62% | 0.58% |
| Other color | 0.61% | 0.43% | 2.21% | 0.46% | 0.00% | 0.00% |
| Other color, no allowance | 3.59% | 3.64% | 4.83% | 5.69% | 0.00% | 0.00% |
| Stitches | 12,741 | 15,018 | 12,166 | 9,659 | 4,320 | 4,891 |
| Cuts | 53 | 33 | 115 | 59 | 12 | 13 |

All modes:

| | A fidelity | A optimized | A enlarged | B at 96 mm | B enlarged | C at 96 mm | C doubled |
|---|---:|---:|---:|---:|---:|---:|---:|
| Size, mm | 90 × 107.9 | 90 × 107.9 | 193.1 × 231.5 | 96 × 100.1 | 212.5 × 221.7 | 96 × 79.6 | 192 × 159.2 |
| State | review | supported | supported | supported | supported | supported | review |
| Marks without thread | 4 | 0 | 0 | 0 | 0 | 0 | 0 |
| Openings kept | 178 of 184 | 182 of 184 | 186 of 187 | 148 of 148 | 148 of 148 | 48 of 52 | 48 of 48 |
| Without thread | 0.06% | 0.06% | 0.09% | 1.59% | 0.85% | 0.58% | 1.03% |
| Other color | 0.43% | 0.43% | 0.39% | 0.46% | 0.49% | 0.00% | 0.00% |
| Line position, 95th percentile, mm | 0.09 | 0.10 | 0.08 | 0.03 | 0.94 | 0.13 | 0.08 |
| Edge position, median, mm | 0.15 | 0.15 | 0.21 | 0.14 | 0.27 | 0.06 | 0.17 |
| Stitches | 15,018 | 15,218 | 36,298 | 9,659 | 60,178 | 4,891 | 8,864 |
| Cuts | 33 | 37 | 105 | 59 | 80 | 13 | 13 |
| Needle-up travel, mm | 323 | 296 | 1,419 | 1,186 | 2,538 | 149 | 261 |
| Stitch length, mm | 0.5 to 6.0 | 0.5 to 5.9 | 0.5 to 6.0 | 0.5 to 6.8 | 0.5 to 6.0 | 0.5 to 3.0 | 0.5 to 3.0 |
| Machine files | J5, J4, J8 * | J5, J4, J8 | J4, J8 | J4, J8 | J4 | J5, J4, J8 | none |
| Time and memory | 48 s, 237 MB | 96 s, 237 MB | 78 s, 470 MB | 60 s, 298 MB | 123 s, 676 MB | 33 s, 152 MB | 64 s, 294 MB |

\* With four very small marks left out. That version is a measurement, not an approval.

B and C have no optimized column, because no small change was needed. B offers one separate proposal, to use one purple thread for two.

What blocks the missing files:

* **A enlarged, J5.** One move of 43.0 mm between two gold pieces. J5 carries about 36 mm per axis after a cut.
* **B at 96 mm, J5.** Moves of up to 46.8 mm.
* **B enlarged, J5 and J8.** Two moves of 102.6 and 105.8 mm between purple parts. J8 carries about 73 mm per axis. The design is also too large for the PR1050X.
* **C doubled.** Two fragments of about one source pixel were not recognized, so the design is held. More size does not help C. It needs a larger picture.

A enlarged fits the PR1050X only turned by 90 degrees.

### The 62 openings of A

An earlier report said that 62 of 233 openings were lost. Each place was checked in the picture.

| What the picture shows | Places | Open now, 90 mm | Optimized | Enlarged |
|---|---:|---:|---:|---:|
| Thread, not an opening | 44 | — | — | — |
| Partly cloth, partly thread | 7 | 0 | 0 | 0 |
| Open cloth | 11 | 5 | 8 | 9 |

The earlier comparison took gold thread beside dark navy thread for cloth. That measurement is corrected. The true losses are gaps of 1.6 to 3.2 source pixels. Most are narrower than thread at 90 mm. The others are too coarse in the picture.

### Enlarging a scroll

A satin column wider than 6.6 mm used to become rows, which ran straight across the folds of an enlarged scroll. Where the picture shows folds, satin may now be up to 12 mm wide. Every throw above 6 mm is split, and the landings alternate between two rows on each side. A at 193.1 mm went from 169 cuts to 105.

### Lines of C

| Technique | Stitches | Openings kept | Without thread | Most penetrations in one point |
|---|---:|---:|---:|---:|
| Running | 3,018 | 51 of 52 | 0.83% | 3 |
| Double running, default | 4,891 | 48 of 52 | 0.58% | 4 |
| Bean | 9,054 | 49 of 52 | 0.58% | 9 |

The thread stays within 0.14 mm of the drawn line for 95% of the length in all three. The halves match to about 98%, and the picture itself to 97%. Symmetry is measured and never forced.

### What the references still lose

* **A.** Most narrow lattice cells close at 90 mm. Shade on one navy thread stays one thread.
* **B.** The worn lines of the screenshot stay uneven. The black diagonals inside the purple grid end in small knots.
* **C.** Leaf teeth and the filigree inside the wings are simplified where lines are closer than the thread.

A larger original picture would help all three more than any setting.

## Long moves

Melco reads every run of at least the chosen number of jumps as one cut (SUMMIT manual, PDF pages 143 and 144). A long move after a cut therefore continues the same run. After a color change it is moved in front of the change, so that both form one run. Needle points and threads stay the same. Brother documents exact counts from one to eight, so J8 leaves more room for travel than J5. No other behavior is assumed, and no long move is split.

These rules follow the documents. No machine has confirmed them.

## Fabric preparation

A recipe widens each filled object by 0.075 to 0.2 mm per side, but only into free cloth. An opening keeps at least 60% of its area. Where two threads only touch, the picture does not say which lies on top. The recipe then proposes an order, marks it as inferred and lets the edges overlap. Denim and knit also get rows across the fill below the visible stitches.

The study uses the 14 designs, four materials and two arms of ADAPTIVE_RECOVERY.md.

| Arm | Passed | Failed | Not applicable |
|---|---:|---:|---:|
| Foundation | 52 | 0 | 4 |
| Foundation and widening | 52 | 0 | 4 |

The four cases are one drawing made of lines alone. It has nothing to widen and is not counted as a success. The amounts come from general practice. No sample has confirmed them, and nothing applies them automatically.

## In Studio

Choose **Read artwork as** before converting. *Automatic* keeps a complete region result and tries objects only when that path refuses the artwork or leaves it in review. *Objects and layers* always uses this path. A picture with several artworks asks which one to use.

* **Optimize at this size** lists the proposals. Each needs a tick before it makes a new version.
* **Details that cannot be sewn as drawn** gives the reason and the needed width. The details can be circled on the picture.
* **Enlarge** shows which machine field fits and prepares the settings for a larger conversion.
* **Threads** and **Sewing order** show the palette beside the picture's own colors, and the blocks in order.
* **Versions side by side** compares sizes, openings, cuts and stitches.
* **Artwork approval** belongs to the exact stitches of one version. It is no machine test.

Select an object on the canvas to change its technique, direction, row distance, thread or place in front, or to leave it out. Every change makes a new version. Undo and redo move between saved versions.

## In the web app

New designs start with *Automatic*. *Objects and layers* and *Color regions* can be chosen in the settings. A finished object version has an **Objects** tab with the same decisions as Studio: approval, offered changes with a choice for every place, candidates and a comparison table, details that are not sewn as drawn, threads, sewing order, layers with edits, and machine profiles. API_SPECIFICATION.md lists the requests behind it.

Objects are sewn without underlay and without pull compensation. The fields for both apply to color regions only. A fabric recipe can add them for a study, but no sample has confirmed the amounts.

## Sew-out packets

`scripts/object_sewout.py` builds packets in sewing order: single color, lettering, geometric, floral, linework, then cotton, knit and denim. Each has the facts of the plan, a thread chart, expected cuts and a blank record. Files without cuts are in `strict`. All others are in `experimental`, sorted by machine. The fabric samples use the same stitch types as the plain file, and the script refuses a pair that differs in anything else.

A qualified operator must supervise every sample.

## Limits

* Photographs cannot separate two threads of one hue. Use flat artwork for that.
* Detailed pictures take 30 to 80 seconds on a six-core laptop and up to 470 MB. The largest reference took 143 seconds in Studio, whose limit is 180.
* Landings inside split satin alternate between only two rows on each side. Watch for a visible line when the first wide sample is sewn.
* Digital checks say nothing about pull, puckering, tie security or thread breaks.

`OBJECT_EVALUATION_PROTOCOL.md` holds the frozen rules for a later independent evaluation. WINDOWS_TROUBLESHOOTING.md explains the messages of a stopped job.

## Reproduction

```powershell
python scripts/object_benchmark.py datasets/release_candidates/challenge.json diya outputs/objects
python scripts/design_modes.py build datasets/object_references/manifest.json reference-a base outputs/modes
python scripts/design_modes.py build datasets/object_references/manifest.json reference-a enlarged outputs/modes 193.1
python scripts/design_modes.py sheet reference-a outputs/modes
python scripts/object_line_study.py datasets/object_references/manifest.json reference-c outputs/lines.json
python scripts/object_fabric_study.py outputs/fabric
python scripts/object_sewout.py outputs/sewout
```

Set PYTHONPATH as in ADAPTIVE_RECOVERY.md. The reference commands need the private pictures.
