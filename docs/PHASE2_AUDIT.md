# Phase 2 engineering audit

Audit date: 2026-12-05. Scope: existing Phase 1 image intake, Phase 2 segmentation source, tests, CLI, and generated synthetic diagnostics. No Phase 3 stitch geometry or machine encoder was added.

## Acceptance evidence

| Requirement | Evidence | Result |
| --- | --- | --- |
| Full existing suite and Phase 1 regressions | pytest on Python 3.11.7 | 45 passed; one Starlette/AnyIO deprecation warning |
| Installable standalone engine and CLI | Editable local install without dependency downloads; stitchai-segment --help and batch invocation | Passed |
| PNG/JPEG validation, limits, EXIF, alpha and background handling | Existing loader and image preprocessing regression tests | Passed; unsupported/corrupt inputs rejected; opaque white is retained |
| Color segmentation | Exact palette for small clean palettes; seeded weighted Lab K-means otherwise; CIE76 merge | Passed on synthetic fixtures |
| Transparent pixels and foreground accounting | Transparent fixture and invariant tests across all seven images | Passed; masks are disjoint and assigned plus explicitly excluded pixels equal foreground |
| Holes and disconnected objects | A/O fixture has 2 holes; transparent ring has 1; same-color island fixture has 3 regions | Passed |
| Noise and complexity handling | Explicit opt-in coverage/component filtering; pixel, scanline run, region and mask-memory limits raise structured errors | Passed; no morphology is applied |
| CLI outputs | Seven per-image folders under outputs/phase2; each contains exact original, normalized RGBA, quantized RGBA, color_masks/*.png, connected_regions.png, palette_preview.png and statistics.json | Passed; stats include preprocessing and segmentation configuration, regions, warnings and threshold comparison |
| Repeat runs | CLI rerun with a lower color cap | Passed; prior generated color masks are removed so output files match current stats |
| Paid APIs/third-party digitizers | Source/dependency review | None used |
| Python compatibility | Runtime used for test/install: Python 3.11.7 | 3.12 remains unverified |

The generated output folders are:
- outputs/phase2/synthetic_logo/
- outputs/phase2/synthetic_logo_transparent/
- outputs/phase2/phase2/disconnected_same_color/
- outputs/phase2/phase2/jpeg_compression_artifacts/
- outputs/phase2/phase2/letters_with_holes/
- outputs/phase2/phase2/similar_intentional_colors/
- outputs/phase2/phase2/transparent_artwork/

The repository ignores outputs/, virtual environments, .env files, credential/secret directories and common private-key/service-account formats. Synthetic source fixtures and the deterministic generator are tracked; generated previews are local diagnostics.

## CIE76 threshold comparison

CIE76 is Euclidean distance in CIELAB using D65/2-degree conversion. The synthetic intentional red pair has measured distance ΔE76 = 14.397. Counts below use default maximum colors 8; columns report detected color candidates at thresholds 5, 10 and 15. Region and hole counts are from the default threshold 10 result.

| Synthetic input | Colors at ΔE 5 / 10 / 15 | Regions at 10 | Holes at 10 |
| --- | ---: | ---: | ---: |
| disconnected_same_color.png | 1 / 1 / 1 | 3 | 0 |
| jpeg_compression_artifacts.jpg | 8 / 6 / 5 | 19 | 2 |
| letters_with_holes.png | 1 / 1 / 1 | 2 | 2 |
| similar_intentional_colors.png | 2 / 2 / 1 | 2 | 0 |
| transparent_artwork.png | 2 / 2 / 2 | 2 | 1 |
| synthetic_logo.jpg | 8 / 8 / 5 | 81 | 3 |
| synthetic_logo_transparent.png | 2 / 2 / 2 | 2 | 0 |

Threshold 10 keeps the intentional red pair separate. At 15 the pair merges, as expected for a distance of about 14.4. Lower thresholds retain more JPEG color candidates; the cap and merge setting trade detail for palette simplicity. The audited defaults are maximum 8 colors and Delta E 10.

## Known limitations

- Validation is synthetic and does not establish behavior across commercial artwork, thread charts, fabrics, stabilizers or machines.
- JPEG boundaries can still fragment into regions: the supplied compressed logo produced 81 connected regions at the default settings. No automatic spatial cleanup is applied because morphology can erase counters and narrow details. Phase 1 median denoising exists but the CLI uses its default radius 0.
- The 8-color cap and CIE76 threshold can collapse intentional colors in complex designs. Raising the cap or lowering the threshold can retain more distinctions but can also retain compression artifacts.
- CIE76 is a basic perceptual metric, not CIEDE2000, thread matching or sew-out color prediction.
- Small-color and small-component filters are opt-in. When enabled, removed pixels are recorded in excluded_mask and structured warnings; users must review exclusions.
- Complexity limits fail with structured errors instead of returning partial segmentation.
- Only PNG and JPEG are accepted. Raster segmentation outputs are not embroidery stitch paths; millimeter coordinates, stitch strategies, sequencing, STAI, previews and machine encoders remain unimplemented.
- Python 3.12 has not been tested. No physical sew-out was possible because no stitch generator exists.

## Reproduction

From the repository root in PowerShell, after installing the engine package:

    stitchai-segment --input datasets\synthetic --output outputs\phase2 --recursive
    pytest

The command writes only local diagnostics under outputs/phase2/, which is Git-ignored.
