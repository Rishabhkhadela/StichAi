"""Designs with very many objects: the same answers, found with less work."""

import json
import sys
from pathlib import Path

import numpy as np
import pytest
from shapely.geometry import Point, box

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))

from stitchai_engine import crowded_order, linework  # noqa: E402
from stitchai_engine.interpret import (  # noqa: E402
    FILLED,
    UP,
    InterpretConfig,
    _finer,
    _flat_masks,
    _reduce,
    _solid_colors,
    interpret,
)
from stitchai_engine.object_conversion import convert  # noqa: E402
from stitchai_engine.object_graph import Intent, ObjectGraph  # noqa: E402
from stitchai_engine.stai import parse, stored, verify  # noqa: E402
from stress_objects import MM_PER_PIXEL, artwork  # noqa: E402


def data(im):
    import io

    f = io.BytesIO()
    im.save(f, "PNG")
    return f.getvalue()


def test_the_stress_picture_is_found_object_by_object():
    im, drawn = artwork(120)
    graph = interpret(data(im), InterpretConfig(width_mm=im.width * MM_PER_PIXEL))
    found = [o for o in graph.objects if o.kind != "mark"]
    # A shape may be divided. Every one of the four kinds stays apart from the others.
    assert drawn <= len(found) <= 1.25 * drawn
    assert {o.color for o in found} == set(graph.colors)


@pytest.fixture(scope="module")
def large():
    im, drawn = artwork(260)
    return convert(data(im), InterpretConfig(width_mm=im.width * MM_PER_PIXEL)), drawn


def test_every_object_of_a_large_design_is_sewn(large):
    result, drawn = large
    plans = result.document["plans"]
    sewn = [p for p in plans if p["object"]["kind"] != "mark"]
    assert len(sewn) >= drawn
    assert [p["object"]["id"] for p in sewn if p["status"] != "supported"] == []


def test_a_large_design_is_marked_for_a_closer_edge(large):
    result, _ = large
    filled = [o for o in result.graph.objects if o.kind in FILLED]
    assert filled and all(o.intent.close_edge for o in filled)


def test_a_large_document_survives_storage(large):
    result, _ = large
    assert parse(stored(result.document)) == json.loads(json.dumps(result.document))
    verify(parse(stored(result.document)))


def test_a_small_design_keeps_the_older_edge():
    im, _ = artwork(24)
    graph = interpret(data(im), InterpretConfig(width_mm=im.width * MM_PER_PIXEL))
    assert not any(o.intent.close_edge for o in graph.objects)
    assert "close_edge" not in json.dumps(graph.to_dict())
    again = ObjectGraph.from_dict(json.loads(json.dumps(graph.to_dict())))
    assert again.to_dict() == graph.to_dict()
    assert Intent("satin").close_edge is False


def test_more_objects_than_allowed_are_refused_and_not_joined():
    im, _ = artwork(60)
    with pytest.raises(ValueError, match="more than 40 objects"):
        interpret(
            data(im), InterpretConfig(width_mm=im.width * MM_PER_PIXEL, max_objects=40)
        )


@pytest.mark.parametrize("size", [0.52, 0.55, 0.62])
def test_a_dot_becomes_one_stitch_on_the_machine_grid(size):
    (a, b), widths = linework.seed(Point(3.02, -1.47).buffer(size / 2))
    assert 0.5 < np.hypot(a[0] - b[0], a[1] - b[1]) <= 1.0
    for v in (*a, *b):
        assert abs(v * 10 - round(v * 10)) < 1e-9
    grown = Point(3.02, -1.47).buffer(size / 2 + 0.0501)
    assert grown.contains(Point(a)) and grown.contains(Point(b))
    assert widths == (linework.THREAD, linework.THREAD)


def test_a_speck_and_a_large_mark_are_no_dot():
    assert linework.seed(Point(0, 0).buffer(0.2)) is None
    assert linework.seed(box(0, 0, 3, 0.4)) is None
    # A thin ring can not be drawn by one stitch through its middle.
    ring = Point(0, 0).buffer(0.75).difference(Point(0, 0).buffer(0.65))
    assert linework.seed(ring) is None


def test_groups_that_hang_together_are_counted():
    close = np.zeros((6, 6), dtype=bool)
    assert crowded_order._groups(close) == 6
    close[0, 1] = close[2, 1] = close[4, 5] = True
    assert crowded_order._groups(close) == 3
    close[2, 3] = close[3, 4] = True
    assert crowded_order._groups(close) == 1


def test_a_generated_picture_is_timed_without_opening_a_list(tmp_path, monkeypatch):
    import stress_objects

    call = ["stress_objects.py", str(tmp_path), "8", "--time"]
    monkeypatch.setattr(sys, "argv", call)
    stress_objects.main()
    row = json.loads((tmp_path / "stress-8.json").read_text(encoding="utf-8"))
    assert row["error"] is None and row["objects"] >= 8
    assert row["seconds"] > 0 and row["peak_memory_mb"] > 0


def test_dots_of_one_color_do_not_vanish_as_a_line_drawing():
    # Middles this wide just pass for lines. A dot has no middle line to trace.
    im, drawn = artwork(400)
    graph = interpret(data(im), InterpretConfig(width_mm=im.width * MM_PER_PIXEL))
    assert drawn <= sum(o.kind != "mark" for o in graph.objects) <= 1.1 * drawn


def test_a_crowded_picture_is_read_again_from_more_pixels():
    im, drawn = artwork(1500)
    width = im.width * MM_PER_PIXEL
    small, k = _reduce(im, [])
    cfg = InterpretConfig(width_mm=width)
    assert k < 0.6 and _finer(im, small, k, cfg)[1] > 0.95
    # Nothing finer where a pixel is small already, or where there is no larger picture.
    near = InterpretConfig(width_mm=0.15 * small.width)
    assert _finer(im, small, k, near) == (small, k)
    assert _finer(im, im, 1.0, cfg) == (im, 1.0)
    coarse = _solid_colors(small, cfg, [], None, (0, 0), k, im)
    assert len(coarse.shapes) == drawn
    assert _flat_masks(coarse.art, small.size)[2].shape == (
        small.height * UP,
        small.width * UP,
    )
