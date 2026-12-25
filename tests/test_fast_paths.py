"""Shortcuts give exactly the results of the slow way."""

import numpy as np
import pytest
import shapely
from stitchai_engine import crowded_order, imaging, linework, painted


def pictures():
    rng = np.random.default_rng(5)
    yield np.zeros((9, 12), dtype=bool)
    yield np.ones((7, 30), dtype=bool)
    one = np.zeros((41, 37), dtype=bool)
    one[20, 0] = True
    yield one
    for share in (0.02, 0.3, 0.93):
        yield rng.random((57, 83)) < share
    smooth = imaging.gaussian(rng.random((120, 90)), 4)
    yield smooth > np.median(smooth)
    yield (smooth > np.median(smooth))[:, :3]


RADII = (
    0.4,
    1,
    1.0,
    1.3,
    1.5,
    2**0.5,
    5**0.5,
    2.5,
    3,
    4.2,
    7.07,
    11,
    40,
    np.float64(3.7),
)


@pytest.mark.parametrize("radius", RADII)
def test_growing_and_shrinking_equal_the_distance_map(radius, monkeypatch):
    for mask in pictures():
        fast = [f(mask, radius) for f in FOUR]
        with monkeypatch.context() as m:
            m.setattr(imaging, "DISC", 0)
            slow = [f(mask, radius) for f in FOUR]
        for a, b in zip(fast, slow, strict=True):
            assert a.dtype == b.dtype == bool and np.array_equal(a, b)


FOUR = (imaging.dilate, imaging.erode, imaging.opening, imaging.closing)


def test_strips_have_the_corners_of_the_library():
    rng = np.random.default_rng(8)
    walk = np.cumsum(rng.normal(0, 1.2, (4000, 2)), axis=0)
    paths = [walk, np.round(walk, 1), np.round(walk, 4) * [1, 0], walk * 1e-3]
    paths.append(np.repeat(np.round(walk[:50], 1), 2, axis=0))
    for p in paths:
        for half in (0.2, 0.15, 0.2 + 1e-9):
            legs = shapely.linestrings(np.stack([p[:-1], p[1:]], axis=1))
            slow = shapely.buffer(legs, half, cap_style="flat")
            fast = linework._strips(p, half)
            assert shapely.to_wkb(fast).tolist() == shapely.to_wkb(slow).tolist()


def one_by_one(self, some=None):
    """The search as it was before, piece by piece."""
    n, s, cost, place = self.n, self.s, self.cost, self.place
    some = np.arange(1, n + 1) if some is None else some
    out = []
    # Turn a stretch around. One of its new neighbors is a near one.
    p = some[:, None] - 1
    e = place[self.after[s[p[:, 0]]]]
    a = np.broadcast_to(p + 1, e.shape)
    out.append((a.ravel(), e.ravel()))
    e2 = place[self.after[s[some]]] - 1
    e2 = np.where(e2 < 0, n, e2)
    out.append((np.broadcast_to(some[:, None], e2.shape).ravel(), e2.ravel()))
    i, e = (np.concatenate(v) for v in zip(*out))
    ok = (e > i) & (e <= n)
    i, e = i[ok], e[ok]
    gain = cost[s[i - 1], s[i]] + cost[s[e], s[e + 1]]
    gain -= cost[s[i - 1], s[e]] + cost[s[i], s[e + 1]]
    gain += (self.go[e] - self.go[i]) - (self.back[e] - self.back[i])
    kind = np.zeros(len(i), dtype=np.int64)
    rows = [np.stack([kind, i, e, i - 1])], [gain]
    for size in range(1, min(crowded_order.PIECE, n - 1) + 1):
        i = some[some + size - 1 <= n]
        e = i + size - 1
        a, b = s[i], s[e]
        gone = cost[s[i - 1], a] + cost[b, s[e + 1]] - cost[s[i - 1], s[e + 1]]
        inner = (self.back[e] - self.back[i]) - (self.go[e] - self.go[i])
        for turned in range(2 if size > 1 else 1):
            head, last = (b, a) if turned else (a, b)
            j = np.hstack(
                [place[self.before[head]], (place[self.after[last]] - 1) % (n + 1)]
            )
            ii = np.broadcast_to(i[:, None], j.shape)
            ok = (j < ii - 1) | (j > ii + size - 1)
            row = np.nonzero(ok)[0]
            j, ii = j[ok], ii[ok]
            head, last = head[row], last[row]
            gain = gone[row] + cost[s[j], s[j + 1]]
            gain -= cost[s[j], head] + cost[last, s[j + 1]]
            if turned:
                gain -= inner[row]
            kind = np.full(len(j), 1 + turned)
            rows[0].append(np.stack([kind, ii, ii + size - 1, j]))
            rows[1].append(gain)
    return np.concatenate(rows[0], axis=1).T, np.concatenate(rows[1])


class NoLinks:
    any = False


@pytest.mark.parametrize("n", [2, 3, 4, 9, 60, 400])
def test_all_changes_of_an_order_at_once(n):
    rng = np.random.default_rng(n)
    spots = np.round(rng.uniform(0, 90, (n, 2)), 1)
    near = np.hypot(*(spots[:, None] - spots[None]).transpose(2, 0, 1))
    near += rng.uniform(0, 2, near.shape)
    search = crowded_order.Search(near, near[0] * 0.5, NoLinks())
    for _ in range(4):
        search.load(rng.permutation(n))
        for some in (None, np.unique(rng.integers(1, n + 1, 7))):
            moves, gain = one_by_one(search, some)
            got = search.changes(some)
            assert np.array_equal(got[0], moves) and np.array_equal(got[1], gain)
            got, keep = search.changes(some, 0.5), gain > 0.5
            assert np.array_equal(got[0], moves[keep])
            assert np.array_equal(got[1], gain[keep])


def test_the_nearest_color_without_one_large_table():
    rng = np.random.default_rng(3)
    planes = list(rng.integers(0, 6, (7, 40, 50)).astype(np.float32))
    owner = painted._lowest(planes)
    assert owner.dtype == np.int64
    assert np.array_equal(owner, np.stack(planes).argmin(axis=0))


def test_stitches_of_a_long_walk_in_blocks(monkeypatch):
    rng = np.random.default_rng(6)
    turn = np.cumsum(rng.normal(0, 0.12, 900))
    walk = np.cumsum(np.stack([np.cos(turn), np.sin(turn)], axis=1) * 0.12, axis=0)
    points = walk.astype(np.float32)
    grid = (np.round(walk * 10) / 10).astype(np.float32)
    cfg = linework.LineConfig()
    every = linework._stitches(points, grid, cfg, 40, 0.2)
    assert len(every[0]) > 1000
    for pairs in (900, 5000, 17):
        monkeypatch.setattr(linework, "PAIRS", pairs)
        monkeypatch.setattr(linework, "FOLDS", 7)
        some = linework._stitches(points, grid, cfg, 40, 0.2)
        for a, b in zip(every, some, strict=True):
            assert a.dtype == b.dtype and np.array_equal(a, b)
