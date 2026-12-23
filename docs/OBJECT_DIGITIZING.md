# Object digitizing

StitchAI can read a picture as embroidery objects before it plans stitches. An object is a line drawing, a column, a fill, a ring, a lattice or a small mark. The older color region path is unchanged and stays the default for hosted jobs. No result here has been sewn.

## From picture to stitches

| Step | Module | What it does |
|---|---|---|
| Read colors | `imaging` | Keeps exact colors in flat artwork. In photographs, light and shadow of one hue become one thread. |
| Find objects | `interpret`, `stroke_graph`, `ruling` | Splits each color into lines, columns and broad areas, straightens ruled lines, sets an embroidery hoop aside. |
| Order layers | `layer_order` | Uses interrupted outlines as evidence. Hidden edges are marked as inferred. |
| Store | `object_graph` | A typed, versioned document with evidence, intent, review state and edits. |
| Sew | `linework`, `column_satin`, `direction_fill`, `travel` | Plans each object. Every full segment is checked against its own shape. |
| Sequence | `object_order` | Shortens moves after cuts. Thread blocks and layers are never traded for that. |
| Compare | `source_audit` | Measures the finished stitches against the raw source pixels. |
| Prepare | `fabric` | Optional. Widens objects and adds foundation as a new version. |

The graph never stores stitches. Equal input gives an equal graph and equal native bytes. A saved edit names the exact graph it was made for and is refused for any other. STAI 1.0.0 is unchanged, and the same verifier rebuilds and compares every native file.

The planner uses NumPy, Pillow and Shapely, which were already required. It needs no GPU, no model weights and no network.

## When a design is held

A design stays in review when any of these is true. The limits describe a comparison with the picture. They are not an accuracy score.

* More than 2% of the drawn area has no thread, or more than 2% of the thread lies on bare ground. The position tolerance is 0.75 source pixel, at least 0.25 mm.
* More than 5% of the drawn area has another color (CIE76 above 30), or a thread differs by more than 15 from the usual solid color below it.
* A separate source mark has no thread and is not listed.
* An object is less than 95% covered.
* A mark is smaller than one stitch. Studio lists it with the design width it needs. The user enlarges the design or accepts leaving it out. Nothing drops it silently.

Lines two or three pixels wide are blended with the cloth in the picture itself. There, any blend of the thread and the cloth counts as the right color.

## Results

Development and challenge designs come from the disclosed manifests. The independent cohort stays locked. J5 is the experimental Brother PR1050X profile and J4 the experimental Melco SUMMIT profile. Every file was decoded by the project's reader and by pyembroidery. No decoded stitch left its shape.

| Set | Native before | Native now | Strict DST | J5 | J4 |
|---|---:|---:|---:|---:|---:|
| Challenge, 7 designs | 5 | 7 | 0 | 6 | 5 |
| Development, 16 designs | 14 | 16 | 8 | 16 | 16 |

Strict DST counts the object path alone. Automatic mode keeps the region result where that is complete, so all nine earlier strict files remain. A replay of the region path gave 142 of 142 identical files.

Diya has no machine file. Two red parts lie 40.7 mm apart, and a cut marker cannot carry a move that long. Border exceeds the J4 limit by 1.1 mm.

### References

The owner supplied three designs as screenshots. All three were refused before, with more than 64 connected regions. The picture files are not in the repository. `datasets/object_references/manifest.json` holds their hashes.

| | A · monogram | B · geometric | C · peacocks |
|---|---:|---:|---:|
| Size, mm | 90 × 107.9 | 96 × 100.0 | 96 × 79.6 |
| Source pixel, mm | 0.39 | 0.48 | 0.34 |
| State | review | review | supported |
| Marks awaiting a decision | 6 | 28 | 0 |
| Width that fits every mark, mm | 193.1 | 212.5 | — |
| Stitches | 12,741 | 12,166 | 4,320 |
| Cuts | 53 | 115 | 12 |
| Without thread | 0.16% | 1.04% | 1.62% |
| Wrong color | 2.18% | 4.62% | 0.00% |
| Openings kept | 171 of 233 | 136 of 152 | 43 of 46 |
| J5, J4 | yes, yes * | yes, no * | yes, yes |

\* Only in an evaluation version that accepts leaving the marks out. That version is a measurement, not an approval.

What the references still lose:

* **A.** Folds inside the acanthus scrolls are light and shadow on one navy thread, so they merge. Lattice cells narrower than the thread close. Two broad scroll parts use a row fill because they are too wide for safe satin.
* **B.** Rings about two pixels apart merge. Yellow, orange and red shading becomes two threads. The purple grid is partly closed, and one small dark purple triangle has no fill. The source comparison marks that spot as missing thread.
* **C.** Leaf teeth and the filigree inside the wings are simplified where lines are closer than the thread. The two halves are measured for symmetry but never forced to match.

A larger original picture would help all three more than any setting.

## Fabric preparation

A recipe widens each filled object by 0.075 to 0.2 mm per side, but only into free cloth. An opening keeps at least 60% of its area. Where two threads only touch, the picture does not say which lies on top. The recipe then proposes an order, marks it as inferred and lets the edges overlap. Denim and knit also get rows across the fill below the visible stitches.

The study uses the 14 designs, four materials and two arms of ADAPTIVE_RECOVERY.md.

| | Before | Now |
|---|---:|---:|
| Foundation | 45 of 56 | 52 of 56 |
| Foundation and widening | 36 of 56 | 52 of 56 |

The four remaining cases are one drawing made of lines alone. It has nothing to widen and is not counted as a success. The two planners differ, so this compares outcomes, not one algorithm. The amounts come from general practice. No sample has confirmed them, and nothing applies them automatically.

## In Studio

Choose **Read artwork as** before converting. *Automatic* keeps a complete region result and tries objects only when that path refuses the artwork or leaves it in review. *Objects and layers* always uses this path. Select an object on the canvas to change its technique, direction, thread or place in front, or to leave it out. Every change makes a new version. Undo and redo move between saved versions. A picture with several artworks asks which one to use.

## Limits

* Photographs cannot separate two threads of one hue. Use flat artwork for that.
* Detailed pictures take 30 to 70 seconds on a six-core laptop and up to 390 MB. The job shows its step and can be cancelled.
* Long moves still block some controller files, as listed above.
* Closing Studio during a job marks that job as interrupted. Retry runs it again from the saved source. This was checked on Windows 11 and may explain the earlier WORKER INTERRUPTED report.
* Digital checks say nothing about pull, puckering, tie security or thread breaks.

## Reproduction

```powershell
python scripts/object_benchmark.py datasets/release_candidates/challenge.json diya outputs/objects
python scripts/object_benchmark.py datasets/object_references/manifest.json reference-c outputs/objects
python scripts/object_fabric_study.py outputs/fabric
python scripts/object_sewout.py outputs/sewout
```

Set PYTHONPATH as in ADAPTIVE_RECOVERY.md. Each benchmark folder holds the native file, object list, source comparison, direction, penetration, jump and layer maps, satin rails, thread chart and machine files where allowed.
