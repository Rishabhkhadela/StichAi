"""Many objects in one design: the fast ways must find the same as the plain ones."""

import math

import numpy as np
import pytest
from shapely import contains_xy
from shapely.affinity import rotate
from shapely.geometry import Polygon, box
from shapely.ops import unary_union
from stitchai_engine import crowded_order, imaging, linework
from stitchai_engine import object_order as order


def shapes():
    rng = np.random.default_rng(5)
    for k in range(60):
        p = rng.uniform(0, 40, (int(rng.integers(3, 12)), 2))
        # Corners and edges that lie exactly on pixel centers are the hard case.
        yield Polygon(np.round(p) + 0.5 if k % 2 else p).buffer(0)
    ring = box(0.5, 0.5, 40.5, 40.5).difference(box(10.5, 10.5, 20.5, 20.5))
    for turn in (0, 1e-9, 1e-6, 1e-4, 30, 45):
        yield rotate(ring, turn)
    yield unary_union(
        [box(0.5, 0.5, 9.5, 9.5), box(9.5, 9.5, 20, 20), box(30, 1, 35, 9)]
    )


def test_pixels_inside_a_shape_equal_the_exact_test():
    yy, xx = np.mgrid[-3:45, -3:46] + 0.5
    for g in shapes():
        assert np.array_equal(imaging.inside(g, -3, -3, 46, 45), contains_xy(g, xx, yy))


@pytest.mark.parametrize("share", [0.03, 0.3, 0.55, 0.9])
@pytest.mark.parametrize("diagonal", [True, False])
def test_many_runs_get_the_same_labels(share, diagonal):
    mask = np.random.default_rng(3).random((70, 90)) < share
    labels, counts = imaging.components(mask, diagonal=diagonal)
    # A flood from every pixel, in reading order.
    want, n = np.zeros(mask.shape, dtype=int), 0
    around = [(0, 1), (1, 0), (0, -1), (-1, 0)]
    around += [(1, 1), (1, -1), (-1, 1), (-1, -1)] if diagonal else []
    for at in zip(*np.nonzero(mask)):
        if want[at]:
            continue
        n += 1
        todo, want[at] = [at], n
        while todo:
            y, x = todo.pop()
            for dy, dx in around:
                p = y + dy, x + dx
                if 0 <= p[0] < 70 and 0 <= p[1] < 90 and mask[p] and not want[p]:
                    want[p] = n
                    todo.append(p)
    assert np.array_equal(labels, want)
    assert counts.tolist() == [0, *np.bincount(want.ravel())[1:].tolist()]


@pytest.mark.parametrize("wide,cap", [(30, 400), (400, 400), (400, 9), (900, 1000)])
def test_distance_to_the_background_is_exact(wide, cap):
    rng = np.random.default_rng(wide)
    mask = np.ones((60, wide), dtype=bool)
    mask[rng.integers(0, 60, wide // 9), rng.integers(0, wide, wide // 9)] = False
    # Rows with a single thin line are measured another way than full rows.
    mask[20:30] = False
    mask[24:26, 3 : wide - 5] = True
    got = imaging.distance(mask, limit=cap)
    ys, xs = np.nonzero(~np.pad(mask, 1))
    for y, x in rng.integers(0, (60, wide), (300, 2)).tolist() + [[24, 9], [25, 20]]:
        want = np.hypot(ys - 1 - y, xs - 1 - x).min()
        assert got[y, x] == pytest.approx(min(want, cap + 1), abs=1e-4)


def test_every_permitted_stitch_is_found():
    """One stitch after the other, as the first version measured them."""
    t = np.linspace(0, 5, 140)
    points = np.stack([4 * np.cos(t), 2.5 * np.sin(1.7 * t)], axis=1)
    g = (np.round(points * 10) / 10).astype(np.float32)
    p = points.astype(np.float32)
    cfg, slack = linework.LineConfig(), 0.1
    got = linework._stitches(p, g, cfg, 40, slack)
    found = {(i, k): w for i, k, _, w in zip(*(v.tolist() for v in got))}
    for i in range(140):
        for k in range(1, min(40, 139 - i) + 1):
            a, d = g[i].astype(float), (g[i + k] - g[i]).astype(float)
            size = math.hypot(*d)
            if not cfg.minimum <= size <= cfg.maximum:
                assert (i, k) not in found
                continue
            q = p[i + 1 : i + k : 1 if k <= 12 else 2].astype(float) - a
            along = np.clip(q @ d / size**2, 0, 1)
            worst = np.hypot(*(q - along[:, None] * d).T).max() if k > 1 else 0.0
            if (i, k) in found:
                assert found[i, k] == pytest.approx(worst, abs=1e-5)
            else:
                assert worst > slack - 1e-5


def crowd(n, tied=0.1, seed=2):
    rng = np.random.default_rng(seed)
    out = []
    for i in range(n):
        c = rng.uniform(0, 90, 2)
        a = c + rng.normal(0, 2, (int(rng.integers(1, 9)), 2))
        after = {f"s{int(rng.integers(0, i))}"} if i and rng.random() < tied else set()
        out.append(order.Stop(f"s{i}", "c", a, a[::-1].copy(), after))
    return out


def length(group, keys, slots):
    at = {s.key: s for s in group}
    way = [(at[k].entries[s], at[k].exits[s]) for k, s in zip(keys, slots)]
    return sum(float(np.abs(b[0] - a[1]).max()) for a, b in zip(way, way[1:]))


def test_a_crowded_thread_is_nearly_as_short_as_the_full_search(monkeypatch):
    group = crowd(110)
    keys, _, report = order.arrange(group, ["c"])
    assert sorted(keys) == sorted(s.key for s in group)
    place = {k: i for i, k in enumerate(keys)}
    assert all(place[b] < place[s.key] for s in group for b in s.after)
    assert length(group, keys, report["slots"]) == pytest.approx(
        report["total_move_mm"], abs=0.1
    )
    monkeypatch.setattr(order, "CROWD", 1000)
    full = order.arrange(crowd(110), ["c"])[2]
    assert report["total_move_mm"] < 1.08 * full["total_move_mm"]
    assert report["moves_over_two_jumps"] <= full["moves_over_two_jumps"]


def test_a_thousand_objects_in_one_thread_find_an_order(monkeypatch):
    # A smaller number of exchanges keeps this test quick. The rules are the same.
    monkeypatch.setattr(crowded_order, "SHAKES", 20)
    group = crowd(1000, tied=0.05)
    keys, _, report = order.arrange(group, ["c"], rounds=3)
    place = {k: i for i, k in enumerate(keys)}
    assert len(place) == 1000
    assert all(place[b] < place[s.key] for s in group for b in s.after)
    # A random order of these points is over forty times as long.
    assert report["total_move_mm"] < 1900
    again = order.arrange(crowd(1000, tied=0.05), ["c"], rounds=3)
    assert again[0] == keys


def test_a_loop_among_the_needs_is_refused():
    group = crowd(90, tied=0)
    group[3].after, group[4].after = {"s4"}, {"s3"}
    with pytest.raises(ValueError, match="contradictory"):
        order.arrange(group, ["c"])


def test_smaller_threads_of_a_large_design_use_the_near_search(monkeypatch):
    seen = []
    real = crowded_order.Crowd.order
    monkeypatch.setattr(
        crowded_order.Crowd,
        "order",
        lambda self, *a, **k: seen.append(len(self.group)) or real(self, *a, **k),
    )
    small = [order.Stop(s.key, "c", s.entries, s.exits) for s in crowd(30, tied=0)]
    order.arrange(small, ["c"])
    assert not seen
    rest = [
        order.Stop(f"r{i}", f"d{i % 9}", s.entries, s.exits)
        for i, s in enumerate(crowd(180, tied=0))
    ]
    order.arrange(small + rest, ["c", *(f"d{i}" for i in range(9))])
    assert seen == [30]
