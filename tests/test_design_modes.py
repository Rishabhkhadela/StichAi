"""Three design modes, size limits and the edits behind them."""

import io
import math

import numpy as np
import pytest
from PIL import Image, ImageDraw
from shapely.geometry import LineString, Polygon, box
from shapely.ops import unary_union
from stitchai_engine import design_modes as modes
from stitchai_engine import linework, object_digitizer, size_limits
from stitchai_engine.interpret import (
    LONGEST_SATIN,
    InterpretConfig,
    _portions,
    _steady,
    interpret,
)
from stitchai_engine.layer_order import _close_seam
from stitchai_engine.object_digitizer import digitize, plan_object
from stitchai_engine.object_graph import (
    EmbroideryObject,
    Evidence,
    GraphError,
    Intent,
    ObjectGraph,
    Relation,
    Stroke,
    apply_edits,
    polygon_record,
)

NAVY, GOLD = (24, 40, 110), (200, 150, 40)


def picture(draw, size=(400, 300)):
    """Draw four times larger and average, as a real picture is."""
    im = Image.new("RGB", (size[0] * 4, size[1] * 4), "white")
    pen = ImageDraw.Draw(im)
    draw(lambda shape, points, **k: getattr(pen, shape)([4 * v for v in points], **k))
    out = io.BytesIO()
    im.resize(size, Image.Resampling.LANCZOS).save(out, "PNG")
    return out.getvalue()


def dotted(draw):
    draw("rectangle", (20, 20, 380, 200), fill=NAVY)
    for x in (60, 200, 340):
        draw("ellipse", (x - 3, 247, x + 3, 253), fill=NAVY)


@pytest.fixture(scope="module")
def base():
    raw = picture(dotted)
    graph = interpret(raw, InterpretConfig(width_mm=40))
    return raw, modes.candidate("fidelity", raw, graph)


def test_a_mark_below_stitch_size_is_explained_with_a_width_that_works(base):
    raw, found = base
    marks = [r for r in found.limits["features"] if r["feature"] == "mark"]
    assert len(marks) == 3
    for row in marks:
        assert row["cause"] == "thread_limit"
        assert row["enlarging_is_enough"] and not row["manual_revision"]
        # Local width and length, not the diagonal of a bounding box.
        assert max(row["size_mm"]) < 0.8
        assert row["objects"] and row["message"] and row["advice"]
    need = max(r["minimum_design_width_mm"] for r in marks)
    larger = interpret(raw, InterpretConfig(width_mm=1.03 * need))
    assert not [o for o in larger.active if o.kind == "mark"]
    assert digitize(larger)[0]["status"] == "supported"
    smaller = interpret(raw, InterpretConfig(width_mm=0.8 * need))
    assert [o for o in smaller.active if o.kind == "mark"]


def test_optimized_keeps_the_size_and_the_original_revision(base):
    raw, found = base
    before = found.graph.sha256
    better = modes.optimized(raw, found)
    assert found.graph.sha256 == before and found.graph.revision == 1
    assert better.graph.width_mm == found.graph.width_mm
    assert better.graph.revision == 2
    assert better.graph.parent_sha256 == before
    assert not [o for o in better.graph.active if o.kind == "mark"]
    assert better.document["status"] == "supported"
    only = [p for p in better.proposals if not p.get("separate")]
    assert [p["key"] for p in only] == ["grow_marks"]
    assert all(p["title"] and p["reason"] and p["visible_change"] for p in only)
    # The same proposal on its own gives the same design, so it can be reviewed alone.
    alone = modes.reviewed(raw, found.graph, [only[0]["edits"]])
    assert alone.graph.sha256 == better.graph.sha256


def test_a_speck_is_never_drawn_larger_on_its_own():
    """Its true shape is unknown. Leaving it out stays the owner's decision."""

    def draw(pen):
        pen("rectangle", (20, 20, 380, 200), fill=NAVY)
        pen("rectangle", (100, 250, 100.75, 253), fill=NAVY)
        pen("ellipse", (297, 247, 303, 253), fill=NAVY)

    raw = picture(draw)
    graph = interpret(raw, InterpretConfig(width_mm=40))
    found = modes.candidate("fidelity", raw, graph)
    better = modes.optimized(raw, found)
    offered = {p["key"]: p for p in better.proposals}
    assert set(offered) == {"grow_marks", "leave_out_specks"}
    assert offered["leave_out_specks"]["separate"]
    assert [e["op"] for e in offered["leave_out_specks"]["edits"]] == ["exclude"]
    # Optimizing on its own leaves the speck open, and the design stays in review.
    assert len([o for o in better.graph.active if o.kind == "mark"]) == 1
    assert better.document["status"] != "supported"
    done = modes.reviewed(raw, better.graph, [offered["leave_out_specks"]["edits"]])
    assert done.document["status"] == "supported"
    notes = modes.review(done.graph, done.document, done.audit, done.limits, [])
    assert {c["op"] for c in notes["changes"]} == {"grow_mark", "exclude"}


def test_summary_reads_the_finished_stitches(base):
    _, found = base
    row = modes.summary(found, seconds=1.0, peak_mb=2.0)
    ops = [c["op"] for c in found.document["commands"]]
    assert row["stitches"] == ops.count("STITCH")
    assert row["cuts"] == ops.count("TRIM")
    assert row["marks_not_sewn"] == 3
    assert row["stitch_mm"]["shortest"] >= 0.5 - 1e-6


def test_fields_come_with_a_source_and_allow_a_turn():
    a = {f["machine"]: f for f in modes.fitting(193.1, 231.5)}
    assert a["Brother PR1050X"]["fits"] and a["Brother PR1050X"]["turned_90_degrees"]
    assert a["Melco SUMMIT"]["fits"] and not a["Melco SUMMIT"]["turned_90_degrees"]
    b = {f["machine"]: f for f in modes.fitting(212.5, 221.7)}
    assert not b["Brother PR1050X"]["fits"] and b["Melco SUMMIT"]["fits"]
    assert all(f["source"] for f in b.values())


def thing(key, kind, polygon=None, strokes=(), technique="none", color="ink-00"):
    return EmbroideryObject(
        key,
        key,
        kind,
        color,
        None if polygon is None else polygon_record(polygon),
        strokes,
        Evidence(1.0),
        Intent(technique),
        review="needs_confirmation" if kind == "mark" else "automatic",
    )


def small_graph(*objects, relations=()):
    return ObjectGraph(
        "test",
        40.0,
        30.0,
        {},
        {"ink-00": [10, 20, 90], "ink-01": [200, 60, 20]},
        tuple(objects),
        tuple(relations),
        metrics={"mm_per_source_pixel": 0.1},
    )


@pytest.mark.parametrize("turn", [0, 17, 45, 71])
def test_a_grown_mark_is_always_sewable(turn):
    a = math.radians(turn)
    c, s = math.cos(a), math.sin(a)
    mark = Polygon(
        [
            (x * c - y * s, x * s + y * c)
            for x, y in box(-0.2, -0.15, 0.2, 0.15).exterior.coords
        ]
    )
    ground = thing(
        "ground",
        "fill",
        box(-8, -8, 8, 8),
        technique="directional_fill",
        color="ink-01",
    )
    graph = small_graph(ground, thing("dot", "mark", mark))
    done = apply_edits(graph, [dict(op="grow_mark", object="dot")])
    o = done.get("dot")
    assert o.kind == "line_drawing" and o.review == "confirmed"
    assert plan_object(o)["status"] == "supported"
    # It was visible in front of the area, so it stays in front.
    assert ("dot", "ground") in {(r.a, r.b) for r in done.relations}
    with pytest.raises(GraphError):
        apply_edits(done, [dict(op="grow_mark", object="dot")])


def test_a_larger_opening_may_not_divide_or_remove_an_object():
    plate = thing("plate", "fill", box(0, 0, 10, 4), technique="directional_fill")
    graph = small_graph(plate)
    ring = [[4, 1], [6, 1], [6, 3], [4, 3]]
    done = apply_edits(graph, [dict(op="widen_opening", object="plate", outline=ring)])
    assert len(done.get("plate").polygon.interiors) == 1
    assert done.get("plate").polygon.area == pytest.approx(36)
    for bad in (
        [[4, -1], [6, -1], [6, 5], [4, 5]],
        [[4, 1], [6, 3], [6, 1], [4, 3]],
        [[4, 1], [6, 1]],
        [[4, 1], [6, 1], [float("nan"), 3]],
        "outline",
    ):
        with pytest.raises(GraphError):
            apply_edits(graph, [dict(op="widen_opening", object="plate", outline=bad)])


def test_engine_faults_and_physical_limits_are_not_mixed_up():
    # 0.2 mm wide: no thread fits at this size, but twice the size solves it.
    thin = Polygon([(0, 0), (4, 0), (4, 0.2), (0, 0.2)])
    f = size_limits.smallest_scale(thing("a", "mark", thin))
    assert 1.0 < f < 1.3
    assert size_limits.smallest_scale(thing("b", "mark", box(0, 0, 3, 2))) == 1.0
    assert size_limits.smallest_scale(thing("c", "mark", box(0, 0, 0.02, 0.02))) is None


def test_an_enlarged_drawing_keeps_its_lines_and_sews_them_as_satin():
    """The same picture must show the same things at every size."""

    def draw(pen):
        pen("rectangle", (15, 15, 90, 135), fill=(210, 30, 60))
        pen("rectangle", (110, 15, 185, 135), fill=(30, 130, 60))
        for v in (15, 135):
            pen("line", (15, v, 185, v), fill="black", width=16)
        for v in (15, 90, 110, 185):
            pen("line", (v, 15, v, 135), fill="black", width=16)
        pen("line", (90, 75, 110, 75), fill="black", width=16)

    # Grain makes this a printed picture instead of flat art.
    im = Image.open(io.BytesIO(picture(draw, size=(200, 150))))
    grain = np.random.default_rng(3).normal(0, 12, (*im.size[::-1], 1))
    im = Image.fromarray(np.clip(np.asarray(im) + grain, 0, 255).astype(np.uint8))
    out = io.BytesIO()
    im.save(out, "PNG")
    small = interpret(out.getvalue(), InterpretConfig(width_mm=40))
    large = interpret(out.getvalue(), InterpretConfig(width_mm=130))
    assert "picture_line_mm" not in small.metrics
    assert large.metrics["picture_line_mm"] > InterpretConfig.line_width
    black = min(large.colors, key=lambda k: sum(large.colors[k]))
    wide = [o for o in large.active if o.color == black]
    assert wide and {o.intent.technique for o in wide} == {"satin"}
    assert {o.intent.technique for o in small.active if o.color == black} == {
        "double_running"
    }
    document, _ = digitize(large)
    assert document["status"] == "supported"
    # Every wide line is sewn as satin at the first try, not as a makeshift fill.
    plans = {p["object"]["id"]: p for p in document["plans"]}
    assert {plans[o.id]["strategy"] for o in wide} == {"satin"}


@pytest.mark.parametrize("gap", [0.05, 0.2, 0.28])
def test_a_tuck_never_floats_beside_its_line(gap):
    """Edges of touching colors can be traced a hair apart. Thread is wider."""
    line = box(0, 0, 60, 2.2)
    cover = box(5, 2.2 + gap, 55, 20)
    tuck = line.buffer(0.45, quad_segs=4).intersection(cover.buffer(0.15))
    merged = unary_union([line, tuck.buffer(0.02)]).buffer(0.02).buffer(-0.02)
    done = _close_seam(line, merged, cover)
    assert done.geom_type == "Polygon" and not done.interiors
    # A cross section through the line is one piece again, edge to edge.
    section = done.intersection(LineString([(30, -1), (30, 5)]))
    assert section.geom_type == "LineString" and section.length > 2.2 + gap
    # Nothing was added away from the seam.
    assert done.difference(line.buffer(0.45 + 0.03)).area < 1e-6


def test_an_open_space_wider_than_a_seam_stays_open():
    line, cover = box(0, 0, 60, 2.2), box(5, 2.6, 55, 20)
    assert _close_seam(line, line, cover).equals(line)


def test_grain_does_not_change_the_width_of_a_drawn_line():
    x = np.linspace(0, 60, 301)
    grain = np.random.default_rng(1).normal(0, 0.25, len(x))
    points = tuple((float(v), 0.0) for v in x)
    even = _steady(
        Stroke(0, 1, points, tuple(np.maximum(0.5, 2 + grain).tolist())), 6.0
    )
    assert np.ptp(even[20:-20]) < 0.25 and abs(np.median(even) - 2) < 0.05
    # A line that really tapers still does.
    taper = tuple((1 + x / 60).tolist())
    assert _steady(Stroke(0, 1, points, taper), 6.0) == pytest.approx(taper)


def network(n):
    """A square net of lines with n by n fields of 20 mm."""
    out = []
    for i in range(n + 1):
        for j in range(n + 1):
            for a, b in ((i + 1, j), (i, j + 1)):
                if a <= n and b <= n:
                    p, q = (20 * i, 20 * j), (20 * a, 20 * b)
                    points = tuple(
                        tuple(float(u + f * (v - u)) for u, v in zip(p, q))
                        for f in np.linspace(0, 1, 9)
                    )
                    out.append(
                        Stroke(i * (n + 1) + j, a * (n + 1) + b, points, (1.9,) * 9)
                    )
    return tuple(out)


@pytest.mark.parametrize("n", [1, 3, 6])
def test_a_large_line_network_is_divided_without_loss(n):
    strokes = network(n)
    parts = _portions(strokes, LONGEST_SATIN)
    assert sorted(k for p in parts for k in p) == list(range(len(strokes)))
    for part in parts:
        assert 20 * len(part) <= LONGEST_SATIN + 20
        joined = LineString()
        for k in part:
            joined = joined.union(LineString(strokes[k].points))
        # Every part hangs together, so it needs no jump inside.
        assert joined.buffer(0.01).geom_type == "Polygon"
    if n == 1:
        assert len(parts) == 1


def test_no_thread_is_merged_without_a_decision():
    def draw(pen):
        pen("rectangle", (20, 20, 180, 280), fill=(95, 29, 89))
        pen("rectangle", (220, 20, 380, 280), fill=(85, 43, 108))

    raw = picture(draw)
    graph = interpret(raw, InterpretConfig(width_mm=40))
    found = modes.candidate("fidelity", raw, graph)
    better = modes.optimized(raw, found)
    assert len({o.color for o in better.graph.active}) == 2
    merges = [p for p in better.proposals if p.get("separate")]
    assert len(merges) == 1 and merges[0]["key"].startswith("merge_")
    merged = modes.reviewed(raw, found.graph, [merges[0]["edits"]])
    assert len({o.color for o in merged.graph.active}) == 1


def test_a_relation_is_not_added_twice():
    lower = thing("low", "fill", box(-5, -5, 5, 5), technique="directional_fill")
    dot = thing("dot", "mark", box(-0.2, -0.1, 0.2, 0.1))
    graph = small_graph(
        lower, dot, relations=[Relation("above", "dot", "low", "visible", "seen")]
    )
    done = apply_edits(graph, [dict(op="grow_mark", object="dot")])
    assert len(done.relations) == 1
    assert linework.visible(done.get("dot")).length > 0


def test_a_large_design_is_not_planned_again_without_a_chance(monkeypatch):
    """Per axis, a cut carries three jumps in the usual profiles and six at most."""
    at = dict(a=0, b=30, c=130, d=290)
    objects = {k: thing(k, "fill", box(x, 0, x + 5, 5)) for k, x in at.items()}
    moves = [["a", "b", 40.0], ["b", "c", 99.0], ["c", "d", 160.0], ["a", "b", 30.0]]
    monkeypatch.setattr(object_digitizer, "FEW", 3)
    # a to b can come below three jumps and b to c below six. c to d never can.
    assert object_digitizer._worth_rejoining(moves, objects) == ["a", "b"]
    assert object_digitizer._worth_rejoining(moves[2:], objects) == []
    # A small design tries every end, because that is quick.
    monkeypatch.setattr(object_digitizer, "FEW", 40)
    assert object_digitizer._worth_rejoining(moves, objects) == ["a", "b", "c", "d"]


def test_edits_that_fit_are_applied_like_one_after_another(monkeypatch):
    """One edit that fails must not take others with it, and a full set is divided."""
    graph = small_graph(
        *(thing(f"fill-{n:03d}", "fill", box(3 * n, 0, 3 * n + 2, 2)) for n in range(9))
    )
    names = [f"fill-{n:03d}" for n in (0, 1, 77, 2, 3, 88, 4, 5, 6)]
    edits = [dict(op="confirm", object=k) for k in names]
    edits = [e if n != 4 else dict(op="nothing") for n, e in enumerate(edits)]
    details = [dict(at_mm=[0, 0], to_mm=1, edits=[n]) for n in range(len(edits))]
    proposal = dict(key="test", edits=edits, details=details)
    one, wanted = graph, []
    for n, e in enumerate(edits):
        try:
            one = apply_edits(one, [e])
        except GraphError:
            continue
        wanted.append(n)
    assert wanted == [0, 1, 3, 6, 7, 8]
    kept, changed = modes._applied(graph, proposal)
    assert kept["edits"] == [edits[n] for n in wanted]
    assert [d["edits"] for d in kept["details"]] == [[n] for n in range(6)]
    assert changed.objects == one.objects and changed.revision == graph.revision + 1
    assert changed.parent_sha256 == graph.sha256
    # A real revision holds a limited number of edits. The rest goes into a second one.
    monkeypatch.setattr(modes, "MOST_EDITS", 4)
    again, parts = modes._applied(graph, proposal)
    assert again == kept and parts.objects == one.objects
    assert parts.revision == graph.revision + 2


def test_a_change_beside_a_lost_mark_is_taken_back():
    ring = [[0, 0], [8, 0], [8, 1], [0, 1]]
    proposal = dict(
        key="test",
        edits=[
            dict(op="widen_opening", object="fill-001", outline=ring),
            dict(op="grow_mark", object="mark-001"),
            dict(op="grow_mark", object="mark-002"),
        ],
        details=[
            dict(at_mm=[4, 0.5], to_mm=1.0, edits=[0]),
            dict(at_mm=[4, 9], to_mm=[0.9, 0.4], edits=[1]),
            dict(at_mm=[20, 9], to_mm=[0.9, 0.4], edits=[2]),
        ],
    )
    # The end of a long opening is far from its middle, and still beside the mark.
    left = modes._beside(proposal, [[8.5, 0.5]])
    assert [e["object"] for e in left["edits"]] == ["mark-001", "mark-002"]
    assert [d["edits"] for d in left["details"]] == [[0], [1]]
    left = modes._beside(proposal, [[4, 8]])
    assert [e["object"] for e in left["edits"]] == ["fill-001", "mark-002"]
    before = dict(lost_marks=[dict(at_mm=[1, 1])])
    after = dict(lost_marks=[dict(at_mm=[1, 1]), dict(at_mm=[2, 2])])
    assert modes._newly_lost(before, after) == [[2, 2]]


def test_a_grown_mark_never_takes_away_the_order_of_the_threads():
    """Two marks that cross the order of two threads once blocked a whole design."""
    graph = small_graph(
        thing("blue", "fill", box(-9, -4, -1, 4), technique="directional_fill"),
        thing(
            "red",
            "fill",
            box(1, -4, 9, 4),
            technique="directional_fill",
            color="ink-01",
        ),
        thing("dot-1", "mark", box(-5.2, -0.15, -4.8, 0.15), color="ink-01"),
        thing("dot-2", "mark", box(4.8, -0.15, 5.2, 0.15)),
    )
    edits = [dict(op="grow_mark", object=k) for k in ("dot-1", "dot-2")]
    details = [dict(at_mm=[0, 0], to_mm=1, edits=[n]) for n in range(2)]
    both = apply_edits(graph, edits)
    assert not modes._threads_have_an_order(both)
    kept, changed = modes._applied(graph, dict(edits=edits, details=details))
    assert [e["object"] for e in kept["edits"]] == ["dot-1"]
    assert changed.get("dot-2").kind == "mark"
    assert modes._threads_have_an_order(changed)
