"""Split satin without a groove, moves a cut code can carry, color at borders."""

import io
import math

import numpy as np
import pytest
from PIL import Image, ImageDraw
from shapely.geometry import box
from stitchai_api.objects import compatibility
from stitchai_engine import object_digitizer, source_audit
from stitchai_engine.column_satin import ColumnConfig, Ribbon, digitize
from stitchai_engine.controller import CARRY
from stitchai_engine.interpret import InterpretConfig, interpret
from stitchai_engine.object_digitizer import reachable
from test_design_modes import small_graph, thing


@pytest.mark.parametrize("width", [6.6, 8.0, 9.4])
def test_landings_inside_wide_satin_do_not_form_a_line(width):
    """Two rows of landings, as before, show as a groove along the column."""
    half = width / 2
    points = np.stack([np.arange(0, 40.05, 0.1), np.zeros(401)], axis=1)
    ribbon = Ribbon(0, 1, points, np.full(len(points), half))
    needles, kinds, _ = digitize(
        [ribbon], box(-half, -half, 40 + half, half), ColumnConfig(maximum=12.0)
    )
    rails = half - 0.5
    inside = [
        q
        for p, q, r, a, b in zip(needles, needles[1:], needles[2:], kinds, kinds[1:])
        if a == b == "satin"
        and abs(q[1]) < rails
        and (q[1] - p[1]) * (r[1] - q[1]) > 0
        and 5 < q[0] < 35
    ]
    assert len(inside) > 100
    y = np.array([q[1] for q in inside])
    # Of any 20 landings in a row, at most a third share a band of 0.3 mm.
    for i in range(len(y) - 20):
        part = np.sort(y[i : i + 20])
        shared = max(
            np.searchsorted(part, v + 0.3, "right") - k for k, v in enumerate(part)
        )
        assert shared <= 7, (i, part)
    legs = [math.dist(a, b) for a, b in zip(needles, needles[1:])]
    assert 0.5 - 1e-9 <= min(legs) and max(legs) <= 7


def fills(**at):
    return [
        thing(k, "fill", box(x, y, x + 5, y + 5), technique="directional_fill", color=c)
        for k, (x, y, c) in at.items()
    ]


def test_a_thread_with_distant_parts_is_recognized():
    far = fills(a=(0, 0, "ink-00"), b=(50, 0, "ink-00"))
    assert not reachable(far, 36.3) and reachable(far, 72.6)
    # A part between them is enough. One of another thread is not.
    assert reachable(far + fills(c=(25, 0, "ink-00")), 36.3)
    assert not reachable(far + fills(c=(25, 0, "ink-01")), 36.3)
    # Moves are limited per axis, so a diagonal may be longer.
    assert reachable(fills(a=(0, 0, "ink-00"), b=(40, 40, "ink-00")), 36.3)
    # Left out objects need no move.
    marks = [thing("m", "mark", box(90, 0, 90.3, 0.3))]
    assert reachable(far[:1] + marks, 36.3)


def test_a_neighbor_may_lead_to_a_distant_object(monkeypatch):
    """The object before the long move cannot come closer. A third one can."""
    monkeypatch.setattr(object_digitizer, "FEW", 2)
    parts = fills(
        a=(0, 0, "ink-00"),
        b=(78, 0, "ink-00"),
        c=(39, 0, "ink-00"),
        d=(45, 9, "ink-01"),
    )
    objects = {o.id: o for o in parts}
    assert object_digitizer._worth_rejoining([["a", "b", 70.0]], objects) == ["c"]
    # No order helps when the third one is missing. Nothing is planned again then.
    del objects["c"]
    assert object_digitizer._worth_rejoining([["a", "b", 70.0]], objects) == []


def test_the_machine_list_explains_a_jump_count_that_cannot_work():
    assert CARRY["brother-pr1050x-j5"] == pytest.approx(36.3)
    assert CARRY["brother-pr1050x-j8"] == pytest.approx(72.6)
    assert CARRY["melco-summit-j4"] == math.inf
    graph = small_graph(*fills(a=(0, 0, "ink-00"), b=(60, 0, "ink-00")))
    doc = dict(status="supported", excluded=[], constraints=dict(color_order=["x"]))
    rows = {r["profile"]: r for r in compatibility(graph, doc, "REJECTED", "TRIM")}
    j5 = rows["brother-pr1050x-j5"]
    assert j5["status"] == "NOT_POSSIBLE" and "36 mm apart" in j5["reason"]
    assert rows["brother-pr1050x-j8"]["status"] == "TEST_ONLY"
    assert rows["melco-summit-j4"]["status"] == "TEST_ONLY"
    # Without one block per thread a color change can lie between the two parts.
    doc["constraints"] = {}
    rows = {r["profile"]: r for r in compatibility(graph, doc, "REJECTED", "TRIM")}
    assert rows["brother-pr1050x-j5"]["status"] == "TEST_ONLY"


def test_color_beside_another_thread_is_counted_apart():
    """Blur along a border is not the same as a wrong thread inside an area."""
    im = Image.new("RGB", (100, 60), "white")
    pen = ImageDraw.Draw(im)
    pen.rectangle([10, 10, 49, 49], fill=(20, 40, 120))
    pen.rectangle([50, 10, 89, 49], fill=(220, 160, 30))
    raw = io.BytesIO()
    im.save(raw, "PNG")
    graph = interpret(raw.getvalue(), InterpretConfig(width_mm=40))
    document, _ = object_digitizer.digitize(graph)
    clean = source_audit.audit(raw.getvalue(), graph, document)
    assert (
        clean["wrong_color_share_with_edges"] >= clean["wrong_color_share_at_borders"]
    )
    assert clean["wrong_color_share_with_edges"] < 0.03

    # A brown strip along the border: a mix of both. And a red spot far from it.
    pen.rectangle([49, 10, 50, 49], fill=(120, 100, 75))
    border = io.BytesIO()
    im.save(border, "PNG")
    found = source_audit.audit(border.getvalue(), graph, document)
    share = found["wrong_color_share_with_edges"]
    assert share > 0.01 and found["wrong_color_share_at_borders"] > 0.9 * share
    pen.rectangle([48, 10, 49, 49], fill=(20, 40, 120))
    pen.rectangle([50, 10, 51, 49], fill=(220, 160, 30))
    pen.rectangle([18, 20, 29, 39], fill=(200, 30, 30))
    spot = io.BytesIO()
    im.save(spot, "PNG")
    found = source_audit.audit(spot.getvalue(), graph, document)
    share = found["wrong_color_share_with_edges"]
    assert share > 0.03 and found["wrong_color_share_at_borders"] < 0.3 * share
