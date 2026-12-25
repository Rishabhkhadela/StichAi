"""Thin lines and awkward line ends must never vanish without a word."""

import io
import math
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image, ImageDraw
from shapely import union_all
from shapely.geometry import LineString, Point, Polygon, box
from stitchai_engine import (
    folds,
    imaging,
    layer_order,
    linework,
    necks,
    object_digitizer,
    stroke_graph,
)
from stitchai_engine.interpret import InterpretConfig, _Builder, _heavy, interpret
from stitchai_engine.object_graph import (
    EmbroideryObject,
    Evidence,
    Intent,
    Relation,
    Stroke,
    polygon_record,
)
from stitchai_engine.source_audit import unlisted


def network(width):
    """Two solid knots inside a net of thin lines, all connected."""
    lines = [LineString([(0, y), (60, y)]) for y in range(0, 61, 10)]
    lines += [LineString([(x, 0), (x, 60)]) for x in range(0, 61, 10)]
    net = union_all([v.buffer(width / 2) for v in lines])
    return union_all([net, Point(20, 20).buffer(3), Point(40, 40).buffer(3)])


def test_separating_parts_never_drops_a_net_of_thin_lines():
    net = network(0.8)
    parts = folds.part(net, 0.5, 4.0)
    assert sum(p.area for p in parts) > 0.99 * net.area


def test_two_blocks_with_a_narrow_neck_are_still_separated():
    blocks = union_all([box(0, 0, 20, 20), box(24, 0, 44, 20), box(19, 9.8, 25, 10.2)])
    parts = folds.part(blocks, 0.5, 4.0)
    assert len(parts) == 2


def spiral(reverse=False):
    """A line whose beginning is curled more tightly than any stitch."""
    turn = np.linspace(0, 5 * math.pi, 120)
    r = 0.12 + 0.012 * turn
    curl = np.stack([r * np.cos(turn), r * np.sin(turn)], axis=1)
    way = curl[-1] - curl[-2]
    way /= np.hypot(*way)
    tail = curl[-1] + way * np.linspace(0.05, 8, 160)[:, None]
    p = np.concatenate([curl, tail])[:: -1 if reverse else 1]
    return linework.Line(0, 1, tuple(map(tuple, p.tolist())), 0.2)


@pytest.mark.parametrize("reverse", [False, True])
def test_line_with_a_curled_start_is_sewn_from_its_other_end(reverse):
    line = spiral(reverse)
    curl = line.points[-1 if reverse else 0]
    needles, guard, _, report = linework.digitize([line], near=curl)
    assert report["outside_corridor"] == 0
    # The straight part is there and nothing leaves the drawn line.
    assert report["walked_length_mm"] > 8
    legs = [LineString(v) for v in zip(needles, needles[1:])]
    assert all(guard.covers(v) for v in legs)


def test_dots_alone_have_no_lines_to_bridge():
    mask = np.zeros((40, 40), dtype=bool)
    mask[10:12, 10:12] = mask[30:32, 25:27] = True
    density = imaging.gaussian(mask.astype(np.float32), 1.0)
    graph = stroke_graph.build(
        mask,
        density=density,
        smoothing=3.0,
        minimum_pixels=6,
        bridge=8.0,
        support=0.1,
    )
    assert graph.strokes == () or len(graph.strokes) == 0


def small_mark(polygon, width):
    """A small satin mark with one bar along x, as the interpreter makes it."""
    x0, y0, x1, y1 = polygon.bounds
    points = tuple(
        (round(float(x), 4), round((y0 + y1) / 2, 4))
        for x in np.linspace(x0 + 0.2, x1 - 0.2, 5)
    )
    return EmbroideryObject(
        "column-001",
        "small mark",
        "column",
        "ink-00",
        polygon_record(polygon),
        (Stroke(0, 1, points, (width,) * 5),),
        Evidence(polygon.area, basis="test"),
        Intent("satin", alternatives=("directional_fill",), reason="test"),
        None,
    )


def test_uneven_small_marks_are_covered_from_some_direction(monkeypatch):
    found = covered_marks()
    monkeypatch.setattr(object_digitizer, "DOT", 0.0)
    assert found > covered_marks()


def covered_marks():
    rng = np.random.default_rng(3)
    full = 0
    for _ in range(8):
        turn = np.linspace(0, 2 * math.pi, 24, endpoint=False)
        r = 0.62 * (1 + rng.normal(0, 0.07, 24))
        ring = np.stack([r * np.cos(turn), r * np.sin(turn)], axis=1)
        polygon = Point(0, 0).buffer(0.1).union(LineString(ring).convex_hull)
        plan = object_digitizer.plan_object(small_mark(polygon, 1.2))
        path = plan["layers"][0]["paths"][0]["needle_positions"]
        needles = [(p["x_mm"], p["y_mm"]) for p in path]
        thread = linework.imprint(needles)
        # The plan may claim full cover only if its thread really gives it.
        if plan["status"] == "supported":
            full += 1
            share = thread.intersection(polygon).area / polygon.area
            assert share >= object_digitizer.TARGET - 0.005
        steps = [math.dist(a, b) for a, b in zip(needles, needles[1:])]
        assert min(steps) >= 0.3
    return full


def test_halves_prefer_a_balanced_cut():
    # A long bar with one tight neck in the middle and a small bulb at its end.
    shape = union_all(
        [box(0, 0, 10, 3), box(9.9, 1.2, 11.1, 1.8), box(11, 0, 20, 3)]
        + [box(19.9, 1.3, 20.6, 1.6), box(20.5, 0.8, 21.8, 2.1)]
    )
    x = np.linspace(0.5, 21, 83)
    wide = np.select([x < 10, x < 11, x < 20, x < 20.5], [3, 0.6, 3, 0.3], 1.3)
    points = tuple((round(float(v), 4), 1.5) for v in x)
    cut = np.searchsorted(x, 15)
    strokes = (
        Stroke(0, 1, points[: cut + 1], tuple(map(float, wide[: cut + 1]))),
        Stroke(1, 2, points[cut:], tuple(map(float, wide[cut:]))),
    )
    parts = necks.halves(shape, strokes)[0]
    assert len(parts) == 2
    assert parts[-1].area > 25
    assert abs(sum(p.area for p in parts) - shape.area) < 0.05


def png(image):
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


def test_flat_artwork_on_white_never_uses_the_rules_for_paintings():
    """A later variable of the same name once switched them on for every picture."""
    im = Image.new("RGB", (400, 400), "white")
    pen = ImageDraw.Draw(im)
    pen.ellipse([60, 60, 200, 200], fill=(19, 48, 91))
    pen.rectangle([220, 220, 340, 340], fill=(244, 170, 56))
    plans = {}
    graph = interpret(png(im), InterpretConfig(width_mm=25), plans=plans)
    assert graph.metrics["color_reading"] == "exact flat colors"
    assert plans == {}


def test_marks_are_compared_with_thread_and_not_with_the_outline():
    im = Image.new("RGB", (400, 400), (90, 60, 45))
    pen = ImageDraw.Draw(im)
    pen.rectangle([100, 100, 300, 300], fill=(230, 220, 190))
    raw = png(im)
    cfg = InterpretConfig(width_mm=40, crop=(0, 0, 400, 400), color_reading="colors")
    graph = interpret(raw, cfg)
    assert unlisted(raw, graph) == []
    (o,) = graph.active
    # Suppose the thread of this object reaches only one corner of it.
    x0, y0, x1, y1 = o.polygon.bounds
    corner = box(x0, y0, x0 + 0.2 * (x1 - x0), y0 + 0.2 * (y1 - y0))
    (missed,) = unlisted(raw, graph, {o.id: corner})
    assert missed.area > 0.9 * o.polygon.area


def test_a_dot_beside_a_listed_dot_gets_a_line_of_its_own(monkeypatch):
    # As if no single stitch could draw a dot of this size.
    monkeypatch.setattr(linework, "SEED", 0.35)
    im = Image.new("RGB", (700, 700), (90, 60, 45))
    pen = ImageDraw.Draw(im)
    pen.rectangle([175, 175, 525, 525], fill=(230, 220, 190))
    # Two dots of 0.45 mm with a gap of a third of a millimeter.
    for x in (70, 77):
        pen.rectangle([x, 70, x + 3, 73], fill=(230, 220, 190))
    raw = png(im)
    cfg = InterpretConfig(width_mm=40, crop=(0, 0, 700, 700), color_reading="colors")
    graph = interpret(raw, cfg)
    marks = [o for o in graph.active if o.kind == "mark"]
    assert len(marks) == 2 and unlisted(raw, graph) == []
    # The audit is content with one of them. The list has to miss the other one.
    for gone in marks:
        rest = tuple(o for o in graph.objects if o.id != gone.id)
        (missed,) = unlisted(raw, replace(graph, objects=rest))
        assert missed.area == pytest.approx(0.2, abs=0.05)


def test_body_wider_than_a_line_is_no_lattice():
    assert not _heavy(network(0.7).buffer(0).difference(Point(20, 20).buffer(4)))
    assert _heavy(network(3.0))


def test_listed_marks_do_not_use_up_the_limit_of_sewn_paths(monkeypatch):
    """1,800 dots of a dotted ground once left a whole design without stitches."""
    monkeypatch.setattr(linework, "SEED", 0.35)
    im = Image.new("RGB", (400, 400), (90, 60, 45))
    pen = ImageDraw.Draw(im)
    for x in (60, 220):
        pen.rectangle([x, 60, x + 100, 160], fill=(230, 220, 190))
    for x in range(60, 340, 40):
        pen.rectangle([x, 300, x + 3, 303], fill=(230, 220, 190))
    cfg = InterpretConfig(width_mm=40, crop=(0, 0, 400, 400), color_reading="colors")
    graph = interpret(png(im), cfg)
    sewn = [o for o in graph.active if o.kind != "mark"]
    assert len(sewn) == 2 and len(graph.active) > 5
    document, _ = object_digitizer.digitize(graph, settings=dict(max_paths=3))
    assert document["status"] != "invalid"
    assert len(document["commands"]) > 100
    # Real paths still count.
    with pytest.raises(ValueError, match="resource limit"):
        object_digitizer.digitize(graph, settings=dict(max_paths=1))


def comb(teeth=40):
    """One line with many short side lines, whose tips and corners add up."""
    lines, x = [], 0.0
    for k in range(teeth):
        turn = 0.7 + 0.9 * ((k * 7) % 5) / 5
        size = 0.75 + 0.13 * ((k * 3) % 4)
        tip = (x + size * math.cos(turn), size * math.sin(turn))
        steps = np.linspace(0, 1, 12)
        tooth = tuple((x + float(t) * (tip[0] - x), float(t) * tip[1]) for t in steps)
        lines.append(linework.Line(k, 1000 + k, tooth, 0.3))
        bar = tuple((x + 1.3 * float(t), 0.0) for t in steps)
        lines.append(linework.Line(k, k + 1, bar, 0.3))
        x += 1.3
    return lines


def test_small_gaps_of_a_large_drawing_are_closed(monkeypatch):
    # The limit is for a whole drawing. This one is short, so the limit is as well.
    monkeypatch.setattr(linework, "UNREACHED", 0.05)
    lines = comb()
    before = linework._sew(lines, None, None, ())[3]
    needles, guard, _, after = linework.digitize(lines)
    assert before["missing_length_mm"] >= linework.UNREACHED
    assert after["missing_length_mm"] < 0.5 * before["missing_length_mm"]
    assert after["outside_corridor"] == 0
    assert after["minimum_stitch_mm"] >= 0.5 - 1e-6
    assert after["peak_landings_per_half_mm"] <= before["peak_landings_per_half_mm"] + 1


def test_a_complete_drawing_is_never_placed_twice(monkeypatch):
    calls = []
    real = linework._sew
    monkeypatch.setattr(
        linework, "_sew", lambda *a: calls.append(len(a[3])) or real(*a)
    )
    linework.digitize(comb(3))
    assert calls == [0]


def test_solid_spots_of_a_line_drawing_are_filled():
    im = Image.new("RGB", (500, 500), "white")
    pen = ImageDraw.Draw(im)
    for r in (230, 190, 150):
        pen.ellipse([250 - r, 250 - r, 250 + r, 250 + r], outline="black", width=5)
    pen.line([20, 250, 480, 250], fill="black", width=5)
    pen.line([250, 20, 250, 480], fill="black", width=5)
    plain = interpret(png(im), InterpretConfig(width_mm=60))
    pen.ellipse([225, 85, 275, 115], fill="black")
    pen.ellipse([225, 385, 275, 415], fill="black")
    spots = interpret(png(im), InterpretConfig(width_mm=60))
    assert not [o for o in plain.objects if o.label == "solid part"]
    solid = [o for o in spots.objects if o.label == "solid part"]
    assert len(solid) == 2
    above = {r.a for r in spots.relations if r.kind == "above"}
    assert {o.id for o in solid} <= above
    # The lines below stay whole, because they hold the drawing together.
    assert any(o.kind == "line_drawing" and len(o.strokes) > 8 for o in spots.objects)


def test_a_dot_inside_the_hole_of_a_ring_is_not_taken_as_covered():
    im = Image.new("RGB", (400, 400), (90, 60, 45))
    pen = ImageDraw.Draw(im)
    pen.ellipse([60, 60, 340, 340], fill=(230, 220, 190))
    pen.ellipse([110, 110, 290, 290], fill=(90, 60, 45))
    pen.ellipse([192, 192, 208, 208], fill=(230, 220, 190))
    raw = png(im)
    cfg = InterpretConfig(width_mm=40, crop=(0, 0, 400, 400), color_reading="colors")
    graph = interpret(raw, cfg)
    dots = [o for o in graph.objects if o.polygon is not None and o.polygon.area < 10]
    ring = replace(graph, objects=tuple(o for o in graph.objects if o not in dots))
    assert len(dots) == 1 and len(ring.objects) == 1
    assert len(unlisted(raw, ring)) == 1
    assert unlisted(raw, graph) == []


def test_solid_spots_between_two_drawings_give_no_contradiction():
    """Lines lie above areas of one thread, but a solid spot lies above its lines."""
    im = Image.new("RGB", (600, 600), "white")
    pen = ImageDraw.Draw(im)
    for k in range(3):
        x = 60 + 180 * k
        pen.rectangle([x, 60, x + 120, 540], outline="black", width=5)
        pen.line([x, 300, x + 120, 300], fill="black", width=5)
        pen.ellipse([x + 98, 270, x + 172, 330], fill="black")
    graph = interpret(png(im), InterpretConfig(width_mm=70))
    solid = [o.id for o in graph.objects if o.label == "solid part"]
    order = graph.order()
    place = {k: i for i, k in enumerate(order)}
    pairs = [(r.a, r.b) for r in graph.relations if r.kind == "above" and r.a in solid]
    assert solid and pairs
    assert all(place[b] < place[a] for a, b in pairs)


def test_a_ring_is_divided_by_a_straight_cut():
    ring = Point(0, 0).buffer(4).difference(Point(0, 0).buffer(2.5))
    turn = np.linspace(0, 2 * math.pi, 61)
    way = tuple((3.25 * math.cos(t), 3.25 * math.sin(t)) for t in turn)
    ways = necks.halves(ring, (Stroke(0, 0, way, (1.5,) * 61),))
    assert ways and all(len(v) >= 2 for v in ways)
    assert abs(sum(p.area for p in ways[0]) - ring.area) < 0.05
    # A crumb is never a part of its own.
    assert necks.halves(Point(0, 0).buffer(0.7), ()) == []


def test_a_short_thick_line_gets_no_second_layer():
    im = Image.new("RGB", (600, 300), "white")
    pen = ImageDraw.Draw(im)
    # One short thick line, and a thin line that ends in a solid disc.
    pen.rounded_rectangle([60, 60, 150, 76], 8, fill="black")
    pen.line([60, 200, 500, 200], fill="black", width=5)
    pen.ellipse([480, 170, 540, 230], fill="black")
    graph = interpret(png(im), InterpretConfig(width_mm=40))
    solid = [o for o in graph.objects if o.label == "solid part"]
    assert len(solid) == 1 and solid[0].polygon.centroid.x > 10


def test_a_small_mark_with_a_waist_is_filled():
    ring = [
        (0.49, 0.63), (0.73, 0.44), (0.79, 0.44), (0.97, 0.57), (1.02, 0.57),
        (1.1, 0.53), (1.2, 0.41), (1.2, 0.29), (1.03, 0.12), (1.01, 0.06),
        (1.02, 0.0), (1.2, -0.12), (1.21, -0.18), (1.14, -0.44), (1.02, -0.57),
        (0.73, -0.52), (0.49, -0.62), (0.31, -0.61), (0.05, -0.36), (0.04, -0.3),
        (0.12, -0.06), (0.0, 0.23), (0.01, 0.35), (0.21, 0.59), (0.31, 0.66),
    ]  # fmt: skip
    mark = replace(
        small_mark(Polygon(ring), 1.21),
        strokes=(Stroke(0, 1, ((0.6, 0.41), (0.62, -0.36)), (1.21, 1.21)),),
    )
    plan = object_digitizer.plan_object(mark)
    assert plan["status"] == "supported"
    assert plan["object"]["report"]["area_ratio"] >= 0.95


def test_touching_pieces_of_one_thread_never_contradict_a_finding():
    # The area covers the joining run of one line. That line touches a second one, and
    # the second one touches the area. Lines alone would all belong above the area.
    color = {"area": "red", "run": "red", "line": "red", "blue": "blue"}
    found = [Relation("above", "area", "run")]
    touching = [
        Relation("above", "run", "line", "visible", "traced edges touch"),
        Relation("above", "line", "area", "visible", "traced edges touch"),
        Relation("above", "blue", "area", "visible", "traced edges touch"),
    ]
    out = layer_order._untangled(found, touching, color)
    pairs = {(r.a, r.b) for r in [*found, *out]}
    assert len(out) == 3 and ("blue", "area") in pairs
    above = {}
    for a, b in pairs:
        above.setdefault(a, set()).add(b)
    assert not layer_order._looped(above)
    # Without a contradiction nothing is turned around.
    assert layer_order._untangled([], touching, color) == touching
    # Different threads show their order, so such a loop stays for the report.
    color["line"] = "green"
    out = layer_order._untangled(found, touching, color)
    above = {"area": {"run"}}
    for r in out:
        above.setdefault(r.a, set()).add(r.b)
    assert layer_order._looped(above)


def test_a_knot_of_short_lines_becomes_a_filled_dot():
    # A short line of 0.5 mm width that ends in a loop, hardly longer than one stitch.
    turns = [t * math.pi / 12 for t in range(25)]
    loop = [
        (round(0.2 - 0.2 * math.cos(t), 3), round(0.2 * math.sin(t), 3)) for t in turns
    ]
    knot = replace(
        small_mark(Point(0, 0).buffer(0.5), 0.5),
        kind="line_drawing",
        geometry=None,
        strokes=(
            Stroke(50, 51, ((-0.6, 0.0), (0.0, 0.0)), (0.5, 0.5)),
            Stroke(51, 51, tuple(loop), (0.5,) * 25),
        ),
        intent=Intent("double_running", alternatives=("running", "bean")),
    )
    plan = object_digitizer.plan_object(knot)
    assert [i["code"] for i in plan["issues"]] == ["line_detail_missing"]
    maker = _Builder.__new__(_Builder)
    maker.cfg, maker.objects, maker.plans = InterpretConfig(width_mm=50), [], {}
    maker.count, maker.inferred = {}, lambda ink, poly: 0.0
    (dot,) = maker.curl(knot, SimpleNamespace(name="ink-00"))
    assert dot.kind == "column" and maker.plans[dot.id][1]["status"] == "supported"
    # A drawing much larger than a dot stays a drawing.
    knot = replace(
        knot,
        strokes=tuple(replace(s, widths=(3.0,) * len(s.widths)) for s in knot.strokes),
    )
    assert maker.curl(knot, SimpleNamespace(name="ink-00")) == [knot]


def test_a_stitch_is_never_sewn_a_third_time():
    a, b, c, d = (0.0, 0.0), (1.0, 0.0), (2.0, 0.0), (0.0, 1.0)
    # There and back once is a normal double line.
    assert linework._no_third_pass([d, a, b, a, d]) == [d, a, b, a, d]
    # The stub from a to b is sewn again on the way to c and back.
    out = linework._no_third_pass([d, a, b, a, b, c, b, a, d])
    legs = [frozenset(v) for v in zip(out, out[1:])]
    assert out[0] == out[-1] == d and {a, b, c, d} == set(out)
    assert max(legs.count(v) for v in legs) == 2
