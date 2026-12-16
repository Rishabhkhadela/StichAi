# Botanical review | Phase 13.2

## Reviewed artwork

Version 6 in the review project was approved for a digital conversion attempt only. It is 472 × 390 pixels at 90 × 74.3644 mm. The revision is 9fd75b2599c041a0be08bdf2e90ead15 and SHA-256 is 6eda24761c286551e6dc35245b339aa35f268de9a5aa80a4082566f8c979f36d. Compare original_and_candidate.png and original_and_flat.png in the review-final evidence folder. Full PNGs and exact operation parameters are there alongside review.json. A new workspace assigns fresh IDs, so verify the hash and dimensions and approve the exact local revision separately.

## Visual assessment

The supplied 768-square botanical composition has a strong central flower, radiating peach and pale yellow petals and curved green and teal leaves. Dark fine lines, overlapping stamens, white petal interiors and several flowers cut off at the frame complicate separation. The owner supplied a visual review. The comments here reflect additional inspection of the PNGs. No embroidery expert score or physical validation exists.

Versions 2 and 3 keep the full frame at 90 mm square. Near-white isolation can remove highlights and leave gray fringe. Flat color grouping suppresses continuous shading but leaves fragmented outlines. Versions 4 and 5 use a hand-selected polygon around the central bloom and progressively stronger mode filtering. Their small leaf remnants and fine isolated lines need attention. These are separate deterministic edits from the original.

Version 6 uses a revised five-color palette plus substrate, a 5 × 5 mode filter, the central selection, the largest four-connected visible component, and a single pass merging color patches below 110 pixels with the larger neighbor sharing the longest boundary. This is an explicit artwork edit before approval. It omits the surrounding flowers, stem, leaves and some small interior details. A small teal wedge remains at lower left. The merge never fills transparent pixels. The crop, color mapping and filter can change topology. The original and every earlier alternative are preserved. No vectorizer or engine cleanup rule changed.

## Full-resolution advisory measurements

The same six swatches from the final edit classify every image by RGB distance. The first represents substrate. Transparent pixels also count as substrate. The measurements use four-connected color regions and eight-connected enclosed substrate. They do not identify which openings the designer intends to protect.

| Measurement | Original | Full flat | Central candidate |
|---|---:|---:|---:|
| Visible RGB values | 161,240 | 5 | 5 |
| Ink pixels under this policy | 396,902 | 375,795 | 110,120 |
| Color components | 39,413 | 6,480 | 72 |
| Components below 16 pixels | 38,551 | 5,691 | 14 |
| Connected foreground components | 363 | 686 | 1 |
| Enclosed substrate areas | 230 | 50 | 2 |
| Same-color runs under 1 mm, horizontal pixel fraction | 43.53% | 32.19% | 6.84% |
| Same-color runs under 1 mm, vertical pixel fraction | 41.74% | 29.92% | 6.58% |
| Gradual adjacent RGB changes | 63.85% | 0% | 0% |

The original has 124,332 near-white pixels, with all channels at least 245. On 58,145 pixels the nearest and second nearest swatch distances differ by less than 12, indicating ambiguous boundaries or shading. Gradual changes count maximum channel steps from 1 to 12 between visible neighbors. They include antialiasing. The central version contains 39,624 coral, 31,084 pale yellow, 20,450 dark, 18,805 olive and 157 teal pixels. Its two enclosed substrate areas total 612 pixels. Review these openings against the original before conversion. The full-resolution figures use a different classifier than Studio's built-in segmentation. Studio's thumbnail gradient proxy also includes resampling effects.

## Engineering interpretation

Studio's bounded scan hit its complexity limit on versions 1–5. The proposed version returned 69 regions, 10 per-region counters, 14 narrow components and 0.191 mm smallest component span. The two global openings above have a different definition. Neither count is a stitch containment test. All intended openings must remain protected during digitizing.

I chose 90 mm to leave nominal room in a 100 mm hoop while retaining about 5.24 pixels per millimeter on the central motif. Reducing width would make narrow spans smaller. Axis-aligned runs and bounding boxes are proxies, especially on diagonals. Inspect the minimum practical widths on the actual fabric.

The larger petal interiors are tatami candidates. Short isolated lines merit review for running paths. Branching and thin outlines need separate rail and width checks before any satin assignment. Small islands can force jumps or trims. Those observations do not select a stitch strategy. The subsequent attempts are documented below.

## Results of the two approved conversions

The owner approved only these two named revisions at their stated dimensions. Studio rechecked their original project, revision, SHA-256 and dimensions before digitizing. Both used 90 mm width, a 100 mm square hoop, automatic strategy, no underlay, zero pull compensation and strict generic DST. The tried designs came from the same preliminary source. Neither is part of an official evaluation.

| Revision | Source hash | Outcome |
|---|---|---|
| Version 6 at 90 ? 74.3644 mm | 6eda24761c286551e6dc35245b339aa35f268de9a5aa80a4082566f8c979f36d | 2.714 s to segmentation rejection. The review scan counted 69 regions. Production segmentation confirmed region_complexity_exceeded with the unchanged cap of 64. No native file or machine plan was published. |
| Four-color study at 90 ? 74.3312 mm | c69616939ca2e4c2fcb3a5788654ca667b48ce2c1d7b6972571e4f84f7403409 | 30.935 s to an unsupported diagnostic STAI. Machine status REJECTED with EXPORT_NOT_ELIGIBLE. |

The four-color revision 0d0b6c25a8d3452287476a5c6a992c25 belongs to its own project. It used the original source, adjusted the lower left boundary, removed the teal swatch, applied a 7 ? 7 mode filter and increased the explicit artwork patch merge threshold to 220 pixels. This changes the artwork, including thin contours and stamens. It leaves the embroidery engine's limits unchanged. Studio measured 36 regions, three counters, seven narrow components and a minimum span of 0.191 mm.

All 36 regions were excluded from sequencing. Thirteen required validated satin columns, eleven lacked a supported strategy and twelve tatami plans retained short unfillable intervals. Two of those fills also had a sub-row-width corridor. There were no running assignments. Twenty-four plans were unsupported and twelve required review. The diagnostic STAI parsed and verified with 3,694 candidate stitch positions across 1,074 paths. Its final commands and simulation event lists were empty. Playback was disabled. Zero stitches, jumps or thread blocks were emitted. Thread order and required trims remain undetermined. The nominal source bounds fit the hoop. No validated grid, DST or independent DST decode exists. Direct machine requests returned HTTP 404 for both projects.

The per-plan engine statistics recorded zero hole intrusion, unauthorized overflow and outside segments. A separate strict geometric test of the 2,620 consecutive within-path candidate segments checked inclusion in the original polygons, including holes. One segment in the olive fill failed exact coverage by approximately 2.512 ? 10??? mm, consistent with floating-point scale. This is recorded separately in the conversion report. No tolerance was changed. There is no accepted-export safety denominator or physical validation.

For the next design, review the center's crowded stamens and separate thin dark branches from broad petal fills before selecting a new revision. Any further edit requires fresh approval. Keep the diagnostic file separate from machine samples.
