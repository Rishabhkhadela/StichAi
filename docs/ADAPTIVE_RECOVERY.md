# Adaptive digitizing • engineering checkpoint 13.2.2

Work began at local 6a7228c. GitHub publication replays the local changes on the full upstream 590e0db tree. The seven drawings are now disclosed development inputs. Their first run is retained in CHALLENGE_FROZEN.json. The independent cohort remains locked. No private inputs, Windows results, controller observations or sew-outs were available. There is no release approval.

## Results at the original dimensions

All five supported plans require cuts. Strict export rejected each. J5 and J4 denote experimental Brother PR1050X and Melco SUMMIT controller assumptions. Count each drawing once across the two profiles.

| Drawing | Original | Native now | Native stitches | Cuts | Native jumps in mm | J5 | J4 | Lowest decoded fill coverage |
|---|---|---|---:|---:|---:|---|---|---:|
| Crest | Review | Supported | 986 | 12 | 1380.27 | Pass | Pass | 98.70% |
| LOOM | Unsupported | Supported | 903 | 4 | 328.46 | Pass | Long travel | 98.52% |
| RK | Both profiles | Supported | 572 | 1 | 445.02 | Pass | Pass | 98.20% |
| Hibiscus | Region limit | Supported | 2185 | 66 | 1706.16 | Pass | Event mismatch | 96.09% |
| Border | Native only | Supported | 330 | 5 | 491.15 | Pass | Long travel | 96.16% |
| Fish illustration | Region limit | Unsupported | — | — | — | Blocked | Blocked | — |
| Diya | Region limit | Unsupported | — | — | — | Blocked | Blocked | — |

Native improved from 2 to 5 of 7, short of six. Strict remains 0 of 7. Experimental J5 rose from one to five, J4 from one to two. Five unique drawings passed at least one experimental check. The seven accepted files matched the independent pyembroidery reader. Decoded motion, source segment, protected hole and hoop violations were all zero. Coverage is a geometric 0.4 mm band model. Modelled digital outcomes cannot establish stitch appearance, durability or controller compatibility.

The historical set has 18 slots, 16 attempted and 14 supported. Both approved private botanical inputs remain unavailable. Nine strict and ten additional experimental files representing five multicolor designs matched the prior bytes. All 16 historical STAI documents matched too. Keep the historical Fish separate from the challenge illustration.

## What changed

The 64-region cap fired during segmentation before planning. A second local exact-palette path previously stopped at 96. Studio recovery now admits up to 500 compact components with at most 262144 pixels, 32768 scanline runs, 524288 cropped mask cells, 32768 exposed edges and an 8 MiB segmentation mask budget. Adjacency pairs use 32-bit arithmetic. The engine indexes spatial neighbors for large inputs, bounds sequencing comparisons and reports intermediate stages for cancellation. Hosted admission and explicit settings stay in place. The worker's memory and command limits still apply.

The high-fragmentation fallback estimates a palette from opaque cross-shaped pixel neighborhoods, tests local mixtures and propagates incident labels synchronously. Every component needs a solid anchor. Alpha and the original file are preserved. Hibiscus went from 564 raster components to 6, Fish from 406 to 8 and Diya from 571 to 12. No inferred layer reveals underlying occluded strokes. The 1.0 reconstruction IoU and preserved hole counts compare vectors to the selected segmentation. They do not establish human agreement about thread ownership. Review ambiguous classifications before any revised artwork is approved.

Crest previously retained short intervals. LOOM lacked valid single satin rails, including a branched stroke. After the existing running, satin, partition and fill checks, an additional trial evaluates two orthogonal directions on the 0.1 mm lattice. It considers complete row intersections at four phases, rejects illegal chords, and finds ordered levels with 0.3–0.5 mm pitch near the 0.4 mm target. The bands require at least 95% intersection, bounded spill and relative line density 0.95–1.10. Smaller shapes can also try variable chords. The recovered examples used tatami. This does not qualify universal branched satin or arbitrary lettering.

The route search compares reversible chains and regional visits under full sequence replay. No cut command is stripped from an accepted plan. RK changed from 246 jumps to 203 and 68 cuts to one, but native jump distance increased from 390.87 to 445.02 mm. Border retained 132 jumps and dropped from 564.82 to 491.15 mm and 15 cuts to five. Melco could not represent long transfers for LOOM or Border within the marker budget. Hibiscus failed J4 event comparison and still needs 66 cuts on J5. Inspect all three before any physical trial. Native travel excludes extra controller markers.

Fish retains a one-pixel component. Even the bounding diagonal requires at least 179.7 mm overall width to fit a 0.5 mm stitch, beyond the tested hoop. That bound does not guarantee conversion. Diya retains narrow accents and 157 uncertain edge assignments. Seek a separately approved revision enlarging fragile details, or evaluate a compatible larger field. Do not delete marks. Vine remains unsupported at 28 and 42 mm. A separate 56 mm route trial reduced 53 cuts to 31 with matched J5 decoding. Buta still requires its subminimum detached detail at 24 mm. No resized design is counted or delivered.

## Foundation and compensation

These are separate studies on the original 14 supported designs. Each material has 14 trials per arm. The historical top-only files are unchanged.

| Material | Foundation before | Now | Combined before | Now |
|---|---:|---:|---:|---:|
| Cotton | 8 | 11 | 4 | 8 |
| Polyester | 8 | 11 | 4 | 9 |
| Denim | 10 | 12 | 6 | 10 |
| Knit | 9 | 11 | 5 | 9 |
| Total | 35 | 45 | 19 | 36 |

Combined success reached 64.3%, short of 80%. Ribbon passed all four combined trials and Monogram passed two. The remaining 20 combined cases stay blocked. The study considers alternative foundation types, inset guides, directional trials and regenerated grid-safe tops. Rectangular satin expansion is capped at half the available neighbor gap. For compensated fill only extra allowance can be clipped at adjacent regions. Original source coverage, pair overlap, ties, local density and complete replay still gate the result. Successful combined plans showed a minimum 98.10% modeled region coverage, 1.10–1.98 penetrations per source mm² and 0.5–6.2033 mm stitch lengths across strategies. Actual registration and tie security need physical evidence. Study results do not authorize a machine download.

## Reproduction

Use a fresh output directory for each invocation, the repository's Python 3.12 test environment, installed engine and shared packages, the API and scripts on PYTHONPATH, and pyembroidery 1.5.1 for independent decoding. The study root needs current and qualified folders from the historical recovery run described in RELEASE_1322.md.

```bash
export PYTHONPATH="$PWD:$PWD/scripts:$PWD/services/api:$PWD/packages/embroidery-engine/src:$PWD/packages/shared-schemas/src"
python scripts/adaptive_workers.py outputs/adaptive/workers
python scripts/adaptive_benchmark.py outputs/adaptive/development
python scripts/fabric_study.py outputs/phase13.2.2-release outputs/adaptive/materials --adaptive
python scripts/size_screen.py outputs/adaptive/size.json --adaptive
```

On Linux, isolated worker processes returned supported native plans at 64, 100, 200 and 500 simple regions. The repeat measured 3.40, 4.06, 3.33 and 8.18 seconds respectively. Peak sampled worker RSS was 137.2 MiB at 500. Cancellation after the strategy-stage signal took 0.087 seconds, left no staged result and exited normally. These are individual runs under varying concurrent test load. All seven drawing workers terminated normally. The persistent Windows WORKER INTERRUPTED report remains open. Use WINDOWS_VERIFY_1322.md. Do not promote any profile before controller import, supervised testing and sew-out review.

SAM2_T4.ipynb is a separate, unexecuted comparison of conventional and model-guided edge assignment on three disclosed development inputs. No CUDA run or model weights were available here. Its cells were syntax checked. No model was integrated. See the model card and API links in the notebook. Existing core dependencies are unchanged. The release protocol remains locked pending explicit authorization.

## Regression verification

Linux Python 3.12.16 with disposable PostgreSQL and Redis passed 629 tests in 258.48 seconds. Three skipped tests require private owner files. One Starlette warning concerns the test client's HTTP dependency. All 61 frontend tests passed. Type checking, lint, the web production build and the local Studio build passed. The seven original development PNGs also regenerated byte-for-byte from the credited SVG sources using Inkscape 1.4 at 512 px width.
