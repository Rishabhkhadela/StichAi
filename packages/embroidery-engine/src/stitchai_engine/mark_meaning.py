"""What a mark below one stitch most likely is, from the picture around it.

The class helps a person to decide. It never removes a mark, and every mark stays in the
list of what was not sewn, whatever its class. Only the picture and the traced marks are
read, so the same mark gets the same class at every sewing size, except for `feasible`.
"""

import math

import numpy as np
from shapely import STRtree

from . import linework
from .linework import GROWTH
from .source_audit import _lab, scene

CLASSES = {
    "decoration": "meaningful decorative detail",
    "stroke": "intentional fine stroke",
    "accent": "small color accent",
    "grain": "texture or grain",
    "noise": "source noise",
    "uncertain": "uncertain artwork",
}
# What a person would miss if it were gone.
MEANT = ("decoration", "stroke", "accent")

# Fewer source pixels than this carry no shape at all.
PIXELS = 5.0
# A mark has to stand out from the grain around it by this many usual deviations.
CLEAR = 3.5
# Contrast, in one channel of 255, that a person sees at once on calm ground.
STRONG = 70.0
WEAK = 32.0
NEAR = 6.0


def _dot(o):
    return o.kind != "mark" and o.review != "excluded" and o.label == "small dot"


def features(raw, graph, document=None, seen=None, dots=False):
    """Measured facts for each mark that has no thread of its own.

    With `dots` the smallest sewn dots are looked at as well.
    """
    marks = [o for o in graph.objects if o.kind == "mark" or dots and _dot(o)]
    if not marks:
        return []
    v = seen or scene(raw, graph, document or dict(commands=[]))
    shapes = [linework.visible(o) for o in marks]
    centers = np.array([s.centroid.coords[0] for s in shapes])
    size = np.array([math.sqrt(max(s.area, 1e-6)) for s in shapes])
    names = sorted(graph.colors)
    lab = _lab(np.array([graph.colors[n] for n in names], dtype=np.float32))
    tone = dict(zip(names, lab))
    area = dict.fromkeys(names, 0.0)
    for o in graph.objects:
        if o.kind != "mark" and o.review != "excluded":
            area[o.color] += o.evidence.visible_area_mm2
    total = max(1e-6, sum(area.values()))
    solid = [
        o
        for o in graph.objects
        if o.kind != "mark" and o.review != "excluded" and linework.visible(o)
    ]
    tree = STRtree([linework.visible(o) for o in solid])
    out = []
    for i, (o, s) in enumerate(zip(marks, shapes)):
        row = dict(
            object=o.id,
            at_mm=[round(float(c), 2) for c in centers[i]],
            size_mm=[round(x, 2) for x in linework.bar(s)[2:]],
            area_mm2=round(s.area, 3),
        )
        long, short = linework.bar(s)[2:]
        row["pixels"] = round(s.area / v.mm**2, 1)
        row["pixels_across"] = round(short / v.mm, 1)
        row["lengthy"] = round(long / max(short, 1e-3), 2)
        row.update(_look(v, s))
        # How many marks of the same thread and a like size lie close by.
        off = np.hypot(*(centers - centers[i]).T)
        like = (
            (off > 0)
            & (off < NEAR)
            & (np.abs(np.log(size / size[i])) < 0.7)
            & np.array([m.color == o.color for m in marks])
        )
        row["like_it"] = int(like.sum())
        around = [solid[k] for k in tree.query(s.buffer(NEAR))]
        same = [
            q
            for q in around
            if q.color == o.color
            and not (dots and _dot(q))
            and linework.visible(q).area < 12 * s.area
        ]
        row["like_it"] += len(same)
        near = [
            (linework.visible(q).distance(s), q)
            for q in around
            if q.color == o.color and q is not o
        ]
        row["to_same_thread_mm"] = round(min((d for d, _ in near), default=99.0), 2)
        other = [
            float(np.linalg.norm(tone[o.color] - tone[q.color]))
            for q in around
            if q.color != o.color and linework.visible(q).distance(s) < 3
        ]
        row["other_threads_near"] = len(other)
        row["thread_share"] = round(area[o.color] / total, 4)
        row["goes_on"] = _goes_on(s, [q for d, q in near if d < 1.5])
        row["doubt"] = next(
            (r for r in o.reasons if r != "too small to sew at this size"), None
        )
        row["grows"] = round(linework.mark_scale(s), 2)
        row["sewn"] = o.kind != "mark"
        out.append(row)
    return out


def _look(v, shape):
    """Contrast and color of a mark against the ring of picture around it."""
    x0, y0, x1, y1 = shape.bounds
    (a, d), (c, b) = v.pixel(x0, y0), v.pixel(x1, y1)
    a, b, c, d = (q / v.k for q in (a, b, c, d))
    h, w = v.rgb.shape[:2]
    pad = max(5, round(0.8 / v.mm))
    u0, u1 = max(0, int(a) - pad), min(w, math.ceil(c) + pad)
    w0, w1 = max(0, int(b) - pad), min(h, math.ceil(d) + pad)
    part = v.rgb[w0:w1, u0:u1]
    ys, xs = np.mgrid[w0:w1, u0:u1] + 0.5
    inside = (xs > a - 0.6) & (xs < c + 0.6) & (ys > b - 0.6) & (ys < d + 0.6)
    near = (xs > a - 2.2) & (xs < c + 2.2) & (ys > b - 2.2) & (ys < d + 2.2)
    ring = part[~near]
    if not inside.any() or len(ring) < 8:
        return dict(contrast=0.0, grain=0.0, clear=0.0, hue=0.0, busy=1.0)
    paper = v.paper[w0:w1, u0:u1]
    bare = np.abs(ring - paper[~near]).max(axis=1) < 45
    busy = 1 - bare.mean()
    base = ring[bare] if bare.sum() >= 8 else ring
    middle = np.median(base, axis=0)
    grain = 1.4826 * np.median(np.abs(base - middle).max(axis=1))
    mine = part[inside]
    off = np.abs(mine - middle).max(axis=1)
    top = np.sort(off)[-max(1, len(off) // 3) :]
    strong = mine[off >= np.median(top)]
    here, there = _lab(np.array([strong.mean(axis=0), middle], dtype=np.float32))
    return dict(
        contrast=round(float(np.median(top)), 1),
        grain=round(float(grain), 1),
        clear=round(float(np.median(top) / max(2.0, grain)), 1),
        chroma=round(float(np.hypot(*here[1:])), 1),
        hue=round(float(np.hypot(*(here - there)[1:])), 1),
        busy=round(float(busy), 2),
    )


def _goes_on(shape, near):
    """Whether a line of the same thread points at this mark, or the mark at a line."""
    p, q, long, short = linework.bar(shape)
    middle = np.add(p, q) / 2
    for o in near:
        if o.kind == "mark" or o.label == "small dot":
            continue
        for s in o.strokes:
            if math.dist(s.points[0], s.points[-1]) < 1.5:
                continue
            for end, inner in (
                (s.points[0], s.points[1]),
                (s.points[-1], s.points[-2]),
            ):
                way = np.subtract(end, inner)
                to = middle - end
                size = np.hypot(*way) * np.hypot(*to)
                if np.hypot(*to) < 1.5 + long and size > 0 and way @ to > 0.85 * size:
                    return True
    return False


def judge(f):
    """(class, reason) from the measured facts of one mark."""
    many = f["like_it"] >= 5 and f["busy"] < 0.5
    if many and f["clear"] >= 5 and f["contrast"] >= STRONG:
        # Even two pixels are a dot when a whole field of equal dots lies around it.
        return "decoration", f"one of {f['like_it'] + 1} equal dots"
    if f["pixels"] < PIXELS:
        # On perfectly even ground nothing appears by chance. Somebody set this point.
        if f["grain"] < 1 and f["busy"] < 0.1 and f["contrast"] >= STRONG:
            return "uncertain", f"clear, but only {f['pixels']:g} pixels of the picture"
        return "noise", f"only {f['pixels']:g} pixels of the picture"
    if f["doubt"]:
        if f["like_it"] >= 12 and f["clear"] >= 3:
            return "decoration", f"weak, but one of {f['like_it'] + 1} similar marks"
        if f["goes_on"]:
            return "uncertain", "very weak, but in line with a drawn stroke"
        return "grain", f["doubt"]
    if f["contrast"] < WEAK or f["clear"] < CLEAR:
        return "grain", "hardly stands out from the material around it"
    if f["busy"] > 0.8:
        return "noise", "lies between other colors, where a picture blurs"
    calm = f["busy"] < 0.4
    if f["hue"] > 22 and f["thread_share"] < 0.12 and calm:
        return "accent", "its own color, used in few places"
    if f["goes_on"] and f["contrast"] >= STRONG:
        return "stroke", "continues a drawn line"
    if f["to_same_thread_mm"] < 0.25 and f["like_it"] < 3:
        return "grain", "a loose part of the edge beside it"
    if f["like_it"] >= 3 and f["clear"] >= 5:
        return "decoration", f"one of {f['like_it'] + 1} similar marks"
    if f["contrast"] < STRONG:
        return "uncertain", "weak, and nothing around it is alike"
    if f["lengthy"] >= 2.5 and f["size_mm"][0] >= 0.5 and calm:
        return "stroke", "a short line"
    if f["pixels"] >= 3 * PIXELS and calm:
        return "decoration", "a clear mark of its own"
    return "uncertain", "clear, but too small to tell what it is"


def classify(raw, graph, document=None, seen=None, dots=False):
    """One row per mark: class, reason, facts and whether one stitch can hold it."""
    out = []
    for f in features(raw, graph, document, seen, dots):
        name, why = judge(f)
        out.append(
            dict(
                f,
                meaning=name,
                meaning_text=CLASSES[name],
                why=why,
                meant=name in MEANT,
                feasible=f["grows"] <= GROWTH,
            )
        )
    return out


def counts(rows):
    """How many marks of each class, and how many of them one stitch can hold."""
    out = {}
    for name in CLASSES:
        mine = [r for r in rows if r["meaning"] == name]
        out[name] = dict(marks=len(mine), feasible=sum(r["feasible"] for r in mine))
    return out
