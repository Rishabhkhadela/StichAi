"""Measuring many changes together must choose the same order as one by one."""

import io

import numpy as np
import pytest
from PIL import Image, ImageDraw
from stitchai_engine import object_order as order
from stitchai_engine import sequencing
from stitchai_engine.interpret import InterpretConfig, interpret
from stitchai_engine.object_digitizer import digitize


def stops(n, entries, threads, tied, seed):
    rng = np.random.default_rng(seed)
    out = []
    for i in range(n):
        q = int(rng.integers(1, entries + 1))
        c = rng.uniform(-50, 50, 2)
        after = {f"s{int(rng.integers(0, i))}"} if i and rng.random() < tied else set()
        a, b = c + rng.normal(0, 3, (q, 2)), c + rng.normal(0, 3, (q, 2))
        out.append(order.Stop(f"s{i}", f"c{i % threads}", a, b, after))
    return out


@pytest.mark.parametrize(
    "n,entries,threads,tied",
    [(6, 3, 1, 0), (18, 9, 1, 0), (24, 5, 2, 0.2), (32, 4, 1, 0.1), (30, 14, 1, 0)],
)
def test_together_and_one_by_one_agree(monkeypatch, n, entries, threads, tied):
    blocks = [f"c{i}" for i in range(threads)]
    monkeypatch.setattr(order, "MANY", 10**9)
    alone = order.arrange(stops(n, entries, threads, tied, n), blocks)
    monkeypatch.setattr(order, "MANY", 0)
    assert order.arrange(stops(n, entries, threads, tied, n), blocks) == alone


def test_remembered_threads_give_the_same_answer():
    group, memo = stops(24, 4, 3, 0.1, 7), {}
    for blocks in (["c0", "c1", "c2"], ["c1", "c0", "c2"], ["c0", "c1", "c2"]):
        fresh = order.arrange(stops(24, 4, 3, 0.1, 7), blocks, rounds=3)
        assert order.arrange(group, blocks, rounds=3, memo=memo) == fresh


def crowded(n=90, seed=4):
    """One thread with many objects. Every third one is a closed line with many ends."""
    rng = np.random.default_rng(seed)
    out = []
    for i in range(n):
        c = rng.uniform(-60, 60, 2)
        if i % 3:
            a = c + rng.normal(0, 3, (2, 2))
            b = a[::-1].copy()
        else:
            turn = np.linspace(0, 2 * np.pi, 15, endpoint=False)
            a = b = c + 4 * np.stack([np.cos(turn), np.sin(turn)], axis=1)
        after = {f"s{i - 1}"} if i % 20 == 7 else set()
        out.append(order.Stop(f"s{i}", "c", a, b, after))
    return out


def test_crowded_thread_keeps_layers_and_uses_every_entry():
    group = crowded()
    keys, picks, report = order.arrange(group, ["c"], rounds=3)
    assert sorted(keys) == sorted(s.key for s in group)
    place = {k: i for i, k in enumerate(keys)}
    assert all(place[b] < place[s.key] for s in group for b in s.after)
    # The search sees a few entries. The final choice is made among all of them.
    chosen = {k: slot for k, slot in zip(keys, report["slots"])}
    seen = set(order._spread(15).tolist())
    assert any(chosen[s.key] not in seen for s in group if len(s.entries) == 15)


def test_crowded_thread_is_as_short_as_with_every_entry(monkeypatch):
    few = order.arrange(crowded(), ["c"], rounds=3)[2]
    monkeypatch.setattr(order, "FEW", 10**9)
    every = order.arrange(crowded(), ["c"], rounds=3)[2]
    assert few["total_move_mm"] < 1.15 * every["total_move_mm"]


def test_later_searches_start_from_the_earlier_order():
    group, earlier = crowded(), {}
    first = order.arrange(group, ["c"], earlier=earlier)
    assert earlier["c"] == first[0]
    again = order.arrange(group, ["c"], rounds=3, earlier=earlier)
    assert again[2]["total_move_mm"] <= first[2]["total_move_mm"] + 0.1
    # A small thread is always searched from the start.
    small, kept = stops(20, 3, 1, 0, 5), {}
    order.arrange(small, ["c0"], earlier=kept)
    assert kept == {}


def test_spread_entries_are_distinct_and_in_range():
    for count in range(1, 40):
        got = order._spread(count).tolist()
        assert len(set(got)) == len(got) == min(count, order.FEW)
        assert min(got) == 0 and max(got) < count


def test_two_colors_with_very_many_objects_are_still_sewn():
    """The color order needs no pair of objects each, when the order of all is known."""
    im = Image.new("RGB", (620, 320), "white")
    pen = ImageDraw.Draw(im)
    for n in range(100):
        x, y = 15 + 30 * (n % 20), 15 + 62 * (n // 20)
        tone = (30, 45, 105) if n % 2 else (190, 40, 50)
        pen.rectangle([x, y, x + 19, y + 30], fill=tone)
    file = io.BytesIO()
    im.save(file, "PNG")
    document, _ = digitize(interpret(file.getvalue(), InterpretConfig(width_mm=100)))
    plans, rules = document["plans"], document["constraints"]
    options = {k: v for k, v in document["settings"].items()}
    tight = sequencing.SequencingConfig(**{**options, "max_edges": 1000})
    # 50 by 50 pairs are more than 1000, but the chain of 100 objects is not.
    nodes, edges, *_ = sequencing.read_inputs(plans, tight, rules)
    assert len(nodes) >= 100 and len(edges) <= 1000
    stream = sequencing.sequence(plans, tight, rules)["commands"]
    assert [c["color"] for c in stream] == [c["color"] for c in document["commands"]]
    # An order that contradicts the colors is never taken as proof of them.
    mixed = dict(rules, region_order=rules["region_order"][::-1])
    with pytest.raises(sequencing.PlanError, match="dependency limit"):
        sequencing.read_inputs(plans, tight, mixed)


def test_a_long_first_move_counts_when_thread_orders_are_compared():
    """A controller that counts jumps reads a long first move as a cut."""

    def dot(key, color, x):
        at = np.array([[float(x), 0.0]])
        return order.Stop(key, color, at, at, set())

    group = [dot("far", "c0", 60), dot("near", "c1", 5)]
    away = order.arrange(group, ["c0", "c1"])[2]
    home = order.arrange(group, ["c1", "c0"])[2]
    assert away["opens_far"] and not home["opens_far"]
    assert order.rank(home) < order.rank(away)
    # The limit comes first, even if every other move is worse.
    worse = {**home, "moves_over_three_jumps": 9, "total_move_mm": 1e6}
    assert order.rank(worse) < order.rank(away)


def test_a_start_point_is_where_the_first_move_begins():
    at = np.array([[60.0, 0.0]])
    group = [order.Stop("s", "c", at, at, set())]
    assert not order.arrange(group, ["c"], start=(50.0, 0.0))[2]["opens_far"]


def test_only_threads_that_begin_near_the_start_are_tried_first():
    def dot(key, color, x, after=()):
        at = np.array([[float(x), 0.0]])
        return order.Stop(key, color, at, at, set(after))

    group = [
        dot("a", "a", 90),
        dot("b", "b", 30),
        dot("c", "c", 1),
        dot("d", "d", 10),
        dot("e", "e", 50),
        dot("f", "f", 2, ["a"]),
    ]
    # Thread c lies above b, e begins too far away, and f waits for an object of a.
    found = order.openers(group, list("abcdef"), {"c": {"b"}})
    assert found == [list("dabcef"), list("bacdef")]
    assert order.openers(group[:1], ["a"], {}) == []
