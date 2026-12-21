"""Candidate row origins on the machine lattice, with full interval accounting."""

import math
from dataclasses import replace

from shapely.geometry import LineString

from .tatami import Limit, feasible, make_path, rotate, subdivide


def stations(bottom, top, phase, cfg):
    from .offsets import Offset, schedule

    if (
        isinstance(phase, Offset)
        and cfg.row_spacing == 0.4
        and cfg.angle in (0, 90)
        and not cfg.reverse
    ):
        first, n = schedule(bottom, top, phase)
        if n <= 0:
            raise Limit("no interior row")
        return first, n
    if (
        type(phase) is not int
        or not 0 <= phase < 4
        or cfg.row_spacing != 0.4
        or cfg.angle not in (0, 90)
        or cfg.reverse
    ):
        raise ValueError("Unsupported row grid")
    first = 4 * math.floor((10 * bottom - phase) / 4) + 4 + phase
    if first / 10 <= bottom:
        first += 4
    n = math.ceil((10 * top - first) / 4)
    if n > 0 and (first + 4 * (n - 1)) / 10 >= top:
        n -= 1
    if n <= 0:
        raise Limit("no interior row")
    return first / 10, n


def chord(s, angle):
    return LineString([rotate(x, s.y, angle) for x in (s.lo, s.hi)])


def fit(spans, polys, angle, cfg):
    """One bounded proposal per original interval. Reject the entire grid on loss."""
    rows = []
    for s in spans:
        if not s.filled:
            raise Limit("short interval")
        lo = math.ceil(10 * s.lo) / 10
        hi = math.floor(10 * s.hi) / 10
        t = replace(s, lo=lo, hi=hi)
        if not feasible(hi - lo, cfg) or not polys[s.component].covers(chord(t, angle)):
            raise Limit("no inward full chord")
        rows.append(t)
    return rows


def lines_for_grid(rows, angle, cfg, region, color):
    paths = []
    total = 0
    order = sorted(
        enumerate(rows),
        key=lambda item: (
            item[1].component,
            item[1].row,
            (-1 if item[1].row % 2 else 1) * item[1].index,
        ),
    )
    for index, s in order:
        xs = subdivide(s, cfg, cfg.max_stitches - total)
        if s.row % 2:
            xs.reverse()
        pts = [rotate(x, s.y, angle) for x in xs]
        total += len(xs) - 1
        paths.append(
            make_path(pts, [index] * (len(xs) - 1), s.component, region, color)
        )
    return tuple(paths)
