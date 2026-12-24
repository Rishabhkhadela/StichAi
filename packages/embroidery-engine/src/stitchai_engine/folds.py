"""Boundaries between neighboring pieces that share one thread color.

A photo of satin shows each column as a pale ridge. Two columns that touch leave a
dark groove between them. The groove is evidence for a boundary, while a slow change of
light is not. No thread color is added here: a groove only separates shapes, so each
of them can be sewn in its own direction.
"""

from dataclasses import dataclass

import numpy as np

from . import imaging, stroke_graph

STRONG, WEAK = 0.03, 0.012


def _curvature(values, sigma):
    """Darkness across the darkest direction. Positive inside a dark line."""
    v = imaging.gaussian(values, sigma)
    gy, gx = np.gradient(v)
    gyy = np.gradient(gy, axis=0)
    gxy, gxx = np.gradient(gx)
    mean, off = (gxx + gyy) / 2, np.sqrt(((gxx - gyy) / 2) ** 2 + gxy**2)
    return (off - mean) * sigma**2


@dataclass(frozen=True)
class Groove:
    """A dark line inside one color, in `up` samples."""

    points: np.ndarray
    # How much darker than its thread, and how much of the thread's purity is left.
    excess: float
    purity: float

    @property
    def overlay(self):
        """A black line drawn over the color, not a gap between two pieces."""
        return self.excess > 0.09 and self.purity < 0.72

    @property
    def length(self):
        return float(np.hypot(*np.diff(self.points, axis=0).T).sum())


def grooves(absorbance, owner, up, *, edge_px=2.0, rim_px=3.4, lone_px=15.0):
    """Return {slot: [Groove]} for dark lines inside each color.

    Thread always turns dark at its outline. A line that stays within `rim_px` of the
    outline is that shade. A short line that meets no other one is shade on a leaf.
    """
    k = 2
    absorbance = np.asarray(absorbance)
    dark = imaging.resize(absorbance.mean(axis=2), k)
    top, low = absorbance.max(axis=2), absorbance.min(axis=2)
    pure = imaging.resize((top - low) / np.maximum(top, 1e-3), k)
    way, _ = imaging.orientation(dark, sigma=1.2, spread=3.0)
    calm = imaging.along_lines(dark, way, 7.0)
    line = _curvature(calm, 2.0)
    step = up // k
    owner = owner[step // 2 :: step, step // 2 :: step]
    out = {}
    for slot in range(int(owner.max()) + 1):
        mask = owner == slot
        if mask.sum() < 60 * k * k:
            continue
        room = imaging.distance(mask, limit=int(8 * k))
        value = np.where(mask & (room >= edge_px * k), line, 0)
        labels, counts = imaging.components(value > WEAK)
        hits = np.bincount(
            labels.ravel(), weights=(value > STRONG).ravel(), minlength=len(counts)
        )
        keep = hits >= 2 * k
        keep[0] = False
        if not keep.any():
            continue
        usual = float(np.median(dark[mask])), float(np.median(pure[mask]))
        graph = stroke_graph.build(keep[labels], smoothing=2.0, minimum_pixels=6)
        degree = graph.degrees()
        found = []
        for s in graph.strokes:
            free = [degree[n] == 1 for n in (s.a, s.b)]
            p = np.array(s.points)
            x, y = np.clip(p - 0.5, 0, np.array(mask.shape[::-1]) - 1.001).T
            near = imaging.bilinear(room, x, y) < rim_px * k
            if near.mean() > 0.7 or s.length < (lone_px if all(free) else 6.0) * k:
                continue
            found.append(
                Groove(
                    _reach(p, free, mask, k * (rim_px + 3.5)) * step,
                    float(np.median(imaging.bilinear(dark, x, y))) - usual[0],
                    float(np.median(imaging.bilinear(pure, x, y)))
                    / max(usual[1], 1e-3),
                )
            )
        if found:
            out[slot] = found
    return out


def _reach(points, free, mask, limit):
    """Lead a free groove end to the outline when it already points at it."""
    h, w = mask.shape
    parts = [points]
    for front in (True, False):
        if not free[0 if front else 1]:
            continue
        p = points if front else points[::-1]
        back = p[min(len(p) - 1, 8)]
        v = p[0] - back
        size = float(np.hypot(*v))
        if size < 1e-6:
            continue
        steps = np.arange(0.5, limit, 0.5)[:, None] * (v / size)
        ray = p[0] + steps
        x = np.clip(ray[:, 0].astype(int), 0, w - 1)
        y = np.clip(ray[:, 1].astype(int), 0, h - 1)
        out = np.flatnonzero(~mask[y, x])
        if not len(out):
            continue
        tail = ray[: int(out[0]) + 2]
        parts = [tail[::-1], *parts] if front else [*parts, tail]
    return np.vstack(parts)


def carve(polygon, lines, width):
    """Cut a polygon along grooves. Returns the pieces, largest first."""
    from shapely.geometry import LineString
    from shapely.ops import unary_union

    cuts = [
        LineString(p).simplify(0.3).buffer(width / 2, cap_style="flat", quad_segs=3)
        for p in lines
        if len(p) > 1 and LineString(p).intersects(polygon)
    ]
    if not cuts:
        return [polygon]
    g = polygon.difference(unary_union(cuts))
    parts = [p for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon"]
    return sorted((p for p in parts if not p.is_empty), key=lambda p: -p.area)


def part(polygon, half, smallest):
    """Separate parts that only a neck narrower than twice `half` holds together."""
    core = polygon.buffer(-half)
    cores = [p for p in getattr(core, "geoms", [core]) if p.area >= smallest]
    if len(cores) < 2:
        return [polygon]
    out = []
    for p in cores:
        # A little more than before the shrinking, so that sharp corners come back.
        whole = p.buffer(1.5 * half, join_style="mitre").intersection(polygon)
        shapes = [g for g in getattr(whole, "geoms", [whole]) if g.area >= smallest]
        for g in out:
            shapes = [q for s in shapes for q in _polygons(s.difference(g))]
        out.extend(q for q in shapes if q.area >= smallest)
    lost = polygon.area - sum(q.area for q in out)
    if lost > min(smallest, 0.02 * polygon.area):
        # Thin lines have no core, but they are no waste either. Nothing may vanish.
        return [polygon]
    return sorted(out, key=lambda p: -p.area)


def _polygons(g):
    return [p for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon"]
