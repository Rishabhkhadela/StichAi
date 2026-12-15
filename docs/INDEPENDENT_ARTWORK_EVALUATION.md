# Phase 12.7 artwork evaluation

## Cohorts and denominator

The fixed 144 include 48 development, 36 additional development, 16 previously locked, 20 regression and 24 observed Lucide cases. Their strict outcomes are 22, 23, 7, 9 and 16 respectively. The 20 block glyphs are part of this denominator. Neither their result nor the other font results measure general text recognition.

| Previously observed set | 12.6 | 12.7 |
|---|---:|---:|
| Block glyph subset | 14/20 | 18/20 |
| Liberation Sans | 10/12 | 12/12 |
| DejaVu pictographs | 1/12 | 3/12 |
| Prior Noto and original challenges | 6/24 | 8/24 |

The last three sets are additional to the fixed 144. Historic directory names locked, unseen and held_out remain for provenance. All three were observed during development. Machine-specific trim experiments are excluded. No customer images were used.

## New challenge

Before tuning, 24 raster files were frozen under datasets/phase12_7 with input hashes, licenses, physical settings, pixel sizes and categories. The manifest SHA-256 is `55b30dcb24df4897c4db15247d473575b649259d4e8dc8e3fcabbefd395e3731`. The lettering uses Open Sans ExtraBold with the distributed Apache license. Other drawings are generated primitives. This is a separately designed synthetic challenge, with a limited range of styling, backgrounds and sizes. It has no independent customer ground truth.

After freezing engine and API code, evaluate127.py checked all hashes, refused an existing destination and ran this set once. No planner changes followed. Derived analyses read stored evidence. There is no retrospective baseline for this cohort.

| Outcome | IDs | Count |
|---|---|---:|
| Strict digital export | B, D, q, S, two, r, tab, ticket, bracket, frame, eclipse | 11 |
| Required detachment | GO, target, tree | 3 |
| Quantized geometry | windows | 1 |
| Review | at, bicycle, boat | 3 |
| Unsupported | zig, barrier, stripe | 3 |
| Region budget | stair, garden, web | 3 |

All 24 ingested, 21 yielded native designs and 15 yielded supported plans. Strict yield is 45.83%. Complex pictographs, fine regions, dense JPEGs and multiple colors remain important gaps. Treat these 24 as observed for every subsequent release. Never tune against them and report them as unseen again.

## Historical notes through 12.6

### Independent artwork evaluation

Phase 12.6 reuses the 144 fixed inputs and configurations for regression. Their Lucide subset was already observed. The separate DejaVu and Liberation sets have also been observed and can guide engineering. None is a fresh holdout.

Before tuning, scripts/freeze126.py created 24 original synthetic challenge inputs. Eight rasterized text designs use Noto Sans Bold with license and font digest included. Sixteen drawn shapes cover clean logos, counters, a narrow orbit, illustrations, multiple colors, isolated components and four JPEGs. The 12 to 70 mm widths and preview settings are in datasets/phase12_6/manifest.json. The generator assumes the recorded Linux fonts. Use the supplied rasters to reproduce the study. scripts/evaluate126.py verifies all hashes and refuses to reuse an existing output directory.

| Group | Before | After |
| --- | ---: | ---: |
| Previously seen block letters | 13/20 | 14/20 |
| Previously seen Liberation | 2/12 | 10/12 |
| Previously seen DejaVu | 0/12 | 1/12 |
| Fresh Noto lettering | — | 4/8 |
| Fresh drawn shapes | — | 2/16 |

The single final pass exported I, P, ampersand, eight, badge and links. The remaining 18 include five cut-first blocks, one grid-first block, five reviews, two unsupported inputs and five resource failures. All four new JPEGs and the dense lattice exceeded representation budgets. Separate characters in JO still require a cut. The glyph g needs review. The R and w require cuts. See held_out.json and lettering_report.json for individual outcomes and widths.

These are synthetic samples. The 25% holdout rate measures this small challenge only. Selection, size and rendering differ across sources. No inference about arbitrary fonts, customer designs or physical stitch quality is justified. Future tuning must treat these cases as observed.
