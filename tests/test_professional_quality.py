"""Curved rows, extra thread visits, size advice, mark meaning and disputed places."""

import io
import math
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image, ImageDraw
from shapely.geometry import LineString, Polygon, box, shape
from stitchai_engine import (
    curved_fill,
    design_modes,
    machine_visits,
    mark_meaning,
    size_advice,
    stitch_direction,
    thread_colors,
)
from stitchai_engine.controller import PROFILES, compile_controller
from stitchai_engine.interpret import _Builder
from stitchai_engine.machine_export import Profile
from stitchai_engine.object_digitizer import (
    digitize,
    plan_object,
)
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
from stitchai_engine.source_audit import scene

J5 = "brother-pr1050x-j5"


def fill(name, polygon, color="red", **intent):
    return EmbroideryObject(
        name,
        "filled shape",
        "fill",
        color,
        polygon_record(polygon),
        (),
        Evidence(round(polygon.area, 3), basis="test"),
        Intent("directional_fill", **intent),
    )


def design(objects, colors, relations=(), size=(200, 200), **metrics):
    return ObjectGraph(
        "test",
        *size,
        dict(sha256=None),
        colors,
        tuple(objects),
        tuple(relations),
        metrics=metrics,
    )


def bow(radius=26.0, wide=7.0, turn=2.0):
    """A band bent like a tail feather."""
    a = np.linspace(-turn / 2, turn / 2, 60)
    ring = LineString([(radius * math.sin(t), radius * math.cos(t)) for t in a])
    return ring.buffer(wide / 2, cap_style="flat", quad_segs=16)


# --- rows that follow a shape ---------------------------------------------------


def test_rows_of_a_bent_band_can_follow_it():
    o = fill("tail", bow())
    row = stitch_direction.compare(o)
    assert row["better"] == "curved", row["why"]
    assert row["curved"]["degrees_off_the_shape"] < (
        row["straight"]["degrees_off_the_shape"] - 6
    )
    assert row["curved"]["coverage"] >= 0.95
    sewn = plan_object(
        replace(o, intent=replace(o.intent, guide=tuple(map(tuple, row["guide"]))))
    )
    assert sewn["status"] == "supported" and not sewn["issues"]
    path = [
        (p["x_mm"], p["y_mm"])
        for p in sewn["layers"][0]["paths"][0]["needle_positions"]
    ]
    legs = [math.dist(a, b) for a, b in zip(path, path[1:])]
    assert min(legs) >= 0.5 - 1e-6 and max(legs) <= 12.1
    # No stitch may leave its shape, however the row bends.
    room = o.polygon.buffer(0.08)
    assert all(room.covers(LineString(p)) for p in zip(path, path[1:]))


@pytest.mark.parametrize("form", [box(-10, -10, 10, 10), box(-25, -4, 25, 4)])
def test_a_shape_without_a_bend_keeps_straight_rows(form):
    row = stitch_direction.compare(fill("plain", form))
    assert row["better"] != "curved" and row["why"]


def test_a_guide_that_bends_too_much_is_refused():
    o = fill("tight", bow(radius=5.0, wide=9.0))
    with pytest.raises(curved_fill.NoGuide):
        curved_fill.Frame(o.polygon, curved_fill.Guide(((-5, 0), (0, 5), (5, 0))), 0.36)
    # The plan then uses straight rows and says so.
    bent = replace(
        o, intent=replace(o.intent, guide=((-5.0, 0.0), (0.0, 5.0), (5.0, 0.0)))
    )
    plan = plan_object(bent)
    if not plan["object"].get("rows_follow_a_guide"):
        assert "guide_not_sewn" in {i["code"] for i in plan["issues"]}
        assert plan["status"] == "review"


def test_a_guide_is_an_edit_of_the_design():
    graph = design([fill("tail", bow())], dict(red=[200, 0, 0]))
    guide = stitch_direction.compare(graph.objects[0])["guide"]
    turned = apply_edits(graph, [dict(op="set_guide", object="tail", points=guide)])
    assert turned.get("tail").intent.guide and turned.revision == 2
    # Old files know nothing of a guide and keep their hash.
    assert "guide" not in str(graph.to_dict())
    again = ObjectGraph.from_dict(turned.to_dict())
    assert again.sha256 == turned.sha256
    square = apply_edits(
        turned,
        [dict(op="set_technique", object="tail", technique="directional_fill")],
    )
    assert not square.get("tail").intent.guide


# --- another visit of a thread --------------------------------------------------


def spots(*places, wide=4.0):
    return [
        fill(f"{color}-{n}", box(x - wide, y - wide, x + wide, y + wide), color)
        for n, (color, x, y) in enumerate(places)
    ]


@pytest.fixture(scope="module")
def far():
    """Red lies in two corners. Blue lies between them."""
    objects = spots(
        ("red", -40, -40), ("red", -28, -40), ("red", 40, 40), ("blue", 0, 0)
    )
    graph = design(objects, dict(red=[200, 0, 0], blue=[0, 0, 200]))
    document, _ = digitize(graph)
    assert document["status"] == "supported"
    return graph, document


def test_a_long_move_is_named_and_solved_with_one_more_stop(far):
    graph, document = far
    moves = machine_visits.long_moves(document, J5)
    assert moves and max(m["mm"] for m in moves) > 36.3
    edits, now, sewn, facts = machine_visits.visits(graph, document, J5)
    assert not machine_visits.long_moves(sewn, J5)
    assert facts["added_stops"] >= 1 and facts["cuts"] == facts["cuts_before"]
    assert {e["op"] for e in edits} == {"split_thread"}
    # Every object is still sewn, with the same spool.
    assert {p["object"]["id"] for p in sewn["plans"]} == {o.id for o in graph.objects}
    for o in graph.objects:
        assert now.colors[now.get(o.id).color] == graph.colors[o.color]
    # The saved edits alone give the same stitches again.
    again, _ = digitize(apply_edits(graph, edits))
    assert again["commands"] == sewn["commands"]


@pytest.mark.parametrize(
    "places",
    [
        # Far from the middle of the hoop: the first move reads like a cut.
        (("red", 56, 0),),
        # Only the change of the thread lies in a long move.
        (("red", -24, 0), ("blue", 24, 0)),
        (("red", -40, -40), ("red", 40, 40), ("blue", 0, 0)),
        (("red", -10, 0), ("red", 10, 0)),
    ],
)
def test_the_named_moves_are_those_that_the_export_refuses(places):
    colors = dict(red=[200, 0, 0], blue=[0, 0, 200])
    colors = {c: colors[c] for c, *_ in places}
    document, _ = digitize(design(spots(*places), colors))
    hoop = Profile(width=360, height=360)
    for profile in PROFILES:
        try:
            compile_controller(document, profile, hoop)
            refused = False
        except ValueError as error:
            refused = str(error)
        assert bool(machine_visits.long_moves(document, profile)) == bool(refused), (
            profile,
            refused,
        )


def test_nothing_is_offered_when_every_move_is_short():
    graph = design(spots(("red", -10, 0), ("red", 10, 0)), dict(red=[200, 0, 0]))
    document, _ = digitize(graph)
    assert machine_visits.visits(graph, document, J5) is None
    assert machine_visits.offer(graph, document) is None


def test_another_visit_never_breaks_a_layer(far):
    graph, _ = far
    above = replace(graph, relations=(Relation("above", "blue-3", "red-2", "user"),))
    document, _ = digitize(above)
    found = machine_visits.visits(above, document, J5)
    if found:
        order = []
        for c in found[2]["commands"]:
            if c["op"] == "STITCH" and c["region"] not in order:
                order.append(c["region"])
        assert order.index("region-red-2") < order.index("region-blue-3")


@pytest.mark.parametrize(
    "change",
    [
        dict(objects=[]),
        dict(objects=["red-0", "red-1", "red-2"]),
        dict(objects=["blue-3"]),
        dict(order=["red", "blue"]),
        dict(order=["red", "blue", "red-visit-2", "red"]),
        dict(color="green"),
    ],
)
def test_a_wrong_visit_is_refused(far, change):
    edit = dict(
        op="split_thread",
        color="red",
        objects=["red-2"],
        order=["red", "blue", "red-visit-2"],
    )
    graph = apply_edits(far[0], [edit])
    assert graph.get("red-2").color == "red-visit-2"
    with pytest.raises(GraphError):
        apply_edits(far[0], [dict(edit, **change)])


def test_first_plans_are_handed_out_before_the_order_changes_them():
    objects = spots(("red", -20, 0), ("red", 0, 9), ("red", 20, 0))
    graph, first = design(objects, dict(red=[200, 0, 0])), {}
    document, _ = digitize(graph, first=first)
    assert set(first) == {o.id for o in objects}
    for o in objects:
        assert first[o.id]["layers"] == plan_object(o)["layers"]
    entered = [p for p in document["plans"] if p["object"].get("entry_travel_stitches")]
    assert entered and all(
        not first[p["object"]["id"]]["object"].get("entry_travel_stitches")
        for p in entered
    )


# --- two colors on one thread ---------------------------------------------------


def seen(objects, tones, size=(60, 40), mm=0.2):
    """A picture on white cloth with every object in its own color."""
    w, h = round(size[0] / mm), round(size[1] / mm)
    im = Image.new("RGB", (w, h), "white")
    pen = ImageDraw.Draw(im)

    def pixel(x, y):
        return (x + size[0] / 2) / mm, (size[1] / 2 - y) / mm

    for o, tone in zip(objects, tones):
        ring = [pixel(*p) for p in o.polygon.exterior.coords]
        pen.polygon(ring, fill=tone)
    rgb = np.asarray(im)
    return SimpleNamespace(rgb=rgb, mm=mm, k=1, unit=mm, pixel=pixel)


def test_a_teal_band_beside_black_ones_is_offered_a_thread():
    objects = spots(
        ("dark", -20, 0), ("dark", -8, 0), ("dark", 8, 0), ("dark", 20, 0), wide=4.5
    )
    graph = design(
        objects, dict(dark=[49, 55, 51]), size=(60, 40), color_order=["dark"]
    )
    teal, black = (52, 70, 68), (49, 46, 41)
    v = seen(objects, [teal, teal, black, black])
    (row,) = thread_colors.separate(None, graph, seen=v)
    assert set(row["objects"]) in ({"dark-0", "dark-1"}, {"dark-2", "dark-3"})
    edit = {k: row[k] for k in ("color", "objects", "rgb", "kept_rgb")}
    done = apply_edits(graph, [dict(op="separate_thread", **edit)])
    assert len({o.color for o in done.objects}) == 2
    assert done.metrics["color_order"] == ["dark", "dark-tone-2"]
    assert (
        max(
            abs(a - b)
            for o, t in zip(done.objects, (teal, teal, black, black))
            for a, b in zip(done.colors[o.color], t)
        )
        <= 2
    )


def test_light_and_shadow_are_not_two_threads():
    objects = spots(*[("dark", x, 0) for x in range(-24, 25, 8)], wide=3.6)
    graph = design(objects, dict(dark=[60, 70, 68]), size=(60, 40))
    shades = [(44 + 5 * n, 60 + 5 * n, 58 + 4 * n) for n in range(len(objects))]
    assert not thread_colors.separate(None, graph, seen=seen(objects, shades))


# --- what a small mark is, and which size shows it ------------------------------


def facts(**change):
    row = dict(
        pixels=20, grain=4.0, like_it=0, busy=0.0, clear=9.0, contrast=120.0, doubt=None,
        goes_on=False, hue=2.0, thread_share=0.4, to_same_thread_mm=3.0,
        lengthy=1.2, size_mm=[0.4, 0.3],
    )  # fmt: skip
    return row | change


@pytest.mark.parametrize(
    "change, meaning",
    [
        (dict(), "decoration"),
        (dict(pixels=2), "noise"),
        # On perfectly even ground nothing appears by chance.
        (dict(pixels=2, grain=0.0), "uncertain"),
        (dict(pixels=2, grain=0.0, contrast=40.0), "noise"),
        (dict(pixels=2, like_it=9), "decoration"),
        (dict(contrast=20.0), "grain"),
        (dict(clear=1.0), "grain"),
        (dict(busy=0.9), "noise"),
        (dict(hue=40.0, thread_share=0.02), "accent"),
        (dict(goes_on=True), "stroke"),
        (dict(contrast=50.0), "uncertain"),
        (dict(doubt="weak"), "grain"),
        (dict(doubt="weak", goes_on=True), "uncertain"),
    ],
)
def test_a_mark_is_named_from_what_the_picture_shows(change, meaning):
    name, why = mark_meaning.judge(facts(**change))
    assert name == meaning and why


def test_uncertain_marks_are_offered_and_never_dropped():
    mark = EmbroideryObject(
        "mark-001",
        "mark below stitch size",
        "mark",
        "red",
        None,
        (Stroke(0, 1, ((0.0, 0.0), (0.3, 0.0)), (0.3, 0.3)),),
        Evidence(0.09, basis="test"),
        Intent("none"),
        review="needs_confirmation",
    )
    graph = design([fill("a", box(5, 5, 15, 15)), mark], dict(red=[200, 0, 0]))
    row = dict(
        meaning="uncertain", meaning_text="uncertain artwork", why="-", meant=False
    )
    (offer,) = design_modes._marks(graph, {"mark-001": row})
    assert offer["key"] == "grow_marks"
    (offer,) = design_modes._marks(graph, {"mark-001": row | dict(meaning="grain")})
    assert offer["key"] == "leave_out_noise" and offer["separate"]


def test_the_smallest_size_of_a_detail_follows_from_thread_and_stitch():
    line = box(0, 0, 2.0, 0.4)
    f = size_advice.needs(line)
    assert 0.3 < f < 0.6
    assert size_advice.needs(box(0, 0, 0.5, 0.2)) == pytest.approx(4 * f, rel=0.02) or (
        size_advice.needs(box(0, 0, 0.5, 0.2)) > 1
    )


def test_size_advice_names_a_width_inside_the_hoop():
    image = Image.new("RGB", (400, 300), "white")
    pen = ImageDraw.Draw(image)
    pen.rectangle((20, 20, 380, 200), fill=(24, 40, 110))
    for x in range(40, 380, 40):
        pen.ellipse((x - 2, 248, x + 2, 252), fill=(24, 40, 110))
    out = io.BytesIO()
    image.save(out, "PNG")
    raw = out.getvalue()
    from stitchai_engine.interpret import InterpretConfig, interpret

    graph = interpret(raw, InterpretConfig(width_mm=40))
    document, _ = digitize(graph)
    found = size_advice.advise(raw, graph, document, sizes=(25, 40, 50, 75, 100))
    by = {r["width_mm"]: r for r in found["sizes"]}
    assert not by[40]["estimated"] and by[75]["estimated"]
    assert by[40]["details_share"] < by[100]["details_share"] == 1
    assert by[100]["stitches"] > by[50]["stitches"]
    assert 50 <= found["minimum_width_mm"] <= found["advised_width_mm"] <= 100
    # The advice holds for a real conversion at that width.
    larger = interpret(raw, InterpretConfig(width_mm=found["advised_width_mm"]))
    assert not [o for o in larger.active if o.kind == "mark"]
    small = size_advice.advise(raw, graph, document, hoop=(45, 45), sizes=(25, 40, 75))
    assert not {r["width_mm"]: r for r in small["sizes"]}[75]["fits_selected_hoop"]
    assert (small["advised_width_mm"] or 0) <= 45
    # Converted, estimated and impossible sizes are never mixed up.
    kinds = {r["width_mm"]: r["class"] for r in small["sizes"]}
    assert kinds == {25: "estimated", 40: "converted", 75: "unsupported"}


def test_a_size_with_too_many_shapes_is_never_advised(monkeypatch):
    image = Image.new("RGB", (400, 400), "white")
    pen = ImageDraw.Draw(image)
    pen.rectangle((20, 20, 380, 90), fill=(24, 40, 110))
    for n in range(48):
        x, y = 40 + 40 * (n % 8), 130 + 40 * (n // 8)
        pen.rectangle((x, y, x + 3, y + 3), fill=(24, 40, 110))
    out = io.BytesIO()
    image.save(out, "PNG")
    raw = out.getvalue()
    from stitchai_engine.interpret import InterpretConfig, TooManyShapes, interpret

    monkeypatch.setattr(size_advice, "SHAPES", 30)
    graph = interpret(raw, InterpretConfig(width_mm=40, max_objects=30))
    document, _ = digitize(graph)
    found = size_advice.advise(raw, graph, document, sizes=(40, 100))
    first, large = found["sizes"]
    assert first["class"] == "converted" and large["class"] == "simplify"
    assert "one design holds 30" in large["reasons"][0]
    assert (found["advised_width_mm"] or 0) < 100 and found["largest_width_mm"] == 40
    with pytest.raises(TooManyShapes):
        interpret(raw, InterpretConfig(width_mm=100, max_objects=30))
    with pytest.raises(GraphError):
        size_advice.advise(raw, graph, document, hoop=(0, 10))


# --- the object limit -----------------------------------------------------------


def test_the_smallest_dots_give_way_to_larger_shapes():
    from stitchai_engine.interpret import InterpretConfig

    b = _Builder.__new__(_Builder)
    b.cfg = InterpretConfig(width_mm=100, max_objects=5)
    b.marks, b.seeds = 0, 4
    b.objects = [
        EmbroideryObject(
            f"dot-{n}",
            "small dot",
            "line_drawing",
            "red",
            None,
            (Stroke(0, 1, ((0.0, n), (0.5, n)), (0.4, 0.4)),),
            Evidence(0.1 + n / 100, basis="test"),
            Intent("bean"),
        )
        for n in range(4)
    ] + [fill(f"f{n}", box(9 * n, 9, 9 * n + 5, 14)) for n in range(3)]
    b.within_limit()
    assert [o.kind for o in b.objects[:4]] == [
        "mark",
        "mark",
        "line_drawing",
        "line_drawing",
    ]
    # Nothing disappears: the dots are listed for a decision.
    assert len(b.objects) == 7 and b.objects[0].review == "needs_confirmation"
    b.cfg = replace(b.cfg, max_objects=2)
    with pytest.raises(ValueError, match="more than 2 objects"):
        b.within_limit()


def test_the_outline_of_a_place_is_checked():
    graph = design([fill("a", box(-5, -5, 5, 5))], dict(red=[200, 0, 0]))
    ring = [[-6, -6], [6, -6], [6, 6], [-6, 6]]
    edit = dict(op="decide_region", outline=ring, decision="cloth", objects=["a"])
    assert apply_edits(graph, [edit]).get("a").review == "excluded"
    kept = apply_edits(graph, [dict(edit, decision="artwork")])
    assert kept.get("a").review != "excluded"
    for wrong in (
        dict(decision="maybe"),
        dict(outline=ring[:2]),
        dict(outline=[[-6, -6], [6, 6], [6, -6], [-6, 6]]),
        dict(objects=["b"]),
    ):
        with pytest.raises(GraphError):
            apply_edits(graph, [edit | wrong])


def test_the_polygon_of_a_plan_is_its_object():
    # Guards the helper above: plans keep the outline that was asked for.
    o = fill("tail", bow())
    assert (
        shape(plan_object(o)["original"]).symmetric_difference(Polygon(o.polygon)).area
        < 0.05
    )


# --- parts that a person adds ---------------------------------------------------


def patch():
    """A red square with a blue one below it."""
    return design(
        [fill("red", box(-10, 0, 10, 20)), fill("blue", box(-10, -20, 10, 0), "blue")],
        dict(red=[200, 30, 30], blue=[30, 30, 200], black=[20, 20, 20]),
        color_order=["blue", "red"],
    )


def dot(x, y, r):
    return [
        [round(q, 3) for q in p]
        for p in LineString([(x, y), (x, y + 1e-6)]).buffer(r).exterior.coords[:-1]
    ]


def test_added_dots_are_sewn_on_top_and_leave_the_original_alone():
    before = patch()
    same = before.sha256
    edits = [
        dict(op="add_dot", color="black", outline=dot(3, 10, 0.7)),
        dict(op="add_dot", color="black", outline=dot(-3, 10, 0.36)),
    ]
    after = apply_edits(before, edits)
    assert before.sha256 == same and after.parent_sha256 == same
    large, small = (
        next(o for o in after.objects if o.id == f"added-00{n}") for n in (1, 2)
    )
    assert large.kind == "column" and large.review == "confirmed"
    # Too small for a bar, so it is one line, and the size it grew by is told.
    assert small.kind == "line_drawing" and "enlarged" in small.reasons[0]
    assert all(
        any(r.a == o.id and r.b == "red" for r in after.relations)
        for o in (large, small)
    )
    done, _ = digitize(after)
    assert done["status"] == "supported"
    sewn = [c["region"] for c in done["commands"] if c["op"] == "STITCH"]
    assert sewn.index("region-added-001") > sewn.index("region-red")
    again = ObjectGraph.from_dict(after.to_dict())
    assert again.sha256 == after.sha256


def test_an_added_line_runs_over_the_area_below_it():
    after = apply_edits(
        patch(),
        [
            dict(
                op="add_line",
                color="black",
                points=[[-8, 4], [0, 6], [8, 16]],
                width_mm=0.6,
            )
        ],
    )
    done, _ = digitize(after)
    plan = next(p for p in done["plans"] if p["object"]["id"] == "added-001")
    assert plan["status"] == "supported"
    assert plan["object"]["technique"] == "double_running"
    points = [
        c["point"]
        for c in done["commands"]
        if c["region"] == "region-added-001" and c["op"] == "STITCH"
    ]
    line = LineString([[-8, 4], [0, 6], [8, 16]])
    from shapely.geometry import Point

    assert max(line.distance(Point(p)) for p in points) < 0.35


@pytest.mark.parametrize(
    "edit",
    [
        dict(op="add_dot", color="green", outline=dot(0, 5, 0.7)),
        dict(op="add_dot", color="black", outline=dot(0, 5, 2.0)),
        dict(op="add_dot", color="black", outline=[[0, 0], [1, 1], [1, 0], [0, 1]]),
        dict(op="add_dot", color="black", outline=[[0, 0], [1, 1]]),
        dict(op="add_line", color="black", points=[[0, 0]], width_mm=0.6),
        dict(op="add_line", color="black", points=[[0, 0], [0.5, 0]], width_mm=0.6),
        dict(op="add_line", color="black", points=[[0, 0], [5, 0]], width_mm=4),
        dict(op="add_line", color="black", points=[[0, 0], ["a", 0]], width_mm=0.6),
        dict(op="keep_order", order=["red"]),
        dict(op="keep_order", order=["red", "blue", "red"]),
        dict(op="keep_order", order=["red", "blue", "pink"]),
    ],
)
def test_a_wrong_addition_is_refused(edit):
    with pytest.raises(GraphError):
        apply_edits(patch(), [edit])


def test_a_kept_thread_order_is_the_order_of_the_file():
    for order in (["blue", "red", "black"], ["red", "blue"]):
        done, _ = digitize(apply_edits(patch(), [dict(op="keep_order", order=order)]))
        seen = list(
            dict.fromkeys(c["color"] for c in done["commands"] if c["op"] == "STITCH")
        )
        assert seen == [f"color-{c}" for c in order if c != "black"]


def test_a_merge_never_uses_a_thread_twice():
    graph = patch()
    graph = replace(graph, colors=dict(graph.colors, wine=[190, 40, 40]))
    graph = replace(
        graph, objects=(*graph.objects, fill("small", box(12, 0, 16, 4), "wine"))
    )

    def merge(drop, keep, name):
        return dict(
            title=f"Sew {drop} in {keep}",
            threads=[drop, keep],
            details=[dict(object=name, edits=[0])],
            edits=[dict(op="set_color", object=name, color=keep)],
        )

    used, after = design_modes.economized(
        graph, [merge("wine", "red", "small"), merge("red", "wine", "red")]
    )
    assert [p["threads"] for p in used] == [["wine", "red"]]
    assert {o.id: o.color for o in after.objects}["small"] == "red"
    assert {o.id: o.color for o in after.objects}["red"] == "red"


def test_a_thread_that_took_over_another_one_is_not_given_away():
    graph = patch()
    graph = replace(graph, colors=dict(graph.colors, wine=[190, 40, 40]))
    graph = replace(
        graph, objects=(*graph.objects, fill("small", box(12, 0, 16, 4), "wine"))
    )

    def merge(drop, keep, name, solid=(1, 100), far=0.0):
        return dict(
            title=f"Sew {drop} in {keep}",
            threads=[drop, keep],
            solid_mm2=list(solid),
            far_off=far,
            details=[dict(object=name, edits=[0])],
            edits=[dict(op="set_color", object=name, color=keep)],
        )

    first = merge("wine", "red", "small")
    used, _ = design_modes.economized(graph, [first, merge("red", "blue", "red")])
    assert [p["threads"] for p in used] == [["wine", "red"]]
    # Too much of the picture would be far from its thread.
    far = merge("wine", "red", "small", far=0.02)
    assert design_modes.economized(graph, [far])[0] == []


def test_no_mode_joins_two_clearly_different_colors():
    """Gray-green into gray-blue is close by the old measure and another color to the eye."""
    graph = patch()
    tones = dict(red=[121, 138, 123], blue=[107, 136, 149])
    graph = replace(graph, colors=dict(graph.colors, **tones))
    lab = [
        design_modes._lab(np.array([c], dtype=np.float32))[0] for c in tones.values()
    ]
    assert np.linalg.norm(lab[0] - lab[1]) < design_modes.CLOSE_THREADS
    offers = design_modes._threads(graph)
    # A person may still ask for it. The offer says what it does.
    assert [p["another_color"] for p in offers] == [True]
    assert "clearly another color" in offers[0]["visible_change"]
    assert design_modes.economized(graph, offers) == ([], graph)
    # Offers published before this rule carry no such note and are measured as well.
    del offers[0]["another_color"]
    assert design_modes.economized(graph, offers)[0] == []
    near = replace(graph, colors=dict(graph.colors, blue=[116, 137, 128]))
    offers = design_modes._threads(near)
    assert [p["another_color"] for p in offers] == [False]
    assert len(design_modes.economized(near, offers)[0]) == 1


def looked_at(colors, width=200):
    """A picture with one block for each color, its graph, stitches and comparison."""
    image = Image.new("RGB", (width, 60 * len(colors) + 20), "white")
    pen = ImageDraw.Draw(image)
    for n, (box_, rgb) in enumerate(colors):
        x0, x1 = box_
        pen.rectangle((x0, 20 + 60 * n, x1, 60 + 60 * n), fill=rgb)
    out = io.BytesIO()
    image.save(out, "PNG")
    from stitchai_engine.interpret import InterpretConfig, interpret

    graph = interpret(out.getvalue(), InterpretConfig(width_mm=80))
    document, _ = digitize(graph)
    return graph, document, scene(out.getvalue(), graph, document)


def test_a_merge_keeps_the_thread_with_the_larger_solid_area():
    green, gray = (136, 135, 94), (151, 148, 139)
    graph, _, seen = looked_at([((20, 180), green), ((80, 110), gray)])
    offers = design_modes._threads(graph, seen)
    assert len(offers) == 1
    drop, keep = offers[0]["threads"]
    assert graph.colors[keep] == list(green) and offers[0]["solid_mm2"][1] > 100
    # The other way round, a large green area would be sewn in gray.
    solid = design_modes.solid_tones(seen)
    limit = design_modes.THREAD_COLOR - design_modes.SPARE
    assert design_modes._joined(solid, graph.colors, keep, drop)[0] < limit
    assert design_modes._joined(solid, graph.colors, drop, keep)[0] > limit


def test_no_more_marks_are_enlarged_than_the_design_can_hold(monkeypatch):
    objects = [fill(f"o{n}", box(9 * n, 0, 9 * n + 8, 8), "red") for n in range(3)]
    for n in range(4):
        wide = 0.36 + 0.02 * n
        dot = fill(f"dot{n}", box(9 * n, 20, 9 * n + wide, 20 + wide), "red")
        objects.append(replace(dot, kind="mark"))
    graph = design(objects, dict(red=[200, 0, 0]))
    offered = design_modes._marks(graph)
    grown = [p for p in offered if p["key"] == "grow_marks"]
    count = len(grown[0]["edits"])
    assert count == 4
    monkeypatch.setattr(design_modes, "MOST_SHAPES", 5)
    grown = next(p for p in design_modes._marks(graph) if p["key"] == "grow_marks")
    # The larger ones come first, and the text says that others wait.
    assert [e["object"] for e in grown["edits"]] == ["dot3", "dot2"]
    assert "2 more stay out" in grown["reason"]


def test_only_openings_that_can_be_sewn_are_offered():
    graph = patch()
    document, _ = digitize(graph)
    plans = {p["object"]["id"]: p for p in document["plans"]}
    red = graph.get("red").polygon
    x, y = red.representative_point().coords[0]

    def opening(wide, high):
        ring = box(x - wide, y - high, x + wide, y + high).exterior.coords[:-1]
        edit = dict(op="widen_opening", object="red", outline=[list(p) for p in ring])
        return edit

    small, slit = opening(0.6, 0.6), opening(0.05, 40)
    found = design_modes._sewable(
        graph,
        dict(
            edits=[small, slit],
            details=[dict(at_mm=[x, y], edits=[0]), dict(at_mm=[x, y], edits=[1])],
        ),
        plans,
    )
    assert slit not in found["edits"]
    after = apply_edits(graph, found["edits"]) if found["edits"] else graph
    done, _ = digitize(after)
    assert done["status"] == "supported"


def test_the_way_to_the_first_stitch_has_the_limit_of_the_chosen_machine():
    """Red, blue, red works with J5 only when a red part 40 mm from the middle is first."""
    graph = design(
        [
            fill("left", box(-52, -5, -40, 5), "red"),
            fill("right", box(40, -5, 52, 5), "red"),
            fill("middle", box(-6, -5, 6, 5), "blue"),
        ],
        dict(red=[190, 25, 49], blue=[30, 45, 105]),
    )
    first = {}
    document, _ = digitize(graph, first=first)
    key, field = "brother-pr1050x-j5", Profile(width=200, height=200)
    with pytest.raises(ValueError, match="long (jump|travel)"):
        compile_controller(document, key, field)
    _, _, better, facts = machine_visits.visits(graph, document, key, first=first)
    assert facts["added_stops"] == 1
    start = next(c["point"] for c in better["commands"] if c["op"] == "JUMP")
    assert 36 < max(map(abs, start)) < 48.4
    assert compile_controller(better, key, field)


def test_the_converted_size_always_has_a_row_of_its_own():
    image = Image.new("RGB", (300, 200), "white")
    ImageDraw.Draw(image).rectangle((20, 20, 280, 180), fill=(24, 40, 110))
    out = io.BytesIO()
    image.save(out, "PNG")
    from stitchai_engine.interpret import InterpretConfig, interpret

    for width, rows in ((64, 7), (75, 6)):
        graph = interpret(out.getvalue(), InterpretConfig(width_mm=width))
        found = size_advice.advise(out.getvalue(), graph, digitize(graph)[0])["sizes"]
        widths = [r["width_mm"] for r in found]
        assert widths == sorted(widths) and len(widths) == rows
        assert [r["width_mm"] for r in found if not r["estimated"]] == [width]
