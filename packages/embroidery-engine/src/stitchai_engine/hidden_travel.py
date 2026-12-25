"""Join separate line pieces of one thread where nothing new becomes visible.

Two pieces whose sewn threads already touch become one drawing. Other pieces can meet
below solid areas of the same thread.

An open grid often breaks into pieces where a satin border or a leaf crosses it. Each
piece would need a trim. A digitizer runs the needle from one piece to the next inside
the border before the border is sewn. The border then covers that run completely.

Nothing visible is added: a joint must lie inside the later area with its full thread
width, and the area is ordered above it. A joint across bare ground is never made.
"""

import math
from dataclasses import replace

from shapely import STRtree, points
from shapely.geometry import LineString, MultiLineString, Point
from shapely.ops import nearest_points, unary_union

from .linework import THREAD
from .object_graph import Evidence, Relation, Stroke, polygon_record
from .travel import Travel

# A joint is sewn out and back. Beyond this length a trim is the better choice.
LONGEST = 14.0
CLEAR = THREAD / 2 + 0.06


def _parts(g):
    return [p for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon"]


def _sewn(o):
    """Width of the thread laid on the widest part of a line drawing."""
    room = max(w for s in o.strokes for w in s.widths) / 2 - THREAD / 2
    return THREAD + 2 * max(0.0, min(o.intent.spread_mm, room))


def _split(o, p):
    """Strokes of `o` with a node at `p`, which lies on one of them."""
    out, done = [], False
    fresh = 1 + max(max(s.a, s.b) for s in o.strokes)
    spot = Point(p)
    near = min(o.strokes, key=lambda s: LineString(s.points).distance(spot))
    for s in o.strokes:
        if s is not near or done or p in (s.points[0], s.points[-1]):
            out.append(s)
            continue
        done = True
        along = LineString(s.points).project(spot)
        far = [0.0]
        for a, b in zip(s.points, s.points[1:]):
            far.append(far[-1] + math.dist(a, b))
        k = next(i for i, d in enumerate(far) if d >= along or i == len(far) - 1)
        w = s.widths[k]
        head = [v for v, d in zip(zip(s.points, s.widths), far) if d < along - 1e-6]
        tail = [v for v, d in zip(zip(s.points, s.widths), far) if d > along + 1e-6]
        out.append(
            Stroke(s.a, fresh, (*(q for q, _ in head), p), (*(v for _, v in head), w))
        )
        out.append(
            Stroke(fresh, s.b, (p, *(q for q, _ in tail)), (w, *(v for _, v in tail)))
        )
    return replace(o, strokes=tuple(out))


def _touching(lines):
    """Pairs of drawings whose thread overlaps, as (gap, i, j, point, point)."""
    shapes = [MultiLineString([LineString(s.points) for s in o.strokes]) for o in lines]
    width = [_sewn(o) for o in lines]
    tree = STRtree(shapes)
    out = []
    for i, g in enumerate(shapes):
        near = tree.query(g.buffer(max(width)), predicate="intersects")
        for j in sorted(near.tolist()):
            if j <= i:
                continue
            gap = g.distance(shapes[j])
            # A quarter of a thread must overlap, so cloth cannot show between them.
            if gap <= (width[i] + width[j]) / 2 - THREAD / 4:
                p, q = nearest_points(g, shapes[j])
                out.append((round(gap, 6), i, j, p.coords[0][:2], q.coords[0][:2]))
    return sorted(out)


def _join_touching(objects, fixed, report):
    """Make one drawing of line pieces that already touch."""
    gone, changed = set(), {}
    for color in sorted({o.color for o in objects}):
        lines = [o for o in objects if o.color == color and _open(o, fixed)]
        if len(lines) < 2:
            continue
        find, unite = _groups(range(len(lines)))
        chosen, current = [], list(lines)
        for gap, i, j, p, q in _touching(lines):
            if not unite(i, j):
                continue
            p, q = (tuple(round(v, 4) for v in t) for t in (p, q))
            current[i], current[j] = _split(current[i], p), _split(current[j], q)
            chosen.append((i, j, p, q))
        for root in sorted({find(i) for i in range(len(lines))}):
            members = [i for i in range(len(lines)) if find(i) == root]
            if len(members) < 2:
                continue
            joints = [
                ((lines[i].id, p), (lines[j].id, q), [p, q])
                for i, j, p, q in chosen
                if find(i) == root
            ]
            first = lines[members[0]].id
            changed[first] = _merge([current[i] for i in members], joints)
            gone |= {lines[i].id for i in members[1:]}
            report["touching_joined"] += len(members)
    return [changed.get(o.id, o) for o in objects if o.id not in gone]


def _open(o, fixed):
    return (
        o.review == "automatic"
        and o.kind in ("lattice", "line_drawing")
        and o.intent.technique == "double_running"
        and o.id not in fixed
    )


def _groups(keys):
    parent = {k: k for k in keys}

    def find(k):
        while parent[k] != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k

    def unite(a, b):
        a, b = find(a), find(b)
        if a == b:
            return False
        parent[max(a, b)] = min(a, b)
        return True

    return find, unite


def _ends(o):
    return sorted({p for s in o.strokes for p in (s.points[0], s.points[-1])})


def _dense(path):
    out = [path[0]]
    for a, b in zip(path, path[1:]):
        n = max(1, math.ceil(math.dist(a, b) / 0.5))
        out += [
            tuple(round(u + (v - u) * k / n, 4) for u, v in zip(a, b))
            for k in range(1, n + 1)
        ]
    return tuple(out)


def _same_node(strokes, spot, keep, drop):
    """Two strokes meet in one point, so they share its node."""
    for k, n in spot.items():
        if n == drop:
            spot[k] = keep
    return [
        Stroke(
            keep if s.a == drop else s.a,
            keep if s.b == drop else s.b,
            s.points,
            s.widths,
        )
        for s in strokes
    ]


def _merge(members, joints):
    """One object from several, with the joints as extra strokes."""
    first = members[0]
    strokes, fresh, spot = [], 0, {}
    for o in members:
        names = {}
        for s in o.strokes:
            for key, p in ((s.a, s.points[0]), (s.b, s.points[-1])):
                if key not in names:
                    names[key] = fresh
                    spot.setdefault((o.id, p), fresh)
                    fresh += 1
            strokes.append(Stroke(names[s.a], names[s.b], s.points, s.widths))
    for (a, p), (b, q), path in joints:
        if spot[a, p] == spot[b, q] or math.dist(p, q) < 1e-3:
            strokes = _same_node(strokes, spot, spot[a, p], spot[b, q])
            continue
        points = _dense(path)
        strokes.append(Stroke(spot[a, p], spot[b, q], points, (THREAD,) * len(points)))
    hidden = [
        LineString(p).buffer(THREAD / 2, quad_segs=4)
        for *_, p in joints
        if math.dist(p[0], p[-1]) >= 1e-3
    ]
    shapes = [
        o.polygon
        if o.polygon is not None
        else unary_union([LineString(s.points).buffer(THREAD / 2) for s in o.strokes])
        for o in members
    ]
    area = unary_union([*shapes, *hidden]).buffer(0.001)
    seen = math.fsum(o.evidence.visible_area_mm2 for o in members)
    under = math.fsum(o.evidence.inferred_area_mm2 for o in members)
    under += math.fsum(g.area for g in hidden)
    kind = next((o for o in members if o.kind == "lattice"), first)
    # Every line still limits this to its own drawn width.
    spread = max(o.intent.spread_mm for o in members)
    needed = [o.minimum_design_width_mm for o in members if o.minimum_design_width_mm]
    return replace(
        first,
        kind=kind.kind,
        label=kind.label,
        geometry=polygon_record(area) if area.geom_type == "Polygon" else None,
        strokes=tuple(strokes),
        evidence=Evidence(
            round(seen, 4),
            round(under, 4),
            kind.evidence.contrast,
            (
                kind.evidence.basis
                + f"; {len(joints)} joints on or below thread of this color"
            )[:400],
        ),
        intent=replace(kind.intent, spread_mm=spread),
        minimum_design_width_mm=max(needed, default=None),
    )


def join(objects, relations):
    """Return (objects, relations, report)."""
    fixed = {k for r in relations for k in (r.a, r.b)}
    gone, changed, extra = set(), {}, []
    report = dict(touching_joined=0, joints=0, pieces_joined=0, hidden_run_mm=0.0)
    objects = _join_touching(objects, fixed, report)
    for color in sorted({o.color for o in objects}):
        mine = [o for o in objects if o.color == color and o.review == "automatic"]
        lines = [o for o in mine if _open(o, fixed)]
        solid = [o for o in mine if o.kind in ("column", "ring", "rosette", "fill")]
        if len(lines) < 2 or not solid:
            continue
        cover = unary_union([o.polygon.buffer(0.01) for o in solid])
        cover = cover.buffer(-CLEAR - 0.01)
        areas = [g for g in _parts(cover) if g.area > 0.5]
        ties = []
        ends = [(o.id, p) for o in lines for p in _ends(o)]
        spots = STRtree(points([p for _, p in ends]))
        for area in areas:
            router = None
            inside = spots.query(area, predicate="covers")
            gates = [ends[k] for k in sorted(inside.tolist())]
            for i, (a, p) in enumerate(gates):
                near = sorted(
                    (math.dist(p, q), b, q)
                    for b, q in gates[i + 1 :]
                    if b != a and math.dist(p, q) <= LONGEST
                )
                for _, b, q in near[:6]:
                    if router is None:
                        router = Travel(area, minimum=0.3)
                    path = [p, q]
                    if not area.covers(LineString(path)):
                        path = router.path(p, q)
                        router.used.clear()
                    if path is None:
                        continue
                    line = LineString(path).simplify(0.05)
                    if not area.covers(line):
                        line = LineString(path)
                    if line.length <= LONGEST and line.length > 0.3:
                        ties.append((line.length, (a, p), (b, q), list(line.coords)))
        find, unite = _groups(o.id for o in lines)
        chosen = [tie[1:] for tie in sorted(ties) if unite(tie[1][0], tie[2][0])]
        groups = {}
        for o in lines:
            groups.setdefault(find(o.id), []).append(o)
        shapes = [o.polygon for o in solid]
        tree = STRtree(shapes)
        for root, members in groups.items():
            if len(members) < 2:
                continue
            inside = {o.id for o in members}
            joints = [t for t in chosen if t[0][0] in inside]
            whole = _merge(members, joints)
            changed[members[0].id] = whole
            gone |= inside - {members[0].id}
            runs = unary_union([LineString(t[2]) for t in joints])
            for j in sorted(tree.query(runs, predicate="intersects").tolist()):
                extra.append(
                    Relation(
                        "above",
                        solid[j].id,
                        whole.id,
                        "visible",
                        "covers the joining run of its own thread",
                    )
                )
            report["joints"] += len(joints)
            report["pieces_joined"] += len(members)
            report["hidden_run_mm"] += runs.length
    report["hidden_run_mm"] = round(report["hidden_run_mm"], 2)
    out = [changed.get(o.id, o) for o in objects if o.id not in gone]
    return out, [*relations, *extra], report
