"""Object graph, line network, column, fill and ordering checks on analytic shapes."""

import io
import json
import math
from collections import Counter

import numpy as np
import pytest
from PIL import Image, ImageDraw
from shapely.geometry import LineString, Point, Polygon, box, shape

from stitchai_engine import (
    column_satin,
    direction_fill,
    imaging,
    linework,
    ruling,
    stroke_graph,
)
from stitchai_engine.controller import compile_controller
from stitchai_engine.geometry_analysis import zhang_suen_skeletonize
from stitchai_engine.fabric import FABRICS, prepare
from stitchai_engine.interpret import InterpretConfig, interpret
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
from stitchai_engine.object_order import Stop, arrange
from stitchai_engine.stai import verify
from stitchai_engine.travel import Travel


def legs(needles):
    return [LineString(e) for e in zip(needles, needles[1:])]


def check_path(needles, polygon, low=0.5, high=7.0):
    for p in needles:
        assert all(abs(v * 10 - round(v * 10)) < 1e-9 for v in p), "off the lattice"
    for e in legs(needles):
        assert low - 1e-9 <= e.length <= high + 1e-9
        assert polygon.covers(e), "a stitch left the shape"


def png(size, draw, scale=4):
    """Anti-aliased drawing. Coordinates are final pixels."""
    im = Image.new("RGB", (size[0] * scale, size[1] * scale), "white")
    draw(ImageDraw.Draw(im), scale)
    out = io.BytesIO()
    im.resize(size, Image.Resampling.LANCZOS).save(out, "PNG")
    return out.getvalue()


# --- raster primitives -------------------------------------------------------


def test_distance_matches_brute_force():
    rng = np.random.default_rng(3)
    mask = rng.random((23, 31)) > 0.12
    got = imaging.distance(mask)
    padded = np.pad(mask, 1)
    off = np.argwhere(~padded) - 1
    for y, x in np.argwhere(mask):
        best = np.sqrt(((off - (y, x)) ** 2).sum(axis=1)).min()
        assert got[y, x] == pytest.approx(best, abs=1e-5)
    assert not got[~mask].any()


def test_wide_areas_use_an_exact_distance_too():
    yy, xx = np.mgrid[0:150, 0:170] + 0.5
    mask = np.hypot(xx - 80, yy - 75) < 62
    mask[70:80, 100:104] = False
    got = imaging.distance(mask)
    off = np.argwhere(~mask)
    for y, x in np.argwhere(mask)[::37]:
        best = np.sqrt(((off - (y, x)) ** 2).sum(axis=1)).min()
        assert got[y, x] == pytest.approx(best, abs=1e-4)
    assert got.max() > 24
    capped = imaging.distance(mask, limit=30)
    assert np.array_equal(capped, np.minimum(got, 31).astype(capped.dtype))


def test_outline_keeps_a_hole_and_its_area():
    yy, xx = np.mgrid[0:120, 0:120] + 0.5
    r = np.hypot(xx - 60, yy - 60)
    field = np.clip(np.minimum(41 - r, r - 18), -1, 1)
    (ring,) = imaging.field_polygons(field, 0.0)
    assert len(ring.interiors) == 1
    assert ring.area == pytest.approx(math.pi * (41**2 - 18**2), rel=0.004)


def test_removed_specks_are_reported():
    mask = np.zeros((20, 20), dtype=bool)
    mask[2:12, 2:12] = True
    mask[16, 16] = True
    kept, removed = imaging.drop_small(mask, 5)
    assert removed == [1] and kept.sum() == 100


def shades(d, k):
    d.rectangle([10 * k, 10 * k, 60 * k, 90 * k], fill=(30, 50, 110))
    d.rectangle([20 * k, 20 * k, 40 * k, 60 * k], fill=(60, 82, 140))
    d.rectangle([80 * k, 10 * k, 130 * k, 90 * k], fill=(196, 150, 70))


def test_flat_shades_are_chosen_colors():
    art = imaging.flat_art(Image.open(io.BytesIO(png((140, 100), shades))))
    assert art.palette[0] == (255, 255, 255) and len(art.palette) == 4
    assert np.allclose(art.coverage.sum(axis=0), 1, atol=1e-5)


def test_shaded_thread_in_a_photo_is_one_color():
    # Relief and grain, as in a photo of real stitches.
    im = Image.open(io.BytesIO(png((140, 100), shades))).convert("RGB")
    rng = np.random.default_rng(5)
    grain = rng.normal(0, 6, (100, 140, 1)) + rng.normal(0, 2, (100, 140, 3))
    noisy = np.clip(np.asarray(im) + grain, 0, 255).astype(np.uint8)
    photo = Image.fromarray(noisy)
    assert imaging.flat_art(photo) is None
    assert len(imaging.separate_inks(imaging.ink_field(photo))) == 2


def test_minimum_filter_shrinks_every_type():
    a = np.zeros((9, 9), dtype=np.uint8)
    a[2:7, 2:7] = 1
    for kind in (np.uint8, bool, np.int32, np.float32):
        assert imaging.window_min(a.astype(kind), 1).sum() == 9


def test_thread_color_is_read_inside_the_thread():
    # A soft picture with one broad gold shape and thin black lines.
    def draw(d, k):
        d.rectangle([10 * k, 10 * k, 60 * k, 90 * k], fill=(200, 165, 110))
        for x in (80, 95, 110, 125):
            d.rectangle([x * k, 10 * k, (x + 2) * k - 1, 90 * k], fill=(20, 20, 20))

    im = Image.open(io.BytesIO(png((140, 100), draw))).convert("RGB")
    soft = np.stack(
        [
            imaging.gaussian(np.asarray(im)[..., c].astype(np.float32), 0.9)
            for c in range(3)
        ],
        axis=2,
    )
    im = Image.fromarray(soft.round().astype(np.uint8))
    inks = imaging.separate_inks(imaging.ink_field(im))
    gold = next(v for v in inks if v.hue is not None)
    black = next(v for v in inks if v.hue is None)
    assert np.abs(np.array(gold.rgb) - (200, 165, 110)).max() <= 8
    assert max(black.rgb) < 110, "a thin line is not read as mid gray"


def test_soft_small_mark_is_listed_with_the_size_it_needs():
    def draw(d, k):
        shades(d, k)
        d.rectangle([68 * k, 20 * k, 71 * k - 1, 23 * k - 1], fill=(196, 150, 70))

    graph = interpret(png((140, 100), draw), InterpretConfig(width_mm=24))
    (mark,) = [o for o in graph.objects if o.kind == "mark"]
    assert mark.review == "needs_confirmation"
    assert mark.minimum_design_width_mm > 24
    document, _ = digitize(graph)
    assert document["status"] != "supported"
    accepted = apply_edits(graph, [dict(op="accept_omissions")])
    assert digitize(accepted)[0]["status"] == "supported"
    with pytest.raises(GraphError):
        apply_edits(accepted, [dict(op="accept_omissions")])


# --- centerlines ---------------------------------------------------------------


def test_circle_centerline_is_subpixel_and_closed():
    yy, xx = np.mgrid[0:200, 0:200] + 0.5
    r = np.hypot(xx - 100, yy - 100)
    density = np.clip(4.5 - np.abs(r - 70), 0, 1)
    graph = stroke_graph.build(density > 0.5, density=density, smoothing=3.0)
    (ring,) = graph.strokes
    assert ring.closed
    p = np.array(ring.points)
    assert np.abs(np.hypot(p[:, 0] - 100, p[:, 1] - 100) - 70).max() < 0.45


def test_fast_thinning_equals_the_reference_method():
    rng = np.random.default_rng(11)
    masks = [rng.random((40, 57)) > p for p in (0.2, 0.5, 0.8)]
    im = Image.new("L", (150, 110), 0)
    d = ImageDraw.Draw(im)
    d.ellipse([8, 8, 90, 100], fill=255)
    d.ellipse([30, 30, 60, 62], fill=0)
    d.line([80, 50, 149, 5], fill=255, width=17)
    masks += [np.asarray(im) > 0, np.ones((9, 14), bool), np.zeros((5, 5), bool)]
    for mask in masks:
        expected = zhang_suen_skeletonize(mask)
        got = stroke_graph.thin(mask)
        assert np.array_equal(got[0], expected[0]) and got[1:] == expected[1:]


def test_crossing_lines_share_one_junction():
    im = Image.new("L", (160, 160), 0)
    d = ImageDraw.Draw(im)
    d.line([10, 80, 150, 80], fill=255, width=7)
    d.line([80, 10, 80, 150], fill=255, width=7)
    graph = stroke_graph.build(np.asarray(im) > 128, smoothing=3.0)
    assert sorted(graph.degrees().values()) == [1, 1, 1, 1, 4]
    assert len(graph.strokes) == 4


# --- line routes ----------------------------------------------------------------


def grid_lines():
    """A ladder: closed cells, odd junctions and one loose tail."""
    p = {0: (0, 0), 1: (8, 0), 2: (16, 0), 3: (0, 6), 4: (8, 6), 5: (16, 6), 6: (22, 9)}
    e = [(0, 1), (1, 2), (3, 4), (4, 5), (0, 3), (1, 4), (2, 5), (5, 6)]
    return [linework.Line(a, b, (p[a], p[b]), 0.4) for a, b in e]


def test_double_running_sews_every_line_twice_without_a_jump():
    lines = grid_lines()
    walk = linework.double_route(lines, 0)
    assert Counter(i for i, *_ in walk) == {i: 2 for i in range(len(lines))}
    needles, guard, footprint, report = linework.digitize(lines)
    check_path(needles, guard.buffer(1e-9))
    assert needles[0] == needles[-1]
    assert report["uniform_passes"] and report["internal_jumps"] == 0
    assert report["missing"] == []
    # The two passes interleave. They do not reuse all holes of a retrace.
    assert report["reused_holes"] < report["stitches"] * 0.35


def test_single_running_retraces_less_and_says_so():
    lines = grid_lines()
    *_, single = linework.digitize(lines, linework.LineConfig(technique="running"))
    *_, double = linework.digitize(lines)
    assert single["retraced_length_mm"] < double["retraced_length_mm"]
    assert single["missing"] == []
    assert not single["uniform_passes"]


def test_tight_curves_get_shorter_stitches():
    def arc(r):
        t = np.linspace(0, math.pi, 80)
        return linework.Line(0, 1, tuple(zip(r * np.cos(t), r * np.sin(t))), 0.4)

    *_, tight = linework.digitize([arc(1.2)])
    *_, wide = linework.digitize([arc(30)])
    assert tight["mean_stitch_mm"] < 0.75 * wide["mean_stitch_mm"]
    assert tight["maximum_centerline_loss_mm"] <= 0.2


def test_separate_drawings_and_specks_are_refused():
    a = linework.Line(0, 1, ((0, 0), (5, 0)), 0.4)
    b = linework.Line(2, 3, ((0, 9), (5, 9)), 0.4)
    with pytest.raises(ValueError, match="separate"):
        linework.digitize([a, b])
    with pytest.raises(ValueError, match="shorter than one stitch"):
        linework.digitize([linework.Line(0, 1, ((0, 0), (0.3, 0)), 0.4)])


def test_line_spread_cannot_leave_a_bare_middle():
    with pytest.raises(ValueError):
        linework.LineConfig(spread=0.35)


def test_ruled_lines_become_straight_and_curves_do_not():
    rng = np.random.default_rng(2)

    def wobbly(a, b, points):
        p = np.array(points) + rng.normal(0, 0.05, (len(points), 2))
        return Stroke(a, b, tuple(map(tuple, p.tolist())), (0.4,) * len(p))

    x = np.linspace(0, 20, 60)
    cross = [
        wobbly(0, 1, np.stack([x[:30], 0 * x[:30]], axis=1)),
        wobbly(1, 2, np.stack([x[29:], 0 * x[29:]], axis=1)),
        wobbly(1, 3, np.stack([0 * x + x[29], x], axis=1)),
    ]
    fixed, report = ruling.straighten(cross, 0.3)
    assert report["applied"] and report["largest_shift_mm"] <= 1.6 * 0.3 + 1e-6
    joint = {s.points[0 if s.a == 1 else -1] for s in fixed}
    assert len(joint) == 1, "the lines still meet in one point"
    for s in fixed:
        p = np.array(s.points)
        v = (p[-1] - p[0]) / np.hypot(*(p[-1] - p[0]))
        assert np.abs((p - p[0]) @ [-v[1], v[0]]).max() < 1e-3
    t = np.linspace(0, 5, 90)
    round_ = [wobbly(0, 1, np.stack([4 * np.cos(t), 4 * np.sin(t)], axis=1))]
    assert ruling.straighten(round_, 0.3)[0] == tuple(round_)


# --- satin columns ----------------------------------------------------------------


def ribbon(a, b, points, width):
    p = np.array(points, dtype=float)
    return column_satin.Ribbon(a, b, p, np.full(len(p), width / 2))


def test_branch_is_one_path_that_covers_its_joint():
    trunk = [(-12, 0), (0, 0), (12, 0)]
    side = [(0, 0), (6, 10)]
    shape_ = LineString(trunk).buffer(1.5).union(LineString(side).buffer(1.2))
    parts = [
        ribbon(0, 1, trunk[:2], 3),
        ribbon(1, 2, trunk[1:], 3),
        ribbon(1, 3, side, 2.4),
    ]
    needles, kinds, report = column_satin.digitize(parts, shape_)
    check_path(needles, shape_)
    assert report["columns"] == 2 and report["unreached_columns"] == 0
    assert report["area_ratio"] > 0.93 and report["internal_jumps"] == 0
    assert kinds.count("satin") > 60


def test_square_ends_and_corners_are_filled():
    # An L with square ends. Its outer corner belongs to one of the two columns.
    g = box(0, 0, 3, 14).union(box(0, 0, 13, 3))
    parts = [ribbon(0, 1, [(1.5, 12.6), (1.5, 1.5), (11.6, 1.5)], 3)]
    needles, _, report = column_satin.digitize(parts, g)
    check_path(needles, g)
    sewn = LineString(needles).buffer(0.2)
    for corner in ((0.3, 0.3), (0.3, 13.7), (2.7, 13.7), (12.7, 0.3), (12.7, 2.7)):
        assert sewn.distance(Point(corner)) < 0.15
    assert report["area_ratio"] > 0.95


def flower(petals=6, radius=3.6):
    t = np.linspace(0, 2 * math.pi, 240, endpoint=False)
    r = radius * (1 + 0.13 * np.cos(petals * t))
    return Polygon(np.stack([r * np.cos(t), r * np.sin(t)], axis=1))


def test_flower_is_sewn_from_its_center():
    g = flower()
    needles, _, report = column_satin.digitize([ribbon(0, 1, [(-1, 0), (1, 0)], 6)], g)
    check_path(needles, g)
    assert [r["lobes"] for r in report["rosettes"]] == [6]
    assert report["area_ratio"] > 0.95


def test_leaf_cluster_is_not_mistaken_for_a_flower():
    arms = [
        LineString([(0, 0), (9 * math.cos(a), 9 * math.sin(a))]) for a in (0, 2.1, 4.2)
    ]
    g = Polygon(
        arms[0]
        .buffer(1.4)
        .union(arms[1].buffer(1.4))
        .union(arms[2].buffer(1.4))
        .exterior
    )
    parts = [ribbon(0, i + 1, list(a.coords), 2.8) for i, a in enumerate(arms)]
    needles, _, report = column_satin.digitize(parts, g)
    assert report["rosettes"] == []
    ends = [Point(a.coords[1]) for a in arms]
    sewn = LineString(needles)
    assert all(sewn.distance(e) < 0.6 for e in ends), "a leaf tip was dropped"


# --- fills and travel ---------------------------------------------------------------


@pytest.mark.parametrize("angle", [0, 33, 90])
def test_rows_respect_holes_at_any_angle(angle):
    g = (
        box(0, 0, 18, 14)
        .difference(Point(6, 7).buffer(2))
        .difference(Point(13, 6).buffer(1.5))
    )
    needles, _, report = direction_fill.digitize(
        g, direction_fill.FillConfig(angle=angle)
    )
    check_path(needles, g)
    assert report["area_ratio"] >= 0.95 and report["skipped_walks"] == 0


def test_rows_restart_after_the_outline_steps_away():
    g = box(0, 0, 20, 18).difference(box(6, 5, 14, 18.1))
    needles, _, report = direction_fill.digitize(g, direction_fill.FillConfig(angle=90))
    check_path(needles, g)
    assert report["area_ratio"] >= 0.97


def test_travel_stays_legal_through_a_narrow_neck():
    g = box(0, 0, 10, 10).union(box(9.9, 4.7, 16, 5.3)).union(box(15.9, 0, 26, 10))
    g = g.difference(Point(5, 5).buffer(2))
    path = Travel(g).path((1.0, 5.0), (25.0, 9.0))
    assert path[0] == (1.0, 5.0) and path[-1] == (25.0, 9.0)
    check_path(path, g)


def test_travel_reports_an_unreachable_goal():
    g = box(0, 0, 4, 4)
    assert Travel(g).path((1.0, 1.0), (9.0, 9.0)) is None


# --- object graph ----------------------------------------------------------------------


def make(key, polygon, color="navy", technique="directional_fill", **kw):
    return EmbroideryObject(
        key,
        key,
        "fill",
        color,
        polygon_record(polygon),
        (),
        Evidence(polygon.area),
        Intent(technique, alternatives=("satin",)),
        **kw,
    )


def sample(**kw):
    objects = (
        make("back", box(0, 0, 20, 20)),
        make("front", box(5, 5, 15, 15), "gold"),
    )
    base = dict(
        name="t",
        width_mm=20.0,
        height_mm=20.0,
        source={},
        objects=objects,
        colors=dict(navy=[1, 2, 60], gold=[200, 160, 60]),
        relations=(Relation("above", "front", "back", "inferred", "guess"),),
    )
    return ObjectGraph(**dict(base, **kw))


def test_graph_survives_json_exactly():
    g = sample()
    again = ObjectGraph.from_dict(json.loads(json.dumps(g.to_dict())))
    assert again.sha256 == g.sha256 and again == ObjectGraph.from_dict(g.to_dict())


@pytest.mark.parametrize(
    "change",
    [
        lambda d: d.update(version="9.0.0"),
        lambda d: d.update(surprise=1),
        lambda d: d["objects"][0].update(kind="magic"),
        lambda d: d["objects"][0].update(extra=1),
        lambda d: d["objects"][1].update(id="back"),
        lambda d: d["relations"][0].update(b="missing"),
        lambda d: d["objects"][0]["intent"].update(spacing_mm=float("nan")),
        lambda d: d["objects"][0]["evidence"].pop("basis"),
    ],
)
def test_malformed_graphs_are_refused(change):
    d = sample().to_dict()
    change(d)
    with pytest.raises(GraphError):
        ObjectGraph.from_dict(d)


def test_layer_loop_is_an_error():
    loop = (Relation("above", "front", "back"), Relation("above", "back", "front"))
    with pytest.raises(GraphError, match="contradictory"):
        sample(relations=loop)


def test_edits_make_a_new_revision_and_keep_the_old_one():
    g = sample()
    before = g.sha256
    assert g.pending()[0]["relation"] == ["above", "front", "back"]
    h = apply_edits(
        g, [dict(op="confirm_order"), dict(op="set_angle", object="back", angle_deg=30)]
    )
    assert g.sha256 == before
    assert (h.revision, h.parent_sha256) == (2, before)
    assert h.pending() == [] and h.get("back").intent.angle_deg == 30
    flipped = apply_edits(h, [dict(op="set_above", a="back", b="front")])
    assert flipped.order() == ["front", "back"]
    assert ObjectGraph.from_dict(flipped.to_dict()).sha256 == flipped.sha256


@pytest.mark.parametrize(
    "edit",
    [
        dict(op="explode"),
        dict(op="confirm", object="nope"),
        dict(op="set_technique", object="back", technique="bean"),
        dict(op="set_color", object="back", color="pink"),
        dict(op="confirm", object="back", note="x"),
    ],
)
def test_invalid_edits_change_nothing(edit):
    with pytest.raises(GraphError):
        apply_edits(sample(), [edit])


def test_unconfirmed_object_stays_in_review():
    o = make(
        "part", box(0, 0, 12, 12), review="needs_confirmation", reasons=("hidden part",)
    )
    plan = plan_object(o)
    assert plan["status"] == "review"
    assert plan["issues"][-1]["code"] == "needs_confirmation"


def test_mark_below_one_stitch_is_refused_not_dropped():
    o = EmbroideryObject(
        "dot",
        "dot",
        "line_drawing",
        "navy",
        None,
        (Stroke(0, 1, ((0.0, 0.0), (0.2, 0.0)), (0.3, 0.3)),),
        Evidence(0.06),
        Intent("double_running"),
    )
    plan = plan_object(o)
    assert plan["status"] == "unsupported" and plan["layers"] == []
    assert plan["issues"][0]["code"] == "not_sewable_at_this_size"


# --- order -----------------------------------------------------------------------------------


def test_order_keeps_layers_and_thread_blocks_with_short_moves():
    at = lambda x, y: np.array([[float(x), float(y)]])
    stops = [
        Stop("a", "navy", at(0, 0), at(0, 0)),
        Stop("b", "navy", at(40, 0), at(40, 0)),
        Stop("c", "navy", at(20, 0), at(20, 0)),
        Stop("d", "gold", at(20, 5), at(20, 5)),
        Stop("e", "navy", at(1, 1), at(1, 1), {"b"}),
    ]
    order, entries, report = arrange(stops, ["navy", "gold"])
    assert len(report["slots"]) == len(order)
    assert order.index("e") > order.index("b") and order[-1] == "d"
    assert len(entries) == 5 and set(order) == set("abcde")
    assert report["longest_move_mm"] <= 40


# --- artwork to machine file --------------------------------------------------------------------


def curl(d, k):
    d.arc([20 * k, 20 * k, 120 * k, 120 * k], 0, 300, fill=(60, 60, 60), width=2 * k)
    d.line([70 * k, 70 * k, 200 * k, 40 * k], fill=(60, 60, 60), width=2 * k)
    d.ellipse([200 * k, 25 * k, 230 * k, 55 * k], outline=(60, 60, 60), width=2 * k)


def test_line_art_becomes_connected_running_and_reaches_dst():
    raw = png((250, 140), curl)
    graph = interpret(raw, InterpretConfig(width_mm=80))
    assert {o.kind for o in graph.objects} == {"line_drawing"}
    document, _ = digitize(graph)
    verify(document)
    assert document["status"] == "supported"
    assert {p["strategy"] for p in document["plans"]} == {"running"}
    data, decoded, *_ = compile_controller(document, "brother-pr1050x-j5")
    assert data and decoded["rows"]
    again, _ = digitize(interpret(raw, InterpretConfig(width_mm=80)))
    assert again["sha256"] == document["sha256"], "the result must be repeatable"


def test_vine_over_a_bar_is_layered_from_visible_outlines():
    def draw(d, k):
        d.rectangle([20 * k, 60 * k, 230 * k, 84 * k], fill=(30, 45, 105))
        for x in (60, 125, 190):
            d.line(
                [x * k, 20 * k, (x + 8) * k, 125 * k], fill=(200, 150, 60), width=9 * k
            )

    graph = interpret(png((250, 145), draw), InterpretConfig(width_mm=80))
    front = {o.id for o in graph.objects if o.color == graph.metrics["color_order"][-1]}
    rgb = graph.colors[graph.metrics["color_order"][-1]]
    assert rgb[0] > rgb[2], "the gold vine lies in front"
    above = [r for r in graph.relations if r.a in front and r.kind == "above"]
    assert above and all(r.evidence == "visible" for r in above)
    document, _ = digitize(graph)
    order = [c["color"] for c in document["commands"] if c["op"] == "STITCH"]
    assert order.index(f"color-{graph.metrics['color_order'][-1]}") > 0
    assert document["validation"]["command_counts"]["COLOR_CHANGE"] == 1


def test_open_grid_keeps_its_openings():
    def draw(d, k):
        d.rectangle([10 * k, 10 * k, 170 * k, 130 * k], fill=(30, 45, 105))
        for x in range(30, 150, 11):
            for y in range(30, 110, 11):
                d.rectangle([x * k, y * k, (x + 6) * k, (y + 6) * k], fill="white")

    graph = interpret(png((180, 140), draw), InterpretConfig(width_mm=60))
    kinds = Counter(o.kind for o in graph.objects)
    assert kinds["lattice"] >= 1 and kinds["column"] + kinds["fill"] >= 1
    document, _ = digitize(graph)
    assert document["status"] == "supported"
    sewn = [
        LineString([(p["x_mm"], p["y_mm"]) for p in q["needle_positions"]])
        for plan in document["plans"]
        for layer in plan["layers"]
        for q in layer["paths"]
    ]
    scale = graph.metrics["mm_per_source_pixel"]
    open_cells = 0
    for x in range(30, 150, 11):
        for y in range(30, 110, 11):
            c = Point((x + 3 - 90) * scale, (70 - y - 3) * scale)
            open_cells += all(line.distance(c) > 0.35 for line in sewn)
    assert open_cells == 11 * 8


def test_hoop_with_a_clasp_gap_is_left_out_but_listed():
    def draw(d, k):
        d.arc(
            [10 * k, 10 * k, 290 * k, 290 * k],
            -75,
            255,
            fill=(214, 150, 60),
            width=9 * k,
        )
        d.rectangle([110 * k, 110 * k, 190 * k, 190 * k], fill=(30, 60, 150))
        # A crumb of the ring's shadow, on its inner edge below the design.
        d.rectangle([144 * k, 278 * k, 156 * k, 280 * k], fill=(60, 60, 60))

    graph = interpret(png((300, 300), draw), InterpretConfig(width_mm=50))
    assert graph.height_mm == pytest.approx(50, abs=0.5), "the crumb adds no height"
    frames = [o for o in graph.objects if o.kind == "frame"]
    assert frames and all(o.review == "excluded" for o in frames)
    assert all(o.kind != "frame" for o in graph.active)
    assert graph.width_mm == pytest.approx(50, abs=0.5)
    document, _ = digitize(graph)
    g = shape(document["plans"][0]["original"])
    assert g.bounds[2] - g.bounds[0] == pytest.approx(49.6, abs=0.6)


def test_artwork_near_the_hoop_edge_is_kept():
    def draw(d, k):
        d.ellipse(
            [10 * k, 10 * k, 290 * k, 290 * k], outline=(214, 150, 60), width=9 * k
        )
        d.rectangle([110 * k, 110 * k, 190 * k, 190 * k], fill=(30, 60, 150))
        d.rectangle([138 * k, 255 * k, 162 * k, 268 * k], fill=(190, 25, 49))

    graph = interpret(png((300, 300), draw), InterpretConfig(width_mm=50))
    assert len({o.color for o in graph.active}) == 2


def test_two_artworks_in_one_picture_need_a_choice():
    def draw(d, k):
        d.rectangle([0, 0, 400 * k, 200 * k], fill=(236, 236, 240))
        for x in (10, 205):
            d.rectangle([x * k, 10 * k, (x + 185) * k, 190 * k], fill="white")
            d.ellipse(
                [(x + 50) * k, 50 * k, (x + 130) * k, 130 * k], fill=(30, 60, 150)
            )

    raw = png((400, 200), draw)
    with pytest.raises(ValueError, match="separate artworks"):
        interpret(raw)
    assert interpret(raw, InterpretConfig(panel=1, width_mm=40)).objects


def test_thread_orders_respect_layers():
    from stitchai_engine.object_order import block_orders

    needs = {"a": set(), "b": {"a"}, "c": set()}
    got = block_orders(["a", "b", "c"], needs)
    assert got[0] == ["a", "b", "c"] and len(got) == 3
    assert all(v.index("a") < v.index("b") for v in got)
    assert len(block_orders(list("abcdef"), {}, limit=10)) == 10


# --- fabric preparation --------------------------------------------------------


def joined():
    """A ring, a bar beside it at 0.3 mm, and a second color that touches the bar."""

    def draw(d, k):
        d.rectangle([10 * k, 10 * k, 70 * k, 90 * k], fill=(30, 50, 110))
        d.rectangle([30 * k, 35 * k, 50 * k, 65 * k], fill="white")
        d.rectangle([72 * k, 10 * k, 100 * k, 90 * k], fill=(30, 50, 110))
        d.rectangle([100 * k, 10 * k, 130 * k, 90 * k], fill=(196, 150, 70))

    return interpret(png((140, 100), draw), InterpretConfig(width_mm=24))


@pytest.mark.parametrize("name", sorted(FABRICS))
def test_fabric_widens_only_into_free_cloth(name):
    graph = joined()
    ready = prepare(graph, name)
    assert ready.parent_sha256 == graph.sha256 and graph.revision == 1
    assert ObjectGraph.from_dict(ready.to_dict()) == ready
    amount = FABRICS[name].allowance_mm
    old = {o.id: o.polygon for o in graph.active}
    new = {o.id: o.polygon for o in ready.active}
    ordered = {frozenset((r.a, r.b)) for r in ready.relations if r.kind == "above"}
    for k, g in new.items():
        assert g.covers(old[k]) and g.area > old[k].area
        assert old[k].buffer(2 * amount + 0.01).covers(g)
        assert len(g.interiors) == len(old[k].interiors), "openings stay"
        for j, h in new.items():
            if j < k and frozenset((j, k)) not in ordered:
                assert g.intersection(h).area < 1e-9
    proposed = [r for r in ready.relations if "Proposed" in r.note]
    assert proposed and all(r.evidence == "inferred" for r in proposed)
    document, _ = digitize(ready)
    assert document["status"] == "supported"
    for p in document["plans"]:
        assert p["object"]["report"]["fabric_foundation"]
        # Everything below the visible stitches stays inside the widened shape.
        path = p["layers"][0]["paths"][0]["needle_positions"]
        line = LineString([(q["x_mm"], q["y_mm"]) for q in path])
        assert new[p["object"]["id"]].buffer(1e-6).covers(line)


def test_fabric_is_never_automatic():
    graph = joined()
    document, _ = digitize(graph)
    assert "fabric" not in graph.metrics
    assert all(
        "fabric_foundation" not in p["object"]["report"] for p in document["plans"]
    )
    with pytest.raises(GraphError, match="unknown fabric"):
        prepare(graph, "silk")
    with pytest.raises(GraphError, match="already"):
        prepare(prepare(graph, "knit"), "cotton")
