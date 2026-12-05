# Research and decisions

## Phase 1 and Phase 2 decisions

- Pillow handles raster decoding, EXIF and median filtering. Review exact release and transitive licenses before deployment.
- NumPy provides array math for color conversion, sampling and clustering. NumPy is BSD-3-Clause licensed; confirm bundled native-library notices and include required notices when distributing.
- No OpenCV, scikit-image, SciPy, embroidery engine or paid API is used in this phase. Connected components use project-owned scanline union-find.
- CIELAB is D65/2-degree with standard sRGB transfer; merge metric is CIE76 Euclidean Delta E (default threshold 10; default cap 8 colors). Delta E is perceptual distance, not thread or fabric matching.
- K-means uses seeded weighted K-means++ initialization and deterministic Lloyd updates on sampled colors. All input foreground pixels are assigned in chunks.
- Alpha-selected pixels alone become thread candidates. Opaque white remains foreground. Coverage and component filters default to no removal; explicit filters return excluded masks and warning counts.
- Connectivity is 8 for color regions and 4 for background holes. This dual convention avoids diagonal foreground/background ambiguity. Raw binary masks retain topology without morphological repair.
- Python 3.12 is the target, but implementation/testing currently uses Python 3.11.7; 3.12 is unverified.

## Open research

Validate thresholds and outputs on licensed logos with JPEG artifacts, antialiasing, transparency, white details, narrow counters and tiny islands. Determine when to present user choices instead of auto-merging. Later evaluate physical thread color calibration, material-specific pull, robust polygon offsets and DST semantics with independent tools and sew-outs.

The Phase 2 synthetic audit compared thresholds 5, 10 and 15. Two intentional red fills remain separate at 5 and 10; at 15 they merge. A JPEG artifact fixture produced 8, 6 and 5 candidates respectively with the default 8-color cap. This supports 10 as a conservative starting default for the supplied fixtures; licensed customer artwork and thread/fabric evaluation are still needed before broader claims.
