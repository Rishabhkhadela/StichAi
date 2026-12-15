"""Estimate color tradeoffs on small uploads without producing stitch candidates."""

import numpy as np
from PIL import Image

from .segmentation import SegmentationConfig, _hole_count, rgb_to_lab, segment_image


def packed_preview(rgba, masks):
    """Encode up to eight disjoint color planes as nibbles, with lossless alpha."""
    import hashlib

    h, w = rgba.shape[:2]
    if h * w > 65536 or not 1 <= len(masks) <= 8:
        raise ValueError("indexed review limit")
    labels = np.zeros((h, w), dtype=np.uint8)
    palette = [(0, 0, 0)]
    for idx, mask in enumerate(masks, 1):
        if mask.mask.shape != labels.shape or np.any(labels[mask.mask]):
            raise ValueError("ambiguous color ownership")
        labels[mask.mask] = idx
        palette.append(mask.candidate.rgb)
    if not np.array_equal(labels > 0, rgba[:, :, 3] > 0):
        raise ValueError("review lost foreground")
    indices = labels.ravel()
    pairs = np.zeros((len(indices) + 1) // 2, dtype=np.uint8)
    pairs[:] = indices[::2] << 4
    pairs[: len(indices) // 2] |= indices[1::2]
    table = np.asarray(palette, dtype=np.uint8)
    alpha = rgba[:, :, 3].tobytes()
    raw = pairs.tobytes() + table.tobytes() + alpha
    unpacked = (
        np.column_stack((pairs >> 4, pairs & 15)).reshape(-1)[: h * w].reshape(h, w)
    )
    if not np.array_equal(labels, unpacked):
        raise ValueError("label map mismatch")
    preview = rgba.copy()
    visible = unpacked > 0
    preview[visible, :3] = table[unpacked[visible]]
    return preview, dict(
        index_bytes=len(pairs),
        alpha_bytes=len(alpha),
        palette_bytes=table.nbytes,
        map_sha256=hashlib.sha256(raw).hexdigest(),
        original_planes_bytes=h * w * len(masks),
        exact_label_roundtrip=True,
        meaning="selected palette with source alpha. Original artwork retained separately",
    )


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
        rgb, encoding = packed_preview(rgba, s.color_masks)
        components = []
        holes = []
        for mask in s.color_masks:
            components.append(len(mask.regions))
            holes.append(sum(r.hole_count for r in mask.regions))
        err = np.linalg.norm(source - rgb_to_lab(rgb[:, :, :3][active]), axis=1)
        if not np.array_equal(s.foreground_mask, active) or s.excluded_mask.any():
            raise ValueError("alpha mismatch")
        result.append(
            dict(
                max_colors=k,
                encoding=encoding,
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


def edge_proposal(image):
    """Review-only consensus over fully covered, locally similar pixels."""
    if image.width * image.height > 65536 or max(image.size) > 512:
        raise ValueError("palette study budget")
    rgba = np.array(image.convert("RGBA"))
    rgb = rgba[:, :, :3]
    pixels = rgb.astype(float)
    lab = rgb_to_lab(rgb.reshape(-1, 3)).reshape(rgb.shape)
    solid = rgba[:, :, 3] == 255
    count = np.ones(solid.shape, dtype=int)
    total = pixels.copy()
    for dy, dx in ((1, 0), (0, 1), (-1, 0), (0, -1)):
        mask = solid & np.roll(solid, (dy, dx), (0, 1))
        if dy:
            mask[0 if dy > 0 else -1, :] = False
        if dx:
            mask[:, 0 if dx > 0 else -1] = False
        mask &= np.linalg.norm(lab - np.roll(lab, (dy, dx), (0, 1)), axis=-1) <= 6
        count += mask
        total[mask] += np.roll(pixels, (dy, dx), (0, 1))[mask]
    # Preserve isolated details and alpha edges. Do not automatically apply.
    use = count >= 4
    rgb[use] = np.rint(total[use] / count[use, None]).astype(np.uint8)
    return Image.fromarray(rgba)


def consensus_proposal(image):
    """Review-only 3x3 medoid approximation. Never cross alpha or high contrast edges."""
    if image.width * image.height > 65536 or max(image.size) > 512:
        raise ValueError("palette study budget")
    rgba = np.array(image.convert("RGBA"))
    rgb = rgba[:, :, :3]
    lab = rgb_to_lab(rgb.reshape(-1, 3)).reshape(rgb.shape)
    if min(image.size) < 3:
        return Image.fromarray(rgba)
    center = lab[1:-1, 1:-1]
    samples = []
    for i in range(3):
        for j in range(3):
            block = lab[i : i + center.shape[0], j : j + center.shape[1]]
            samples.append(block)
    samples = np.stack(samples)
    mask = (np.linalg.norm(samples - center, axis=-1).max(axis=0) <= 8) & (
        np.lib.stride_tricks.sliding_window_view(rgba[:, :, 3], (3, 3)).min(
            axis=(-2, -1)
        )
        == 255
    )
    # A close consensus has to include the center. Preserve isolated accents.
    median = np.median(samples, axis=0)
    delta = np.linalg.norm(samples - median, axis=-1)
    mask &= (delta[4] <= 4) & ((delta <= 3).sum(axis=0) >= 6)
    y, x = np.where(mask)
    nearest = delta[:, y, x].argmin(axis=0)
    rgb[y + 1, x + 1] = rgb[y + nearest // 3, x + nearest % 3]
    return Image.fromarray(rgba)
