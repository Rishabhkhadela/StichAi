"""Estimate color tradeoffs on small uploads without producing stitch candidates."""

import numpy as np
from PIL import Image

from .segmentation import SegmentationConfig, _hole_count, rgb_to_lab, segment_image


def analyze(image, colors, merge=0):
    """Count diagnostic masks only. This does not authorize vectorization."""
    if (
        image.width * image.height > 65536
        or max(image.size) > 512
        or not 2 <= colors <= 8
    ):
        raise ValueError("palette study budget")
    rgba = np.asarray(image.convert("RGBA"))
    active = rgba[:, :, 3] > 0
    if not active.any():
        raise ValueError("empty artwork")
    source = rgb_to_lab(rgba[:, :, :3][active])
    result = []
    for k in sorted({colors, min(4, colors), 2}, reverse=True):
        # This mask-only pass never enters the 64-region production vectorizer.
        s = segment_image(
            image,
            SegmentationConfig(
                max_colors=k,
                color_merge_delta_e=merge,
                max_regions=8192,
                max_pixels=65536,
                max_scanline_runs=65536,
            ),
        )
        rgb = np.zeros_like(rgba)
        rgb[:, :, 3] = rgba[:, :, 3]
        components = []
        holes = []
        for mask in s.color_masks:
            rgb[mask.mask, :3] = mask.candidate.rgb
            components.append(len(mask.regions))
            holes.append(sum(r.hole_count for r in mask.regions))
        err = np.linalg.norm(source - rgb_to_lab(rgb[:, :, :3][active]), axis=1)
        if not np.array_equal(s.foreground_mask, active) or s.excluded_mask.any():
            raise ValueError("alpha mismatch")
        result.append(
            dict(
                max_colors=k,
                colors=len(components),
                regions=sum(components),
                components=components,
                holes_by_color=holes,
                alpha_holes=_hole_count(active),
                alpha_iou=1.0,
                alpha_area_delta_px=0,
                alpha_boundary_displacement_px=0,
                mean_delta_e=float(err.mean()),
                p95_delta_e=float(np.percentile(err, 95)),
                thread_priority=sorted(
                    [
                        dict(rgb=m.candidate.rgb, pixels=m.candidate.pixel_count)
                        for m in s.color_masks
                    ],
                    key=lambda v: (-v["pixels"], v["rgb"]),
                ),
                high_error_pixels=int((err > 10).sum()),
                max_delta_e=float(err.max()),
                changed_pixels=int(np.count_nonzero(err > 1e-6)),
                review=True,
                preview=Image.fromarray(rgb),
            )
        )
    # Never silently apply a recommendation. A small region count alone is insufficient.
    base = result[0]
    for r in result:
        r["fidelity_gate"] = bool(
            r["mean_delta_e"] <= min(8, base["mean_delta_e"] + 1)
            and r["p95_delta_e"] <= 15
            and r["regions"] <= 64
            and r["alpha_holes"] == base["alpha_holes"]
        )
    return result
