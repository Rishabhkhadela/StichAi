# Alpha-aware preprocessing

The API stores the uploaded bytes and normalized RGBA before preprocessing. For inputs up to two million pixels, alpha-v1 searches for one exact RGB across all fully opaque pixels. Where all partially transparent pixels differ by at most one premultiplied byte per channel from this pigment, it corrects only neighboring partial pixels within a five-by-five window. Full alpha, transparent gaps, original dimensions and opaque details are untouched. Conflicting pigment evidence or large images bypass correction. A subtle intentional translucent shade within this bound can change. Inspect processed.png and preprocessing.json.

Foreground IoU is exactly one by invariant. This is a mask measure. Existing Lab clustering, pixel, component, edge, vertex and memory caps still apply. Aggressive JPEG filtering, median replacement, morphology and resizing risk changing the fine lines in the fragmented test. The resource error remains actionable by supplying a lossless source or separating artwork into approved components.

## Phase 12.3

Small images up to 512 px per side and 65,536 total pixels can use local Compare palettes to inspect existing Lab segmentation at 8, 4 or 2 colors where applicable. The diagnostic pass counts up to 8,192 components without vectorization. Actual conversion retains its 64-region ceiling. No alternative is applied automatically. Alpha overlap does not measure color fidelity.
