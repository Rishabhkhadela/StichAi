"""Secondary palette classification for anti-aliased flat graphics only."""

from dataclasses import replace
from hashlib import sha256

import numpy as np
from PIL import Image, ImageFilter

from .segmentation import _label_runs, segment_image


def classify(pre, cfg):
    if (
        cfg.max_regions != 64
        or cfg.color_merge_delta_e
        or cfg.alpha_threshold
        or pre.image.width * pre.image.height > 262144
        or not 2 <= cfg.max_colors <= 12
    ):
        return
    rgba = np.array(pre.image)
    rgb = rgba[:, :, :3]
    alpha = rgba[:, :, 3]
    solid = alpha == 255
    active = alpha > 0
    if not (solid.any() and (~active).any() and (active & ~solid).sum() >= 16):
        return
    # Protect actual ink seeds and thin strokes. Infer a pigment only from a
    # fully opaque, flat cross. A disconnected accent needs its own anchor.
    core = solid.copy()
    core[[0, -1], :] = False
    core[:, [0, -1]] = False
    for axis in (0, 1):
        for step in (-1, 1):
            core &= np.roll(solid, step, axis) & (np.roll(rgb, step, axis) == rgb).all(
                2
            )
    if core.sum() < 0.83 * active.sum():
        return
    colors = np.unique(rgb[core], axis=0)
    if not 2 <= len(colors) <= cfg.max_colors:
        return
    labels = np.full(active.shape, -1, dtype=np.int16)
    for i, c in enumerate(colors):
        labels[solid & (rgb == c).all(2)] = i
    edge = active & (labels < 0)
    if not 0 < edge.sum() <= min(18000, active.sum() * 0.1):
        return
    local = []
    for i in range(len(colors)):
        local.append(
            np.asarray(Image.fromarray(labels == i).filter(ImageFilter.MaxFilter(7)))[
                edge
            ]
        )
    local = np.stack(local, axis=1)
    palette = colors.astype(float)
    delta = rgb[edge].astype(float)[:, None] - palette
    errors = np.linalg.norm(delta, axis=2)
    errors[~local] = np.inf
    if not local.any(axis=1).all():
        return

    dist = errors.min(1) * alpha[edge] / 255
    # Measure residual to a local two-pigment blend, including rounded alpha.
    residual = dist.copy()
    for i, u in enumerate(palette):
        for j, v in enumerate(palette[:i]):
            use = local[:, i] & local[:, j]
            if not use.any():
                continue
            d = v - u
            a = delta[use, i]
            t = np.clip((a @ d) / (d @ d), 0, 1)
            residual[use] = np.minimum(
                residual[use],
                np.linalg.norm(a - t[:, None] * d, axis=1) * alpha[edge][use] / 255,
            )
    # At a junction the vector renderer may composite more than two inks.
    # Test a convex blend of up to three nearby solid pigments. This test
    # does not allow assignment to a nonincident label.
    from itertools import combinations

    if (residual > 6).any():
        wide = np.stack(
            [
                np.asarray(
                    Image.fromarray(labels == i).filter(ImageFilter.MaxFilter(17))
                )[edge]
                for i in range(len(colors))
            ],
            axis=1,
        )
        for n in (2, 3):
            for ids in combinations(range(len(palette)), n):
                use = (residual > 6) & wide[:, ids].all(1)
                if not use.any():
                    continue
                u = palette[ids[0]]
                mat = palette[list(ids[1:])] - u
                a = delta[use, ids[0]]
                w = a @ np.linalg.pinv(mat)
                ok = (w >= 0).all(1) & (w.sum(1) <= 1)
                err = np.linalg.norm(a - w @ mat, axis=1) * alpha[edge][use] / 255
                residual[use] = np.minimum(residual[use], np.where(ok, err, np.inf))
    # Assign a mixed edge only to an incident solid label. Synchronous
    # fronts are order independent and never bridge transparent gaps.
    for _ in range(6):
        incident = np.stack(
            [
                np.asarray(
                    Image.fromarray(labels == i).filter(ImageFilter.MaxFilter(3))
                )[edge]
                for i in range(len(colors))
            ],
            axis=1,
        )
        costs = np.where(incident, errors, np.inf)
        add = (labels[edge] < 0) & np.isfinite(costs.min(1))
        pending = labels[edge]
        pending[add] = costs[add].argmin(1)
        labels[edge] = pending
        if (pending >= 0).all():
            break
    else:
        return
    winner = labels[edge]
    # Never erase unanchored components or invent a new pigment island.
    components = []
    for i in range(len(colors)):
        groups = _label_runs(labels == i, 8, 32768)
        components.append(len(groups))
        if any(
            not any(
                solid[y, lo:hi].any()
                and ((rgb[y, lo:hi] == colors[i]).all(1) & solid[y, lo:hi]).any()
                for y, lo, hi in group
            )
            for group in groups.values()
        ):
            return
    rgb[edge] = colors[winner]
    seg = segment_image(replace(pre, image=Image.fromarray(rgba)), cfg)
    if (
        seg.statistics.algorithm != "exact"
        or not np.array_equal(active, seg.foreground_mask)
        or seg.statistics.excluded_pixels
    ):
        return
    return seg, dict(
        method="local-pigment-1",
        palette=colors.tolist(),
        classification_pixels=int(edge.sum()),
        max_residual=float(residual.max()),
        ambiguous=int((residual > 6).sum()),
        component_counts=components,
        alpha_sha256=sha256(alpha.tobytes()).hexdigest(),
        label_sha256=sha256(labels.astype("<i2").tobytes()).hexdigest(),
    )
