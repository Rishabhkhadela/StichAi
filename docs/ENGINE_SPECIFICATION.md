# Engine specification

## Implemented: raster preprocessing

The standalone Pillow-based package validates PNG/JPEG signature and decoded format, encoded byte and pixel limits, corruption, and Pillow decompression safety errors. It applies EXIF orientation, RGBA normalization, alpha preservation, explicit compositing and optional median denoising. Opaque white is never removed implicitly.

## Implemented: color segmentation

Input is a PIL RGBA image or Phase 1 PreprocessResult. Foreground is alpha > configurable threshold; transparent/below-threshold pixels never enter clustering. Opaque white is ordinary foreground color. No morphological operation is applied.

For a small clean palette (unique RGB count <= both exact_color_limit and max_colors), exact RGB classes are retained. Otherwise seeded, deterministic weighted Lloyd K-means++ runs in CIELAB over a deterministic pixel sample; all foreground pixels are assigned to final centers in chunks. The configured random seed, sorted unique sample colors, stable argmin tie behavior, and fixed iteration/tolerance make results repeatable.

RGB conversion uses the standard sRGB transfer curve, D65 reference white, 2-degree observer and CIELAB equations. Perceptual merging uses CIE 1976 Delta E (Euclidean distance in Lab). The default merge threshold is 10.0 and the default output cap is 8 colors. Both are configurable. Closest eligible pairs are merged iteratively with sample/frequency-weighted centroids. This can merge a chain of nearby shades; inspect warnings and thresholds for designs where subtle shades are intentional.

minimum_color_coverage is relative to alpha-selected foreground and defaults to zero, retaining small colors. min_component_area defaults to zero; only explicit settings filter islands. Every such excluded pixel is represented in excluded_mask and warnings. Result validation enforces disjoint color masks and accounts for every foreground pixel as assigned or excluded.

Connected components use an in-house scanline run union-find with 8-connectivity. Region masks are cropped boolean arrays retaining interior holes. Hole counts use 4-connected background, the dual convention. No dilation, erosion or contour simplification occurs. Color IDs hash representative RGB; region IDs derive from color ID, top-left position and pixel area. Segmentation statistics and coded warnings expose counts, algorithm, filtering and complexity. Pixel, scanline-run, output-mask-memory and region limits raise SegmentationComplexityError with a structured error warning.

## Planned

Palette/region editing, topology-preserving vector contours, px-to-mm transform, geometric stitch paths (running, satin, tatami, underlay), sequencing, machine constraints, STAI, stitch preview, DST/PES/EXP/JEF, API upload/digitization jobs and ML recommendations are not implemented.

## Debug CLI

Run python -m stitchai_engine.segmentation_cli --input <file-or-directory> --output outputs\phase2 --recursive to process supported PNG/JPEG files. The CLI writes original, preprocessed, quantized, per-color masks, connected-region visualization, palette preview and statistics JSON for each image. Statistics include warnings and CIE76 comparisons at 5, 10 and 15. The CLI is part of the standalone engine package and has no API or frontend dependency. Local debug outputs are Git-ignored.
