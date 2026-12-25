"""Large connected shapes are cut at their narrowest passages, and nothing is lost."""

import math

import numpy as np
import pytest
from shapely import union_all
from shapely.geometry import LineString, Point, box
from stitchai_engine import necks
from stitchai_engine.object_graph import Stroke


def chain(blobs=6, arms=5, bridge=0.5):
    """Round knots with arms in a row, joined by thin bridges."""
    parts, strokes = [], []
    for n in range(blobs):
        x, hub = 12.0 * n, 100 * n
        parts.append(Point(x, 0).buffer(1.6))
        for k in range(arms):
            turn = math.radians(50 + 260 * k / max(1, arms - 1) - 180)
            tip = (x + 4 * math.sin(turn), 4 * math.cos(turn))
            parts.append(LineString([(x, 0), tip]).buffer(0.6))
            strokes.append(line(hub, hub + 1 + k, (x, 0), tip, 1.2))
        if n:
            ends = (x - 12, 0), (x, 0)
            parts.append(LineString(ends).buffer(bridge / 2))
            strokes.append(line(hub - 100, hub, *ends, bridge))
    return union_all(parts), strokes


def line(a, b, p, q, width, steps=12):
    points = tuple(
        (p[0] + (q[0] - p[0]) * i / steps, p[1] + (q[1] - p[1]) * i / steps)
        for i in range(steps + 1)
    )
    return Stroke(a, b, points, (width,) * (steps + 1))


def test_shape_is_cut_only_at_its_thin_bridges():
    shape, strokes = chain()
    parts = necks.divide(shape, strokes, limit=8)
    assert len(parts) == 6
    # Every cut lies on a bridge, between two knots.
    for part in parts:
        x0, _, x1, _ = part.bounds
        assert sum(x0 < 12 * n < x1 for n in range(6)) == 1


def test_no_area_is_lost():
    shape, strokes = chain()
    parts = necks.divide(shape, strokes, limit=8)
    assert abs(union_all(parts).area - shape.area) < 0.05
    # A slit is closed by any thread, which is 0.4 mm wide.
    assert shape.difference(union_all(parts).buffer(0.02)).area < 1e-6
    for i, a in enumerate(parts):
        # Only the lap at a cut line is sewn twice.
        assert all(a.intersection(b).area < 0.5 for b in parts[i + 1 :])


def test_small_shape_stays_whole():
    shape, strokes = chain(blobs=2, arms=3)
    assert necks.divide(shape, strokes, limit=16) == [shape]


def test_result_does_not_depend_on_the_run():
    shape, strokes = chain()
    first = [p.wkb for p in necks.divide(shape, strokes, limit=8)]
    assert first == [p.wkb for p in necks.divide(shape, strokes, limit=8)]


@pytest.mark.parametrize("points", [2, 4])
def test_short_stroke_has_no_neck(points):
    s = line(0, 1, (0, 0), (1, 0), 0.5, steps=points - 1)
    assert necks.neck(s) is None


def test_neck_is_the_narrowest_place():
    s = line(0, 1, (0, 0), (12, 0), 1.0)
    wide = list(s.widths)
    wide[4] = 0.3
    width, at, way = necks.neck(Stroke(0, 1, s.points, tuple(wide)))
    assert width == pytest.approx(0.3)
    assert at[0] == pytest.approx(4.0)
    assert abs(way[0]) == pytest.approx(1.0)


def barbell(bridge, left=3.0, right=3.0):
    """Two discs joined by a long line of the given width."""
    shape = union_all(
        [
            Point(0, 0).buffer(left),
            Point(20, 0).buffer(right),
            LineString([(0, 0), (20, 0)]).buffer(bridge / 2),
        ]
    )
    return shape, [line(0, 1, (0, 0), (20, 0), bridge, steps=40)]


def test_hairline_between_two_areas_is_cut():
    shape, strokes = barbell(0.2)
    parts = necks.separate(shape, strokes)
    assert len(parts) == 2
    assert abs(union_all(parts).area - shape.area) < 0.01


def test_passage_with_room_for_a_thread_stays():
    shape, strokes = barbell(0.5)
    assert necks.separate(shape, strokes) == [shape]


def test_hairline_to_a_crumb_stays():
    shape, strokes = barbell(0.2, right=0.3)
    # The far side would be too small to sew alone, so nothing is cut off.
    parts = necks.separate(shape, strokes, least=3.0)
    assert parts == [shape]


def test_a_cut_line_runs_on_across_the_cut():
    """The thread ends before the end of its shape, so both parts overlap a little."""
    shape, strokes = chain(blobs=3)
    parts = necks.divide(shape, strokes, limit=8)
    laps = [
        a.intersection(b)
        for n, a in enumerate(parts)
        for b in parts[n + 1 :]
        if a.distance(b) < 0.1
    ]
    assert len(laps) == 2
    for lap in laps:
        x0, y0, x1, y1 = lap.bounds
        assert 0.7 < x1 - x0 < 0.9 and y1 - y0 < 0.6
    # Nothing leaves the shape.
    assert union_all(parts).difference(shape).area < 1e-6
    # A broad passage is sewn up to the cut anyway.
    wide, strokes = chain(blobs=3, bridge=1.6)
    parts = necks.divide(wide, strokes, limit=8)
    assert abs(sum(p.area for p in parts) - wide.area) < 0.05


def test_a_cut_hairline_runs_on_but_touching_shapes_do_not():
    a, b = Point(0, 0).buffer(2), Point(9, 0).buffer(2)
    hair = LineString([(0, 0), (9, 0)]).buffer(0.15)
    way = line(1, 2, (2, 0), (7, 0), 0.3)
    one, two = necks.separate(union_all([a, b, hair]), [way])
    x0, _, x1, _ = one.intersection(two).bounds
    assert 0.7 < x1 - x0 < 0.9
    # Two broad shapes that touch are narrow at one point only.
    x = np.linspace(-6, 6, 61)
    touch = Stroke(
        1, 2, tuple((float(v), 0.0) for v in x), tuple((0.2 + 1.2 * np.abs(x)).tolist())
    )
    assert necks.neck(touch)[0] < 0.4 and not necks._runs_on(touch, necks.neck(touch))
    assert necks._runs_on(way, necks.neck(way))


def test_shapes_that_touch_in_a_hairline_come_apart():
    big, crumb = box(0, 0, 4, 2), box(4.05, 0.8, 4.65, 1.4)
    shape = union_all([big, crumb, box(3.9, 1.08, 4.2, 1.12)])
    assert shape.geom_type == "Polygon"
    parts = necks._pinched(shape)
    assert [round(p.area, 1) for p in parts] == [8.0, 0.4]
    assert parts in necks.halves(shape, [])
    # Nothing but the hairline itself is lost.
    assert shape.area - union_all(parts).area < 0.01


def test_a_shape_without_a_hairline_is_not_pinched():
    shape = union_all([box(0, 0, 4, 2), box(3.9, 0.8, 5, 1.2)])
    assert len(necks._pinched(shape)) == 1
