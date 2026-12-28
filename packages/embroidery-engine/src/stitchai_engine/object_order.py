"""Object sequence with short moves after each cut.

DST controllers read a run of jumps as a cut. A long move after a cut therefore needs
more jump records than such a marker allows. This module keeps moves short by choosing
the object order and, for closed line tours, the entry point. Thread blocks and layer
relations are hard limits and are never traded for a shorter move.
"""

import math
import random
from dataclasses import dataclass, field
from functools import lru_cache

import numpy as np

# A jump record moves 12.1 mm per axis. Two of them are cheap in every profile.
SHORT = 23.5
# Three. A Brother count of five has no room for more after its own marker.
LONG = 35.5
# Six. The same holds for a count of eight, the largest one that is documented.
FAR = 71.5
# A cut takes about as long as this much extra travel, in millimeters.
CUT = 25.0
# Longest move, per axis, that a hidden way may replace. If the way cannot be sewn after
# all, then every cut marker can still carry this move.
HIDDEN = SHORT
# Exchanges of two stretches that are tried on one crowded thread.
SHAKES = 300
# In a design with more objects than `FULLEST`, the last tries win one percent of the
# travel and take as long as all others.
FULLEST, LESS = 900, 80


@dataclass
class Stop:
    """One object to visit. `entries[i]` leaves at `exits[i]`."""

    key: str
    color: str
    entries: np.ndarray
    exits: np.ndarray
    after: set = field(default_factory=set)


# Three full jumps. A longer first move can already be read as a cut.
OPENING = 36.0


def _hop(a, b):
    """Per-axis move, because jump records are limited per axis."""
    return np.abs(a[:, None] - b[None]).max(axis=2)


def _price(h):
    # Equal points need no cut at all. Every other move costs one.
    return (
        h
        + np.where(h > 1e-9, CUT, 0)
        + np.where(h > SHORT, 60 + 12 * (h - SHORT), 0)
        + np.where(h > LONG, 200, 0)
        + np.where(h > FAR, 5000, 0)
    )


def _linked(h, price, tie):
    """Costs `price` of moves `h`, where a tied pair needs no cut.

    `tie` is true where the way can be sewn below later thread, see `hidden_ways`.
    """
    return np.where(tie & (h <= HIDDEN), np.minimum(price, 2 + 0.8 * h), price)


def _score(order, cost, first):
    """Best entry choice along a fixed order by dynamic programming."""
    state = first[order[0]]
    for a, b in zip(order, order[1:]):
        state = np.minimum.reduce(state[:, None] + cost[a][b])
    return float(state.min())


@lru_cache(64)
def _pairs(n, size):
    """(piece, place) for places in front of the piece and for places behind it."""
    i, j = np.indices((n - size + 1, n - size + 1))
    return (i[j < i], j[j < i]), (i[j > i], j[j > i])


@lru_cache(64)
def _stretches(n):
    i, j = np.indices((n + 1, n + 1))
    keep = j >= i + 2
    return i[keep], j[keep]


# Above this many objects in one thread, `crowded_order` looks for the order. It uses
# a few entries of each object.
FEW = 6
CROWD = 70
# In a design with this many objects, it does so for smaller threads as well.
LARGE = 200
SHARE = 24
# From this many open changes on, measuring them together is faster than one by one.
# That holds for objects with few entries, because the tables grow with their square.
MANY = 24
BROAD = 32


def _moved(size, i, j, way):
    """Moved pieces as rows, see `_Runs`: a change and two stretches of the old order."""
    none = np.zeros_like(i)
    piece = [i, i + size - 1, way]
    forward = np.stack([j, i + size, *piece, j, i - 1, none], axis=1)
    later = np.stack([i, j + size, i + size, j + size - 1, none, *piece], axis=1)
    return np.where((j < i)[:, None], forward, later)


class _Bounds:
    """Lowest possible cost of an order, and of every small change of it.

    Every step counts with its cheapest entry, as if each step could choose alone.
    """

    def __init__(self, order, near, open_):
        self.order, self.near, self.open = order, near, open_
        n = len(order)
        # Position n is the open end.
        o = np.array(order)
        self.step = near[o[:, None], o]
        go = self.step.ravel()
        there = np.cumsum(go[1 :: n + 1])
        self.there = np.concatenate([[0.0], there])
        self.back = np.concatenate([[0.0], np.cumsum(go[n :: n + 1])])
        self.enter = np.vstack([open_[o][None], self.step])
        self.leave = np.hstack([self.step, np.zeros((n, 1))])
        self.base = np.concatenate([[0.0], open_[o[0]] + self.there])
        self.tail = np.concatenate([self.there[-1] - self.there, [0.0]])

    def pieces(self, size, begin=0):
        """Yield (piece, place in the order without it, turned around, cost)."""
        n, there = len(self.order), self.there
        # Both lists are sorted by piece.
        (i, j), (u, v) = (
            [w[np.searchsorted(pair[0], begin) :] for w in pair]
            for pair in _pairs(n, size)
        )
        last = i + size - 1
        a = self.base[j] + there[i - 1] - there[j]
        a += self.leave[i - 1, i + size] + self.tail[i + size]
        e = v + size - 1
        b = self.base[u] + self.enter[u, u + size] + there[e] - there[u + size]
        b += self.tail[e + 1]
        end = u + size - 1
        for way in range(2 if size > 1 else 1):
            run = self.back if way else there
            p, q = (last, i) if way else (i, last)
            low = a + self.enter[j, p] + self.leave[q, j] + run[last] - run[i]
            yield i, j, way, low
            p, q = (end, u) if way else (u, end)
            low = b + self.step[e, p] + self.leave[q, e + 1] + run[end] - run[u]
            yield u, v, way, low

    def moves(self, size, limit, begin=0):
        """Places for every short piece that may cost less than `limit`.

        Each row is (piece, place in the order without it, turned around), in that
        order. Pieces in front of `begin` are left out.
        """
        found = []
        for i, j, way, low in self.pieces(size, begin):
            k = np.flatnonzero(low <= limit)
            found.append(np.stack([i[k], j[k], np.full(len(k), way)], axis=1))
        found = np.concatenate(found)
        return found[np.lexsort(found.T[::-1])]

    def stretches(self):
        """All (from, up to) and their cost when turned around."""
        i, j = _stretches(len(self.order))
        low = self.base[i] + self.enter[i, j - 1] + self.back[j - 1] - self.back[i]
        low += self.leave[i, j] + self.tail[j]
        return i, j, low

    def turns(self, limit):
        """Stretches (from, up to) that may cost less than `limit` turned around."""
        i, j, low = self.stretches()
        k = np.flatnonzero(low <= limit)
        return list(zip(i[k].tolist(), j[k].tolist()))


class _Tour(_Bounds):
    """One order with the cost of every beginning and every ending.

    A changed order shares its beginning and its ending with the present one. Only the
    part between them is new, so most changes are refused after a few additions. Sums
    in another sequence differ in the last digits. `SAFE` covers that, and whatever
    passes is measured again from the start.
    """

    SAFE = 1e-7

    def __init__(self, order, table, first, open_, known=None):
        super().__init__(order, table.near, open_)
        self.table, self.cost, self.first = table, table.cost, first
        cost = table.cost
        n = len(order)
        # `known` is a tour with the same places in front of `i` and from `j` on.
        before, i, j = known or (None, 0, n)
        self.ahead = before.ahead[:i] if i else [first[order[0]]]
        state = self.ahead[-1]
        for k in range(len(self.ahead), n):
            state = np.minimum.reduce(state[:, None] + cost[order[k - 1]][order[k]])
            self.ahead.append(state)
        self.behind = before.behind[j:][::-1] if j < n else [np.zeros(len(state))]
        rest = self.behind[-1]
        for i in range(n - 1 - len(self.behind), -1, -1):
            rest = (cost[order[i]][order[i + 1]] + rest[None]).min(axis=1)
            self.behind.append(rest)
        self.behind.reverse()

    def together(self, count):
        """Whether to measure this many changes at once."""
        size = self.table.size
        return size <= BROAD and count > MANY * max(1, (size / 8) ** 2)

    def screen(self, found, limit):
        """Changes from `found` that may cost less than `limit`, in the same sequence.

        `found` holds (start, stop, turned, extra), see `_Runs`. Many changes are
        measured at once. The result is exact up to rounding, which `SAFE` covers.
        """
        if self.runs is None:
            self.runs = _Runs(self, *self.was)
        self.was = ()
        return self.runs.below(found, limit)

    # Tables of this order, and the tables of the order before with the changed part.
    runs, was = None, ()

    def follow(self, order, i, j):
        """The tour after a change that keeps every place outside `i` to `j`."""
        new = _Tour(order, self.table, self.first, self.open, known=(self, i, j))
        if self.runs is not None:
            new.was = self.runs, i, j
        elif self.was:
            runs, a, b = self.was
            new.was = runs, min(a, i), max(b, j)
        return new

    def value(self, i, middle, j):
        cost, order = self.cost, self.order
        if i:
            state = self.ahead[i - 1]
            last = order[i - 1]
        else:
            state, last = self.first[middle[0]], middle[0]
            middle = middle[1:]
        for b in middle:
            state = np.minimum.reduce(state[:, None] + cost[last][b])
            last = b
        if j < len(order):
            state = np.minimum.reduce(state[:, None] + cost[last][order[j]])
            state = state + self.behind[j]
        return float(state.min())


class _Runs:
    """Cost of whole stretches of a tour, in both directions, from doubling tables.

    Entry `t` of level `m` is the cheapest way from every entry of object `t` to every
    entry of the object `2**m` places on. A stretch of any length takes a few of them.
    """

    def __init__(self, tour, before=None, begin=0, end=None):
        table = tour.table
        n = len(tour.order)
        end = n if end is None else end
        # The last axis counts places or changes. It is the long one, which is fast.
        self.table = table
        self.order, self.n = np.array(tour.order), n
        self.first = _even([tour.first[k] for k in tour.order], table.size)
        self.ahead = _even(tour.ahead, table.size)
        self.behind = _even(tour.behind, table.size)
        self.ways = []
        for a, b in ((0, 1), (1, 0)):
            # Only steps that touch a changed place differ from the tables before.
            low, high = 0, n - 2
            if before:
                low, high = max(0, begin - 1), min(n - 2, end - 1)
            t = np.arange(low, high + 1)
            part = self.steps(self.order[t + a], self.order[t + b])
            if before:
                step = before.ways[a][0].copy()
                step[:, :, low : high + 1] = part
            else:
                step = np.ascontiguousarray(part)
            levels = [step]
            while levels[-1].shape[2] > 2 ** (len(levels) - 1):
                last, far = levels[-1], 2 ** (len(levels) - 1)
                one, two = last[:, :, :-far], last[:, :, far:]
                if a:
                    one, two = two, one
                if before:
                    level = before.ways[a][len(levels)].copy()
                    size = level.shape[2]
                    part = slice(max(0, low - 2 * far + 1), min(size, high + 1))
                    level[:, :, part] = _join(one[:, :, part], two[:, :, part])
                else:
                    level = _join(one, two)
                levels.append(level)
            self.ways.append(levels)

    def steps(self, a, b):
        """Costs from object `a[k]` to object `b[k]`, with `k` as the last axis."""
        return self.table.steps(a, b)

    def pair(self, state, a, b):
        """State after the step from place `a[k]` to place `b[k]`, for every change."""
        part = self.steps(self.order[a], self.order[b])
        return np.minimum.reduce(np.add(part, state[:, None], order="C"), axis=0)

    def run(self, state, start, stop, turned):
        """State after passing the places from `start` to `stop`, or back."""
        for way in (0, 1):
            mine = np.flatnonzero(turned == way)
            if not len(mine):
                continue
            here = (stop if way else start)[mine].copy()
            left = (stop - start)[mine].copy()
            part = state[:, mine]
            for m in range(len(self.ways[way]) - 1, -1, -1):
                use = np.flatnonzero(left >= 2**m)
                if not len(use):
                    continue
                at = here[use] - (2**m if way else 0)
                part[:, use] = _push(part[:, use], self.ways[way][m], at)
                here[use] += -(2**m) if way else 2**m
                left[use] -= 2**m
            state[:, mine] = part
        return state

    def below(self, found, limit):
        """Numbers of the changes that may cost less than `limit`, one at a time."""
        begin = 0
        for part in self.measured(np.asarray(found, dtype=np.int64)):
            yield from (begin + np.flatnonzero(part < limit)).tolist()
            begin += len(part)

    def costs(self, found):
        """Cost of every change."""
        return np.concatenate([np.zeros(0), *self.measured(found)])

    def measured(self, found, chunk=512):
        """Costs of the changes, some hundred at a time."""
        for begin in range(0, len(found), chunk):
            part = found[begin : begin + chunk]
            i, j = part[:, 0], part[:, 1]
            state = None
            last = i - 1
            for start, stop, turned in ((2, 3, 4), (5, 6, 7)):
                a, b, way = part[:, start], part[:, stop], part[:, turned]
                has = b >= a
                enter = np.where(way == 1, b, a)
                if state is None:
                    state = self.first[:, enter]
                    go = np.flatnonzero(i > 0)
                    if len(go):
                        begun = self.ahead[:, i[go] - 1]
                        state[:, go] = self.pair(begun, last[go], enter[go])
                    state = self.run(state, a, b, way)
                    last = np.where(way == 1, a, b)
                    continue
                go = np.flatnonzero(has)
                if len(go):
                    moved = self.pair(state[:, go], last[go], enter[go])
                    state[:, go] = self.run(moved, a[go], b[go], way[go])
                    last = np.where(has, np.where(way == 1, a, b), last)
            go = np.flatnonzero(j < self.n)
            if len(go):
                done = self.pair(state[:, go], last[go], j[go])
                state[:, go] = done + self.behind[:, j[go]]
            yield state.min(axis=0)


def _even(rows, size):
    """Rows of different length as columns of one table. Missing entries cost `inf`."""
    out = np.full((len(rows), size), np.inf)
    for k, row in enumerate(rows):
        out[k, : len(row)] = row
    return np.ascontiguousarray(out.T)


def _join(one, two):
    """Cheapest way through two tables after one another."""
    out = one[:, 0, None] + two[0, None]
    for k in range(1, one.shape[1]):
        np.minimum(out, one[:, k, None] + two[k, None], out=out)
    return out


def _push(state, table, at):
    """Cheapest state after one table each."""
    way = table.take(at, axis=2)
    way += state[:, None]
    return np.minimum.reduce(way, axis=0)


def _choices(order, cost, first):
    """The best entry of every object. `cost(a, b)` is the table for two objects."""
    state, back = first[order[0]], []
    for a, b in zip(order, order[1:]):
        table = state[:, None] + cost(a, b)
        back.append(table.argmin(axis=0))
        state = table.min(axis=0)
    pick = [int(state.argmin())]
    for row in reversed(back):
        pick.append(int(row[pick[-1]]))
    return pick[::-1]


def _allowed(order, stops, place):
    for i in order:
        for b in stops[i].after:
            if b in place and place[b] > place[stops[i].key]:
                return False
    return True


def arrange(
    stops,
    blocks,
    *,
    start=None,
    rounds=6,
    kicks=12,
    memo=None,
    earlier=None,
    tries=None,
    ties=None,
):
    """Return (ordered keys, chosen entry points, report).

    `blocks` is the thread order. `after` names objects that must be sewn earlier.
    `memo` keeps what is known about each thread. Only calls with the same stops may
    share one. Another thread order then repeats no search that it has already done.
    `earlier` keeps the last order of every crowded thread. Later searches start there.
    `tries` limits the work on a crowded thread, to compare many thread orders.
    `ties(group, color)` tells which objects of one thread need no cut between them.
    """
    result, picks, chosen = [], [], []
    here = np.array([start if start is not None else (0.0, 0.0)])
    begin = here[0]
    for color in blocks:
        group = [s for s in stops if s.color == color]
        if not group:
            continue
        key = color, here.tobytes(), rounds, kicks, not result, tries
        known = {} if memo is None else memo
        if key not in known:
            if len(group) > (SHARE if len(stops) > LARGE else CROWD):
                known[key] = _crowded(
                    group,
                    color,
                    here,
                    known,
                    earlier,
                    not result,
                    rounds,
                    tries or (LESS if len(stops) > FULLEST else SHAKES),
                    ties,
                )
            else:
                table = known.get(color) or _Table(group, ties and ties(group, color))
                known[color] = table
                known[key] = _block(group, here, rounds, kicks, table, not result)
        order, slots = known[key]
        for i, k in zip(order, slots):
            result.append(group[i].key)
            picks.append(tuple(map(float, group[i].entries[k])))
            chosen.append((group[i], k))
        here = group[order[-1]].exits[slots[-1]][None]
    moves = [
        float(np.abs(a.exits[i] - b.entries[k]).max())
        for (a, i), (b, k) in zip(chosen, chosen[1:])
    ]
    return (
        result,
        picks,
        dict(
            slots=[k for _, k in chosen],
            long_moves=[
                [a.key, b.key, round(m, 2)]
                for (a, _), (b, _), m in zip(chosen, chosen[1:], moves)
                if m > SHORT
            ],
            longest_move_mm=round(max(moves, default=0.0), 2),
            # A controller that counts jumps would read this first move as a cut.
            opens_far=bool(chosen)
            and float(np.abs(begin - np.array(picks[0])).max()) > OPENING,
            moves_over_two_jumps=sum(m > 24.2 for m in moves),
            moves_over_three_jumps=sum(m > 36.3 for m in moves),
            total_move_mm=round(math.fsum(moves), 1),
        ),
    )


def _crowded(group, color, here, known, earlier, opening, rounds, tries, ties=None):
    """Order of one thread with many objects, from its last order if there is one."""
    from .crowded_order import Crowd

    crowd = known.get(color) or Crowd(group, ties and ties(group, color))
    known[color] = crowd
    begin = None
    if earlier and color in earlier:
        at = {s.key: i for i, s in enumerate(group)}
        begin = [at[k] for k in earlier[color]]
    # A short trial of another thread order takes no fresh starts.
    found = crowd.order(here, opening, begin, quick=rounds <= 3, tries=tries)
    if earlier is not None:
        earlier[color] = [group[i].key for i in found[0]]
    return found


class _Table:
    """Cost between every two objects of one thread, and the cheapest of each."""

    def __init__(self, group, tie=None):
        self.wide = None
        self.size = max(len(s.entries) for s in group)
        self.cost = [[_price(_hop(a.exits, b.entries)) for b in group] for a in group]
        if tie is not None:
            for i, a in enumerate(group):
                for k, b in enumerate(group):
                    way = tie[i, : len(a.exits), k][:, None]
                    if way.any():
                        hop = _hop(a.exits, b.entries)
                        self.cost[i][k] = _linked(hop, self.cost[i][k], way)
        self.near = np.array([[c.min() for c in row] for row in self.cost])

    def steps(self, a, b):
        """Costs from object `a[k]` to object `b[k]`, with `k` as the last axis."""
        n = len(self.cost)
        if self.wide is None:
            # All costs in one array of equal tables, by first times count plus second.
            self.wide = np.full((n, n, self.size, self.size), np.inf)
            for i, row in enumerate(self.cost):
                for k, part in enumerate(row):
                    self.wide[i, k, : part.shape[0], : part.shape[1]] = part
            self.wide = self.wide.reshape(-1, self.size, self.size)
        return self.wide.take(a * n + b, axis=0).transpose(1, 2, 0)


def _block(group, here, rounds, kicks, table, opening=False):
    n = len(group)
    keys = {s.key: i for i, s in enumerate(group)}
    for s in group:
        s.after = {k for k in s.after if k in keys}
    cost, near = table.cost, table.near
    # Reaching the first object follows a thread change, which has the same limit.
    first = [_price(_hop(here, s.entries))[0] for s in group]
    if opening:
        first = [
            f + np.where(_hop(here, s.entries)[0] > OPENING, 500, 0)
            for f, s in zip(first, group)
        ]
    begun = []
    seeds = sorted(range(n), key=lambda i: (first[i].min(), i))[:4]
    for seed in seeds:
        if group[seed].after:
            continue
        order, left = [seed], set(range(n)) - {seed}
        while left:
            done = {group[i].key for i in order}
            ready = [i for i in left if group[i].after <= done]
            if not ready:
                order = None
                break
            i = min(ready, key=lambda i: (near[order[-1], i], i))
            order.append(i)
            left.remove(i)
        if order:
            begun.append((_score(order, cost, first), order))
    if not begun:
        order, left = [], set(range(n))
        while left:
            done = {group[i].key for i in order}
            ready = [i for i in left if group[i].after <= done]
            if not ready:
                raise ValueError("contradictory object order")
            order.append(min(ready, key=lambda i: (first[i].min(), i)))
            left.remove(order[-1])
        begun = [(_score(order, cost, first), order)]
    open_ = np.array([float(f.min()) for f in first])
    tied = any(s.after for s in group)

    def allowed(trial):
        if not tied:
            return True
        place = {group[k].key: at for at, k in enumerate(trial)}
        return _allowed(trial, group, place)

    def better(tour, i, middle, j, value):
        if tour.value(i, middle, j) >= value - 1e-6 + tour.SAFE:
            return None
        trial = tour.order[:i] + middle + tour.order[j:]
        if not allowed(trial):
            return None
        new = _score(trial, cost, first)
        return (new, trial) if new < value - 1e-6 else None

    def refine(value, order):
        """Move short pieces and turn stretches around until nothing helps."""
        tour = _Tour(order, table, first, open_)
        # The bounds are exact up to rounding. Most orders end there.
        slack = 1e-6 + tour.SAFE
        for _ in range(rounds):
            changed = False
            for size in range(1, min(3, n) + 1):
                begin = 0
                while begin is not None:
                    left, begin = begin, None
                    found = tour.moves(size, value + slack, left)
                    ahead = range(len(found))
                    if tour.together(len(found)):
                        ahead = tour.screen(_moved(size, *found.T), value)
                    for i, j, way in (found[k].tolist() for k in ahead):
                        order = tour.order
                        piece = order[i : i + size]
                        if way:
                            piece = piece[::-1]
                        if j < i:
                            got = j, piece + order[j:i], i + size
                        else:
                            got = i, order[i + size : j + size] + piece, j + size
                        new = better(tour, *got, value)
                        if new is not None:
                            value, changed = new[0], True
                            tour = tour.follow(new[1], got[0], got[2])
                            # One move for each piece. Go on with the next piece.
                            begin = i + 1
                            break
            after = 0, 0
            while after is not None:
                left, after = after, None
                found = [m for m in tour.turns(value + slack) if m >= left]
                ahead = range(len(found))
                if tour.together(len(found)):
                    spans = [(i, j, i, j - 1, 1, 0, -1, 0) for i, j in found]
                    ahead = tour.screen(spans, value)
                for i, j in (found[k] for k in ahead):
                    new = better(tour, i, tour.order[i:j][::-1], j, value)
                    if new is not None:
                        value, changed = new[0], True
                        tour = tour.follow(new[1], i, j)
                        after = i, j + 1
                        break
            if not changed:
                break
        return value, tour.order

    begun = sorted((v, tuple(o)) for v, o in begun)
    value, order = min(refine(v, list(o)) for v, o in dict.fromkeys(begun))
    if n >= 8 and kicks:
        # Exchange two stretches and refine again. The fixed seed keeps this repeatable.
        dice = random.Random(n)
        for _ in range(kicks):
            a, b, c = sorted(dice.sample(range(1, n), 3))
            trial = order[:a] + order[b:c] + order[a:b] + order[c:]
            if not allowed(trial):
                continue
            got = refine(_score(trial, cost, first), trial)
            if got[0] < value - 1e-6:
                value, order = got
    return order, _choices(order, lambda a, b: cost[a][b], first)


def _spread(count, most=None):
    """Up to `most` evenly spread numbers below `count`."""
    most = most or FEW
    if count <= most:
        return np.arange(count)
    return np.arange(most) * count // most


def block_orders(blocks, needs, limit=48):
    """Thread orders that respect `needs`, the given one first. Bounded."""
    out = [list(blocks)]

    def grow(done, left):
        if len(out) >= limit:
            return
        if not left:
            if done != out[0]:
                out.append(done)
            return
        for c in left:
            if not needs.get(c, set()) & set(left):
                grow([*done, c], [v for v in left if v != c])

    grow([], list(blocks))
    return out


def openers(stops, blocks, needs, start=(0.0, 0.0)):
    """The given thread order with another thread first, the nearest one at the start.

    Only threads that no layer holds back, and that begin near enough for a first move.
    """
    near = {}
    for s in stops:
        if not s.after:
            far = float(np.abs(s.entries - np.array(start)).max(axis=1).min())
            near[s.color] = min(far, near.get(s.color, math.inf))
    ready = [
        c
        for c in blocks[1:]
        if not needs.get(c, set()) & set(blocks) - {c}
        and near.get(c, math.inf) <= OPENING
    ]
    ready.sort(key=lambda c: near[c])
    return [[c, *(b for b in blocks if b != c)] for c in ready]


def rank(report):
    """Compare two travel plans. Moves that no cut marker can carry count first."""
    return (
        report["opens_far"],
        report["moves_over_three_jumps"],
        report["moves_over_two_jumps"],
        report["total_move_mm"],
    )
