"""Corrections drawn by a person: geometry, stitches, checks and history."""

import io
import json
import math

import pytest
from PIL import Image, ImageDraw
from shapely.geometry import LineString, Point, Polygon, shape
from stitchai_engine import linework
from stitchai_engine.interpret import InterpretConfig, interpret
from stitchai_engine.object_conversion import convert
from stitchai_engine.object_graph import GraphError, ObjectGraph, apply_edits

RED, BLACK, BLUE = (200, 30, 40), (20, 20, 20), (30, 60, 170)


def picture():
    """10 pixels are one millimeter. The middle of the picture is the origin."""
    im = Image.new("RGB", (800, 800), "white")
    d = ImageDraw.Draw(im)
    d.rectangle((20, 20, 379, 379), fill=RED)
    d.line((60, 600, 300, 600), fill=BLACK, width=8)
    d.line((380, 600, 700, 600), fill=BLACK, width=8)
    d.rectangle((500, 60, 739, 99), fill=BLUE)
    d.rectangle((740, 740, 779, 779), fill=BLUE)
    out = io.BytesIO()
    im.save(out, "PNG")
    return out.getvalue()


RAW = picture()
CFG = InterpretConfig(width_mm=76.0)


@pytest.fixture(scope="module")
def graph():
    return interpret(RAW, CFG)


def at(graph, px, py):
    """Millimeters of a pixel."""
    x, y = graph.metrics["center_source_px"]
    mm = graph.metrics["mm_per_source_pixel"]
    return [(px - x) * mm, (y - py) * mm]


def ring(graph, *points):
    return [at(graph, *p) for p in points]


def near(graph, px, py, kind=None):
    p = Point(at(graph, px, py))
    return min(
        (o for o in graph.active if kind in (None, o.kind)),
        key=lambda o: linework.visible(o).distance(p),
    )


def sewn(document, key):
    """Needle paths of one object, divided where the thread is cut or changed."""
    paths, last = [[]], None
    for c in document["commands"]:
        if c["op"] == "STITCH" and c["region"] == "region-" + key:
            paths[-1].append(tuple(c["point"]))
        elif paths[-1] and c["op"] != "STITCH":
            paths.append([])
        last = c
    assert last
    return [p for p in paths if p]


def changed(graph, *edits, complete=True):
    """The complete conversion of a corrected version, as the service does it."""
    revision = dict(parent_sha256=graph.sha256, edits=list(edits))
    done = convert(RAW, CFG, revisions=[json.loads(json.dumps(revision))])
    assert done.graph.parent_sha256 == graph.sha256
    again = ObjectGraph.from_dict(json.loads(json.dumps(done.graph.to_dict())))
    assert again.sha256 == done.graph.sha256
    supported = all(p["status"] == "supported" for p in done.document["plans"])
    assert supported == complete, done.reasons
    return done


def covered(document, key, px_point):
    lines = [LineString(p) for p in sewn(document, key) if len(p) > 1]
    return min(v.distance(Point(px_point)) for v in lines) < 0.3


def test_an_extended_line_is_sewn_as_one_line(graph):
    line = near(graph, 700, 600, "line_drawing")
    path = ring(graph, (698, 600), (740, 640), (740, 700))
    done = changed(graph, dict(op="extend_line", object=line.id, points=path))
    after = done.graph.get(line.id)
    assert len(after.strokes) == len(line.strokes) + 1
    assert after.review == "confirmed" and graph.get(line.id) == line
    assert covered(done.document, line.id, at(graph, 740, 690))
    # No cut between the old and the new part.
    assert len(sewn(done.document, line.id)) == 1


def test_two_joined_lines_need_one_cut_less(graph):
    left, right = (near(graph, x, 600, "line_drawing") for x in (100, 650))
    assert left.id != right.id
    path = ring(graph, (300, 600), (380, 600))
    edit = dict(op="join_lines", object=left.id, other=right.id, points=path)
    before = convert(RAW, CFG).document
    done = changed(graph, edit)
    assert right.id not in {o.id for o in done.graph.objects}
    assert covered(done.document, left.id, at(graph, 340, 600))
    assert covered(done.document, left.id, at(graph, 680, 600))
    assert len(sewn(done.document, left.id)) == 1

    def cuts(document):
        return sum(c["op"] == "TRIM" for c in document["commands"])

    assert cuts(done.document) == cuts(before) - 1


def test_a_new_outline_moves_the_stitches(graph):
    block = near(graph, 760, 760)
    outline = ring(graph, (700, 740), (779, 740), (779, 779), (700, 779))
    edit = dict(op="set_outline", object=block.id, outline=outline, holes=[])
    done = changed(graph, edit)
    after = done.graph.get(block.id)
    assert after.polygon.area == pytest.approx(2 * block.polygon.area, rel=0.05)
    assert covered(done.document, block.id, at(graph, 712, 760))
    assert after.id == block.id and after.color == block.color


def test_no_stitch_crosses_a_protected_opening(graph):
    big = near(graph, 200, 200)
    hole = ring(graph, (150, 150), (250, 150), (250, 250), (150, 250))
    done = changed(graph, dict(op="protect_opening", outline=hole))
    kept = Polygon(hole).buffer(-0.35)
    last, crossing = None, 0
    for c in done.document["commands"]:
        if c["op"] == "STITCH":
            if last and LineString([last, c["point"]]).intersects(kept):
                crossing += 1
            last = c["point"]
        else:
            last = None
    assert not crossing
    assert not done.graph.get(big.id).polygon.intersects(kept)
    assert len(done.graph.metrics["protected"]) == 1


def test_an_opening_that_divides_an_object_leaves_both_parts(graph):
    bar = near(graph, 600, 80)
    hole = ring(graph, (600, 50), (640, 50), (640, 110), (600, 110))
    done = changed(graph, dict(op="protect_opening", outline=hole))
    parts = [o for o in done.graph.active if o.id.startswith(bar.id)]
    assert len(parts) == 2 and len({o.id for o in parts}) == 2
    for px in (550, 700):
        p = at(graph, px, 80)
        assert any(o.polygon.contains(Point(p)) for o in parts)


def test_a_line_through_an_opening_is_never_cut_silently(graph):
    hole = ring(graph, (150, 580), (200, 580), (200, 620), (150, 620))
    with pytest.raises(GraphError, match="runs through this opening"):
        apply_edits(graph, [dict(op="protect_opening", outline=hole)])


def test_a_color_that_contradicts_the_picture_is_sewn_but_held(graph):
    green = [40, 120, 60]
    outline = ring(graph, (100, 100), (200, 100), (200, 200), (100, 200))
    done = changed(
        graph,
        dict(op="add_thread", color="ink-20", rgb=green),
        dict(op="add_area", outline=outline, color="ink-20"),
        complete=False,
    )
    assert any("another color" in r or "does not match" in r for r in done.reasons)
    o = done.graph.get("added-001")
    assert o.color == "ink-20" and done.graph.colors["ink-20"] == green
    assert covered(done.document, o.id, at(graph, 150, 150))
    order = [
        c["region"].removeprefix("region-")
        for c in done.document["commands"]
        if c["op"] == "STITCH"
    ]
    # It lies on top of the red square.
    assert order.index(o.id) > len(order) - 1 - order[::-1].index(
        near(graph, 200, 200).id
    )


def test_an_object_can_move_to_a_new_thread(graph):
    block = near(graph, 760, 760)
    done = changed(
        graph,
        dict(op="add_thread", color="ink-20", rgb=[36, 64, 164]),
        dict(op="set_color", object=block.id, color="ink-20"),
    )
    colors = {
        c["color"] for c in done.document["commands"] if c["region"][7:] == block.id
    }
    assert colors == {"color-ink-20"}


def test_a_missed_part_comes_back_in_its_own_color(graph):
    block = near(graph, 760, 760)
    without = apply_edits(graph, [dict(op="exclude", object=block.id)])
    assert block.id not in {o.id for o in without.active}
    outline = ring(graph, (740, 740), (779, 740), (779, 779), (740, 779))
    done = changed(
        graph,
        dict(op="exclude", object=block.id),
        dict(op="add_thread", color="ink-20", rgb=[30, 60, 170]),
        dict(op="add_area", outline=outline, color="ink-20"),
    )
    assert covered(done.document, "added-001", at(graph, 760, 760))


def test_wrong_corrections_are_refused(graph):
    line = near(graph, 100, 600, "line_drawing")
    block, big = near(graph, 760, 760), near(graph, 200, 200)
    far = ring(graph, (500, 200), (520, 220))
    small = ring(graph, (200, 200), (203, 200), (203, 203))
    eight = ring(graph, (100, 100), (200, 200), (200, 100), (100, 200))
    square = ring(graph, (500, 300), (600, 300), (600, 400), (500, 400))
    for edit, why in (
        (dict(op="extend_line", object=line.id, points=far), "no end of this line"),
        (dict(op="extend_line", object=block.id, points=far), "only a drawn line"),
        (dict(op="extend_line", object=line.id, points=[[0, 0]]), "2 to 400"),
        (
            dict(op="extend_line", object=line.id, points=[[0, 0], [900, 0]]),
            "leaves the design",
        ),
        (
            dict(op="extend_line", object=line.id, points=[[0, 0], [math.nan, 0]]),
            "2 to 400",
        ),
        (dict(op="join_lines", object=line.id, other=big.id, points=far), "only a|end"),
        (dict(op="set_outline", object=big.id, outline=small, holes=[]), "different"),
        (dict(op="set_outline", object=big.id, outline=eight, holes=[]), "crosses"),
        (dict(op="set_outline", object=big.id, outline=square, holes=[]), "different"),
        (dict(op="protect_opening", outline=square), "nothing is sewn"),
        (dict(op="add_area", outline=small, color="ink-00"), "cannot be sewn"),
        (dict(op="add_area", outline=square, color="ink-77"), "unknown color"),
        (dict(op="add_thread", color=big.color, rgb=[1, 2, 3]), "taken"),
        (dict(op="add_thread", color="ink-20", rgb=[1, 2, 300]), "color"),
    ):
        with pytest.raises(GraphError, match=why):
            apply_edits(graph, [edit])


def test_recorded_shapes_stay_valid(graph):
    hole = ring(graph, (150, 150), (250, 150), (250, 250), (150, 250))
    after = apply_edits(graph, [dict(op="protect_opening", outline=hole)])
    assert shape(after.metrics["protected"][0]).area == pytest.approx(
        Polygon(hole).area, rel=1e-3
    )
    assert after.sha256 == ObjectGraph.from_dict(after.to_dict()).sha256
