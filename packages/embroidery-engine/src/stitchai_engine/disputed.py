"""Places where the two comparisons with the picture disagree, for a person to decide.

One comparison uses a fixed limit of contrast, the other one a limit taken from the cloth
itself. Pale petals and the weave of a cloth lie between them. No program can tell which
of the two is right, so each place is named with its outline and the reason. The decision
is an edit of the design, `decide_region`, and it is never made here.

"artwork"  the pale part is drawn, or the specks are drawn. The design has to show them.
"cloth"    nothing is drawn there. The named pale objects are left out, and nothing else
           that lies in the same outline.
"""

import math

import numpy as np
from PIL import Image, ImageDraw
from shapely.geometry import Polygon

from . import imaging

DECISIONS = ("artwork", "cloth")
# Smaller places are decided together, as one entry without an outline.
LEAST, MOST = 0.8, 60
# Pieces closer than this in millimeters are one place.
NEAR = 0.6
CORNERS = 400


def outline(points):
    """A checked outline in millimeters. An empty one means all the small places."""
    if not isinstance(points, (list, tuple)) or len(points) > CORNERS:
        raise ValueError("a place needs an outline")
    if not points:
        return None
    if len(points) < 3 or any(
        not isinstance(p, (list, tuple))
        or len(p) != 2
        or any(type(q) not in (int, float) or not abs(q) <= 2000 for q in p)
        for p in points
    ):
        raise ValueError("the outline of a place is not usable")
    shape = Polygon(points)
    if not shape.is_valid or not shape.area > 0:
        raise ValueError("the outline of a place is not usable")
    return shape


def _decisions(graph):
    """Decisions of the design, a later one over an earlier one."""
    return [e for e in graph.edits if e.get("op") == "decide_region"]


def _mask(points, v):
    out = Image.new("1", v.size)
    ImageDraw.Draw(out).polygon([v.pixel(*p) for p in points], fill=1)
    return np.asarray(out)


def _places(v):
    """Labels of the disputed places, their sizes, and which of them stand alone."""
    differ = (v.facts["faint"] | v.facts["texture"]) & ~v.outside
    reach = 0.5 * NEAR / v.unit
    wide = imaging.dilate(differ, reach) if reach >= 1 else differ
    labels, counts = imaging.components(wide, limit=400000)
    own = np.bincount(labels[differ], minlength=len(counts)) * v.unit**2
    own[0] = 0
    order = np.argsort(-own, kind="stable")
    single = [int(k) for k in order[:MOST] if own[k] >= LEAST]
    return differ, labels, own, single


def decided(v, graph):
    """What the decisions change: (drawn by the second comparison, all decided).

    The fixed comparison never changes. It stays comparable from version to version.
    """
    known = _decisions(graph)
    if not known or v.drawn is None:
        return v.drawn, False
    differ, labels, own, single = _places(v)
    answer = np.zeros(labels.shape, dtype=np.uint8)
    for e in known:
        value = 1 + DECISIONS.index(e["decision"])
        if e["outline"]:
            mine = _mask(e["outline"], v)
            # A place counts as a whole when its larger part lies in the outline.
            met = np.bincount(labels[differ & mine], minlength=len(own)) * v.unit**2
            take = [k for k in single if met[k] > 0.5 * own[k]]
            answer[np.isin(labels, take) & differ] = value
            answer[mine & differ] = value
        else:
            answer[differ & ~np.isin(labels, single)] = value
    drawn = (v.drawn | (answer == 1) & differ) & ~((answer == 2) & differ)
    open_ = np.bincount(labels[differ & (answer == 0)], minlength=len(own))
    left = float(open_[1:].sum()) * v.unit**2
    waiting = any(open_[k] * v.unit**2 > 0.5 * own[k] for k in single)
    return drawn, not waiting and left <= max(LEAST, 0.02 * float(own.sum()))


def _pale_objects(v, graph, labels, share=0.5):
    """{place: objects that mostly show what is disputed there}."""
    out = {}
    for o in graph.objects:
        if o.review == "excluded":
            continue
        if o.polygon is not None:
            rings = [(o.polygon.exterior.coords, 1)]
            rings += [(r.coords, 0) for r in o.polygon.interiors]
        else:
            rings = [(s.points, None) for s in o.strokes]
        if not rings:
            continue
        lines = [([v.pixel(*p) for p in ring], fill) for ring, fill in rings]
        spot = np.concatenate([np.array(ring) for ring, _ in lines])
        x0, y0 = np.maximum(np.floor(spot.min(axis=0)).astype(int) - 2, 0)
        x1, y1 = np.minimum(np.ceil(spot.max(axis=0)).astype(int) + 3, v.size)
        if x1 <= x0 or y1 <= y0:
            continue
        part = Image.new("1", (int(x1 - x0), int(y1 - y0)))
        pen = ImageDraw.Draw(part)
        for ring, fill in lines:
            ring = [(x - x0, y - y0) for x, y in ring]
            if fill is None:
                pen.line(ring, fill=1, width=max(1, round(0.4 / v.unit)))
            elif len(ring) >= 3:
                pen.polygon(ring, fill=fill)
        mine = np.asarray(part)
        crop = np.s_[y0:y1, x0:x1]
        pale = mine & v.facts["faint"][crop]
        if not mine.any() or pale.sum() < share * mine.sum():
            continue
        met = np.bincount(labels[crop][pale])
        out.setdefault(int(met.argmax()), []).append(o.id)
    return out


def regions(v, graph):
    """Every disputed place with outline, size, contrast, reason and decision."""
    if v.drawn is None:
        return []
    differ, labels, own, single = _places(v)
    height, width = v.im.height, v.im.width
    contrast = np.abs(v.rgb - v.paper).max(axis=2)
    known = _decisions(graph)
    pale = _pale_objects(v, graph, labels)
    out = []

    def tone(mask):
        ys, xs = np.nonzero(mask)
        ys, xs = np.minimum(ys // v.k, height - 1), np.minimum(xs // v.k, width - 1)
        cloth = np.broadcast_to(v.paper, v.rgb.shape)[ys, xs]
        rgb = [int(round(float(q))) for q in np.median(v.rgb[ys, xs], axis=0)]
        bare = [int(round(float(q))) for q in np.median(cloth, axis=0)]
        return rgb, bare, int(round(float(np.median(contrast[ys, xs]))))

    def row(name, mask, area, ring):
        faint = float(v.facts["faint"][mask].mean()) >= 0.5
        rgb, bare, off = tone(mask)
        sewn = float(v.sewn[mask].mean())
        answer = None
        for e in known:
            if ring and e["outline"]:
                shape, mine = Polygon(e["outline"]), Polygon(ring)
                if shape.intersection(mine).area > 0.5 * mine.area:
                    answer = e["decision"]
            elif not ring and not e["outline"]:
                answer = e["decision"]
        if faint:
            why = (
                f"This part differs from the cloth by only {off} of 255. The fixed"
                " comparison asks for 45 and calls it bare cloth. It has a clear edge,"
                " so the reading took it for pale artwork."
            )
        else:
            why = (
                f"These specks differ from the cloth by {off} of 255, enough for the"
                " fixed comparison to call them drawn. The cloth itself varies as much"
                " here, so the reading took them for its weave."
            )
        return dict(
            id=name,
            kind="faint" if faint else "texture",
            area_mm2=round(area, 2),
            outline=ring,
            rgb=rgb,
            cloth_rgb=bare,
            contrast=off,
            sewn_share=round(sewn, 3),
            read_as="artwork" if faint else "cloth",
            why=why,
            decision=answer,
        )

    boxes = _boxes(labels, len(own))
    for n, k in enumerate(single, 1):
        y0, y1, x0, x1 = boxes[k]
        spot = np.s_[max(0, y0 - 2) : y1 + 2, max(0, x0 - 2) : x1 + 2]
        part = np.pad(labels[spot] == k, 1)
        corner = spot[1].start - 1, spot[0].start - 1
        mask = np.zeros(labels.shape, dtype=bool)
        mask[spot] = (labels[spot] == k) & differ[spot]
        r = row(f"place-{n:02d}", mask, float(own[k]), _ring(part, corner, v))
        x, y = v.place(corner[0] + part.shape[1] / 2, corner[1] + part.shape[0] / 2)
        r["at_mm"] = [round(float(x), 2), round(float(y), 2)]
        r["objects"] = pale.get(k, [])
        out.append(r)
    rest = differ & ~np.isin(labels, single)
    area = float(rest.sum()) * v.unit**2
    if area > 0:
        r = row("small-places", rest, area, [])
        pieces = np.count_nonzero(own > 0) - len(single)
        single_ = set(single)
        r["objects"] = [i for k, ids in pale.items() if k not in single_ for i in ids]
        r.update(at_mm=None, places=int(pieces))
        out.append(r)
    return out


def _boxes(labels, n):
    ys, xs = np.nonzero(labels)
    which = labels[ys, xs]
    out = np.empty((n, 4), dtype=np.int64)
    for i, (values, low) in enumerate(((ys, 1), (ys, 0), (xs, 1), (xs, 0))):
        edge = np.full(n, 1 << 40 if low else -1)
        (np.minimum if low else np.maximum).at(edge, which, values)
        out[:, i] = edge if low else edge + 1
    return out


def _ring(part, corner, v):
    """Outline in millimeters around a place. Holes stay out, they are never disputed.

    It is never empty: without an outline a decision would mean all the small places.
    """
    ys, xs = np.nonzero(part)
    x0, x1, y0, y1 = xs.min() - 0.5, xs.max() + 1.5, ys.min() - 0.5, ys.max() + 1.5
    around = [
        [round(float(q), 3) for q in v.place(x + corner[0], y + corner[1])]
        for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))
    ]
    field = imaging.gaussian(part.astype(np.float32), 0.8) - 0.4
    found = imaging.field_polygons(field, 0.0, minimum_area=1.0)
    if not found:
        return around
    shape = Polygon(max(found, key=lambda g: g.area).exterior)
    step = 0.05 / v.unit
    simple = shape.simplify(step)
    while len(simple.exterior.coords) > CORNERS and step < 1e3:
        step *= 1.5
        simple = shape.simplify(step)
    ring = [v.place(x + corner[0], y + corner[1]) for x, y in simple.exterior.coords]
    ring = [[round(float(x), 3), round(float(y), 3)] for x, y in ring[:-1]]
    shape = Polygon(ring) if len(ring) >= 3 else None
    if shape is None or not shape.is_valid or not math.isfinite(shape.area):
        shape = shape.buffer(0) if shape is not None else None
        if shape is None or shape.geom_type != "Polygon" or not shape.area:
            return around
        ring = [
            [round(x, 3), round(y, 3)] for x, y in shape.simplify(0.02).exterior.coords
        ]
        ring = ring[:-1]
    return ring
