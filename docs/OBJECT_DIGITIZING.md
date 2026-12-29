# Object digitizing

StitchAI can read a picture as embroidery objects before it plans stitches. An object is a line drawing, a column, a fill, a ring, a lattice or a small mark. The older color region path is unchanged and stays the default for hosted jobs. No result here has been sewn.

## From picture to stitches

| Step | Module | What it does |
|---|---|---|
| Read colors | `imaging` | Keeps exact colors in flat artwork. In photographs, light and shadow of one hue become one thread. |
| Read paintings and scans | `painted` | On tinted or dark ground: follows the ground, evens out slow changes of light, and reduces grain and brush shades to solid thread colors. |
| Find objects | `interpret`, `stroke_graph`, `ruling`, `mesh` | Splits each color into lines, columns and broad areas, straightens ruled lines, sets an embroidery hoop aside. |
| Separate shapes | `necks` | Divides shapes that only touch, at their narrow necks. |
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

A painting or a photograph is measured twice. The fixed limit above stays the same for every design, so old and new results can be compared. The second measurement takes the limit from the cloth itself, see *Pale artwork*. If only the fixed one objects, the design stays in review until a person confirms the reading. Both results are in `source_audit.json`.

A picture blends a thin line with the cloth, and two threads where they meet. There, any blend of the two counts as the right color. The report also keeps the number without this allowance, and says which part of that lies right beside another thread.

## Which color is cloth

Cloth gets no thread, so this choice decides the whole design.

1. **Found in the picture.** The usual color of the border counts as cloth. If that color covers less than 3% of the picture, it is only the edge of a photo. Then the most common color of the whole picture is the cloth, and the edge is left out. A note says so.
2. **Uncertain.** If less than 70% of the border has the cloth color and another color is common too, a note names both.
3. **Named by a person.** `ground` in `InterpretConfig`, `cloth_rgb` in the API, or *Cloth color* in the web Studio. `around`, `surroundings_rgb` or *Surroundings of the cloth* names a wall or table beside a photographed cloth. The color must occur in the picture. A named color always leads to the reading as objects with solid colors.
4. **Marked by a person.** *Mark artwork and cloth* in both Studios, `areas` in the API. Up to 64 outlines name a part as artwork or as cloth. A marked part overrules every rule below, in the reading and in the comparison. A later outline lies on top of an earlier one. **Load proposed areas** reads such outlines from a file that another program wrote, for example `scripts/foreground_study.py areas` with an AI mask. A person checks and removes them before the conversion. No AI model is part of the engine.

Nothing in a stencil print says whether the birds or the gaps between them are cloth. Only a person can decide that.

A part counts as drawn when it differs from the cloth by more than 45 of 255 in one color channel. Since 2026-12-25 it also counts when its hue differs by more than 14 in CIELAB, even if it is just as bright. Examples are olive leaves on mauve paper. This holds for areas only. A blurred edge, or a narrow gap between two red shapes, passes through other hues and stays bare. The comparison with the picture uses the same rule. It is called `source-pixels-5` since then.

### Pale artwork

White petals on pale green paper differ from it by only 25 of 255. On calm paper that is easy to see, on a coarse weave it is not. So the engine measures how calm the bare cloth is, and an area above that unrest counts as drawn when it has a clear edge. The same measure tells specks of a coarse weave from small marks. The rules in short:

* A pale area takes along weaker parts of the same color, also behind dark lines.
* Light changes slowly over a picture. A place where the measured tone of the paper jumps shows a pale flower, and its tone is taken from the places around it.
* A small pale spot that is only a darker or grayer cloth is a shadow or a worn place. It gets no thread of its own. It is listed for a person if nothing else explains it.
* Pale areas are never sewn without a word. A note names their share, and *Open questions* asks for a confirmation when the fixed measurement cannot see them.

### Threads for small areas

The palette comes from what is common in the picture. The gold center of a flower is 0.03% of it. So every area that is large enough to sew and clearly off its thread is asked for its color again. It moves to a thread that fits, or its color becomes one more thread, at most two above the normal number. Two dark paints that are close, such as maroon and black, stay apart when the picture shows two tones and no transition between them. Pale lines between white flowers get their own gray. The blur of thin lines goes back to the thread of these lines.

### Direction of visible thread

`source_direction.py` compares the sewn thread with the lines that the picture shows. *Direction* in the Studio shows both as colors. When a fill runs across clearly visible lines, Studio offers to turn its rows. It never turns them by itself, because brush strokes are no thread. In the 30 complex pictures only 5 to 17% of the artwork shows a clear direction.

### Places that only a person can decide

Where the fixed and the second measure disagree, the page *Artwork or cloth* outlines each place on the picture, tells how much it differs from the cloth, and asks: artwork or cloth? The largest places are asked one by one, and all smaller ones together. Nothing is chosen beforehand. The answers make a new version that is sewn and measured again. The fixed measure keeps its definition and stays visible.

### What a tiny mark is

`mark_meaning.py` sorts every mark by what the picture shows: decoration, fine stroke, small accent, uncertain, texture or grain, noise. It looks at contrast, sharpness, the calmness of the ground, size and neighbors. Nothing is dropped because of it. It decides which marks count when the engine speaks of meaningful details.

## Three ways to sew one artwork

| Mode | What it does |
|---|---|
| Maximum Fidelity | The artwork as read, at the given size. Details below one stitch stay listed. |
| Professional Embroidery | **Recommended for most artwork, because it keeps every thread.** Proposes visible changes one by one: enlarging a tiny mark, keeping a narrow opening visible, or letting the rows of a bent shape follow it. Each accepted change is a version of its own. |
| Production Optimized | The same, and it joins threads that hardly differ and leaves out loose specks. A thread is joined only as a whole, so that a spool is saved. A pair from a CIEDE2000 distance of 10 on is clearly two colors. The mode never joins it. It stays a single offer that says so. |
| Enlarged | Reads the picture again at a larger width and plans every physical value anew. |

A mark is enlarged by up to three times. If it needs more, the only proposal is to leave it out, and that is never applied by itself. Two similar threads are never merged without a decision. A machine file made from proposed changes goes to an `experimental` folder.

An offer has to hold before it is made. Every shape around an opening is tried first, and an opening with a drawn mark inside is left alone. At most 40 openings are offered, the largest first, and a third of that in a design with more than 1,000 shapes. A merge of two threads is predicted from the picture with the limits of the comparison: the thread of the larger solid area stays, and a thread that already took over another one is not given away. No more marks are enlarged than fit into 2,000 shapes. A design with more than 500 changes gets one version for each 500.

`size_limits` names one cause for each detail: too small for thread, too coarse in the picture, solved by another stitch type, waiting for a decision, or an engine fault. Widths come from trial plans.

## Results

Development and challenge designs come from the disclosed manifests. The independent cohort was run once after all this work. Its result is in OBJECT_EVALUATION_PROTOCOL.md. J5 and J8 are experimental Brother PR1050X profiles with a jump count of five and eight. J4 is the experimental Melco SUMMIT profile. Every file was decoded by the project's reader and by pyembroidery. No decoded stitch left its shape.

| Set | Native | Strict DST | J5 | J4 | J8 |
|---|---:|---:|---:|---:|---:|
| Challenge, 7 designs | 7 | 0 | 6 | 7 | 7 |
| Development, 16 designs | 16 | 9 | 16 | 16 | 16 |
| Own ornaments, 3 designs | 2 | 0 | 1 | 2 | 2 |

J5 carries 22 of the 23 disclosed designs, J8 and J4 carry all 23. Strict DST counts the object path alone. Automatic mode keeps the region result where that is complete, so all nine earlier strict files remain. A replay of the region path gave 142 of 142 identical files.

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
| Stitches | 15,018 | 15,218 | 36,222 | 9,659 | 60,178 | 4,891 | 8,864 |
| Cuts | 33 | 37 | 106 | 59 | 80 | 13 | 13 |
| Needle-up travel, mm | 323 | 296 | 1,476 | 1,186 | 2,538 | 149 | 261 |
| Stitch length, mm | 0.5 to 6.0 | 0.5 to 5.9 | 0.5 to 6.0 | 0.5 to 6.8 | 0.5 to 6.0 | 0.5 to 3.0 | 0.5 to 3.0 |
| Machine files | J5, J4, J8 * | J5, J4, J8 | J5, J4, J8 | J4, J8 | J4 | J5, J4, J8 | none |
| Highest memory | 248 MB | 248 MB | 486 MB | 299 MB | 702 MB | 151 MB | 311 MB |

\* With four very small marks left out. That version is a measurement, not an approval.

B and C have no optimized column, because no small change was needed. B offers one separate proposal, to use one purple thread for two.

What blocks the missing files:

* **B at 96 mm, J5.** Two parts of one purple thread lie 46.0 mm apart. J5 carries 36.3 mm per axis after a cut, so no sewing order helps.
* **B enlarged, J5 and J8.** The same two parts lie 101 mm apart. J8 carries 72.6 mm per axis. The design is also too large for the PR1050X.
* **C doubled.** Two fragments of about one source pixel were not recognized, so the design is held. More size does not help C. It needs a larger picture.

A enlarged used to have no J5 file. Its longest move fell from 42.8 to 30.1 mm, for one more cut and 57 mm more travel. It fits the PR1050X only turned by 90 degrees.

### Owner decisions

The primary candidates are A optimized at 90 mm, B at 96 mm with both purples, and C at 96 mm. The enlarged versions of A and B stay as premium versions. Each of the four marks and of the narrow openings of A is offered on its own, and none is approved. After accepting them, one more opening can close, because a repair beside it starts later. The new version lists it and offers it again.

### Why other color rose in B without the allowance

The plain number for B went from 4.83% to 5.69%. The files of `2d77a1e`, measured the same way, show where it comes from:

| Plain other-color share of B | Before | Now |
|---|---:|---:|
| Right beside another thread | 2.79% | 5.28% |
| Everywhere else | 2.01% | 0.41% |

Before, some areas had a wrong thread. That part fell to a fifth. B now has nine threads instead of seven and all 28 small marks, so there are more borders between two threads. The screenshot is blurred there, and a mix of two threads often looks like a third one. These pixels cannot be sewn better, and no definition was changed. Both numbers stay in every report.

### The 62 openings of A

An earlier report said that 62 of 233 openings were lost. Each place was checked in the picture.

| What the picture shows | Places | Open now, 90 mm | Optimized | Enlarged |
|---|---:|---:|---:|---:|
| Thread, not an opening | 44 | — | — | — |
| Partly cloth, partly thread | 7 | 0 | 0 | 0 |
| Open cloth | 11 | 5 | 8 | 9 |

The earlier comparison took gold thread beside dark navy thread for cloth. That measurement is corrected. The true losses are gaps of 1.6 to 3.2 source pixels. Most are narrower than thread at 90 mm. The others are too coarse in the picture.

### Enlarging a scroll

A satin column wider than 6.6 mm used to become rows, which ran straight across the folds of an enlarged scroll. Where the picture shows folds, satin may now be up to 12 mm wide. Every throw above 6 mm is split. A at 193.1 mm went from 169 cuts to 106.

The landings of split satin used to alternate between two rows on each side, which can show as a groove. They are now spread by the golden section. In enlarged A, the share of neighboring landings on one line fell from 27% to 17% in the typical column, and from 50% to 26% in the worst tenth. Nothing else changed.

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

### Rows that follow a shape

`curved_fill.py` lays rows along a guide line through the middle of a bent fill, at a constant distance, and divides them where they would get too long. `stitch_direction.py` sews both versions and compares coverage, gaps, stitch lengths, needle points and thread. Curved rows are offered only when they win. A guide with a sharp bend, or one that comes too close to itself, is refused, and straight rows wait for a review.

### Which size

`size_advice.py` estimates for 50, 75, 100, 125, 150 and 200 mm how many details and openings can be shown, with stitches, cuts and machine fields. It names the smallest practical width and an advised one, never beyond the chosen hoop. Only the converted size is measured. It also names the width from which the picture itself is too coarse. A larger design then shows pixels and wins no information.

## Long moves

Melco reads every run of at least the chosen number of jumps as one cut (SUMMIT manual, PDF pages 143 and 144). A long move after a cut therefore continues the same run. After a color change it is moved in front of the change, so that both form one run. Needle points and threads stay the same. Brother documents exact counts from one to eight, so J8 leaves more room for travel than J5. No other behavior is assumed, and no long move is split.

When a design still has a move over three jumps, the order is searched again from other ends. That repeats as long as it helps. Some designs have no such order. Two parts of one purple thread in B lie 46.0 mm apart at 96 mm. Each thread is sewn in one block, so J5 cannot carry B in any such order. The machine list says this.

`machine_visits.py` can then sew one thread in two visits. Other threads come in between, and the long way falls on a color change. No cut is removed and no command is added. It costs a stop: the operator loads the same spool again, or gives both color numbers the same needle. It is only searched when somebody asks for it, and the result is a new version.

These rules follow the documents. No machine has confirmed them. MACHINE_CAPABILITY_PROFILES.md lists them with the tests.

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

* **Three ways to sew it** prepares the professional or the production version. **Offered changes** lists each proposal. Each needs a tick before it makes a new version.
* **Artwork or cloth** asks about places that the picture leaves open.
* **Which size shows how much** compares six widths and the one you converted.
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

`scripts/object_sewout.py` builds packets in sewing order: single color, lettering, geometric, floral, linework, then cotton and knit, and at last celtic at 50 mm as the first complex candidate. Each has the facts of the plan, a thread chart, expected cuts and a blank record. Files without cuts are in `strict`. All others are in `experimental`, sorted by machine. The fabric samples use the same stitch types as the plain file, and the script refuses a pair that differs in anything else.

A qualified operator must supervise every sample.

## Limits

* Photographs cannot separate two threads of one hue. Use flat artwork for that.
* The most common color at the border counts as the ground, see *Which color is cloth*. In a photograph of a cut piece of cloth that is the wall behind it, so the cloth itself gets sewn. Name both colors, or crop the picture to the cloth.
* Parts that differ from the ground no more than its own unrest are not sewn. A note names their color and their share of the picture. An example is gold thread on gold cloth.
* A picture may hold up to 2,000 objects. Above that the engine refuses it and names a smallest area that would fit. Studio does not offer that setting yet.
* Tracing looks at about 600 by 600 pixels, whatever the size of the design. When a picture shows more than 1,600 shapes and a pixel covers more than 0.2 mm, its colors are read again from up to two million pixels. Other large designs can still lose fine detail.
* A native file may be up to 32 MB. A document that is larger is written in the shared form of STAI_SCHEMA_V1.md, which takes about a third of the space and says exactly the same.
* Results on 20 real pictures, with every failure, are in REAL_WORLD_COMPLEX_ARTWORK_CHALLENGE.md.
* A complete job of a detailed picture takes 35 to 200 seconds on a six-core laptop and up to 730 MB of memory. A changed version uses the kept reading and takes about half as long. The most memory measured is 798 MB. Measured times are in PRODUCTION_DIGITIZING_AND_PRIVATE_BETA_READINESS.md.
* Landings inside split satin no longer line up on the screen. Only a sewn sample shows whether a line is visible on cloth.
* Digital checks say nothing about pull, puckering, tie security or thread breaks.

## Conversion time

Complete conversions as Studio runs them. The code before this step and today's code ran at the same time on the same computer, one design after the other.

| Design | Before | Now | Less |
|---|---:|---:|---:|
| A at 90 mm | 51.7 s | 36.4 s | 30% |
| A at 193.1 mm | 102.5 s | 66.2 s | 35% |
| B at 96 mm | 70.3 s | 58.3 s | 17% |
| B at 212.5 mm | 143.7 s | 106.9 s | 26% |
| C at 96 mm | 42.9 s | 25.7 s | 40% |

Shapes, layouts and paths are now kept instead of calculated again, and the order search looks at many moves at once. The stitches of all 31 test designs stayed the same in that step. The limit is still 180 seconds. No single function takes more than a tenth of the time now, so a much faster engine would need another design.

`OBJECT_EVALUATION_PROTOCOL.md` holds the frozen rules and the result of the one independent evaluation. WINDOWS_TROUBLESHOOTING.md explains the messages of a stopped job.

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
