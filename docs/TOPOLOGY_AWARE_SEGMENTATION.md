# Topology-aware raster processing

An artwork retains its source SHA-256, full-color normalized image, processed image and final color masks. The comparison panel uses the actual normalized, processed, segmented and technical previews. Fully opaque white remains foreground. Native planning keeps the existing artwork scale and vector boundaries.

## What failed

All 15 previously budget-limited Lucide inputs had several nearly identical opaque RGB values. The earlier single-pigment test required exact equality of every opaque sample. Antialiased boundary RGB then reached clustering as separate pigments. This generated 71–443 mask components per image. These were representation limits. The process did not exhaust system memory.

## Recovery rule

Only a region-count exception can enter ink-2. The prior alpha-v1 stage still runs first. The input must have at most 262,144 pixels, at least 64 opaque pixels, 16 translucent samples, transparency and at most eight opaque colors. At least 95% of opaque samples must agree exactly. Every 8-connected alpha island must contain that pigment. An alternate opaque patch larger than 32 pixels, more than 8,192 scan runs in either diagnostic mask, over 64 alpha islands, maximum premultiplied channel error above 2.1 or mean alpha-weighted CIE76 error above 0.5 blocks recovery.

The replacement changes RGB only on foreground, never alpha. It records original opaque colors, dominant color, changed pixel count, mask hash and measured errors. The original remains available. Small intentional, nearly indistinguishable pigment changes are a residual risk. Review the comparison before use. JPEG noise without transparency cannot enter this route. The same production segmentation limits apply to the second attempt.

## Ownership and bounds

The hierarchy is pigment → source region → vector components and interior rings → optional owned cells. Within a region, foreground uses 8-connectivity and voids use 4-connectivity. A spatial label raster records stable region IDs. Horizontal and vertical pairs count shared pixel sides once, excluding background and diagonal touches. A foreground equality assertion precedes graph publication. The diagnostic index is limited to two million pixels and 64 regions. Larger inputs retain ordinary validation without this optional graph.

For P pixels, R regions and K scan runs, label construction costs O(P + sum of bounding box areas) time. Adjacent-pair and color sorting cost O(P log P) worst case. Auxiliary space is O(P + R² + K) apart from existing input masks. The graph never creates a right to cross a boundary. Physical distances are derived from the original vector transform. Checkerboards, tiny separate pigments, color counters and antialiasing are covered by tests/test_phase124.py.
