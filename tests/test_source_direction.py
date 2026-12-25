"""Direction of visible lines in a picture, and of the thread. All are drawn here."""

from types import SimpleNamespace

import numpy as np
import pytest
from shapely.geometry import box
from stitchai_engine import source_direction as D


def stripes(angle, size=120, wide=5.0, grain=0.02, depth=0.1):
    """Parallel threads that run at `angle` degrees, with y pointing up."""
    y, x = np.mgrid[0:size, 0:size].astype(np.float32)
    turn = np.radians(angle)
    across = x * np.sin(turn) + y * np.cos(turn)
    noise = np.random.default_rng(3).normal(0, grain, (size, size))
    tone = 0.5 + depth * np.sin(2 * np.pi * across / wide) + noise
    return tone.astype(np.float32)


@pytest.mark.parametrize("angle", [0, 20, 45, 90, 135, 170])
def test_the_direction_of_visible_thread_is_found(angle):
    inside = np.zeros((120, 120), dtype=bool)
    inside[10:110, 10:110] = True
    turn, sure = D.field(stripes(angle), inside)
    clear = sure > D.SURE
    assert clear.sum() > 0.8 * inside.sum()
    seen, even = D.usual(turn[clear], sure[clear])
    assert D.apart(seen, angle) < 6 and even > 0.95


def test_grain_alone_shows_no_direction():
    inside = np.ones((120, 120), dtype=bool)
    _, sure = D.field(stripes(0, depth=0, grain=0.03), inside)
    assert (sure > D.SURE).mean() < 0.05


def test_the_edge_of_an_area_is_no_direction():
    tone = np.full((120, 120), 0.8, dtype=np.float32)
    tone[:, 60:] = 0.2
    inside = np.zeros((120, 120), dtype=bool)
    inside[:, 62:] = True
    _, sure = D.field(tone, inside)
    assert not (sure > D.SURE).any()


def test_opposite_directions_are_the_same():
    angle = np.array([1.0, 179.0])
    seen, even = D.usual(angle, np.ones(2))
    assert D.apart(seen, 0) < 0.1 and even > 0.99
    assert D.apart(5, 175) == pytest.approx(10)
    assert D.usual(angle, np.zeros(2)) == (None, 0.0)


def view():
    """A picture with lines at 0 degrees, as the comparison sees it."""

    class View:
        size, k, unit, mm = (240, 240), 2, 0.1, 0.2

        @staticmethod
        def pixel(x, y):
            return 120 + x / 0.1, 120 - y / 0.1

    v = View()
    v.rgb = np.repeat(255 * stripes(0)[..., None], 3, 2)
    v.ink = v.sewn = np.ones((240, 240), dtype=bool)
    v.drawn, v.owner = None, np.ones((240, 240), dtype=np.uint8)
    return v


def rows(turned):
    out = []
    for i, q in enumerate(np.arange(-11, 11, 0.35)):
        ends = [(-11, q), (11, q)][:: 1 if i % 2 else -1]
        out += [(y, x) if turned else (x, y) for x, y in ends]
    return dict(commands=[dict(op="STITCH", point=list(p), region="r") for p in out])


def test_thread_along_the_picture_agrees_and_across_it_does_not():
    v = view()
    along, across = D.compare(rows(False), v), D.compare(rows(True), v)
    assert along["close_share"] > 0.95 and along["mean_difference_deg"] < 8
    assert across["close_share"] < 0.05 and across["mean_difference_deg"] > 80
    assert along["objects"][0]["object"] == "r"


def fill(technique="directional_fill"):
    o = SimpleNamespace(
        id="r",
        label="leaf",
        polygon=box(-11, -11, 11, 11),
        intent=SimpleNamespace(technique=technique),
    )
    return SimpleNamespace(active=[o])


def test_a_turn_is_offered_and_never_made():
    v = view()
    offers = D.turns(D.compare(rows(True), v), fill())
    assert len(offers) == 1 and offers[0]["objects"] == ["r"]
    edit = offers[0]["edit"]
    assert edit["op"] == "set_angle" and D.apart(edit["angle_deg"], 0) < 6
    # Thread that already follows the picture, and satin, get no offer.
    assert not D.turns(D.compare(rows(False), v), fill())
    assert not D.turns(D.compare(rows(True), v), fill("satin"))


def test_an_unclear_direction_gets_no_offer():
    v = view()
    v.rgb = np.repeat(255 * stripes(0, depth=0.0)[..., None], 3, 2)
    assert not D.turns(D.compare(rows(True), v), fill())


def test_the_map_shows_both_directions_side_by_side():
    v = view()
    im = np.asarray(D.picture(D.look(rows(True), v))).astype(int)
    half = (im.shape[1] - 4) // 2
    left, right = im[60, half // 2], im[60, half + 4 + half // 2]
    # Lines at 0 degrees are red, thread at 90 degrees is cyan.
    assert left[0] > left[1] + 80 and right[1] > right[0] + 80
