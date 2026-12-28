"""Continuous line embroidery from a branched stroke graph.

One connected drawing becomes one continuous needle path. Three routes are offered:

* ``double_running`` sews every line exactly twice, out and back, ending where it
  started. The return pass prefers holes between the outbound ones. This is not the
  same as retracing a finished path over its own penetrations.
* ``running`` sews every line once and retraces only what an odd junction forces.
* ``bean`` follows the ``running`` route with three passes per stitch.

Needle points are chosen on the 0.1 mm machine lattice, so later rounding cannot
move a validated stitch.
"""

import heapq
import math
from collections import Counter
from dataclasses import asdict, dataclass
from functools import cached_property, lru_cache

import numpy as np
import shapely
from shapely import buffer, covers, linestrings, polygons, prepare, union_all
from shapely.geometry import LineString, MultiLineString, Point
from shapely.ops import unary_union

from .recent import Recent

GRID = 10
THREAD = 0.4
# A line needs two penetrations. Shorter stitches break thread or tie knots.
STITCH = 0.5
# Needle points move to the machine grid. One grid step more survives that rounding.
ROOM = STITCH + 1 / GRID
# Thread covers more than this line shows. A little more is honest, much is not.
NARROW = 0.55 * THREAD


@dataclass(frozen=True)
class LineConfig:
    technique: str = "double_running"
    target: float = 1.8
    minimum: float = 0.5
    maximum: float = 3.0
    deviation: float = 0.05
    corridor: float = THREAD / 2
    step: float = 0.1
    spread: float = 0.0
    max_stitches: int = 60000

    def __post_init__(self):
        if self.technique not in ("double_running", "running", "bean"):
            raise ValueError("unknown line technique")
        values = (
            self.target,
            self.minimum,
            self.maximum,
            self.deviation,
            self.corridor,
            self.step,
            self.spread,
        )
        if not all(type(v) in (int, float) and math.isfinite(v) for v in values):
            raise ValueError("finite line settings required")
        if not (
            0.3 <= self.minimum <= self.target <= self.maximum <= 7
            and 0 < self.deviation < self.corridor <= 0.5
            and 0.05 <= self.step <= 0.2
            and 0 <= self.spread <= THREAD / 2
            and type(self.max_stitches) is int
            and self.max_stitches > 0
        ):
            raise ValueError("invalid line settings")


# Every second path is measured again some hundred others later. The areas are small.
_IMPRINTS = Recent(1500)


def _strips(p, half):
    """One flat strip for each leg: the corners and the order of `buffer`, bit by bit."""
    step = p[1:] - p[:-1]
    size = np.sqrt(step[:, 0] * step[:, 0] + step[:, 1] * step[:, 1])
    if not (size > 1e-6).all():
        # What a leg without length becomes is left to the library.
        legs = linestrings(np.stack([p[:-1], p[1:]], axis=1))
        return buffer(legs, half, cap_style="flat")
    x, y = half * step[:, 0] / size, half * step[:, 1] / size
    left, right = np.stack([-y, x], axis=1), np.stack([y, -x], axis=1)
    a, b = p[:-1], p[1:]
    return polygons(np.stack([b + left, b + right, a + right, a + left, b + left], 1))


def imprint(needles, *, width=THREAD):
    """Area under the sewn thread, as one flat strip per stitch.

    This is the same measure the DST audit applies to decoded stitches. An estimate
    here can therefore not be more generous than the final check.
    """
    p = np.asarray(needles, dtype=float)

    def make():
        return union_all(_strips(p, width / 2))

    # One path is measured by its technique, by a repair and by the final report.
    return _IMPRINTS.get((p.tobytes(), width), make)


@dataclass(frozen=True)
class Line:
    """A stroke in millimeters. `width` is the drawn width, not a stitch width."""

    a: int
    b: int
    points: tuple[tuple[float, float], ...]
    width: float

    # Route searches ask for it millions of times on a large drawing.
    @cached_property
    def length(self):
        return math.fsum(map(math.dist, self.points, self.points[1:]))


def _heading(points, forward, *, leaving):
    """Unit direction over the first or last half millimeter of a line."""
    p = points if forward else points[::-1]
    if not leaving:
        p = p[::-1]
    a = p[0]
    walked = 0.0
    b = p[-1]
    for u, v in zip(p, p[1:]):
        walked += math.dist(u, v)
        if walked >= 0.5:
            b = v
            break
    d = math.dist(a, b) or 1.0
    x, y = (b[0] - a[0]) / d, (b[1] - a[1]) / d
    return (x, y) if leaving else (-x, -y)


def _turn(u, v):
    if u is None:
        return 0.0
    return math.acos(max(-1.0, min(1.0, u[0] * v[0] + u[1] * v[1])))


def _incident(lines):
    table = {}
    for i, s in enumerate(lines):
        table.setdefault(s.a, []).append(i)
        if s.b != s.a:
            table.setdefault(s.b, []).append(i)
    return table


def double_route(lines, start):
    """Depth-first out-and-back tour. Every line appears exactly twice."""
    table = _incident(lines)
    used = set()
    reached = {start}
    walk = []
    # Frames hold (node, heading on arrival, line to return along).
    stack = [(start, None, None)]
    while stack:
        node, heading, back = stack[-1]
        options = []
        for i in table.get(node, ()):
            if i in used:
                continue
            s = lines[i]
            forward = s.a == node
            out = _heading(s.points, forward, leaving=True)
            options.append((_turn(heading, out), i, forward))
        if not options:
            stack.pop()
            if back is not None:
                walk.append((back[0], not back[1], 2))
            continue
        _, i, forward = min(options)
        used.add(i)
        s = lines[i]
        far = s.b if forward else s.a
        walk.append((i, forward, 1))
        if far in reached:
            walk.append((i, not forward, 2))
            continue
        reached.add(far)
        stack.append((far, _heading(s.points, forward, leaving=False), (i, forward)))
    return walk


def _shortest(lines, table, source, targets):
    best = {source: (0.0, None)}
    queue = [(0.0, source)]
    left = set(targets)
    while queue and left:
        cost, node = heapq.heappop(queue)
        if cost > best[node][0]:
            continue
        left.discard(node)
        for i in table[node]:
            s = lines[i]
            far = s.b if s.a == node else s.a
            total = cost + s.length
            if far not in best or total < best[far][0]:
                best[far] = (total, i)
                heapq.heappush(queue, (total, far))
    return best


def single_route(lines, start=None):
    """Few-retrace open route. Odd junctions are paired by nearest shortest paths."""
    table = _incident(lines)
    degree = Counter()
    for s in lines:
        degree[s.a] += 1
        degree[s.b] += 1
    odd = sorted(k for k, v in degree.items() if v % 2)
    extra = Counter()
    if len(odd) > 2:
        pairs = []
        reach = {k: _shortest(lines, table, k, odd) for k in odd}
        for k in odd:
            pairs.extend((reach[k][j][0], k, j) for j in odd if j > k and j in reach[k])
        free = set(odd)
        # Two odd nodes stay unpaired. They become the open ends.
        for _, a, b in sorted(pairs):
            if len(free) <= 2:
                break
            if a in free and b in free:
                free -= {a, b}
                node = b
                while node != a:
                    i = reach[a][node][1]
                    extra[i] += 1
                    s = lines[i]
                    node = s.b if s.a == node else s.a
        odd = sorted(free)
    copies = {i: 1 + extra[i] % 2 for i in range(len(lines))}
    # Removing even duplicate pairs keeps parity and shortens the route.
    begin = odd[0] if odd else (start if start is not None else lines[0].a)
    remaining = dict(copies)
    stack = [(begin, None)]
    out = []
    while stack:
        node, via = stack[-1]
        choices = [i for i in table[node] if remaining[i]]
        if not choices:
            stack.pop()
            if via is not None:
                out.append(via)
            continue
        i = min(choices)
        remaining[i] -= 1
        s = lines[i]
        forward = s.a == node
        stack.append((s.b if forward else s.a, (i, forward)))
    out.reverse()
    seen = Counter()
    walk = []
    for i, forward in out:
        seen[i] += 1
        walk.append((i, forward, seen[i]))
    return walk


def _dense(line, step):
    """Arc-length samples of one line, both end nodes included."""
    p = np.asarray(line.points, dtype=float)
    d = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])
    n = max(1, math.ceil(d[-1] / step))
    s = np.linspace(0, d[-1], n + 1)
    return np.stack([np.interp(s, d, p[:, 0]), np.interp(s, d, p[:, 1])], axis=1), s


def _trace(lines, walk, cfg, degree):
    """Concatenate a walk. Returns points, landing cost, and line provenance."""
    cache = {}
    points, cost, owner = [], [], []
    for order, (i, forward, turn) in enumerate(walk):
        if i not in cache:
            cache[i] = _dense(lines[i], cfg.step)
        p, s = cache[i]
        total = s[-1]
        count = max(1, round(total / cfg.target))
        phase = s / total * count if total else s
        # The return pass aims between the holes of the outbound pass.
        wish = 0.5 - 0.5 * np.cos(2 * np.pi * (phase + 0.5 * (turn - 1)))
        near = np.zeros_like(s)
        for node, away in ((lines[i].a, s), (lines[i].b, total - s)):
            if degree[node] >= 3:
                near = np.maximum(near, np.clip(1 - away / 0.25, 0, 1))
        c = 0.12 * wish + 0.10 * near
        if not forward:
            p, c = p[::-1], c[::-1]
        if cfg.spread:
            p = p + _shift(p, s if forward else total - s, total, lines[i], turn, cfg)
        first = 0 if order == 0 else 1
        points.append(p[first:])
        cost.append(c[first:])
        owner.extend([i] * (len(p) - first))
    return np.concatenate(points), np.concatenate(cost), np.array(owner)


def _shift(p, along, total, line, turn, cfg):
    """Sideways offset so two passes cover a line wider than one thread.

    Both passes meet at the ends of the line. A line no wider than the thread stays
    centered. Travel direction already mirrors the second pass, so one sign is enough.
    """
    room = min(cfg.spread, max(0.0, line.width / 2 - THREAD / 2))
    if room < 0.03 or len(p) < 3:
        return np.zeros_like(p)
    t = np.gradient(p, axis=0)
    t /= np.maximum(np.hypot(*t.T), 1e-9)[:, None]
    ramp = np.clip(np.minimum(along, total - along) / max(0.4, room), 0, 1)
    return np.stack([-t[:, 1], t[:, 0]], axis=1) * (room * ramp)[:, None]


# Pairs of landings measured together. More of them no longer fit the fast memory.
TOGETHER = 1500
# Pairs of samples whose distance is measured at once.
PAIRS = 1_000_000
# Stitches that are checked for a fold at once.
FOLDS = 40_000


@lru_cache(32)
def _inner(reach):
    """Samples to test between landings `k` apart, by row `k`, padded with the first.

    Long stitches test every second sample. The first three columns come from
    `quick`: three samples refuse most stitches that cut a corner.
    """
    rows = [np.arange(1, max(k, 2), 1 if k <= 12 else 2) for k in range(reach + 1)]
    full = np.ones((reach + 1, max(map(len, rows))), dtype=np.int64)
    quick = np.ones((reach + 1, 3), dtype=np.int64)
    for k, row in enumerate(rows):
        full[k, : len(row)] = row
        m = len(row)
        quick[k] = row[[m // 4, m // 2, 3 * m // 4]]
    return full, quick, np.array([len(row) for row in rows])


def _stitches(points, g, cfg, reach, slack):
    """Every permitted stitch as (from, samples ahead, length, drawn detail lost)."""
    n = len(points)
    top = min(reach, n - 1)
    ahead = np.arange(1, top + 1)
    x, y = np.full((2, n + top), np.nan, dtype=np.float32)
    x[:n], y[:n] = g.T
    # A long walk has millions of pairs, and few of them have a permitted length. Some
    # steps at a time are looked at together. The pairs keep their sequence.
    found = []
    for steps in np.array_split(ahead, min(top, math.ceil(top * n / PAIRS))):
        at = steps[:, None] + np.arange(n)
        dx, dy = x[at] - x[:n], y[at] - y[:n]
        size = np.hypot(dx, dy)
        # A landing behind the last sample is `nan` and fails both tests.
        ok = (size >= cfg.minimum - 1e-9) & (size <= cfg.maximum + 1e-9)
        k, i = np.nonzero(ok)
        found.append((k + steps[0], i, dx[k, i], dy[k, i], size[k, i]))
    k, i, dx, dy, size = (np.concatenate(v) for v in zip(*found))
    px, py = points.T.copy()
    full, quick, count = _inner(reach)

    def off(pick, inner):
        spots = i[pick, None] + inner
        u, v = dx[pick, None], dy[pick, None]
        a, b = px[spots] - x[i[pick], None], py[spots] - y[i[pick], None]
        t = np.clip((a * u + b * v) / (size[pick] ** 2)[:, None], 0, 1)
        return np.hypot(a - t * u, b - t * v).max(axis=1)

    worst = np.zeros(len(k), dtype=np.float32)
    # The pairs are sorted by `k`, so a block needs few padded samples.
    begin = int(np.searchsorted(k, 2))
    while begin < len(k):
        pick = np.arange(begin, min(begin + TOGETHER, len(k)))
        begin += len(pick)
        long = k[pick] > 6
        if long.any():
            far = pick[long]
            some = off(far, quick[k[far]])
            bad = some > max(slack, cfg.minimum + 0.05)
            worst[far[bad]] = np.inf
            pick = np.concatenate([pick[~long], far[~bad]])
            if not len(pick):
                continue
        steps = k[pick]
        worst[pick] = off(pick, full[steps, : count[steps].max()])
    fine = worst <= slack
    # A fold at a tip leaves the drawn tip outside, yet the stitch itself can
    # still lie exactly on the line. Check that direction only where needed.
    folds = np.flatnonzero(~fine & (worst <= cfg.minimum + 0.05) & (k > 1))
    for begin in range(0, len(folds), FOLDS):
        fold = folds[begin : begin + FOLDS]
        inner = np.arange(int(k[fold].max()) + 1)
        spots = i[fold, None] + np.where(inner <= k[fold, None], inner, 0)
        ax, ay = px[spots], py[spots]
        keep = np.ones(len(fold), dtype=bool)
        for t in (0.2, 0.4, 0.6, 0.8):
            cx = x[i[fold]] + t * dx[fold]
            cy = y[i[fold]] + t * dy[fold]
            near = np.hypot(ax - cx[:, None], ay - cy[:, None]).min(axis=1)
            keep &= near <= slack
        fine[fold[keep]] = True
    return i[fine], k[fine], size[fine], worst[fine]


def place(points, landing, cfg, guard):
    """Choose needle points by dynamic programming over one continuous walk.

    Each candidate stitch joins two lattice points. It must meet the length limits
    and stay inside the thread corridor of the walked line. The drawn line must stay
    close to the stitch as well, which forces tips and corners to receive a landing.
    Returns (indices, deviations). Deviation is the drawn detail lost by a stitch.
    """
    n = len(points)
    q = np.round(points * GRID).astype(np.int64)
    g = (q / GRID).astype(np.float32)
    points = np.asarray(points, dtype=np.float32)
    spacing = np.hypot(*np.diff(points, axis=0).T)
    typical = float(np.median(spacing)) if n > 1 else cfg.step
    reach = max(2, math.ceil(cfg.maximum / max(typical, 1e-6)) + 1)
    slack = cfg.corridor - 0.02
    inf = np.inf
    table = np.full((n, reach + 1), inf)
    loss = np.zeros((n, reach + 1), dtype=np.float32)
    if n > 1:
        rows, k, length, w = _stitches(points, g, cfg, reach, slack)
        cost = ((length - cfg.target) / cfg.target) ** 2
        cost += np.where(length < 0.8, 2.0 * (0.8 - length), 0)
        cost += 0.6 * (w / cfg.deviation) ** 2
        cost += np.where(w > slack, 40 * (w / cfg.corridor) ** 2, 0)
        table[rows + k, k] = cost + landing[rows + k]
        loss[rows + k, k] = w
    span = np.arange(1, reach + 1)
    # `reach` entries before the start stay unreachable, so no index needs a test.
    ahead = np.full(n + reach, inf)
    best = ahead[reach:]
    prior = np.zeros(n, dtype=np.int64)
    best[0] = 0.0
    first = 1
    # No stitch is shorter than `least` samples. That many landings in a row cannot
    # depend on each other, so they are decided together.
    some = np.flatnonzero(np.isfinite(table).any(axis=0))
    least = int(some[0]) if len(some) else reach
    for _ in range(12):
        for i in range(first, n, least):
            here = np.arange(i, min(i + least, n))
            total = ahead[here[:, None] + reach - span] + table[here, 1:]
            k = total.argmin(axis=1)
            low = total[here - i, k]
            best[here] = low
            prior[here] = np.where(low < inf, here - (k + 1), 0)
        # The exact last sample can be closer than one stitch to its neighbours.
        # Accept the nearest reachable landing and report the remainder.
        end = n - 1
        while end > 0 and not math.isfinite(best[end]):
            end -= 1
        if end == 0:
            raise NoFirstStitch("line shorter than one stitch")
        chain = [end]
        while chain[-1] != 0:
            chain.append(int(prior[chain[-1]]))
        chain.reverse()
        spots = q[chain] / GRID
        legs = linestrings(np.stack([spots[:-1], spots[1:]], axis=1))
        bad = np.nonzero(~covers(guard, legs))[0]
        if not len(bad):
            break
        # The sampled test above is only a filter. Exact containment decides.
        for m in bad.tolist():
            table[chain[m + 1], chain[m + 1] - chain[m]] = inf
        # Landings before the first refused stitch keep their best way.
        first = chain[int(bad[0]) + 1]
    else:
        raise ValueError("no stitch placement inside the thread corridor")
    tail = float(np.hypot(*(points[end:] - spots[-1]).T).max())
    lost = [float(loss[j, j - i]) for i, j in zip(chain, chain[1:])]
    return chain, lost, tail


_CORRIDORS = Recent(1500)


def corridor(lines, cfg):
    """The sewn thread's own footprint around the drawn lines, or the ink if wider."""
    half = [max(cfg.corridor, s.width / 2) - 0.01 for s in lines]

    def make():
        return unary_union(
            [
                LineString(s.points).simplify(0.01).buffer(r, quad_segs=6)
                for s, r in zip(lines, half)
            ]
        )

    # Another start, another landing or another technique keeps the same corridor.
    return _CORRIDORS.get((tuple(s.points for s in lines), tuple(half)), make)


def same_start(lines, near):
    """Whether a path that should begin at `near` begins where it does without a wish.

    The wish decides nothing else, so the two paths are then one.
    """
    drawn = [s for s in lines if s.length > 1e-6]
    return all(
        _start(some, near)[0] == _start(some, None)[0]
        for some in (lines, drawn)
        if some
    )


def _start(lines, near):
    """Prefer an open end, then the point closest to `near`."""
    degree = Counter()
    spot = {}
    for s in lines:
        degree[s.a] += 1
        degree[s.b] += 1
        spot[s.a], spot[s.b] = s.points[0], s.points[-1]
    if near is None:
        near = (min(p[0] for p in spot.values()), min(p[1] for p in spot.values()))
    return min(spot, key=lambda k: (math.dist(spot[k], near), k)), degree


class NoFirstStitch(ValueError):
    """No permitted stitch leaves the start of the line."""


def digitize(lines, cfg=None, *, near=None):
    """Return the needle path, its permitted corridor and an honest detail report.

    A tight curl can leave no room for the first stitch. The line is then started from
    its other ends, the nearest one first.
    """
    try:
        return _digitize(lines, cfg, near)
    except NoFirstStitch:
        start, degree = _start(lines, near)
        ends = {}
        for s in lines:
            ends[s.a], ends[s.b] = s.points[0], s.points[-1]
        others = [k for k, v in degree.items() if v == 1 and k != start]
        others.sort(key=lambda k: (math.dist(ends[k], ends[start]), k))
        for k in others[:4]:
            try:
                return _digitize(lines, cfg, ends[k])
            except NoFirstStitch:
                continue
        raise


# Drawn line in millimeters that may lie beside the thread of one whole drawing.
UNREACHED = 0.5


def _digitize(lines, cfg, near):
    """One path. With too many small gaps it is placed again with landings there.

    A path may stop a tenth of a millimeter before the tip of a line, and at a junction
    every pass takes the inner corner. In a large net these tiny gaps add up.
    """
    got = _sew(lines, cfg, near, ())
    wanted = []
    for _ in range(3):
        if got[3]["missing_length_mm"] < UNREACHED:
            break
        for m in got[3]["missing"]:
            line = [s for s in lines if s.length > 1e-6][m["line"]]
            tip = min(
                line.points[0], line.points[-1], key=lambda p: math.dist(p, m["at_mm"])
            )
            at_tip = math.dist(tip, m["at_mm"]) < 0.5 * m["length_mm"] + 0.02
            wanted.append(tip if at_tip else m["at_mm"])
        try:
            again = _sew(lines, cfg, near, wanted)
        except ValueError:
            break
        if again[3]["missing_length_mm"] >= got[3]["missing_length_mm"]:
            break
        got = again
    return got


def _sew(lines, cfg, near, wanted):
    cfg = cfg or LineConfig()
    lines = [s for s in lines if s.length > 1e-6]
    if not lines:
        raise ValueError("no drawn lines")
    total = math.fsum(s.length for s in lines)
    if total < cfg.minimum:
        raise ValueError(f"line of {total:.3f} mm is shorter than one stitch")
    if 2 * total / cfg.minimum > cfg.max_stitches * 4:
        raise ValueError("line budget")
    start, degree = _start(lines, near)
    table = _incident(lines)
    seen, stack = {start}, [start]
    while stack:
        node = stack.pop()
        for i in table[node]:
            for far in (lines[i].a, lines[i].b):
                if far not in seen:
                    seen.add(far)
                    stack.append(far)
    if seen != set(table):
        raise ValueError("separate drawings require separate objects")
    if cfg.technique == "double_running":
        walk = double_route(lines, start)
    else:
        walk = single_route(lines, start)
    points, landing, owner = _trace(lines, walk, cfg, degree)
    if len(points) > 400_000:
        raise ValueError("line budget")
    for x, y in wanted:
        away = np.hypot(points[:, 0] - x, points[:, 1] - y)
        landing -= 6.0 * np.clip(1 - away / 0.12, 0, 1)
    guard = corridor(lines, cfg)
    prepare(guard)
    chain, lost, tail = place(points, landing, cfg, guard)
    needles = [tuple((np.round(points[i] * GRID) / GRID).tolist()) for i in chain]
    if cfg.technique == "double_running" and needles[-1] != needles[0]:
        # The tour returns to its first hole when the closing step is long enough.
        closing = LineString((needles[-1], needles[0]))
        if closing.length >= cfg.minimum and guard.covers(closing):
            needles.append(needles[0])
            lost.append(0.0)
    if cfg.technique == "double_running":
        needles = _no_third_pass(needles)
    if cfg.technique == "bean":
        needles = [needles[0]] + [
            p for a, b in zip(needles, needles[1:]) for p in (b, a, b)
        ]
    if len(needles) - 1 > cfg.max_stitches:
        raise ValueError("stitch budget")
    legs = linestrings([(a, b) for a, b in zip(needles, needles[1:])])
    outside = int((~covers(guard, legs)).sum())
    if outside:
        raise ValueError(f"{outside} stitches leave the thread corridor")
    footprint = imprint(needles)
    missing = _missing(lines, footprint)
    passes = Counter(i for i, *_ in walk)
    drawn = math.fsum(lines[i].length * n for i, n in passes.items())
    sizes = [math.dist(a, b) for a, b in zip(needles, needles[1:])]
    cells = Counter((math.floor(x * 2), math.floor(y * 2)) for x, y in needles)
    ends = [k for k, v in degree.items() if v == 1]
    report = dict(
        technique=cfg.technique,
        settings=asdict(cfg),
        lines=len(lines),
        junctions=sum(v >= 3 for v in degree.values()),
        open_ends=len(ends),
        drawn_length_mm=total,
        walked_length_mm=drawn,
        retraced_length_mm=drawn - total,
        uniform_passes=len(set(passes.values())) == 1,
        stitches=len(sizes),
        minimum_stitch_mm=min(sizes),
        maximum_stitch_mm=max(sizes),
        mean_stitch_mm=math.fsum(sizes) / len(sizes),
        maximum_centerline_loss_mm=max([*lost, tail]),
        lost_steps=sum(v > cfg.corridor for v in lost),
        missing=missing,
        missing_length_mm=math.fsum(m["length_mm"] for m in missing),
        reused_holes=len(needles) - len(set(needles)),
        peak_landings_per_half_mm=max(cells.values()),
        outside_corridor=outside,
        internal_jumps=0,
        footprint_ratio=footprint.intersection(guard).area / guard.area,
    )
    return needles, guard, footprint, report


def _no_third_pass(needles):
    """Leave out a stitch there and back where the same stitch is sewn once more.

    Two lines that leave a junction side by side can share one stitch. The thread needs
    it twice at most, and the path stays connected without the extra pair.
    """
    legs = Counter(frozenset(v) for v in zip(needles, needles[1:]))
    if not legs or max(legs.values()) < 3:
        return needles
    out = []
    for p in needles:
        leg = frozenset((out[-1], p)) if out else None
        if len(out) > 1 and out[-2] == p and legs[leg] > 2:
            out.pop()
            legs[leg] -= 2
        else:
            out.append(p)
    return out


def _missing(lines, footprint):
    """Drawn centerline the sewn thread does not reach. Nothing is dropped silently."""
    shield = footprint.buffer(0.05)
    prepare(shield)
    out = []
    drawn = [LineString(s.points) for s in lines]
    for i in np.nonzero(~covers(shield, drawn))[0].tolist():
        rest = drawn[i].difference(shield)
        for part in getattr(rest, "geoms", [rest]):
            if part.is_empty or part.length < 0.05:
                continue
            c = part.interpolate(0.5, normalized=True)
            out.append(dict(line=i, length_mm=part.length, at_mm=(c.x, c.y)))
    return out


def compare_techniques(lines, cfg=None, *, near=None):
    """Measured tradeoffs for one drawing. No winner is assumed."""
    base = asdict(cfg or LineConfig())
    rows = {}
    for name in ("double_running", "running", "bean"):
        try:
            *_, report = digitize(
                lines, LineConfig(**dict(base, technique=name)), near=near
            )
        except ValueError as error:
            rows[name] = dict(error=str(error))
            continue
        rows[name] = {
            k: report[k]
            for k in (
                "stitches",
                "walked_length_mm",
                "retraced_length_mm",
                "uniform_passes",
                "maximum_centerline_loss_mm",
                "missing_length_mm",
                "peak_landings_per_half_mm",
                "reused_holes",
            )
        }
    return rows


def counters(ink, footprint, *, minimum_area=0.0):
    """How much of each enclosed open space survives the sewn thread width."""
    from shapely.geometry import Polygon

    rows = []
    for part in getattr(ink, "geoms", [ink]):
        for ring in part.interiors:
            hole = Polygon(ring)
            if hole.area <= minimum_area:
                continue
            open_area = hole.difference(footprint).area
            rows.append(
                dict(
                    area_mm2=hole.area,
                    open_ratio=open_area / hole.area,
                    clearance_mm=_inscribed(hole),
                    at_mm=tuple(hole.representative_point().coords[0]),
                )
            )
    return rows


def visible(o):
    """Visible outline of an object. A dot may be traced as a point with a width."""
    if o.polygon is not None:
        return o.polygon
    if not o.strokes:
        return None
    whole = unary_union(
        [LineString(s.points).buffer(max(s.widths) / 2, quad_segs=6) for s in o.strokes]
    )
    return whole if whole.geom_type == "Polygon" else whole.convex_hull


def bar(polygon):
    """A compact shape as one line along its longer axis: ends, length and width."""
    ring = list(polygon.minimum_rotated_rectangle.exterior.coords)
    sides = [(ring[0], ring[1], ring[2], ring[3]), (ring[1], ring[2], ring[3], ring[0])]
    a, b, c, d = max(sides, key=lambda s: math.dist(s[0], s[1]))
    p = ((a[0] + d[0]) / 2, (a[1] + d[1]) / 2)
    q = ((b[0] + c[0]) / 2, (b[1] + c[1]) / 2)
    return p, q, math.dist(a, b), math.dist(b, c)


def short_line(p, q, inset, wide):
    """Points and widths of the line from p to q, `inset` shorter on both ends."""
    long = math.dist(p, q)
    inset = min(inset, 0.45 * long)
    points = tuple(
        tuple(round(u + f * (v - u), 4) for u, v in zip(p, q))
        for f in np.linspace(inset / long, 1 - inset / long, 5).tolist()
    )
    return points, (round(wide, 4),) * 5


def holds_a_stitch(polygon):
    """The line that sews a very small mark inside its outline, or None."""
    p, q, long, short = bar(polygon)
    wide = min(short, 1.15 * _inscribed(polygon))
    if long - THREAD < ROOM - 1e-9 or wide < NARROW:
        return None
    return short_line(p, q, THREAD / 2, wide)


# Smallest mark that one shortest stitch still draws at its own size, in mm².
SEED = 0.15


def seed(polygon):
    """The single stitch that draws a dot shorter than thread and stitch, or None.

    Both needle points lie on the machine grid and at most half a grid step outside the
    mark. The thread between them covers most of the mark and little beside it.
    """
    if polygon.area < SEED:
        return None
    x0, y0, x1, y1 = polygon.bounds
    if max(x1 - x0, y1 - y0) > 2:
        return None
    room = polygon.buffer(0.5 / GRID)
    xs = np.arange(math.floor(x0 * GRID), math.ceil(x1 * GRID) + 1)
    ys = np.arange(math.floor(y0 * GRID), math.ceil(y1 * GRID) + 1)
    p = np.stack([v.ravel() for v in np.meshgrid(xs, ys)], axis=1) / GRID
    p = p[shapely.contains_xy(room, p[:, 0], p[:, 1])]
    a, b = np.triu_indices(len(p), 1)
    size = np.hypot(*(p[a] - p[b]).T)
    # A little more than the shortest stitch leaves the planner no doubt.
    fits = (size > STITCH + 1e-6) & (size <= 1.0)
    a, b = a[fits], b[fits]
    if not len(a):
        return None
    strips = buffer(
        linestrings(p[np.stack([a, b], axis=1)]), THREAD / 2, cap_style="flat"
    )
    inside = shapely.area(shapely.intersection(strips, polygon))
    beside = shapely.area(strips) - inside
    k = int(np.argmax(np.round(inside - beside, 6)))
    if inside[k] < 0.6 * polygon.area or beside[k] > 0.35 * (inside[k] + beside[k]):
        return None
    ends = [tuple((np.round(p[v[k]] * GRID) / GRID).tolist()) for v in (a, b)]
    return tuple(ends), (THREAD, THREAD)


# A mark that would have to grow further is no longer the drawn mark.
GROWTH = 3.0


def mark_scale(polygon):
    """How much larger a very small mark must be to hold one stitch."""
    _, _, long, short = bar(polygon)
    wide = min(short, 1.15 * _inscribed(polygon))
    return max(1.0, (THREAD + ROOM + 1e-6) / long, NARROW / max(wide, 1e-6))


def _inscribed(polygon):
    from shapely import maximum_inscribed_circle

    return 2 * float(maximum_inscribed_circle(polygon, tolerance=0.02).length)


def minimum_width(design_width, details, *, share=1.0):
    """Smallest overall width at which the given share of details becomes sewable.

    Each detail is (current size, required size) in millimeters. Scaling is linear,
    so this is a lower bound for that detail only. It never promises a clean result.
    """
    factors = sorted(max(1.0, need / have) for have, need in details if have > 0)
    if not factors:
        return design_width
    index = min(len(factors) - 1, max(0, math.ceil(share * len(factors)) - 1))
    return math.ceil(design_width * factors[index] * 10) / 10


def mirror_pairs(groups, *, axis=None, tolerance=1.5):
    """Report near-mirrored drawings about a vertical axis. Geometry is not changed."""
    clouds = [np.concatenate([_dense(s, 0.5)[0] for s in lines]) for lines in groups]
    if not clouds:
        return None, []
    everything = np.concatenate(clouds)
    if axis is None:
        axis = float((everything[:, 0].min() + everything[:, 0].max()) / 2)
        # Refine by the best self-overlap of a coarse horizontal profile.
        best = None
        for shift in np.arange(-3, 3.01, 0.25):
            c = axis + shift
            hits = set(map(tuple, np.floor(everything).astype(int)))
            flipped = everything.copy()
            flipped[:, 0] = 2 * c - flipped[:, 0]
            score = sum(tuple(v) in hits for v in np.floor(flipped).astype(int))
            if best is None or score > best[0]:
                best = (score, c)
        axis = float(best[1])
    pairs = []
    for i, a in enumerate(clouds):
        flipped = a.copy()
        flipped[:, 0] = 2 * axis - flipped[:, 0]
        for j in range(i, len(clouds)):
            b = clouds[j]
            if abs(len(a) - len(b)) > 0.35 * max(len(a), len(b)):
                continue
            tree = MultiLineString([LineString(s.points) for s in groups[j]])
            sample = flipped[:: max(1, len(flipped) // 200)]
            gaps = [tree.distance(Point(p)) for p in sample.tolist()]
            typical = float(np.median(gaps))
            if typical <= tolerance:
                pairs.append(
                    dict(
                        a=i,
                        b=j,
                        axis_mm=axis,
                        median_gap_mm=typical,
                        p90_gap_mm=float(np.quantile(gaps, 0.9)),
                    )
                )
    return axis, pairs
