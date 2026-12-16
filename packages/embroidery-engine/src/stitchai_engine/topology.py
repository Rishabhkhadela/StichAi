"""Bounded topology evidence and conservative recovery of single-ink alpha rasters."""

from dataclasses import replace
from hashlib import sha256

import numpy as np
from PIL import Image

from .compact import MAX_COMPONENTS
from .segmentation import _label_runs, rgb_to_lab


def restore_ink(pre, meta):
    """Only after a component rejection. Preserve every alpha byte and every island."""
    if pre.image.width * pre.image.height > 262144:
        return
    rgba = np.array(pre.image)
    a = rgba[:, :, 3]
    solid = a == 255
    active = a > 0
    if solid.sum() < 64 or ((a > 0) & ~solid).sum() < 16 or not (a == 0).any():
        return
    rgb = rgba[:, :, :3]
    colors, counts = np.unique(rgb[solid], axis=0, return_counts=True)
    ref = colors[counts.argmax()]
    if counts.max() < 0.95 * counts.sum() or len(colors) > 8:
        return
    delta = np.abs(rgb.astype(float) - ref) * a[:, :, None] / 255
    if delta.max() > 2.1:
        return
    # A detached secondary pigment or a sizeable alternate opaque patch is a feature.
    core = solid & (rgb == ref).all(axis=2)
    groups = _label_runs(active, 8, 8192)
    if len(groups) > 64 or any(
        not any(core[y, lo:hi].any() for y, lo, hi in runs) for runs in groups.values()
    ):
        return
    alternatives = solid & ~core
    patches = _label_runs(alternatives, 8, 8192)
    if any(sum(hi - lo for y, lo, hi in runs) > 32 for runs in patches.values()):
        return
    changed = active & (rgb != ref).any(axis=2)
    err = (
        np.linalg.norm(rgb_to_lab(rgb[active]) - rgb_to_lab(ref), axis=1)
        * a[active]
        / 255
    )
    if err.mean() > 0.5:
        return
    rgb[active] = ref
    return replace(pre, image=Image.fromarray(rgba)), dict(
        meta,
        version="ink-2",
        method="Bounded single-ink alpha reconstruction after region limit",
        changed_pixels=int(changed.sum()),
        max_premultiplied_delta=float(delta.max()),
        mean_alpha_weighted_delta_e=float(err.mean()),
        original_solid_rgb=colors.tolist(),
        dominant=ref.tolist(),
        alpha_sha256=sha256(a.tobytes()).hexdigest(),
        alpha_components=len(groups),
        changed_mask_sha256=sha256(changed.tobytes()).hexdigest(),
    )


def adjacency(seg):
    w, h = seg.statistics.image_width, seg.statistics.image_height
    if w * h > 2_000_000 or seg.statistics.region_count > MAX_COMPONENTS:
        return dict(measured=False, reason="diagnostic budget")
    radix = seg.statistics.region_count + 1
    labels = np.zeros((h, w), dtype=np.int16)
    nodes = []
    for m in seg.color_masks:
        for r in m.regions:
            x, y, rw, rh = r.bbox_xywh
            labels[y : y + rh, x : x + rw][r.mask] = len(nodes) + 1
            nodes.append(
                dict(
                    source=r.region_id,
                    color=r.color_id,
                    holes=r.hole_count,
                    pixels=r.pixel_count,
                    bbox=r.bbox_xywh,
                )
            )
    if not np.array_equal(labels > 0, seg.foreground_mask & ~seg.excluded_mask):
        raise ValueError("topology label mismatch")
    edges = {}
    for a, b in ((labels[1:], labels[:-1]), (labels[:, 1:], labels[:, :-1])):
        diff = (a != b) & (a > 0) & (b > 0)
        pairs = np.minimum(a[diff], b[diff]) * radix + np.maximum(a[diff], b[diff])
        keys, counts = np.unique(pairs, return_counts=True)
        for k, c in zip(keys, counts):
            edges[int(k)] = edges.get(int(k), 0) + int(c)
    return dict(
        measured=True,
        nodes=nodes,
        shared_edges=[
            (nodes[k // radix - 1]["source"], nodes[k % radix - 1]["source"], edges[k])
            for k in sorted(edges)
        ],
        label_sha256=sha256(labels.astype("<i2").tobytes()).hexdigest(),
    )
