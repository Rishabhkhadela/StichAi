"""Secondary exact-palette admission for small, lossless local inputs."""

from dataclasses import replace

import numpy as np

from .segmentation import segment_image

MAX_COMPONENTS = 96


def compact_pass(pre, cfg, edge_budget, *, staged=False):
    """Return None when this image requires normal rejection or review."""
    if (
        cfg.max_regions != 64
        or cfg.color_merge_delta_e
        or pre.image.width * pre.image.height > 262144
    ):
        return
    rgba = np.asarray(pre.image)
    if (
        rgba.ndim != 3
        or rgba.shape[-1] != 4
        or np.any((rgba[:, :, 3] != 0) & (rgba[:, :, 3] != 255))
    ):
        return
    # Bound work before allocating another set of masks. Transparent RGB is immaterial.
    if pre.image.getcolors(cfg.max_colors + 1) is None:
        return
    seg = segment_image(
        pre,
        replace(
            cfg,
            max_regions=500 if staged else MAX_COMPONENTS,
            max_mask_bytes=min(cfg.max_mask_bytes, 8388608),
            max_scanline_runs=min(cfg.max_scanline_runs, 32768),
        ),
    )
    st = seg.statistics
    if (
        st.algorithm != "exact"
        or st.source_unique_color_count != st.color_count
        or not seg.supported
        or st.excluded_pixels
        or not 64 < st.region_count <= (500 if staged else MAX_COMPONENTS)
    ):
        return
    cells = edges = 0
    groups = {}
    for mask in seg.color_masks:
        ids = []
        for r in mask.regions:
            cells += r.mask.size
            if cells > 524288:
                return
            pad = np.pad(r.mask, 1)
            edges += sum(int(np.count_nonzero(np.diff(pad, axis=ax))) for ax in (0, 1))
            if edges > min(edge_budget, 32768):
                return
            ids.append(r.region_id)
        groups[mask.candidate.color_id] = ids
    return seg, dict(
        mode="exact-compact-1",
        regions=st.region_count,
        mask_cells=cells,
        exposed_edges=edges,
        color_groups=groups,
        region_limit=500 if staged else MAX_COMPONENTS,
    )


def local_skeleton(region, transform):
    """Thin the exact cropped mask, then restore the absolute graph frame."""
    from .geometry_analysis import analyze_skeleton_widths
    from .satin_centerline import build_skeleton_graph

    x, y, w, h = region.bbox_xywh
    local = analyze_skeleton_widths(region.mask, transform, offset_xy=(x, y))
    canvas = np.zeros(
        (transform.canvas_height_px, transform.canvas_width_px), dtype=bool
    )
    canvas[y : y + h, x : x + w] = local.skeleton
    return build_skeleton_graph(canvas, transform), local.widths_mm
