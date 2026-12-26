"""Objects of one thread that show two colors in the picture.

The reading joins colors that lie close together, because most of them are light and
shadow on one material. A dark teal band beside a black line is such a pair as well, and
there a person sees two threads. Whole objects tell the cases apart: their typical
colors fall into two groups with nothing in between. This is only offered. One more
thread is a visible change and one more stop of the machine.
"""

import math

import numpy as np
from PIL import Image, ImageDraw

from . import linework
from .source_audit import _lab, _lab_picture, scene

# Smallest distance of the two groups in CIE Lab, and its part in hue alone.
APART, HUE = 6.5, 4.0
# Most of a group lies this close to its middle, as a share of that distance.
TIGHT, MOST = 0.35, 0.9
# Thread area that is worth a color of its own.
AREA = 40.0
# Smaller objects take too much color from what lies beside them. They follow the
# nearer group, and only objects of `SURE` square millimeters show where a gap is.
SMALL, SURE = 1.0, 4.0
# Empty part of the way between the groups. Light and shadow leave no gap.
EMPTY = 0.4


def measured(graph, v):
    """{object id: (thread, area in mm², typical Lab color in the picture)}."""
    lab = _lab_picture(v.rgb)
    h, w = lab.shape[:2]
    out = {}
    for o in graph.active:
        shape = linework.visible(o) if o.kind != "mark" else None
        if shape is None or shape.area < SMALL:
            continue
        # The edge of a shape is blended with its neighbor.
        core = shape.buffer(-0.75 * v.mm)
        shape = core if core.area > 0.4 * shape.area else shape

        def dots(ring):
            return [tuple(c / v.k for c in v.pixel(*p)) for p in ring.coords]

        parts = getattr(shape, "geoms", [shape])
        rings = [(dots(g.exterior), [dots(r) for r in g.interiors]) for g in parts]
        flat = np.array([p for ring, _ in rings for p in ring])
        x0, y0 = np.maximum(np.floor(flat.min(axis=0)).astype(int) - 1, 0)
        x1, y1 = np.ceil(flat.max(axis=0)).astype(int) + 2
        x1, y1 = min(w, x1), min(h, y1)
        if x1 - x0 < 1 or y1 - y0 < 1:
            continue
        plane = Image.new("1", (int(x1 - x0), int(y1 - y0)))
        draw = ImageDraw.Draw(plane)
        for ring, holes in rings:
            draw.polygon([(x - x0, y - y0) for x, y in ring], fill=1)
            for hole in holes:
                draw.polygon([(x - x0, y - y0) for x, y in hole], fill=0)
        mine = np.asarray(plane)
        if mine.sum() >= 6:
            tone = np.median(lab[y0:y1, x0:x1][mine], axis=0)
            out[o.id] = o.color, float(shape.area), tone
    return out


def _groups(area, tone):
    """Division of weighted colors at a wide gap, or None."""
    sure = area >= SURE
    if sure.sum() < 2:
        return None
    share = area[sure] / area[sure].sum()
    off = tone - share @ tone[sure]
    # Direction in which the objects differ most.
    _, axes = np.linalg.eigh((off[sure] * share[:, None]).T @ off[sure])
    along = off @ axes[:, -1]
    steps = np.sort(along[sure])
    # The widest gaps first. A single odd object can make one that divides nothing.
    for k in np.argsort(-np.diff(steps), kind="stable")[:6].tolist():
        low = np.flatnonzero(along <= (steps[k] + steps[k + 1]) / 2)
        high = np.setdiff1d(np.arange(len(area)), low)
        if min(area[low].sum(), area[high].sum()) < AREA:
            continue
        a, b = (np.average(tone[v], axis=0, weights=area[v]) for v in (low, high))
        gap = float(np.linalg.norm(a - b))
        if gap < APART or math.hypot(*(a - b)[1:]) < HUE:
            continue
        if steps[k + 1] - steps[k] < EMPTY * gap:
            continue
        way = (b - a) / gap
        close = [
            area[v][np.abs((tone[v] - m) @ way) <= TIGHT * gap].sum() / area[v].sum()
            for v, m in ((low, a), (high, b))
        ]
        if min(close) >= MOST:
            return low, high, a, b, gap
    return None


def separate(raw, graph, document=None, seen=None):
    """Threads that show two colors: (thread, objects, new color, facts) for each."""
    v = seen or scene(raw, graph, document or dict(commands=[]))
    found = measured(graph, v)
    out = []
    for color in graph.colors:
        ids = [k for k, r in found.items() if r[0] == color]
        if len(ids) < 2:
            continue
        area = np.array([found[k][1] for k in ids])
        tone = np.array([found[k][2] for k in ids])
        best = _groups(area, tone)
        if best is None:
            continue
        low, high, a, b, gap = best
        now = _lab(np.array(graph.colors[color], dtype=np.float32)[None, None])[0, 0]
        # The group that fits the present thread better keeps it.
        if np.linalg.norm(a - now) < np.linalg.norm(b - now):
            part, target = high, b
        else:
            part, target = low, a
        out.append(
            dict(
                color=color,
                objects=sorted(ids[i] for i in part),
                lab=[round(float(c), 1) for c in target],
                rgb=_to_rgb(target),
                kept_rgb=_to_rgb(b if part is low else a),
                area_mm2=round(float(area[part].sum()), 1),
                difference=round(gap, 1),
            )
        )
    return out


def _to_rgb(lab):
    from .painted import _rgb

    value = _rgb(np.asarray(lab, dtype=np.float32)[None, None])[0, 0]
    return [int(round(min(255.0, max(0.0, float(c))))) for c in value]
