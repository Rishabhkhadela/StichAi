"""Join separate line pieces of one thread below solid areas of the same thread.

An open grid often breaks into pieces where a satin border or a leaf crosses it. Each
piece would need a trim. A digitizer runs the needle from one piece to the next inside
the border before the border is sewn. The border then covers that run completely.

Nothing visible is added: a joint must lie inside the later area with its full thread
width, and the area is ordered above it. A joint across bare ground is never made.
"""

import math
from dataclasses import replace

from shapely import STRtree
from shapely.geometry import LineString, Point
from shapely.ops import unary_union

from .linework import THREAD
from .object_graph import Evidence, Relation, Stroke, polygon_record
from .travel import Travel

# A joint is sewn out and back. Beyond this length a trim is the better choice.
LONGEST = 14.0
CLEAR = THREAD / 2 + 0.06


def _parts(g):
    return [p for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon"]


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
        points = _dense(path)
        strokes.append(Stroke(spot[a, p], spot[b, q], points, (THREAD,) * len(points)))
    hidden = [LineString(p).buffer(THREAD / 2, quad_segs=4) for *_, p in joints]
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
    spread = min(o.intent.spread_mm for o in members)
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
                + f"; {len(joints)} runs hidden below later stitches of this thread"
            )[:400],
        ),
        intent=replace(kind.intent, spread_mm=spread),
        minimum_design_width_mm=max(needed, default=None),
    )


def join(objects, relations):
    """Return (objects, relations, report)."""
    fixed = {k for r in relations for k in (r.a, r.b)}
    gone, changed, extra = set(), {}, []
    report = dict(joints=0, pieces_joined=0, hidden_run_mm=0.0)
    for color in sorted({o.color for o in objects}):
        mine = [o for o in objects if o.color == color and o.review == "automatic"]
        lines = [
            o
            for o in mine
            if o.kind in ("lattice", "line_drawing")
            and o.intent.technique == "double_running"
            and o.id not in fixed
        ]
        solid = [o for o in mine if o.kind in ("column", "ring", "rosette", "fill")]
        if len(lines) < 2 or not solid:
            continue
        cover = unary_union([o.polygon.buffer(0.01) for o in solid])
        cover = cover.buffer(-CLEAR - 0.01)
        areas = [g for g in _parts(cover) if g.area > 0.5]
        ties = []
        for area in areas:
            router = None
            gates = []
            for o in lines:
                for p in _ends(o):
                    if area.covers(Point(p)):
                        gates.append((o.id, p))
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
        parent = {o.id: o.id for o in lines}

        def find(k):
            while parent[k] != k:
                parent[k] = parent[parent[k]]
                k = parent[k]
            return k

        chosen = []
        for tie in sorted(ties):
            a, b = find(tie[1][0]), find(tie[2][0])
            if a != b:
                parent[b] = a
                chosen.append(tie[1:])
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
