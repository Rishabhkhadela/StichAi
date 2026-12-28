"""Ways below later thread instead of cuts, and the estimate of the sewing time."""

from dataclasses import replace

import pytest
from shapely.geometry import LineString, box, shape
from stitchai_engine import design_modes, hidden_ways, sewing_time
from stitchai_engine.controller import compile_controller
from stitchai_engine.machine_export import Profile
from stitchai_engine.object_digitizer import digitize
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

HIDE = [dict(op="hide_ways")]


def fill(name, polygon, color, spacing=0.4):
    return EmbroideryObject(
        name,
        "filled shape",
        "fill",
        color,
        polygon_record(polygon),
        (),
        Evidence(round(polygon.area, 3), basis="test"),
        Intent("directional_fill", angle_deg=90.0, spacing_mm=spacing),
    )


def design(cover=(60, 110, 200), below=(30, 60, 170), gap=0.0, spacing=0.3):
    """Two blocks of one thread. A later block covers the way, except for `gap`."""
    objects = [
        fill("left", box(-15, -5, -6, 5), "blue"),
        fill("right", box(6, -5, 15, 5), "blue"),
        fill("top-a", box(-8, -7, -gap / 2, 7), "sky", spacing),
        fill("top-b", box(gap / 2, -7, 8, 7), "sky", spacing),
    ]
    if not gap:
        objects[2:] = [fill("top", box(-8, -7, 8, 7), "sky", spacing)]
    return ObjectGraph(
        "test",
        60,
        40,
        dict(sha256="0" * 64, size_px=[600, 400], crop_px=[0, 0, 600, 400]),
        dict(blue=list(below), sky=list(cover)),
        tuple(objects),
        tuple(
            Relation("above", o.id, k, "user")
            for o in objects[2:]
            for k in ("left", "right")
            if o.polygon.intersects(next(v for v in objects if v.id == k).polygon)
        ),
        metrics=dict(color_order=["blue", "sky"]),
    )


def cuts(document):
    return sum(c["op"] == "TRIM" for c in document["commands"])


def steps(document, color):
    last = None
    for c in document["commands"]:
        if c["op"] == "STITCH" and c["color"] == color:
            if last:
                yield last, tuple(c["point"])
            last = tuple(c["point"])
        else:
            last = None


def test_a_way_below_later_thread_saves_a_cut_and_stays_below_it():
    before, _ = digitize(design())
    after, _ = digitize(apply_edits(design(), HIDE))
    assert before["status"] == after["status"] == "supported"
    assert cuts(after) == cuts(before) - 1
    ways = [
        p["object"]["hidden_way"] for p in after["plans"] if "hidden_way" in p["object"]
    ]
    assert len(ways) == 1 and ways[0]["stitches"] >= 3
    # Between the two blocks the thread runs, and only where the cover lies on top.
    cover = box(-8, -7, 8, 7).buffer(-0.2)
    between = [
        LineString(s)
        for s in steps(after, "color-blue")
        if max(s[0][0], s[1][0]) > -5.9 and min(s[0][0], s[1][0]) < 5.9
    ]
    assert between and all(cover.contains(s) for s in between)
    assert all(0.35 <= s.length <= 7 for s in between)
    # The cover is sewn afterwards.
    colors = [c["color"] for c in after["commands"] if c["op"] == "STITCH"]
    assert colors.index("color-sky") > len(colors) - 1 - colors[::-1].index(
        "color-blue"
    )


@pytest.mark.parametrize(
    "case",
    [
        # Bare cloth lies between the two covers.
        dict(gap=2.0),
        # The dark thread would show through the pale one.
        dict(cover=(250, 250, 250), below=(10, 10, 10)),
        # Loose rows leave small gaps, and the painted stitches show the thread there.
        dict(spacing=0.4),
    ],
)
def test_a_way_that_could_be_seen_stays_a_cut(case):
    before, _ = digitize(design(**case))
    after, _ = digitize(apply_edits(design(**case), HIDE))
    assert cuts(after) == cuts(before)
    assert not any("hidden_way" in p["object"] for p in after["plans"])


@pytest.mark.parametrize("x", [-26, 26])
def test_a_line_beyond_every_covering_shape_keeps_its_cut(x):
    """Lines lie outside the map of the covers, on either side."""
    line = LineString([(x, -4), (x, 4)]).segmentize(0.4)
    graph = replace(
        design(),
        objects=(
            EmbroideryObject(
                "line",
                "line",
                "line_drawing",
                "blue",
                None,
                (Stroke(0, 1, tuple(line.coords), (0.5,) * len(line.coords)),),
                Evidence(1.0),
                Intent("double_running"),
            ),
            *design().objects,
        ),
    )
    plans = {p["object"]["id"]: p for p in digitize(graph)[0]["plans"]}
    cover = hidden_ways.Cover(
        {o.id: o for o in graph.objects},
        plans,
        ["color-blue", "color-sky"],
        {f"color-{k}": v for k, v in graph.colors.items()},
    )
    for a, b, start, goal in (
        ("left", "line", (-10.0, 0.0), (float(x), 0.0)),
        ("line", "right", (float(x), 0.0), (10.0, 0.0)),
    ):
        assert cover.way(a, b, start, goal) is None
    done, _ = digitize(apply_edits(graph, HIDE))
    assert done["status"] == "supported"
    assert sum("hidden_way" in p["object"] for p in done["plans"]) <= 1


def test_a_way_is_judged_like_the_machine_file(monkeypatch):
    done, _ = digitize(apply_edits(design(), HIDE))
    (plan,) = [p for p in done["plans"] if "hidden_way" in p["object"]]
    points = [
        (q["x_mm"], q["y_mm"])
        for q in plan["layers"][0]["paths"][0]["needle_positions"]
    ]
    info = compile_controller(done, "brother-pr1050x-j8", Profile(width=60, height=40))
    found = hidden_ways.covered(shape(plan["original"]), points)
    assert found == pytest.approx(info[4]["coverage"][plan["region"]], abs=1e-9)
    # A way that would leave the design without a machine file is not used.
    monkeypatch.setattr(hidden_ways, "covered", lambda *_: 0.9505)
    refused, _ = digitize(apply_edits(design(), HIDE))
    assert cuts(refused) == cuts(done) + 1
    assert not any("hidden_way" in p["object"] for p in refused["plans"])


def test_nothing_is_hidden_without_the_decision():
    graph = design()
    done, _ = digitize(graph)
    assert not any("hidden_way" in p["object"] for p in done["plans"])
    assert "hidden_ways" not in graph.metrics
    changed = apply_edits(graph, HIDE)
    assert changed.metrics["hidden_ways"] is True and changed.objects == graph.objects
    assert design_modes.CHANGES["hide_ways"]
    with pytest.raises(GraphError):
        apply_edits(graph, [dict(op="hide_ways", objects=["left"])])


def test_a_way_never_crosses_an_opening_that_has_to_stay_visible():
    hole = [[-2, -6], [2, -6], [2, 6], [-2, 6]]
    graph = apply_edits(design(), [dict(op="protect_opening", outline=hole), *HIDE])
    done, _ = digitize(graph)
    kept = box(-1.6, -5.6, 1.6, 5.6)
    for color in ("color-blue", "color-sky"):
        assert not any(LineString(s).intersects(kept) for s in steps(done, color))


def test_the_painted_check_finds_a_way_on_top():
    way = [(-5.0, 0.0), (0.0, 0.0), (5.0, 0.0)]
    rows = [(-6.0, -3.0), (6.0, -3.0)]
    seen = hidden_ways.showing(
        [(way, 1, 1), (rows, 2, 0)], (-7, -4, 7, 4), {2: [box(-6, -3.2, 6, -2.8)]}
    )
    assert seen[1] > hidden_ways.SHOWS


def test_the_time_estimate_names_its_assumptions():
    commands = [
        dict(op="JUMP", point=[10, 0]),
        *(dict(op="STITCH", point=[10 + k, 0]) for k in range(800)),
        dict(op="TRIM", point=None),
        dict(op="COLOR_CHANGE", point=None),
        dict(op="JUMP", point=[0, 0]),
    ]
    found = sewing_time.measure(dict(commands=commands))
    assert (found["stitches"], found["jumps"], found["cuts"]) == (800, 2, 1)
    assert found["thread_changes"] == 1 and found["sewn_mm"] == 799
    assert found["needle_up_mm"] == 10 + 809
    assert found["estimated_minutes"] == pytest.approx(1 + (7 + 9 + 0.2) / 60, abs=0.06)
    assert found["assumed"] == sewing_time.ASSUMED
    assert found["measured_on_a_machine"] is False
