"""Fabric preparation as an explicit, new revision of an object graph.

Thread pulls cloth together, so a shape sews out narrower than drawn. A recipe widens
each filled object a little and asks for foundation stitches below it. The values are
starting points from general practice. They are not calibrated by sewing, and nothing
applies them automatically.

Widening is capped per edge. It never enters another object that has no declared layer
order, never closes an opening, and never applies to lines, which keep thread width.
Where two threads only touch, the picture does not say which lies on top. A gap would
open there on cloth, so this revision proposes an order and lets the edges overlap. The
proposal is marked as inferred and the user can turn it around.
"""

import json
from dataclasses import asdict, dataclass, replace

from shapely import unary_union
from shapely.geometry import LineString, Polygon, mapping

from .object_graph import GraphError, Relation, Stroke

# An opening keeps at least this share of its area.
OPENING = 0.6


@dataclass(frozen=True)
class Fabric:
    allowance_mm: float
    pitch_mm: float
    inset_mm: float
    length_mm: float
    # Rows across the fill hold a loose or stretchy cloth. An edge run is lighter.
    rows: bool


FABRICS = {
    "cotton": Fabric(0.10, 2.1, 0.5, 2.5, False),
    "polyester": Fabric(0.075, 2.1, 0.4, 2.5, False),
    "denim": Fabric(0.15, 2.0, 0.5, 3.0, True),
    "knit": Fabric(0.20, 2.4, 0.6, 2.5, True),
}


def _shape(o):
    if o.polygon is not None:
        return o.polygon
    return unary_union([LineString(s.points).buffer(0.2) for s in o.strokes])


def _widen(polygon, amount, blocked):
    """Grow outward, then take back everything that is not free cloth."""
    grown = _grow(polygon, amount).simplify(0.005)
    if not blocked.is_empty:
        grown = grown.difference(blocked).union(polygon)
    for ring in polygon.interiors:
        hole = Polygon(ring)
        rest = hole.difference(grown)
        if rest.area < OPENING * hole.area:
            grown = grown.difference(hole)
    parts = [g for g in getattr(grown, "geoms", [grown]) if g.geom_type == "Polygon"]
    grown = max(parts, key=lambda g: g.area)
    # Difference can leave whiskers. Opening by a hair removes them.
    calm = grown.buffer(-0.01).buffer(0.01, join_style="mitre")
    calm = calm.intersection(grown).union(polygon)
    return calm if calm.geom_type == "Polygon" and calm.is_valid else polygon


def _grow(g, amount):
    return g.buffer(amount, join_style="mitre", mitre_limit=2)


def _joints(graph, shapes, reach):
    """Proposed orders for threads that touch without one. Never a contradiction."""
    known = {frozenset((r.a, r.b)) for r in graph.relations if r.kind == "above"}
    wish = {c: i for i, c in enumerate(graph.metrics.get("color_order", []))}
    items = [o for o in graph.active if o.polygon is not None]
    for i, a in enumerate(items):
        for b in items[i + 1 :]:
            if (
                a.color == b.color
                or frozenset((a.id, b.id)) in known
                or shapes[a.id].distance(shapes[b.id]) > reach
            ):
                continue
            # The smaller color block goes on top unless an order is already planned.
            size = [(wish.get(o.color, -1), -shapes[o.id].area, o.id) for o in (a, b)]
            upper, lower = (a, b) if size[0] > size[1] else (b, a)
            for top, under in ((upper, lower), (lower, upper)):
                link = Relation(
                    "above",
                    top.id,
                    under.id,
                    "inferred",
                    "the threads only touch. Proposed so the joint cannot open",
                )
                trial = replace(graph, relations=(*graph.relations, link))
                try:
                    trial.order()
                except GraphError:
                    continue
                graph = trial
                break
    return graph


def prepare(graph, name, *, widen=True):
    """Return a new revision for one fabric. The input graph stays untouched."""
    if name not in FABRICS:
        raise GraphError(f"unknown fabric {name}")
    if "fabric" in graph.metrics:
        raise GraphError("this revision is already prepared for a fabric")
    recipe = FABRICS[name]
    amount = recipe.allowance_mm
    shapes = {o.id: _shape(o) for o in graph.active}
    base = graph
    if widen:
        graph = _joints(graph, shapes, 0.05)
    ordered = {frozenset((r.a, r.b)) for r in graph.relations if r.kind == "above"}
    objects, rows = [], {}
    for o in graph.objects:
        if not widen or o.polygon is None or o.review == "excluded" or o.kind == "mark":
            objects.append(o)
            continue
        near = [
            g
            for k, g in shapes.items()
            if k != o.id
            and frozenset((k, o.id)) not in ordered
            and g.distance(o.polygon) < 4 * amount
        ]
        # Both sides leave the same strip free, so two widened edges never meet.
        blocked = unary_union([_grow(g, amount) for g in near])
        wide = _widen(o.polygon, amount, blocked)
        gained = wide.area - o.polygon.area
        full = o.polygon.length * amount
        rows[o.id] = dict(
            gained_mm2=round(gained, 4), share=round(min(1.0, gained / full), 3)
        )
        strokes = tuple(
            Stroke(s.a, s.b, s.points, tuple(w + 2 * amount for w in s.widths))
            for s in o.strokes
        )
        objects.append(
            replace(o, geometry=json.loads(json.dumps(mapping(wide))), strokes=strokes)
        )
    return replace(
        graph,
        objects=tuple(objects),
        parent_sha256=base.sha256,
        revision=base.revision + 1,
        edits=(*base.edits, dict(op="fabric", name=name)),
        metrics=dict(
            graph.metrics, fabric=dict(asdict(recipe), name=name, widened=rows)
        ),
        notes=(
            *graph.notes,
            f"{'widened and ' if widen else ''}underlaid for {name}. "
            "The values are not proven by sewing",
        ),
    )
