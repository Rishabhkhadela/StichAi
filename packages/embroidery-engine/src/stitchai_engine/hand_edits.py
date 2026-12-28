"""Corrections that a person draws: lines, outlines, openings and areas.

Every function returns changed objects, never stitches. The planner sews the changed
objects from the beginning and every check runs again, so nothing here can bypass a
limit. What cannot be done exactly as drawn is refused with a reason.
"""

import math
from dataclasses import replace

import numpy as np
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

from . import imaging, linework, stroke_graph

# Millimeters per sample when the center line of a drawn shape is traced.
CELL = 0.08
# A click this close to the end of a line means that end.
SNAP = 4.0
# A drawn piece may be this long, and no area may be larger.
LONGEST, LARGEST = 400.0, 40000.0
# Smaller parts than this stay with the cloth, because no stitch draws them.
CRUMB = 0.35
# Widest satin, widest line, as in the reading of a picture.
SATIN, LINE = 6.6, 1.15
# An outline may change this much. A larger change is a new area.
LEAST, MOST = 0.2, 5.0


def _refuse(text):
    from .object_graph import GraphError

    raise GraphError(text)


def points(value, least, name, room):
    """Checked points in millimeters inside the design. `room` is its size."""
    if (
        not isinstance(value, (list, tuple))
        or not least <= len(value) <= 400
        or any(not isinstance(p, (list, tuple)) or len(p) != 2 for p in value)
        or any(
            type(n) not in (int, float) or not math.isfinite(n)
            for p in value
            for n in p
        )
    ):
        _refuse(f"{name} needs {least} to 400 points")
    if any(abs(x) > room[0] / 2 + 1 or abs(y) > room[1] / 2 + 1 for x, y in value):
        _refuse(f"{name} leaves the design")
    return tuple((round(float(x), 4), round(float(y), 4)) for x, y in value)


def outline(value, name, room, holes=()):
    """A checked closed shape in millimeters."""
    if not isinstance(holes, (list, tuple)) or len(holes) > 64:
        _refuse(f"{name} has too many openings")
    shape = Polygon(
        points(value, 3, name, room), [points(h, 3, name, room) for h in holes]
    )
    if not shape.is_valid or not 0 < shape.area <= LARGEST:
        _refuse(f"{name} crosses itself or is empty")
    return shape


# --- lines ---------------------------------------------------------------------


def _drawn_line(o):
    if o.kind != "line_drawing" or not o.strokes:
        _refuse("only a drawn line can be extended or joined")
    return o


def _ends(o):
    """[(node, point, width there, how many strokes meet)] of all stroke ends."""
    count = {}
    for s in o.strokes:
        for node in (s.a, s.b):
            count[node] = count.get(node, 0) + 1
    out = {}
    for s in o.strokes:
        for node, k in ((s.a, 0), (s.b, -1)):
            out.setdefault(node, (node, s.points[k], s.widths[k], count[node]))
    return list(out.values())


def _end(o, at, reach=SNAP):
    """The end of the line that a click means. A free end wins over a crossing."""
    found = sorted(
        (math.dist(p, at) + (0.0 if n == 1 else 0.5), node, p, w)
        for node, p, w, n in _ends(o)
    )
    if not found or math.dist(found[0][2], at) > reach:
        _refuse(f"no end of this line lies within {reach:g} mm of the first point")
    return found[0][1:]


def _tidy(path):
    """Without points that repeat."""
    out = [path[0]]
    for p in path[1:]:
        if math.dist(p, out[-1]) > 0.02:
            out.append(p)
    return tuple(out)


def _with(o, strokes, path, width, reason):
    from .object_graph import polygon_record

    geometry = o.geometry
    if o.polygon is not None:
        # The recorded outline grows by the new piece.
        piece = LineString(path).buffer(max(width, 0.3) / 2, quad_segs=6)
        whole = unary_union([o.polygon, piece])
        geometry = polygon_record(whole) if whole.geom_type == "Polygon" else None
    return replace(
        o,
        geometry=geometry,
        strokes=strokes,
        review="confirmed",
        reasons=(*o.reasons, reason),
        minimum_design_width_mm=None,
    )


def extended(o, path, room):
    """(line with a new piece at one of its ends, the path of that piece)."""
    from .object_graph import Stroke

    path = points(path, 2, "a line", room)
    node, start, width = _end(_drawn_line(o), path[0])
    path = _tidy((start, *path[1:]))
    if len(path) < 2 or not 0.4 <= LineString(path).length <= LONGEST:
        _refuse("the new piece is too short or too long")
    width = min(1.2, max(0.3, width))
    new = 1 + max(max(s.a, s.b) for s in o.strokes)
    stroke = Stroke(node, new, path, (round(width, 4),) * len(path))
    return _with(o, (*o.strokes, stroke), path, width, "extended by the user"), path


def joined(o, other, path, room):
    """(both lines as one, the path between them). The first and last point name ends."""
    from .object_graph import Stroke

    path = points(path, 2, "a line", room)
    a, start, wide = _end(_drawn_line(o), path[0])
    same = other.id == o.id
    if not same:
        _drawn_line(other)
        if other.color != o.color:
            _refuse("two lines of different thread cannot become one")
    b, goal, narrow = _end(other, path[-1])
    if same and a == b:
        _refuse("both points mean the same end of this line")
    path = _tidy((start, *path[1:-1], goal))
    strokes = o.strokes
    if not same:
        shift = 1 + max(max(s.a, s.b) for s in o.strokes)
        strokes += tuple(
            replace(s, a=s.a + shift, b=s.b + shift) for s in other.strokes
        )
        b += shift
        if o.polygon is not None and other.polygon is not None:
            piece = LineString(path) if len(path) > 1 else Point(path[0])
            whole = unary_union([o.polygon, other.polygon, piece.buffer(0.15)])
            from .object_graph import polygon_record

            whole = polygon_record(whole) if whole.geom_type == "Polygon" else None
            o = replace(o, geometry=whole)
        else:
            o = replace(o, geometry=None)
    if len(path) < 2:
        # The ends already touch. They only become one point.
        strokes = tuple(
            replace(s, a=a if s.a == b else s.a, b=a if s.b == b else s.b)
            for s in strokes
        )
        return _with(o, strokes, (start, goal), 0.3, "joined by the user"), path
    if LineString(path).length > LONGEST:
        _refuse("the new piece is too long")
    widths = np.linspace(wide, narrow, len(path)).clip(0.3, 1.2)
    stroke = Stroke(a, b, path, tuple(round(float(w), 4) for w in widths))
    o = _with(o, (*strokes, stroke), path, max(widths), "joined by the user")
    return o, path


# --- shapes --------------------------------------------------------------------


def center_lines(shape):
    """Center lines of a drawn shape with their widths, as the reading makes them."""
    from .object_graph import Stroke

    x0, y0, x1, y1 = shape.bounds
    cell = max(CELL, max(x1 - x0, y1 - y0) / 3000)

    def sample(ring):
        return [((x - x0) / cell + 4, (y1 - y) / cell + 4) for x, y in ring.coords]

    drawn = Polygon(sample(shape.exterior), [sample(r) for r in shape.interiors])
    size = math.ceil((x1 - x0) / cell) + 8, math.ceil((y1 - y0) / cell) + 8
    mask = imaging.inside(drawn, 0, 0, *size)
    found = stroke_graph.build(
        mask, density=None, smoothing=4.0, minimum_pixels=6, bridge=0.0, support=0.10
    )
    return tuple(
        Stroke(
            s.a,
            s.b,
            tuple(
                (round((x - 4) * cell + x0, 4), round(y1 - (y - 4) * cell, 4))
                for x, y in s.points
            ),
            tuple(round(w * cell, 4) for w in s.widths),
        )
        for s in found.strokes
    )


def shaped(key, color, shape, label, reason, old=None):
    """A drawn shape as an object with the stitch type that suits its width."""
    from .direction_fill import FillConfig, best_angle
    from .interpret import _girth
    from .object_graph import (
        LARGEST_DOT,
        EmbroideryObject,
        Evidence,
        Intent,
        _added,
        polygon_record,
    )

    if shape.area < CRUMB:
        _refuse(f"an area below {CRUMB:g} mm² cannot be sewn")
    strokes = center_lines(shape)
    girth = _girth(strokes) if strokes else None
    if (girth is None or girth["length"] < 1.0) and shape.area <= LARGEST_DOT:
        return replace(
            _added(key, color, shape),
            label=label,
            parent=old.parent if old else None,
            reasons=(reason,),
        )
    rings = len(shape.interiors) == 1 and all(s.a == s.b for s in strokes)
    slender = girth["length"] / max(girth["p50"], 1e-6) if girth else 0
    if girth and girth["p90"] <= LINE:
        width = min(1.2, max(0.3, girth["p50"]))
        kind = "line_drawing"
        intent = Intent(
            "double_running",
            spread_mm=round(max(0.0, min(0.2, (width - 0.4) / 2)), 3),
            alternatives=("bean", "running"),
            reason="a thin shape sewn there and back",
        )
    elif girth and girth["p98"] <= SATIN and (slender >= 1.8 or rings):
        kind = "ring" if rings else "column"
        intent = Intent(
            "satin",
            alternatives=("directional_fill",),
            reason=f"width {girth['p10']:.1f} to {girth['p98']:.1f} mm suits satin",
        )
    else:
        kind = "fill"
        angle = old.intent.angle_deg if old and old.kind == "fill" else None
        if angle is None:
            angle = round(best_angle(shape, FillConfig()), 2)
        intent = Intent(
            "directional_fill",
            angle_deg=angle,
            spacing_mm=old.intent.spacing_mm if old else 0.4,
            alternatives=("satin",) if strokes else (),
            reason="rows for a broad shape",
        )
    return EmbroideryObject(
        key,
        label,
        kind,
        color,
        polygon_record(shape),
        strokes,
        Evidence(round(shape.area, 4), basis="drawn by a person"),
        intent,
        parent=old.parent if old else None,
        review="confirmed",
        reasons=(reason,),
    )


def reshaped(o, shape):
    """The object with another outline."""
    if o.polygon is None:
        _refuse("this object has no outline. Extend its line instead")
    before = o.polygon.area
    if not LEAST * before <= shape.area <= MOST * before:
        _refuse(
            "this outline is very different. Leave the object out and draw a new area"
        )
    if not shape.intersects(o.polygon):
        _refuse("the new outline lies beside the object")
    return shaped(o.id, o.color, shape, o.label, "outline drawn by the user", o)


def opened(objects, hole):
    """({id: changed object or None}, {new id: the id it came from}) for an opening.

    Everything that covers the opening is cut back to its edge. A drawn line through it
    is refused, because cutting a line is another decision.
    """
    changed, parts = {}, {}
    for o in objects:
        if o.review == "excluded" or o.kind == "mark":
            continue
        shape = linework.visible(o)
        if shape is None or shape.intersection(hole).area <= 0.02:
            continue
        if o.kind == "line_drawing" or o.polygon is None:
            if hole.buffer(0.02).contains(shape):
                changed[o.id] = None
                continue
            _refuse(
                f"the line {o.id} runs through this opening. Leave the line out first,"
                " or draw the opening beside it"
            )
        left = shape.difference(hole)
        left = [
            g
            for g in getattr(left, "geoms", [left])
            if g.geom_type == "Polygon" and g.area >= CRUMB
        ]
        left.sort(key=lambda g: (-g.area, g.bounds))
        changed[o.id] = None
        for n, g in enumerate(left):
            key = f"{o.id}-cut-{n}" if n else o.id
            if n:
                parts[key] = o.id
            changed[key] = shaped(
                key, o.color, g, o.label, "opening drawn by the user", o
            )
    if not changed:
        _refuse("nothing is sewn at this opening")
    return changed, parts
