"""Order of many objects in one thread, from near neighbors only.

The full search in `object_order` compares every object with every place. That grows
with the square of their number, and each improvement starts it again. Here an object is
only tried next to the few objects that lie closest to it. One pass finds improvements
everywhere and applies all that do not touch each other.

The search has two parts. In the first one every step chooses its cheapest entry. The
second one measures each change exactly, because the place where an object is entered
decides where it is left. Layer relations are hard limits in both.
"""

import random

import numpy as np

from .object_order import (
    CUT,
    FEW,
    OPENING,
    SHAKES,
    SHORT,
    _choices,
    _even,
    _hop,
    _linked,
    _price,
    _Runs,
    _spread,
)

# Neighbors tried for each end of a piece.
CLOSE = 8
# Longest piece that is moved to another place.
PIECE = 3
LITTLE = 1e-6
# Above this many objects, fewer entries of each are searched. The cost of the exact
# part grows with their third power.
MANY = 500
FEWER = 4
# Threads up to this size are searched from several first objects.
FULL = 150
STARTS = 5
# Cost of one cut with the longest move that every cut marker can carry.
FINE = CUT + SHORT


class Links:
    """Objects that must be sewn before others, as pairs of numbers."""

    def __init__(self, group):
        at = {s.key: i for i, s in enumerate(group)}
        pairs = [(at[k], i) for i, s in enumerate(group) for k in s.after if k in at]
        self.first, self.then = np.array(sorted(pairs), dtype=np.int64).reshape(-1, 2).T
        self.any = len(self.first) > 0

    def hold(self, place):
        return bool((place[self.first] < place[self.then]).all())

    def limits(self, place, n):
        """For every place: the last place of its needs and the first that needs it."""
        need = np.full(n + 2, -1, dtype=np.int64)
        wait = np.full(n + 2, n + 2, dtype=np.int64)
        a, b = place[self.first], place[self.then]
        np.maximum.at(need, b, a)
        np.minimum.at(wait, a, b)
        return need, wait


class Ranges:
    """Largest value of any stretch, from doubling tables."""

    def __init__(self, values):
        self.levels = [values]
        while 2 ** len(self.levels) <= len(values):
            last, far = self.levels[-1], 2 ** (len(self.levels) - 1)
            self.levels.append(np.maximum(last[:-far], last[far:]))

    def most(self, a, b):
        """Largest value from `a` up to and with `b`, for arrays with `b >= a`."""
        size = b - a + 1
        level = np.floor(np.log2(size)).astype(np.int64)
        out = np.empty(len(a), dtype=self.levels[0].dtype)
        for k in np.unique(level).tolist():
            pick = level == k
            row = self.levels[k]
            out[pick] = np.maximum(row[a[pick]], row[b[pick] - 2**k + 1])
        return out


class Search:
    """One order as a round trip through an extra object `n`, its open start and end."""

    def __init__(self, near, open_, links):
        n = len(near)
        self.n, self.links = n, links
        self.cost = np.zeros((n + 1, n + 1))
        self.cost[:n, :n] = near
        self.cost[n, :n] = open_
        reach = near.copy()
        np.fill_diagonal(reach, np.inf)
        k = min(CLOSE, n - 1)
        before = np.argpartition(reach, k - 1, axis=0)[:k].T
        after = np.argpartition(reach, k - 1, axis=1)[:, :k]
        ends = np.full((n, 1), n)
        # The best neighbors in front of and behind every object, and the open ends.
        self.before = np.vstack(
            [np.hstack([np.sort(before, 1), ends]), [[n] * (k + 1)]]
        )
        self.after = np.vstack([np.hstack([np.sort(after, 1), ends]), [[n] * (k + 1)]])

    def load(self, order):
        n, cost = self.n, self.cost
        self.s = s = np.concatenate([[n], order, [n]])
        self.place = np.empty(n + 1, dtype=np.int64)
        self.place[s[:-1]] = np.arange(n + 1)
        self.go = np.concatenate([[0.0], np.cumsum(cost[s[:-1], s[1:]])])
        self.back = np.concatenate([[0.0], np.cumsum(cost[s[1:], s[:-1]])])
        if self.links.any:
            self.need, self.wait = self.links.limits(self.place, n)
            self.needs = Ranges(self.need)
        return self.go[-1]

    def changes(self, some=None, least=None):
        """(kind, i, e, j, gain): turn i..e in place, or move it behind place j.

        With `least`, only those that gain more than it. The sequence stays the same.
        """
        n, s, cost, place = self.n, self.s, self.cost, self.place
        some = np.arange(1, n + 1) if some is None else some
        # Turn a stretch around. One of its new neighbors is a near one.
        e = place[self.after[s[some - 1]]]
        e2 = place[self.after[s[some]]] - 1
        e = np.concatenate([e, np.where(e2 < 0, n, e2)])
        i = np.broadcast_to(np.concatenate([some, some])[:, None], e.shape)
        ok = (e > i) & (e <= n)
        i, e = i[ok], e[ok]
        before, first, last, after = s[i - 1], s[i], s[e], s[e + 1]
        gain = cost[before, first] + cost[last, after]
        gain -= cost[before, last] + cost[first, after]
        gain += (self.go[e] - self.go[i]) - (self.back[e] - self.back[i])
        if least is not None:
            ok = gain > least
            i, e, gain = i[ok], e[ok], gain[ok]
        rows, gains = [np.stack([np.zeros_like(i), i, e, i - 1])], [gain]
        # Short pieces of every length, straight and turned, all at once.
        ways = [(1, 0), *((size, t) for size in range(2, PIECE + 1) for t in (0, 1))]
        ways = [w for w in ways if w[0] < n]
        if not ways:
            return rows[0].T, gain
        fits = [some[some + size - 1 <= n] for size, _ in ways]
        i, count = np.concatenate(fits), [len(v) for v in fits]
        size, turned = (np.repeat(v, count) for v in zip(*ways))
        e = i + size - 1
        a, b, front, behind = s[i], s[e], s[i - 1], s[e + 1]
        gone = cost[front, a] + cost[b, behind] - cost[front, behind]
        inner = (self.back[e] - self.back[i]) - (self.go[e] - self.go[i])
        head, last = np.where(turned, b, a), np.where(turned, a, b)
        j = np.hstack(
            [place[self.before[head]], (place[self.after[last]] - 1) % (n + 1)]
        )
        row, column = np.nonzero((j < i[:, None] - 1) | (j > e[:, None]))
        j = j[row, column]
        head, last, x, y = head[row], last[row], s[j], s[j + 1]
        gain = gone[row] + cost[x, y]
        gain -= cost[x, head] + cost[last, y]
        gain -= np.where(turned, inner, 0.0)[row]
        if least is not None:
            ok = np.flatnonzero(gain > least)
            row, j, gain = row[ok], j[ok], gain[ok]
        rows.append(np.stack([1 + turned[row], i[row], e[row], j]))
        gains.append(gain)
        return np.concatenate(rows, axis=1).T, np.concatenate(gains)

    def allowed(self, moves):
        """Changes that keep every layer relation."""
        if not self.links.any or not len(moves):
            return np.ones(len(moves), dtype=bool)
        kind, i, e, j = moves.T
        ok = np.ones(len(moves), dtype=bool)
        turned = np.flatnonzero((kind != 1) & (e > i))
        # Nothing inside a turned stretch may need another object of that stretch.
        ok[turned] = self.needs.most(i[turned], e[turned]) < i[turned]
        ahead = np.flatnonzero((kind > 0) & (j < i))
        ok[ahead] &= self.needs.most(i[ahead], e[ahead]) <= j[ahead]
        later = np.flatnonzero((kind > 0) & (j > e))
        if len(later):
            wait = np.full(len(later), self.n + 2)
            for k in range(PIECE):
                spot = np.minimum(i[later] + k, e[later])
                # A member of the piece itself moves along.
                w = self.wait[spot]
                inside = w <= e[later]
                if inside.any():
                    w = np.where(inside, self._beyond(spot, e[later]), w)
                wait = np.minimum(wait, w)
            ok[later] &= wait > j[later]
        return ok

    def _beyond(self, spot, end):
        """First place behind `end` that needs the object at `spot`."""
        first, then = self.place[self.links.first], self.place[self.links.then]
        out = np.full(len(spot), self.n + 2)
        for k, (p, e) in enumerate(zip(spot.tolist(), end.tolist())):
            far = then[(first == p) & (then > e)]
            if len(far):
                out[k] = far.min()
        return out

    def around(self, awake, reach):
        """Places up to `reach` steps from the given objects."""
        spots = self.place[awake]
        some = np.unique(np.concatenate([spots + d for d in range(-reach, reach + 1)]))
        return some[(some >= 1) & (some <= self.n)]

    def ends(self, moves):
        """Objects that got a new neighbor through these changes."""
        kind, i, e, j = np.array(moves).T
        spots = np.concatenate([i - 1, i, e, e + 1, j, np.minimum(j + 1, self.n + 1)])
        found = np.unique(self.s[spots])
        return found[found < self.n]

    def apply(self, moves):
        """The order after changes that do not touch each other."""
        s = self.s.copy()
        for kind, i, e, j in moves:
            if kind == 0:
                s[i : e + 1] = self.s[i : e + 1][::-1]
                continue
            piece = self.s[i : e + 1]
            if kind == 2:
                piece = piece[::-1]
            if j < i:
                s[j + 1 : e + 1] = np.concatenate([piece, self.s[j + 1 : i]])
            else:
                s[i : j + 1] = np.concatenate([self.s[e + 1 : j + 1], piece])
        return s[1:-1]


def span(move):
    """First and last step of an order that a change replaces."""
    kind, i, e, j = move
    if kind == 0:
        return i - 1, e
    return (j, e) if j < i else (i - 1, j)


def apart(moves, most=400):
    """The first changes, best first, whose stretches do not overlap."""
    taken, out = [], []
    for move in moves[:most]:
        a, b = span(move)
        if all(b < c or a > d for c, d in taken):
            taken.append((a, b))
            out.append(move)
    return out


def _still(search, moves, good, chosen):
    """Objects to look at again: around every change made, and every one put off."""
    left = moves[good[: 4 * len(chosen) + 40]]
    return np.union1d(search.ends(chosen), search.ends(left))


def descend(search, order, awake=None, rounds=2000):
    """Improve an order until no near change helps. Returns (cost, order).

    With `awake`, only the surroundings of those objects are searched.
    """
    value, everywhere = search.load(order), awake is None
    for _ in range(rounds):
        some = None if awake is None else search.around(awake, 2)
        moves, gain = search.changes(some, LITTLE)
        good = np.flatnonzero(search.allowed(moves))
        if not len(good):
            if awake is None or not everywhere:
                break
            awake = None
            continue
        good = good[np.argsort(-gain[good], kind="stable")]
        chosen = apart(moves[good].tolist())
        order, awake = search.apply(chosen), _still(search, moves, good, chosen)
        value = search.load(order)
    return value, order


def _groups(close):
    """Number of groups that hang together through close neighbors."""
    close, left, count = close | close.T, np.ones(len(close), dtype=bool), 0
    while left.any():
        count += 1
        new = np.zeros(len(close), dtype=bool)
        new[left.argmax()] = True
        while new.any():
            left &= ~new
            new = close[new].any(axis=0) & left
    return count


def begin(near, open_, links, seed=0):
    """Always the nearest object whose needs are sewn already.

    `seed` counts through the objects that can come first, the nearest one first.
    """
    n = len(near)
    missing = np.bincount(links.then, minlength=n) if links.any else np.zeros(n, int)
    out = {}
    for a, b in zip(links.first.tolist(), links.then.tolist()):
        out.setdefault(a, []).append(b)
    shut = np.where(missing > 0, np.inf, 0.0)
    row, order = open_, []
    for step in range(n):
        i = int(np.argmin(row + shut))
        if seed and not step:
            free = np.argsort(row + shut, kind="stable")
            free = free[np.isfinite(shut[free])]
            i = int(free[seed * len(free) // STARTS]) if len(free) else i
        if not np.isfinite(shut[i]):
            raise ValueError("contradictory object order")
        order.append(i)
        shut[i] = np.inf
        for b in out.get(i, ()):
            missing[b] -= 1
            if not missing[b]:
                shut[b] = 0.0
        row = near[i]
    return np.array(order)


def shake(search, value, order, tries, dice):
    """Exchange two neighboring stretches, repair the surroundings, keep the better."""
    n = search.n
    far = max(2, min(50, n // 3))
    for _ in range(tries):
        a = dice.randrange(0, n - 2)
        b = a + dice.randint(1, min(far, n - a - 1))
        c = b + dice.randint(1, min(far, n - b)) if b < n else b
        if c <= b:
            continue
        trial = np.concatenate([order[:a], order[b:c], order[a:b], order[c:]])
        if search.links.any:
            place = np.empty(n + 1, dtype=np.int64)
            place[trial] = np.arange(n)
            if not search.links.hold(place):
                continue
        # The objects on both sides of the three new steps.
        middle = a + c - b
        ends = {max(a - 1, 0), a, middle - 1, middle, c - 1, min(c, n - 1)}
        got = descend(search, trial, awake=trial[sorted(ends)])
        if got[0] < value - LITTLE:
            value, order = got
    return value, order


class Tour:
    """One order with the exact cost of every beginning and every ending."""

    def __init__(self, order, table, first):
        self.order, self.table, self.first = order.tolist(), table, first
        steps = table.steps(order[:-1], order[1:]).transpose(2, 0, 1)
        state = first[order[0]]
        self.ahead = [state]
        for step in steps:
            state = np.minimum.reduce(state[:, None] + step)
            self.ahead.append(state)
        rest = np.zeros(table.size)
        self.behind = [rest]
        for step in steps[::-1]:
            rest = np.minimum.reduce(step + rest, axis=1)
            self.behind.append(rest)
        self.behind.reverse()
        self.value = float(state.min())
        # What each step costs more than with its cheapest entries.
        pick, paid = int(state.argmin()), []
        for state, step in zip(self.ahead[-2::-1], steps[::-1]):
            ways = state + step[:, pick]
            last, pick = pick, int(ways.argmin())
            paid.append(step[pick, last])
        # Steps that no cut marker may be able to carry.
        self.long = sum(v > FINE for v in paid)
        near = table.near[order[:-1], order[1:]]
        self.slack = np.concatenate([[0.0], np.array(paid[::-1]) - near, [0.0]])


def _stretches(moves):
    """Changes as a replaced part and two stretches of the old order, see `_Runs`."""
    kind, i, e, j = moves.T
    i, e = i - 1, e - 1
    none = np.zeros_like(i)
    way = (kind == 2).astype(np.int64)
    turn = np.stack([i, e + 1, i, e, none + 1, none, none - 1, none], axis=1)
    front = np.stack([j, e + 1, i, e, way, j, i - 1, none], axis=1)
    later = np.stack([i, j, e + 1, j - 1, none, i, e, way], axis=1)
    moved = np.where((j <= i)[:, None], front, later)
    return np.where((kind == 0)[:, None], turn, moved)


def finish(search, table, first, order, rounds=1000):
    """Improve an order with its exact cost until no near change helps.

    Returns the `Tour` through the best order.
    """
    tour, awake = Tour(order, table, first), None
    for _ in range(rounds):
        search.load(order)
        some = None if awake is None else search.around(awake, 3)
        moves, gain = search.changes(some)
        # A change wins what its new steps save, and at most the slack around them.
        slack = np.convolve(tour.slack, np.ones(5), "same")
        _, i, e, j = moves.T
        gain = gain + slack[i - 1] + slack[e] + slack[np.minimum(j, len(slack) - 1)]
        moves = moves[gain > LITTLE]
        moves = np.unique(moves[search.allowed(moves)], axis=0)
        gain = tour.value - _Runs(tour).costs(_stretches(moves))
        good = np.flatnonzero(gain > LITTLE)
        if not len(good):
            if awake is None:
                break
            awake = None
            continue
        good = good[np.argsort(-gain[good], kind="stable")]
        chosen = apart(moves[good].tolist())
        while True:
            trial = search.apply(chosen)
            new = Tour(trial, table, first)
            # Two changes can disagree about an entry between them. The best one alone
            # is always an improvement.
            if len(chosen) == 1 or new.value <= tour.value - gain[good[0]] + LITTLE:
                break
            chosen = chosen[: len(chosen) // 2]
        if new.value >= tour.value:
            break
        order, tour, awake = trial, new, _still(search, moves, good, chosen)
    return tour


class Crowd:
    """One thread with many objects. A few entries of each find the order.

    Costs between two objects are worked out when they are needed. A table of all pairs
    would take a gigabyte for two thousand objects.
    """

    def __init__(self, group, tie=None):
        self.group, self.links, self.tie = group, Links(group), tie
        most = FEW if len(group) <= MANY else FEWER
        self.few = [_spread(len(s.entries), most) for s in group]
        n, self.size = len(group), max(map(len, self.few))
        # A missing entry is infinitely far from everything.
        self.enter = np.full((n, self.size, 2), -np.inf)
        self.leave = np.full((n, self.size, 2), np.inf)
        for i, (s, k) in enumerate(zip(group, self.few)):
            self.enter[i, : len(k)] = s.entries[k]
            self.leave[i, : len(k)] = s.exits[k]
        if tie is not None:
            self.tied = np.zeros((n, self.size, n), dtype=bool)
            for i, k in enumerate(self.few):
                self.tied[i, : len(k)] = tie[i, k]
        self.near = np.empty((n, n))
        for i in range(0, n, 32):
            gap = self.leave[i : i + 32][:, None, :, None] - self.enter[None, :, None]
            gap = np.abs(gap)
            hop = np.maximum(gap[..., 0], gap[..., 1])
            self.near[i : i + 32] = _price(hop.min(axis=(2, 3)))
            if tie is not None:
                # The cheapest pair of places counts, with a cut or with a hidden way.
                low = hop.min(axis=3)
                own = self.tied[i : i + 32].transpose(0, 2, 1)
                low = _linked(low, np.full_like(low, np.inf), own).min(axis=2)
                self.near[i : i + 32] = np.minimum(self.near[i : i + 32], low)
        # Groups of objects that lie apart need at least this many long moves.
        self.gaps = _groups(self.near <= FINE) - 1

    def steps(self, a, b):
        """Costs from object `a[k]` to object `b[k]`, with `k` as the last axis."""
        gone, come = self.leave[a].T, self.enter[b].T
        gap = np.abs(gone[:, :, None] - come[:, None])
        hop = np.maximum(gap[0], gap[1])
        if self.tie is None:
            return _price(hop)
        return _linked(hop, _price(hop), self.tied[a, :, b].T[:, None])

    def order(self, here, opening, earlier=None, quick=False, tries=SHAKES):
        """(order, chosen entries) from the place `here`, for every object once."""
        whole = [_price(_hop(here, s.entries))[0] for s in self.group]
        if opening:
            whole = [
                f + np.where(_hop(here, s.entries)[0] > OPENING, 500, 0)
                for f, s in zip(whole, self.group)
            ]
        first = _even([f[k] for f, k in zip(whole, self.few)], self.size).T
        open_ = first.min(axis=1)
        search = Search(self.near, open_, self.links)
        if earlier is not None:
            order = finish(search, self, first, np.array(earlier)).order
            return order, _choices(order, self.exact, whole)
        n, starts, best = len(self.group), [], None
        for seed in range(1 if quick or n > FULL else STARTS):
            value, order = descend(search, begin(self.near, open_, self.links, seed))
            starts.append((value, order.tolist()))
        # The fixed seed keeps this repeatable.
        dice, tries = random.Random(n), min(tries, 2 * n)
        for k, (value, order) in enumerate(sorted(starts)):
            order = np.array(order)
            # A long move in a small thread depends on where it begins. Every start gets
            # the exchanges as long as a move is left that could be shorter.
            if not quick and (not k or best.long > self.gaps):
                value, order = shake(search, value, order, tries, dice)
            tour = finish(search, self, first, order)
            if best is None or (tour.value, tour.order) < (best.value, best.order):
                best = tour
        return best.order, _choices(best.order, self.exact, whole)

    def exact(self, a, b):
        """Costs between all entries of two objects."""
        hop = _hop(self.group[a].exits, self.group[b].entries)
        if self.tie is None:
            return _price(hop)
        return _linked(hop, _price(hop), self.tie[a, : len(hop), b][:, None])
