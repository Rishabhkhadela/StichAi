"""Rows that follow a bent shape, such as a leaf, a petal or a feather.

One smooth guide line runs along the middle of the shape. Every row keeps a constant
distance from it, so the distance between rows is the same everywhere and only the
direction changes. Rows of a guide that bends too much would crowd on its inner side.
Such a guide is refused, never squeezed in.

The guide comes from the outline or from the user, not from threads seen in a photograph.
"""

import math
from dataclasses import dataclass

import numpy as np
from shapely import intersection, linestrings
from shapely.geometry import LineString, Point, Polygon

# Rows on the inner side may shrink to this part of the guide's length, and rows on the
# outer side may grow to this part. Stitches keep a safe length in between.
SHRINK, GROW = 0.45, 1.8
# A guide has to leave its own straight line by this much, in millimeters and as a
# share of its length. Less is not worth another direction.
BEND_MM, BEND = 0.8, 0.04
STEP = 0.1
# How far the middle of one stitch may lie beside its curved row, in millimeters.
CHORD = 0.08


class NoGuide(ValueError):
    """The shape has no simple bent middle, or it bends too much."""


@dataclass(frozen=True)
class Guide:
    """A smooth line through a few points, continued straight at both ends."""

    points: tuple

    def __post_init__(self):
        if not 3 <= len(self.points) <= 24:
            raise NoGuide("a guide needs 3 to 24 points")
        for p in self.points:
            if len(p) != 2 or not all(math.isfinite(v) and abs(v) <= 1e4 for v in p):
                raise NoGuide("a guide point is two finite numbers")
        gaps = [math.dist(a, b) for a, b in zip(self.points, self.points[1:])]
        if min(gaps) < 0.3:
            raise NoGuide("guide points lie too close together")


def _spline(p, step=STEP):
    """Natural cubic spline by chord length, sampled at even distances."""
    p = np.asarray(p, dtype=float)
    t = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])
    n, h = len(p), np.diff(t)
    m = np.eye(n)
    r = np.zeros((n, 2))
    for i in range(1, n - 1):
        m[i, i - 1 : i + 2] = h[i - 1], 2 * (h[i - 1] + h[i]), h[i]
        r[i] = 6 * ((p[i + 1] - p[i]) / h[i] - (p[i] - p[i - 1]) / h[i - 1])
    c = np.linalg.solve(m, r)
    s = np.linspace(0, t[-1], max(8, math.ceil(t[-1] / step)) + 1)
    k = np.clip(np.searchsorted(t, s, side="right") - 1, 0, n - 2)
    a, b, w = (t[k + 1] - s)[:, None], (s - t[k])[:, None], h[k][:, None]
    fine = (
        c[k] * a**3 / (6 * w)
        + c[k + 1] * b**3 / (6 * w)
        + (p[k] / w - c[k] * w / 6) * a
        + (p[k + 1] / w - c[k + 1] * w / 6) * b
    )
    d = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(fine, axis=0).T))])
    even = np.linspace(0, d[-1], len(fine))
    return np.stack([np.interp(even, d, fine[:, i]) for i in (0, 1)], axis=1)


class Frame:
    """Rows beside a guide: u is the distance along it, v the distance from it."""

    def __init__(self, polygon, guide, pitch):
        line = _spline(guide.points)
        ring = np.array(polygon.exterior.coords)
        reach = float(np.ptp(ring, axis=0).max()) * 1.5 + 2
        for end, other in ((0, 1), (-1, -2)):
            way = line[end] - line[other]
            way = way / np.hypot(*way)
            more = line[end] + way * np.arange(STEP, reach, STEP)[:, None]
            line = np.vstack([more[::-1], line] if end == 0 else [line, more])
        self.line = line
        leg = np.gradient(line, axis=0)
        self.along = leg / np.hypot(*leg.T)[:, None]
        self.normal = np.stack([-self.along[:, 1], self.along[:, 0]], axis=1)
        gap = np.hypot(*np.diff(line, axis=0).T)
        self.u = np.concatenate([[0], np.cumsum(gap)])
        turn = np.unwrap(np.arctan2(self.along[:, 1], self.along[:, 0]))
        self.bend = np.gradient(turn, self.u)
        path = LineString(line)
        dense = LineString(ring).segmentize(0.25)
        away, near = [], []
        for x, y in dense.coords:
            s = path.project(Point(x, y))
            k = min(int(np.searchsorted(self.u, s)), len(line) - 1)
            away.append(float((np.array([x, y]) - line[k]) @ self.normal[k]))
            near.append(k)
        away, near = np.array(away), np.array(near)
        lo, hi = near.min(), near.max() + 1
        low, high = away.min(), away.max()
        # How long a step along the guide becomes on the outermost rows.
        size = 1 - np.stack([self.bend[lo:hi] * low, self.bend[lo:hi] * high])
        self.shrink, self.grow = float(size.min()), float(size.max())
        if self.shrink < SHRINK or self.grow > GROW:
            raise NoGuide("the shape bends too much for one guide")
        # A stitch is straight. In a bend it must be short enough to stay on its row.
        bent = max(1e-6, float(np.abs(self.bend[lo:hi]).max()))
        self.length = min(3.0, max(1.6, math.sqrt(8 * CHORD / bent)))
        count = max(1, math.ceil((high - low) / pitch))
        step = (high - low) / count
        levels = low + step * (np.arange(count) + 0.5)
        self.rows = []
        rows = linestrings(line + levels[:, None, None] * self.normal)
        for level, row, g in zip(levels, rows, intersection(polygon, rows)):
            spans, spots = [], line + level * self.normal
            for part in getattr(g, "geoms", [g]):
                if part.geom_type != "LineString" or part.length <= 1e-6:
                    continue
                ends = self._places(level, spots, part.coords)
                if max(ends) - min(ends) > 1e-6:
                    spans.append((min(ends), max(ends)))
            self.rows.append((float(level), sorted(_joined(spans))))

    def _places(self, level, row, spots):
        """Distance along the guide of points that lie on one row."""
        out = []
        for p in np.asarray(spots):
            k = int(np.argmin(np.hypot(row[:, 0] - p[0], row[:, 1] - p[1])))
            off = float((p - self.line[k]) @ self.along[k])
            out.append(
                float(self.u[k]) + off / max(0.2, 1 - float(self.bend[k]) * level)
            )
        return out

    def spot(self, u, v):
        n = [np.interp(u, self.u, self.normal[:, i]) for i in (0, 1)]
        size = math.hypot(*n)
        return tuple(
            float(np.interp(u, self.u, self.line[:, i])) + v * n[i] / size
            for i in (0, 1)
        )

    def position(self, p):
        k = int(np.argmin(np.hypot(*(self.line - np.asarray(p)).T)))
        return float(self.u[k])

    def direction(self, p):
        """Row direction in degrees at one point."""
        k = int(np.argmin(np.hypot(*(self.line - np.asarray(p)).T)))
        return math.degrees(math.atan2(self.along[k, 1], self.along[k, 0]))


def _joined(spans):
    out = []
    for a, b in sorted(spans):
        if out and a - out[-1][1] < 1e-3:
            out[-1] = out[-1][0], max(b, out[-1][1])
        else:
            out.append((a, b))
    return out


def middle(polygon, stations=41):
    """Points in the middle of a shape, station by station along its long axis."""
    whole = Polygon(polygon.exterior)
    box = whole.minimum_rotated_rectangle
    if box.geom_type != "Polygon":
        raise NoGuide("no area")
    p = np.array(box.exterior.coords)
    sides = [(math.dist(p[k], p[k + 1]), k) for k in (0, 1)]
    long, k = max(sides)
    wide = min(sides)[0]
    if wide <= 0 or long / wide < 1.4:
        raise NoGuide("the shape has no long axis")
    along = (p[k + 1] - p[k]) / long
    across = np.array([-along[1], along[0]])
    ring = np.array(whole.exterior.coords)
    u, v = ring @ along, ring @ across
    at = np.linspace(u.min(), u.max(), stations + 2)[1:-1]
    a = at[:, None] * along + (v.min() - 1) * across
    b = at[:, None] * along + (v.max() + 1) * across
    rows = []
    split = 0
    for x, g in zip(at, intersection(whole, linestrings(np.stack([a, b], axis=1)))):
        parts = [
            q for q in getattr(g, "geoms", [g]) if q.length > 1e-6 and not q.is_empty
        ]
        if not parts:
            continue
        spans = [sorted(float(np.dot(c, across)) for c in q.coords) for q in parts]
        best = max(spans, key=lambda s: s[-1] - s[0])
        split += (best[-1] - best[0]) < 0.8 * sum(s[-1] - s[0] for s in spans)
        rows.append((x, (best[0] + best[-1]) / 2, best[-1] - best[0]))
    if len(rows) < 8 or split > 0.2 * len(rows):
        raise NoGuide("the shape forks")
    return np.array(rows), along, across, long


def find(polygon, points=7):
    """A guide for this shape, or `NoGuide` with the reason."""
    rows, along, across, long = middle(polygon)
    x, y, wide = rows.T
    center, half = (x.min() + x.max()) / 2, max(1e-6, np.ptp(x) / 2)
    t = (x - center) / half
    weight = np.sqrt(wide / wide.max())
    fit = np.polynomial.polynomial.polyfit(t, y, 3, w=weight)
    model = np.polynomial.polynomial.polyval(t, fit)
    off = float(np.sqrt(np.average((model - y) ** 2, weights=weight)))
    straight = np.polyval(np.polyfit(t, model, 1, w=weight), t)
    bend = float(np.ptp(model - straight))
    if bend < max(BEND_MM, BEND * long):
        raise NoGuide("the shape is almost straight")
    if off > 0.35 * bend:
        raise NoGuide("the middle of the shape is not one smooth line")
    k = np.linspace(-1, 1, points)
    spots = (center + half * k)[:, None] * along
    spots = spots + np.polynomial.polynomial.polyval(k, fit)[:, None] * across
    return Guide(tuple((round(float(a), 3), round(float(b), 3)) for a, b in spots))


def alignment(polygon, needles, kinds, frame):
    """Mean angle in degrees between sewn rows and the course of the shape."""
    total = weight = 0.0
    for a, b, kind in zip(needles, needles[1:], kinds):
        size = math.dist(a, b)
        if kind != "row" or size < 1.0:
            continue
        way = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
        want = frame.direction(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2))
        total += size * abs((way - want + 90) % 180 - 90)
        weight += size
    return total / weight if weight else None
