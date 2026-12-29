"""Which color lies in front, from visible continuity only."""

import math
from dataclasses import replace

import numpy as np
from shapely import STRtree, dwithin, get_num_coordinates, points, prepare
from shapely.geometry import LineString, MultiLineString, MultiPolygon, Polygon, box
from shapely.ops import unary_union

from .object_graph import Evidence, Relation, polygon_record


def _parts(g):
    return [
        p
        for p in getattr(g, "geoms", [g])
        if p.geom_type == "Polygon" and not p.is_empty
    ]


def _shape_of(o):
    return o.polygon


# Above this many objects, only the part of a neighbor that lies near an object is used.
MANY = 200


def _around(g, reach, many):
    """A cut of a shape to the surroundings of `g`, or the shape itself."""
    if not many:
        return lambda other: other
    x0, y0, x1, y1 = g.bounds
    near = box(x0 - reach, y0 - reach, x1 + reach, y1 + reach)

    def cut(other):
        if get_num_coordinates(other) < 40:
            return other
        part = other.intersection(near)
        # Where the cut only touches the shape, lines and points can be left over.
        return part if part.geom_type == "Polygon" else MultiPolygon(_parts(part))

    return cut


def settle(objects, relations, cfg, metrics, notes):
    """Add color relations and tuck lower objects slightly under upper ones."""
    solid = [
        o
        for o in objects
        if o.review != "excluded" and o.kind != "mark" and o.polygon is not None
    ]
    colors = sorted({o.color for o in solid})
    area = {c: unary_union([o.polygon for o in solid if o.color == c]) for c in colors}
    front, votes = {}, {}
    wide = {c: area[c].buffer(TOUCH + 0.1) for c in colors}
    for i, a in enumerate(colors):
        for b in colors[i + 1 :]:
            found = junctions(area[a], area[b], near=(wide[a], wide[b]))
            if found is None:
                continue
            votes[(a, b)] = found
            lead = found["smooth_a"] - found["smooth_b"]
            sure = abs(lead) >= 0.12 and min(found["seen_a"], found["seen_b"]) >= 4
            if sure:
                front[(a, b) if lead > 0 else (b, a)] = abs(lead)
    metrics["color_layers"] = [
        dict(colors=[a, b], **{k: round(v, 3) for k, v in found.items()})
        for (a, b), found in sorted(votes.items())
    ]
    if len(front) < len(votes):
        notes.append("some colors only touch. Their order does not change the picture")
    for pair in metrics.get("lines_on_top", ()):
        if set(pair) <= set(colors):
            front.pop((pair[1], pair[0]), None)
            front[tuple(pair)] = 2.0
    chosen = dict(front)
    # Contradicting color loops are possible in woven artwork. Drop the weakest.
    while True:
        loop = _loop(chosen)
        if not loop:
            break
        weakest = min(loop, key=lambda k: chosen[k])
        notes.append(
            "two colors cross both over and under each other. Check their order"
        )
        del chosen[weakest]
    rank = _color_rank(colors, chosen, solid)
    metrics["color_order"] = sorted(colors, key=rank.get)
    shapes = {o.id: o.polygon for o in solid}
    byid = {o.id: o for o in objects}
    tree_ids = [o.id for o in solid]
    tree = STRtree([shapes[k] for k in tree_ids])
    extra = []
    grown = {}
    for o in solid:
        above = []
        cut = _around(shapes[o.id], max(cfg.tuck, 0.3) + 0.5, len(solid) > MANY)
        for j in tree.query(shapes[o.id].buffer(cfg.tuck + 0.3)):
            other = byid[tree_ids[int(j)]]
            if (other.color, o.color) in chosen and cut(shapes[other.id]).distance(
                shapes[o.id]
            ) < 0.3:
                above.append(other)
        if not above:
            continue
        cover = unary_union([cut(shapes[v.id]) for v in above])
        base = shapes[o.id]
        reach = base.buffer(cfg.tuck, quad_segs=4).intersection(cover.buffer(0.15))
        merged = unary_union([base, reach.buffer(0.02)]).buffer(0.02).buffer(-0.02)
        merged = _close_seam(base, merged, cover)
        merged = max(_parts(merged), key=lambda g: g.area)
        merged = _keep_holes(base, merged).simplify(0.02)
        inside = [
            v for v in above if cut(shapes[v.id]).intersection(merged).area > 1e-8
        ]
        if not merged.is_valid or merged.geom_type != "Polygon" or not inside:
            continue
        # A tuck may not spill onto cloth or onto a color that is not above.
        blocked = [
            cut(shapes[tree_ids[int(j)]])
            for j in tree.query(merged)
            if tree_ids[int(j)] != o.id
            and byid[tree_ids[int(j)]] not in above
            and byid[tree_ids[int(j)]].color != o.color
        ]
        if blocked:
            blocked = unary_union(blocked)
            before = blocked.intersection(base).area
            if blocked.intersection(merged).area > before + 1e-6:
                continue
        added = merged.area - base.area
        if o.kind in ("lattice", "line_drawing"):
            merged, added = base, 0.0
        grown[o.id] = (merged, added)
        for v in inside:
            extra.append(
                Relation(
                    "above",
                    v.id,
                    o.id,
                    "visible",
                    "its outline runs on where the other one stops",
                )
            )
    out = []
    for o in objects:
        if o.id in grown:
            polygon, added = grown[o.id]
            e = o.evidence
            o = replace(
                o,
                geometry=polygon_record(polygon),
                evidence=Evidence(
                    e.visible_area_mm2,
                    round(e.inferred_area_mm2 + max(0.0, added), 4),
                    e.contrast,
                    (e.basis + "; edge tucked under the color in front")[:400],
                ),
            )
        out.append(o)
    extra += _lines_on_top(out, metrics.get("lines_on_top", ()), relations + extra)
    relations = [*relations, *extra, *_leftovers(out, relations + extra, rank)]
    metrics["inferred_area_mm2"] = round(
        math.fsum(o.evidence.inferred_area_mm2 for o in out), 3
    )
    return out, relations


def _lines_on_top(objects, pairs, relations):
    """A drawn line that shows inside a filled area belongs above that area."""
    pairs = {tuple(p) for p in pairs}
    known = {frozenset((r.a, r.b)) for r in relations if r.kind == "above"}
    active = [o for o in objects if o.review != "excluded" and o.kind != "mark"]
    under = [o for o in active if o.polygon is not None and o.kind != "line_drawing"]
    if not pairs or not under:
        return []
    tree = STRtree([o.polygon for o in under])
    out = []
    for o in active:
        if o.kind != "line_drawing":
            continue
        lines = MultiLineString([LineString(s.points) for s in o.strokes])
        for j in sorted(int(v) for v in tree.query(lines, predicate="intersects")):
            b = under[j]
            if (o.color, b.color) in pairs and frozenset((o.id, b.id)) not in known:
                out.append(
                    Relation(
                        "above", o.id, b.id, "visible", "the line shows on this area"
                    )
                )
    return out


SOLID_PART = "solid part"
KIND = dict(fill=0, lattice=1, column=2, ring=2, rosette=2, line_drawing=3)


def _color_rank(colors, chosen, solid):
    """One sewing order for all threads. Evidence first, then fills before lines."""
    weight = {}
    for c in colors:
        parts = [(o.polygon.area, KIND[o.kind]) for o in solid if o.color == c]
        total = sum(a for a, _ in parts)
        weight[c] = (sum(a * k for a, k in parts) / total, -total, c)
    left, out = set(colors), []
    while left:
        # `chosen` pairs are (front, behind). A front color waits for the other one.
        ready = [c for c in left if not any(a == c and b in left for a, b in chosen)]
        c = min(ready, key=weight.get)
        out.append(c)
        left.remove(c)
    return {c: i for i, c in enumerate(out)}


def _level(o):
    """Order within one thread. A solid spot of a line drawing covers its lines."""
    return 4 if o.label == SOLID_PART else KIND[o.kind]


def _leftovers(objects, relations, rank):
    """Traced edges may overlap by a hair. One global thread order settles them."""
    solid = [
        o
        for o in objects
        if o.review != "excluded" and o.kind != "mark" and o.polygon is not None
    ]
    shapes = [o.polygon for o in solid]
    known = {frozenset((r.a, r.b)) for r in relations if r.kind == "above"}
    out = []
    tree = STRtree(shapes)
    for i, a in enumerate(solid):
        for j in sorted(int(v) for v in tree.query(shapes[i])):
            b = solid[j]
            if j <= i or frozenset((a.id, b.id)) in known:
                continue
            if shapes[i].intersection(shapes[j]).area <= 1e-8:
                continue
            x = (rank[a.color], _level(a), i)
            y = (rank[b.color], _level(b), j)
            if a.color == b.color and "lattice" in (a.kind, b.kind):
                # Bar ends and joining runs of a grid belong below its solid border.
                x, y = (a.kind != "lattice", x), (b.kind != "lattice", y)
            upper, lower = (a, b) if x > y else (b, a)
            out.append(
                Relation("above", upper.id, lower.id, "visible", "traced edges touch")
            )
    return _untangled(relations, out, {o.id: o.color for o in solid})


def _untangled(relations, touching, color):
    """Turn touching edges of one thread around where they contradict real findings.

    The order of two pieces of one thread does not change the picture. A loop between
    different threads, or among the findings themselves, stays and is reported.
    """
    above = {}
    for r in relations:
        if r.kind == "above":
            above.setdefault(r.a, set()).add(r.b)

    def reaches(start, goal):
        seen, todo = {start}, [start]
        while todo:
            for k in above.get(todo.pop(), ()):
                if k == goal:
                    return True
                if k not in seen:
                    seen.add(k)
                    todo.append(k)
        return False

    for r in touching:
        above.setdefault(r.a, set()).add(r.b)
    if not _looped(above):
        return touching
    for r in touching:
        if color[r.a] == color[r.b]:
            above[r.a].discard(r.b)
    out = []
    for r in touching:
        if color[r.a] == color[r.b]:
            if reaches(r.b, r.a):
                r = replace(r, a=r.b, b=r.a)
            above.setdefault(r.a, set()).add(r.b)
        out.append(r)
    return out


def _looped(above):
    """True when some object is above itself in the end."""
    waiting = {}
    for lower in above.values():
        for k in lower:
            waiting[k] = waiting.get(k, 0) + 1
    ready = [k for k in above if k not in waiting]
    while ready:
        for k in above.get(ready.pop(), ()):
            waiting[k] -= 1
            if not waiting[k]:
                ready.append(k)
    return any(waiting.values())


# Outlines this close to each other touch.
TOUCH = 0.3


def junctions(a, b, *, touch=TOUCH, arm=1.1, skip=0.3, near=None):
    """Compare outlines where two colors and bare cloth meet.

    The front outline runs straight through such a place. The one behind ends there
    and turns away. Returns the share of smooth passages for both colors. `near` holds
    both areas grown by `touch` + 0.1, if they are known already.
    """
    grown = near or [g.buffer(touch + 0.1) for g in (a, b)]
    if grown[0].intersection(grown[1]).area < 0.5:
        return None
    result = {}
    for key, mine, other in (("a", a, b), ("b", b, a)):
        prepare(other)
        turns = []
        for part in _parts(mine):
            if not dwithin(other, part, touch):
                continue
            for ring in (part.exterior, *part.interiors):
                turns += _turns(ring, other, touch, arm, skip)
        result["seen_" + key] = len(turns)
        result["smooth_" + key] = (
            sum(t < 38 for t in turns) / len(turns) if turns else 0.0
        )
    return result


def _touching(other, q, touch):
    """Which places of an outline lie within `touch` of a prepared shape."""
    x0, y0, x1, y1 = other.bounds
    # Mostly two areas meet along a short piece. The rest is far from the whole box.
    far = touch + 1e-6
    x, y = q.T
    near = (x > x0 - far) & (x < x1 + far) & (y > y0 - far) & (y < y1 + far)
    near[near] = dwithin(other, points(q[near]), touch)
    return near


def _turns(ring, other, touch, arm, skip):
    step = 0.12
    n = int(ring.length / step)
    if n < 40:
        return []
    p = np.array(ring.coords)
    d = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])
    s = np.arange(n) * d[-1] / n
    q = np.stack([np.interp(s, d, p[:, k]) for k in (0, 1)], axis=1)
    # `other` is prepared. This is much faster than the exact distance.
    contact = _touching(other, q, touch)
    if contact.all() or not contact.any():
        return []
    k, m = int(arm / step), int(skip / step)
    out = []
    for i in np.nonzero(contact != np.roll(contact, 1))[0].tolist():
        # A junction needs a real stretch of cloth on one side and contact on the other.
        ahead = contact[np.arange(i, i + k) % n].mean()
        behind = contact[np.arange(i - k, i) % n].mean()
        if abs(ahead - behind) < 0.8:
            continue
        u = q[(i - m) % n] - q[(i - k) % n]
        v = q[(i + k) % n] - q[(i + m) % n]
        den = np.hypot(*u) * np.hypot(*v)
        if den > 1e-9:
            out.append(math.degrees(math.acos(np.clip(u @ v / den, -1, 1))))
    return out


def _closed(shape_, gap):
    return shape_.buffer(gap / 2, quad_segs=4).buffer(-gap / 2, quad_segs=4)


def _cracked(merged, room, gap):
    """Whether closing the outline near `room` would fill a visible part of it."""
    x0, y0, x1, y1 = room.bounds
    around = box(x0 - 2 * gap, y0 - 2 * gap, x1 + 2 * gap, y1 + 2 * gap)
    near = merged.intersection(around)
    filled = _closed(near, gap).difference(near).intersection(room)
    return any(g.area > 0.049 for g in _parts(filled))


def _close_seam(base, merged, cover, gap=0.3):
    """Join a tuck to its object across the hairline between two traced edges.

    Edges of touching colors can lie up to `gap` apart when one picture pixel is large.
    That is less than one thread. Left open, the tuck would be a loose strip and the
    crack would stop every satin stitch.
    """
    between = base.buffer(gap, quad_segs=4).intersection(cover.buffer(gap, quad_segs=4))
    # A crack lies between the two and outside the object. Mostly there is none.
    room = [g for g in _parts(between.difference(merged)) if g.area > 0.049]
    if not any(_cracked(merged, g, gap) for g in room):
        return merged
    seam = _closed(merged, gap).difference(merged).intersection(between)
    # Rounded corners leave crumbs. A real crack is much longer than it is wide.
    cracks = [g for g in _parts(seam) if g.area > 0.05]
    if not cracks:
        return merged
    return unary_union([merged, *(g.buffer(0.01) for g in cracks)])


def _keep_holes(base, merged):
    """Growing under another color may not close an opening to bare cloth."""
    return Polygon(
        merged.exterior, [r for r in merged.interiors if Polygon(r).area > 0.02]
    ).buffer(0)


def _loop(edges):
    follow = {}
    for a, b in edges:
        follow.setdefault(a, []).append(b)
    state, path = {}, []

    def visit(v):
        state[v] = 1
        path.append(v)
        for w in follow.get(v, ()):
            if state.get(w) == 1:
                ring = path[path.index(w) :] + [w]
                return list(zip(ring, ring[1:]))
            if w not in state:
                found = visit(w)
                if found:
                    return found
        state[v] = 2
        path.pop()
        return None

    for v in sorted(follow):
        if v not in state:
            found = visit(v)
            if found:
                return found
    return None
