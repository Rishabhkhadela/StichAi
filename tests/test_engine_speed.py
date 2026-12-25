"""The faster search and memory helpers give the results of the plain definitions."""

import math
from dataclasses import asdict

import numpy as np
import pytest
from stitchai_engine import imaging, stai
from stitchai_engine.landings import near_duplicates
from stitchai_engine.object_digitizer import _record
from stitchai_engine.recent import Recent


def test_recent_keeps_only_the_newest():
    made = []
    memory = Recent(2)

    def make(key):
        made.append(key)
        return key * 2

    for key in (1, 2, 1, 3, 1, 2):
        assert memory.get(key, lambda k=key: make(k)) == key * 2
    # 2 was dropped for 3 while 1 stayed in use.
    assert made == [1, 2, 3, 2]


def plain_near(points, radius):
    """Every point against the first point that each neighboring cell remembers."""
    known, near = {}, 0
    for x, y in points:
        k = (math.floor(x / radius), math.floor(y / radius))
        near += any(
            0 < math.dist((x, y), known[k[0] + i, k[1] + j]) <= radius
            for i in (-1, 0, 1)
            for j in (-1, 0, 1)
            if (k[0] + i, k[1] + j) in known
        )
        known.setdefault(k, (x, y))
    return near


@pytest.mark.parametrize("seed", range(6))
def test_near_landings_match_the_plain_count(seed):
    rng = np.random.default_rng(seed)
    for size, digits in ((400, 1), (400, 2), (60, 3), (1, 1), (0, 1)):
        spots = np.round(rng.uniform(-4, 4, (size, 2)), digits)
        points = [tuple(p) for p in spots.tolist()]
        for radius in (0.1, 0.15, 0.4):
            assert near_duplicates(points, radius) == plain_near(points, radius)


def test_peaks_match_a_plain_loop():
    rng = np.random.default_rng(3)
    labels = rng.integers(0, 9, (40, 50))
    values = rng.normal(size=(40, 50)).astype(np.float32)
    got = imaging.peaks(labels, values, 9)
    for k in range(1, 9):
        assert got[k] == values[labels == k].max()


def test_layer_records_equal_the_standard_ones():
    from test_design_modes import small_graph, thing
    from shapely.geometry import box
    from stitchai_engine import object_digitizer as od

    graph = small_graph(
        thing("a", "fill", box(0, 0, 9, 6), technique="directional_fill")
    )
    seen = []
    keep = od._record
    try:
        od._record = lambda layer: seen.append(layer) or keep(layer)
        od.digitize(graph)
    finally:
        od._record = keep
    assert seen
    for layer in seen:
        assert _record(layer) == asdict(layer)


def test_native_files_keep_their_nesting_and_number_limits():
    assert stai.parse(b"[" * 65 + b"]" * 65)
    for bad in (b"[" * 66 + b"]" * 66, b"[" * 5000 + b"]" * 5000, b'{"a":[1e999]}'):
        with pytest.raises(ValueError):
            stai.parse(bad)
    with pytest.raises(ValueError, match="duplicate"):
        stai.parse(b'{"a":1,"a":1}')


def test_sewing_order_is_the_one_of_the_first_search():
    """The digest comes from the plain search that this version replaced."""
    import hashlib
    import random

    from stitchai_engine.object_order import Stop, arrange

    def case(seed):
        rng = random.Random(seed)

        def spot():
            return rng.randint(0, 400) / 10, rng.randint(0, 400) / 10

        stops = []
        for i in range(rng.choice([1, 3, 6, 9, 14, 24])):
            ends = [spot() for _ in range(rng.choice([1, 2, 4]))]
            after = {f"s{q}" for q in range(i) if rng.random() < 0.06}
            exits = np.array([spot() for _ in ends])
            stops.append(Stop(f"s{i}", "c", np.array(ends), exits, after))
        order, entries, travel = arrange(stops, ["c"])
        # The way to the first stitch was not looked at then.
        travel.pop("opens_far")
        return order, entries, travel

    found = repr([case(n) for n in range(30)]).encode()
    assert hashlib.sha256(found).hexdigest() == (
        "ed30a11c31e46537aede41b7c59cc4fec98904566d267e63ad30864f017cfb52"
    )
