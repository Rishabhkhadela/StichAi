"""Try visible, contained top stitches instead of an exposed needle-up transfer."""

import math
from collections import Counter

from shapely import prepare
from shapely.geometry import LineString


def routes(a, b):
    """At most 57 polylines. Keep new punctures on the 0.1 mm lattice."""
    d = math.dist(a, b)
    if not 0 < d <= 18:
        return
    x, y = a
    u, v = b
    for delta in (0, 0.2, -0.2, 0.6, -0.6, 1, -1, 2, -2):
        yield (
            (
                round((x + u) / 2 - (v - y) * delta / d, 1),
                round((y + v) / 2 + (u - x) * delta / d, 1),
            ),
        )
        for cx, cy in ((x, v), (u, y)):
            yield ((round(cx + delta, 1), round(cy + delta, 1)),)
    for t in (0.2, -0.2, 0.6, -0.6, 1, -1):
        yield tuple(
            (
                round(x + (u - x) * s - (v - y) * t / d, 1),
                round(y + (v - y) * s + (u - x) * t / d, 1),
            )
            for s in (1 / 3, 2 / 3)
        )

    # A short vertical entry at either end can clear a re-entrant corner.
    for s, z in ((a, b), (b, a)):
        for dy in (0.6, -0.6, 1, -1):
            elbow = (round(s[0], 1), round(s[1] + dy, 1))
            for dx in (0, 0.3, -0.3):
                tip = (round(elbow[0] + dx, 1), elbow[1])
                k = max(1, math.ceil(math.dist(tip, z) / 6))
                if k > 3:
                    continue
                mids = tuple(
                    tuple(round(p + (q - p) * j / k, 1) for p, q in zip(tip, z))
                    for j in range(k)
                )
                yield mids if s == a else mids[::-1]


def bridge_order(nodes, stream, cfg):
    """Keep order and movements. Reconsider only same-layer tatami boundaries."""
    if (
        not cfg.routed
        or cfg.reinforce
        or cfg.direct
        or cfg.trim_before
        or len(nodes) > 180
        or len(stream) > 3000
        or len({(n.region, n.layer, n.color) for n in nodes.values()}) != 1
        or not all(
            n.strategy == "tatami" and n.role == "TOP_STITCH" for n in nodes.values()
        )
    ):
        return
    from shapely.geometry import MultiLineString

    from .machine_export import grid
    from .sequencing import legal

    n = next(iter(nodes.values()))
    if n.future.is_empty:
        return
    foot = n.future.buffer(1e-8)
    prepare(foot)
    lines = MultiLineString([k.points for k in nodes.values()])
    prepare(lines)
    from shapely import STRtree
    from shapely.geometry import Point

    index = STRtree([Point(c["point"]) for c in stream if c["op"] == "STITCH"])
    added = []
    cell = lambda p: (math.floor(p[0] * 2), math.floor(p[1] * 2))
    landed = [tuple(c["point"]) for c in stream if c["op"] == "STITCH"]
    occupied = Counter(map(cell, landed))
    total = sum(LineString(k.points).length for k in nodes.values())
    allowance = min(40.0, total * 0.08)
    moves = []
    patches = []
    attempts = 0
    for i, c in enumerate(stream):
        moves.append(c)
        if (
            c["op"] != "JUMP"
            or not i
            or stream[i - 1]["op"] != "TRIM"
            or attempts >= 16
        ):
            continue
        attempts += 1
        a, b = tuple(stream[i - 2]["point"]), tuple(c["point"])
        target = nodes[c["path"]]
        previous = nodes[stream[i - 1]["path"]]
        viable = []
        for length, mid in sorted(
            (LineString((a, *m, b)).length, m) for m in set(routes(a, b))
        ):
            pts = (a, *mid, b)
            path = LineString(pts)
            if length > min(allowance, 18):
                break
            if not path.is_simple:
                continue
            if not all(
                legal(target, l, r) and math.dist(l, r) <= 6
                for l, r in zip(pts, pts[1:])
            ):
                continue
            if not (
                previous.travel_guard.covers(path)
                and target.travel_guard.covers(path)
                and foot.covers(path)
            ):
                continue
            if not n.holes.is_empty and path.relate_pattern(n.holes, "T********"):
                continue
            # Never retrace a fill interval or stack bridges.
            if any(path.intersects(old) for old in patches):
                continue
            rounded = LineString([(grid(x) / 10, grid(y) / 10) for x, y in pts])
            if not n.guard.covers(rounded) or not foot.covers(rounded):
                continue
            hits = Counter(map(cell, pts[1:]))
            if any(occupied[k] + v > min(5, n.density_limit) for k, v in hits.items()):
                continue
            if any(
                len(index.query(Point(p), predicate="dwithin", distance=0.18))
                or any(math.dist(p, q) < 0.18 for q in added)
                for p in pts[1:]
            ):
                continue
            if not path.relate_pattern(lines, "1********"):
                viable.append((length, mid))
                break
        if not viable:
            continue
        length, mid = min(viable)
        if len(stream) + 2 * len(patches) + len(mid) > cfg.max_commands:
            continue
        allowance -= length
        patches.append(LineString((a, *mid, b)))
        del moves[-2:]
        for point in (*mid, b):
            occupied[cell(point)] += 1
            added.append(point)
            moves.append(dict(c, op="STITCH", tag="connector", point=point))
    if patches:
        return [dict(c, id=i) for i, c in enumerate(moves)]
