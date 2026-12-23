"""Object sequence with short moves after each cut.

DST controllers read a run of jumps as a cut. A long move after a cut therefore needs
more jump records than such a marker allows. This module keeps moves short by choosing
the object order and, for closed line tours, the entry point. Thread blocks and layer
relations are hard limits and are never traded for a shorter move.
"""

import math
import random
from dataclasses import dataclass, field

import numpy as np

# A jump record moves 12.1 mm per axis. Two of them are cheap in every profile.
SHORT = 23.5
# Three. A Brother count of five has no room for more after its own marker.
LONG = 35.5
# Six. The same holds for a count of eight, the largest one that is documented.
FAR = 71.5
# A cut takes about as long as this much extra travel, in millimeters.
CUT = 25.0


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


def _score(order, cost, first):
    """Best entry choice along a fixed order by dynamic programming."""
    state = first[order[0]]
    for a, b in zip(order, order[1:]):
        state = np.minimum.reduce(state[:, None] + cost[a][b])
    return float(state.min())


def _floor(order, near, open_):
    """No choice of entry points can make this order cheaper than this."""
    return open_[order[0]] + sum(near[a][b] for a, b in zip(order, order[1:]))


def _choices(order, cost, first):
    state, back = first[order[0]], []
    for a, b in zip(order, order[1:]):
        table = state[:, None] + cost[a][b]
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


def arrange(stops, blocks, *, start=None, rounds=6, kicks=12):
    """Return (ordered keys, chosen entry points, report).

    `blocks` is the thread order. `after` names objects that must be sewn earlier.
    """
    result, picks, chosen = [], [], []
    here = np.array([start if start is not None else (0.0, 0.0)])
    for color in blocks:
        group = [s for s in stops if s.color == color]
        if not group:
            continue
        order, slots = _block(group, here, rounds, kicks, opening=not result)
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
            moves_over_two_jumps=sum(m > 24.2 for m in moves),
            moves_over_three_jumps=sum(m > 36.3 for m in moves),
            total_move_mm=round(math.fsum(moves), 1),
        ),
    )


def _block(group, here, rounds, kicks, opening=False):
    n = len(group)
    keys = {s.key: i for i, s in enumerate(group)}
    for s in group:
        s.after = {k for k in s.after if k in keys}
    cost = [[_price(_hop(a.exits, b.entries)) for b in group] for a in group]
    # Reaching the first object follows a thread change, which has the same limit.
    first = [_price(_hop(here, s.entries))[0] for s in group]
    if opening:
        first = [
            f + np.where(_hop(here, s.entries)[0] > OPENING, 500, 0)
            for f, s in zip(first, group)
        ]
    near = np.array([[c.min() for c in row] for row in cost])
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
    table = near.tolist()
    open_ = [float(f.min()) for f in first]
    tied = any(s.after for s in group)

    def better(trial, value):
        # The bound is exact up to rounding. Most orders end here.
        if _floor(trial, table, open_) > value + 1e-6:
            return None
        if tied:
            place = {group[k].key: at for at, k in enumerate(trial)}
            if not _allowed(trial, group, place):
                return None
        new = _score(trial, cost, first)
        return new if new < value - 1e-6 else None

    def refine(value, order):
        """Move short pieces and turn stretches around until nothing helps."""
        for _ in range(rounds):
            changed = False
            for size in (1, 2, 3):
                for i in range(n - size + 1):
                    part = order[i : i + size]
                    rest = order[:i] + order[i + size :]
                    for j in range(len(rest) + 1):
                        if j == i:
                            continue
                        for piece in (part, part[::-1]) if size > 1 else (part,):
                            trial = rest[:j] + piece + rest[j:]
                            new = better(trial, value)
                            if new is not None:
                                value, order, changed = new, trial, True
                                break
                        else:
                            continue
                        break
            for i in range(n - 1):
                for j in range(i + 2, n + 1):
                    trial = order[:i] + order[i:j][::-1] + order[j:]
                    new = better(trial, value)
                    if new is not None:
                        value, order, changed = new, trial, True
            if not changed:
                break
        return value, order

    begun = sorted((v, tuple(o)) for v, o in begun)
    value, order = min(refine(v, list(o)) for v, o in dict.fromkeys(begun))
    if n >= 8 and kicks:
        # Exchange two stretches and refine again. The fixed seed keeps this repeatable.
        dice = random.Random(n)
        for _ in range(kicks):
            a, b, c = sorted(dice.sample(range(1, n), 3))
            trial = order[:a] + order[b:c] + order[a:b] + order[c:]
            if tied:
                place = {group[k].key: at for at, k in enumerate(trial)}
                if not _allowed(trial, group, place):
                    continue
            got = refine(_score(trial, cost, first), trial)
            if got[0] < value - 1e-6:
                value, order = got
    return order, _choices(order, cost, first)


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


def rank(report):
    """Compare two travel plans. Moves that no cut marker can carry count first."""
    return (
        report["moves_over_three_jumps"],
        report["moves_over_two_jumps"],
        report["total_move_mm"],
    )
