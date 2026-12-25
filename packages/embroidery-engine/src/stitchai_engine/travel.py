"""Sewn travel inside one shape. Every edge of the search graph is a legal stitch.

A route found here needs no later smoothing, rounding or repair. It starts and ends
on exact lattice points and never leaves the shape or crosses a hole.
"""

import heapq
import math
from collections import Counter

import numpy as np
from shapely import contains_xy, covers, linestrings, prepare
from shapely.geometry import LineString

from .recent import Recent

GRID = 10
# Search graphs of the last shapes. Several tries on one shape share its graph.
_GRAPHS = Recent(6)


class Travel:
    def __init__(self, polygon, *, minimum=0.5, maximum=2.6, budget=1100):
        self.polygon = polygon
        self.minimum, self.maximum = minimum, maximum
        self.budget = budget
        self.nodes = None
        self.used = Counter()
        self.reached = {}
        prepare(polygon)

    def _build(self):
        key = self.polygon.wkb, self.minimum, self.maximum, self.budget
        self.nodes, self.spots, self.links = _GRAPHS.get(key, self._make)

    def _make(self):
        g = self.polygon
        x0, y0, x1, y1 = g.bounds
        step = max(6, math.ceil(math.sqrt(g.area / self.budget) * GRID))
        xs = np.arange(math.ceil(x0 * GRID), math.floor(x1 * GRID) + 1)
        ys = np.arange(math.ceil(y0 * GRID), math.floor(y1 * GRID) + 1)
        a, b = np.meshgrid(xs[step // 2 :: step], ys[step // 2 :: step])
        found = [np.stack([a.ravel(), b.ravel()], axis=1)]
        # Outline waypoints keep narrow necks connected between the grid points.
        for inset, limit in ((0.3, 200), (0.12, 260)):
            inner = g.buffer(-inset, quad_segs=3).simplify(0.06)
            ring_points = []
            for part in getattr(inner, "geoms", [inner]):
                if part.is_empty:
                    continue
                for ring in (part.exterior, *part.interiors):
                    ring_points.extend(ring.segmentize(1.5).coords[:-1])
            if ring_points:
                every = max(1, math.ceil(len(ring_points) / limit))
                found.append(
                    np.round(np.array(ring_points[::every]) * GRID).astype(np.int64)
                )
        q = np.unique(np.concatenate(found), axis=0)
        p = q / GRID
        p = p[contains_xy(g, p[:, 0], p[:, 1])]
        spots = [tuple(v) for v in p.tolist()]
        reach = min(self.maximum, max(1.3, 0.32 * step))
        n = len(p)
        links = [[] for _ in range(n)]
        pairs = []
        for i in range(0, n, 64):
            # Nodes are sorted by x. Everything past `far` is out of reach.
            block = p[i : i + 64]
            far = np.searchsorted(p[:, 0], block[-1, 0] + reach + 1e-6, side="right")
            d = np.hypot(*(block[:, None] - p[None, i:far]).transpose(2, 0, 1))
            u, v = np.nonzero((d >= self.minimum) & (d <= reach))
            keep = u < v
            pairs.append(np.stack([u[keep] + i, v[keep] + i], axis=1))
        pairs = np.concatenate(pairs) if pairs else np.zeros((0, 2), dtype=int)
        if not len(pairs):
            return p, spots, links
        ok = covers(g, linestrings(p[pairs]))
        size = np.hypot(*(p[pairs[:, 0]] - p[pairs[:, 1]]).T)
        for (u, v), d in zip(pairs[ok].tolist(), size[ok].tolist()):
            links[u].append((v, d))
            links[v].append((u, d))
        return p, spots, links

    def _near(self, point):
        """Nodes that one stitch reaches from here. One place is asked for often."""
        point = tuple(point)
        if point not in self.reached:
            self.reached[point] = self._look(point)
        return self.reached[point]

    def _look(self, point):
        d = np.hypot(*(self.nodes - np.asarray(point)).T)
        index = np.nonzero((d >= self.minimum) & (d <= self.maximum))[0]
        if not len(index):
            return []
        legs = np.stack(
            [
                np.repeat(np.array([point], dtype=float), len(index), 0),
                self.nodes[index],
            ],
            axis=1,
        )
        ok = covers(self.polygon, linestrings(legs))
        return list(zip(index[ok].tolist(), d[index][ok].tolist()))

    def _straight(self, a, b):
        size = math.dist(a, b)
        if not self.polygon.covers(LineString((a, b))):
            return None
        parts = max(1, math.ceil(size / 2.2))
        out = [a]
        for k in range(1, parts):
            f = k / parts
            out.append(
                tuple(round((u + f * (v - u)) * GRID) / GRID for u, v in zip(a, b))
            )
        out.append(b)
        legs = [LineString(e) for e in zip(out, out[1:])]
        if all(self.minimum <= e.length and self.polygon.covers(e) for e in legs):
            return out
        return None

    def path(self, a, b):
        """Lattice points from a to b, both included, or None."""
        out = self._find(a, b)
        if out:
            self.used.update(frozenset(e) for e in zip(out, out[1:]))
        return out

    def _find(self, a, b):
        a, b = tuple(map(float, a)), tuple(map(float, b))
        if a == b:
            return [a]
        if math.dist(a, b) >= self.minimum:
            direct = self._straight(a, b)
            if direct and not any(
                self.used[frozenset(e)] for e in zip(direct, direct[1:])
            ):
                return direct
        if self.nodes is None:
            self._build()
        if not len(self.nodes):
            return None
        goal = dict(self._near(b))
        best, prior, queue = {}, {}, []
        # Only a stitch between two used points can be a repeated one.
        worn = {p for e in self.used for p in e}
        # A fixed price per stitch prefers a few normal stitches over many short ones.
        price = 0.4
        for i, d in self._near(a):
            best[i], prior[i] = d + price, None
            heapq.heappush(queue, (d + price, i))
        final = (math.inf, None)
        while queue:
            d, i = heapq.heappop(queue)
            if d > best[i]:
                continue
            if d >= final[0]:
                break
            if i in goal and d + goal[i] + price < final[0]:
                final = (d + goal[i] + price, i)
            spot = self.spots[i]
            seen = spot in worn
            for j, size in self.links[i]:
                # Thread piles up when the same stitch repeats. Spread the travel.
                again = self.used[frozenset((spot, self.spots[j]))] if seen else 0
                total = d + size + price + 3.0 * again
                if total < best.get(j, math.inf):
                    best[j], prior[j] = total, i
                    heapq.heappush(queue, (total, j))
        if final[1] is None:
            return None
        out, i = [b], final[1]
        while i is not None:
            out.append(tuple(self.nodes[i].tolist()))
            i = prior[i]
        out.append(a)
        return out[::-1]
