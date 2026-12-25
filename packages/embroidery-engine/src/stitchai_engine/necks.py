"""Division of a large connected shape at its narrowest passages.

Satin is one continuous path. In a shape with hundreds of branches, one passage that is
too tight for the needle leaves everything behind it empty. Real artwork often touches
in many places, so such a shape is no single object. It is cut where it is narrowest,
until every part is small enough. No area is lost: a cut is thinner than any thread.
"""

import math
from collections import Counter

import numpy as np
from shapely import union_all
from shapely.geometry import LineString, Point

# Width of a cut in millimeters. Thread is 0.4 mm wide and closes it.
SLIT = 0.01
# A line of thread ends about 0.3 mm in front of the end of its shape. Two parts of one
# line therefore overlap by this much on each side of a cut, or a gap would show.
LAP = 0.4
LINE = 1.2


def neck(stroke):
    """(width, point, direction) of the narrowest passage, or None on a short stroke."""
    p = np.asarray(stroke.points, dtype=float)
    wide = np.asarray(stroke.widths, dtype=float)
    if len(p) < 5:
        return None
    along = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])
    # Close to a junction the measured width is that of the junction.
    begin, end = 0.5 * wide[0], along[-1] - 0.5 * wide[-1]
    inside = np.flatnonzero((along >= begin) & (along <= end))
    inside = inside[(inside > 0) & (inside < len(p) - 1)]
    if not len(inside):
        return None
    middle = np.abs(along[inside] - 0.5 * along[-1]) / max(along[-1], 1e-9)
    i = int(inside[np.argmin(wide[inside] * (1 + 0.1 * middle))])
    way = p[min(i + 2, len(p) - 1)] - p[max(i - 2, 0)]
    size = math.hypot(*way)
    if size < 1e-9:
        return None
    return float(wide[i]), p[i], way / size


def groups(strokes, limit):
    """Cluster of every node, joined across wide passages first."""
    parent = {k: k for s in strokes for k in (s.a, s.b)}
    weight = Counter()

    def find(k):
        while parent[k] != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k

    degree = Counter(k for s in strokes for k in (s.a, s.b))
    found = {i: neck(s) for i, s in enumerate(strokes) if s.a != s.b}
    for s in strokes:
        if s.a == s.b:
            weight[s.a] += 1

    def unite(i, most):
        a, b = find(strokes[i].a), find(strokes[i].b)
        if a == b:
            weight[a] += 1
            return True
        if weight[a] + weight[b] + 1 > most:
            return False
        parent[max(a, b)] = min(a, b)
        weight[min(a, b)] = weight[a] + weight[b] + 1
        return True

    # A free end belongs to its line, and a stroke without a neck cannot be cut.
    fixed = [
        i
        for i, v in found.items()
        if v is None or 1 in (degree[strokes[i].a], degree[strokes[i].b])
    ]
    for i in fixed:
        unite(i, math.inf)
    rest = sorted(set(found) - set(fixed), key=lambda i: (-found[i][0], i))
    left = [i for i in rest if not unite(i, limit)]
    # A crumb of one or two strokes stays with the neighbor it joins most broadly.
    for i in left:
        ends = [weight[find(k)] for k in (strokes[i].a, strokes[i].b)]
        if min(ends) <= 2:
            unite(i, 1.5 * limit)
    return {k: find(k) for k in parent}, found


def divide(polygon, strokes, limit=16):
    """Parts of a shape in millimeters, largest first. One part when nothing is cut."""
    home, found = groups(strokes, limit)
    apart = [i for i, s in enumerate(strokes) if s.a != s.b and home[s.a] != home[s.b]]
    cuts = {i: _cut(polygon, found[i]) for i in apart}
    cuts = {i: c for i, c in cuts.items() if c is not None}
    parts = _parts(polygon, list(cuts.values()))
    lines = [found[i] for i in cuts if _runs_on(strokes[i], found[i])]
    return _lapped(polygon, parts, lines)


def _runs_on(stroke, found):
    """True for a cut through a line, false where two broad shapes merely touch."""
    wide, at, _ = found
    if wide > LINE:
        return False
    p = np.asarray(stroke.points, dtype=float)
    beside = np.asarray(stroke.widths)[np.hypot(*(p - at).T) <= 2 * LAP]
    return float(np.median(beside)) <= max(0.6, 1.5 * wide)


def _lapped(polygon, parts, lines):
    """Let both sides of a cut line run on a little. Nothing leaves the shape."""
    if len(parts) < 2:
        return parts
    out = list(parts)
    for wide, p, way in lines:
        at = Point(p)
        reach = LineString([p - LAP * way, p + LAP * way])
        patch = reach.buffer(0.5 * wide + 0.1, cap_style="flat").intersection(polygon)
        for g in getattr(patch, "geoms", [patch]):
            if g.geom_type != "Polygon" or g.distance(at) > 0.1:
                continue
            for k, part in enumerate(out):
                if part.distance(at) > 0.1:
                    continue
                more = part.union(g)
                if more.geom_type == "Polygon" and more.is_valid:
                    out[k] = more
    if max(g.area for g in out) > polygon.area - 1e-6:
        # The end behind the cut is shorter than the overlap. One side got the whole
        # shape back, so there is nothing to divide here.
        return [polygon]
    return sorted(out, key=lambda g: (-g.area, g.bounds))


def separate(polygon, strokes, *, thread=0.4, least=1.0):
    """Parts of a shape that hang together only by passages narrower than a thread.

    No stitch fits through such a passage. In a picture it is a touching edge or a
    hairline. A cut stays only if both of its sides have at least `least` mm².
    """
    found = [(neck(s), s) for s in strokes if s.a != s.b]
    tight = [(v, s) for v, s in found if v and v[0] < thread]
    tight.sort(key=lambda t: t[0][0])
    made = [(_cut(polygon, v), v, s) for v, s in tight]
    lines = {id(c): v for c, v, s in made if c is not None and _runs_on(s, v)}
    cuts = [c for c, *_ in made if c is not None]
    while cuts:
        parts = _parts(polygon, cuts, 0.0)
        small = [p for p in parts if p.area < least]
        if not small:
            return _lapped(
                polygon, parts, [lines[id(c)] for c in cuts if id(c) in lines]
            )
        # The widest passage beside a crumb is closed again.
        drop = {
            max(k for k, c in enumerate(cuts) if c.distance(p) < SLIT)
            for p in small
            if any(c.distance(p) < SLIT for c in cuts)
        }
        if not drop:
            break
        cuts = [c for k, c in enumerate(cuts) if k not in drop]
    return [polygon]


def halves(polygon, strokes, least=1.0, most=3):
    """Ways to divide a shape into parts of at least `least` mm², the best one first.

    For a shape that no single path fills. A small end that is cut off leaves the same
    difficult shape behind, so the largest part has to be as small as possible.
    """
    options = []
    for s in strokes:
        found = neck(s)
        cut = found and _cut(polygon, found)
        if cut:
            lines = [found] if _runs_on(s, found) else []
            options.append(_lapped(polygon, _parts(polygon, [cut], 0.0), lines))
    # One cut often only opens a loop. Several at once separate clusters.
    limit = len(strokes) // 2
    while limit >= 1:
        options.append(divide(polygon, strokes, limit))
        limit //= 2
    options.append(_across(polygon, least))
    # Not more parts than needed: each one adds a start, an end and a trim.
    fair = [v for v in options if len(v) > 1 and v[-1].area >= least]
    fair.sort(key=lambda v: v[0].area * (1 + 0.05 * len(v)))
    out = []
    for v in fair:
        sizes = [round(p.area, 1) for p in v]
        if sizes not in [[round(p.area, 1) for p in w] for w in out]:
            out.append(v)
    crumbs = _pinched(polygon)
    return out[:most] + ([crumbs] if len(crumbs) > 1 else [])


def _pinched(polygon, half=0.05, least=0.15):
    """Parts that hang together by a hairline only, the small ones included.

    Two shapes of a picture that touch in one pixel are one polygon. No stitch passes
    there, so a crumb on the far side stays bare unless it is sewn as a mark of its own.
    """
    cores = polygon.buffer(-half)
    cores = [g for g in getattr(cores, "geoms", [cores]) if g.geom_type == "Polygon"]
    parts = []
    for core in cores:
        part = core.buffer(half * 1.01, join_style="mitre").intersection(polygon)
        part = max(getattr(part, "geoms", [part]), key=lambda g: g.area, default=None)
        if part is not None and part.geom_type == "Polygon" and part.area >= least:
            parts.append(part)
    return sorted(parts, key=lambda g: (-g.area, g.bounds)) or [polygon]


def _across(polygon, least):
    """Parts left and right of the shortest straight cut through the middle."""
    c = np.array(polygon.centroid.coords[0])
    reach = math.hypot(*np.ptp(np.array(polygon.exterior.coords), axis=0))
    best = None
    for turn in range(0, 180, 15):
        way = np.array([math.cos(math.radians(turn)), math.sin(math.radians(turn))])
        line = LineString([c - reach * way, c + reach * way])
        parts = _parts(polygon, [line.buffer(SLIT / 2, cap_style="flat")], 0.0)
        if len(parts) < 2 or parts[-1].area < least:
            continue
        length = line.intersection(polygon).length
        if best is None or length < best[0]:
            best = length, parts
    return best[1] if best else [polygon]


def _cut(polygon, found):
    """Slit across the polygon at one neck, or None if it misses the polygon."""
    width, p, way = found
    across = np.array([-way[1], way[0]]) * max(3 * width, 0.5)
    chord = LineString([p - across, p + across]).intersection(polygon)
    parts = [g for g in getattr(chord, "geoms", [chord]) if g.length > 0]
    if not parts:
        return None
    chord = min(parts, key=lambda g: g.distance(Point(p)))
    a, b = np.array(chord.coords[0]), np.array(chord.coords[-1])
    over = 0.02 * (b - a) / max(math.dist(a, b), 1e-9)
    return LineString([a - over, b + over]).buffer(SLIT / 2, cap_style="flat")


def _parts(polygon, cuts, least=0.02):
    if not cuts:
        return [polygon]
    left = polygon.difference(union_all(cuts))
    parts = [
        g
        for g in getattr(left, "geoms", [left])
        if g.geom_type == "Polygon" and g.area > least
    ]
    return sorted(parts, key=lambda g: (-g.area, g.bounds))
