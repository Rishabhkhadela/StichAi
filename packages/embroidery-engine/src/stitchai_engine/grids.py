"""Colored grids, read from the regular openings between their lines.

Blur can melt the lines of a small grid into one mesh. The pale openings still stand in
even rows. They fix every line of the grid, and the median along a complete line tells
its thread, whatever crosses it.

Work happens on source pixels. Nothing here depends on a particular design.
"""

import math
from dataclasses import dataclass, replace

import numpy as np

from . import imaging


@dataclass(frozen=True)
class Line:
    slot: int
    start: tuple[float, float]
    stop: tuple[float, float]
    width: float
    # Fixed coordinate of the line and its range along the other axis.
    axis: int
    at: float
    span: tuple[float, float]
    color: tuple[float, float, float]


@dataclass(frozen=True)
class Grid:
    origin: np.ndarray
    u: np.ndarray
    v: np.ndarray
    lines: tuple[Line, ...]

    def spot(self, i, j):
        p = self.origin + i * self.u + j * self.v
        return float(p[0]), float(p[1])


def _holes(owner, line):
    """Centers of small compact openings, in source pixels."""
    labels, counts = imaging.components(owner < 0)
    ys, xs = np.nonzero(labels)
    k = labels[ys, xs]
    n = len(counts)
    x0, x1 = np.full(n, np.inf), np.full(n, -np.inf)
    y0, y1 = np.full(n, np.inf), np.full(n, -np.inf)
    np.minimum.at(x0, k, xs)
    np.maximum.at(x1, k, xs)
    np.minimum.at(y0, k, ys)
    np.maximum.at(y1, k, ys)
    wide, high = x1 - x0 + 1, y1 - y0 + 1
    with np.errstate(invalid="ignore"):
        good = (
            (counts >= max(3, 0.15 * line**2))
            & (counts <= (5 * line) ** 2)
            & (counts > 0.55 * wide * high)
            & (np.maximum(wide, high) < 2.5 * np.minimum(wide, high))
        )
    good[0] = False
    total = np.maximum(counts, 1)
    cx = np.bincount(k, xs, n) / total
    cy = np.bincount(k, ys, n) / total
    return np.stack([cx[good], cy[good]], axis=1)


def _steps(p):
    """The two shortest repeated steps between openings, or None."""
    d = p[:, None] - p[None]
    far = np.hypot(d[..., 0], d[..., 1])
    np.fill_diagonal(far, np.inf)
    near = np.sort(far, axis=1)[:, 0]
    pitch = float(np.median(near))
    i, j = np.nonzero((far < 2.2 * pitch) & np.isfinite(far))
    v = d[i, j]
    size = np.hypot(*v.T)
    close = np.hypot(*(v[:, None] - v[None]).transpose(2, 0, 1)) < 0.2 * pitch
    votes = close.sum(axis=1)
    best = []
    free = np.ones(len(v), dtype=bool)
    for _ in range(2):
        if not free.any() or votes[free].max() < 4:
            return None
        # Diagonals repeat as well, but a side of the cell is shorter.
        often = free & (votes >= max(4, 0.6 * votes[free].max()))
        k = int(np.flatnonzero(often)[size[often].argmin()])
        step = np.median(v[close[k]], axis=0)
        best.append(step)
        # The second step must point elsewhere.
        turn = np.abs(v[:, 0] * step[1] - v[:, 1] * step[0])
        free &= turn > 0.5 * size * np.hypot(*step)
    return best


def read(absorbance, owner, black, hues, up, line):
    """Regular grids of colored lines. `owner` is enlarged `up` times."""
    small = owner[up // 2 :: up, up // 2 :: up]
    p = _holes(small, line)
    out = []
    while len(p) >= 9:
        # Take openings in groups that lie close together.
        far = np.hypot(*(p[:, None] - p[None]).transpose(2, 0, 1))
        group = np.zeros(len(p), dtype=bool)
        group[0] = True
        while True:
            more = (far[:, group].min(axis=1) < 5.5 * line) & ~group
            if not more.any():
                break
            group |= more
        part, p = p[group], p[~group]
        if len(part) < 9:
            continue
        grid = _fit(part, absorbance, small, black, hues, line)
        if grid:
            out.append(grid)
    return out


def _fit(p, absorbance, owner, black, hues, line):
    steps = _steps(p)
    if steps is None:
        return None
    u, v = steps
    origin = p[int(np.hypot(*(p - np.median(p, axis=0)).T).argmin())]
    for _ in range(3):
        at = np.linalg.solve(np.stack([u, v], axis=1), (p - origin).T).T
        cell = np.round(at)
        good = np.abs(at - cell).max(axis=1) < 0.25
        if good.sum() < 9:
            return None
        base = np.c_[cell[good], np.ones(good.sum())]
        if np.linalg.matrix_rank(base) < 3:
            return None
        fit = np.linalg.lstsq(base, p[good], rcond=None)[0]
        u, v, origin = fit
    if good.mean() < 0.7:
        return None
    i0, j0 = cell[good].min(axis=0)
    i1, j1 = cell[good].max(axis=0)
    if i1 - i0 < 2 or j1 - j0 < 2 or good.sum() < 0.6 * (i1 - i0 + 1) * (j1 - j0 + 1):
        return None
    origin = origin + i0 * u + j0 * v
    n = (int(i1 - i0) + 1, int(j1 - j0) + 1)
    grid = Grid(origin, u, v, ())
    lines = []
    for axis in (0, 1):
        for k in range(n[axis] + 1):
            found = _line(grid, axis, k - 0.5, n[1 - axis], absorbance, hues, line)
            if found:
                lines.append(found)
    inner = [v for v in lines if 0 < v.at < n[v.axis] - 1]
    # Close hues waver from line to line. The lines inside one grid share a thread.
    for one in inner:
        near = [o.slot for o in inner if _close(hues, o.slot, one.slot)]
        most = max(sorted(hues), key=near.count)
        lines[lines.index(one)] = replace(one, slot=most)
    if len(inner) < 4 or len({v.axis for v in inner}) < 2:
        return None
    return Grid(origin, u, v, tuple(lines))


def _close(hues, a, b):
    return abs((hues[a] - hues[b] + 180) % 360 - 180) < 40


def _line(grid, axis, at, count, absorbance, hues, line):
    """One line of a grid with its thread, or None where nothing is drawn."""

    def spot(s, off=0.0):
        a = np.full(np.shape(s), at + off)
        i, j = (a, s) if axis == 0 else (s, a)
        return grid.origin + i[..., None] * grid.u + j[..., None] * grid.v

    h, w = absorbance.shape[:2]

    def look(p):
        x = np.clip(p[..., 0], 0, w - 1.001)
        y = np.clip(p[..., 1], 0, h - 1.001)
        return np.stack(
            [imaging.bilinear(absorbance[..., k], x, y) for k in range(3)], axis=-1
        )

    # Look beside the openings. At a crossing the other line mixes in.
    s = (np.arange(count)[:, None] + np.linspace(-0.22, 0.22, 7)).ravel()
    step = grid.u if axis == 0 else grid.v
    pitch = float(np.hypot(*step))
    offs = np.linspace(-0.5, 0.5, 21)
    rows = np.stack([look(spot(s, o)) for o in offs])
    middle = np.median(rows, axis=1)
    depth = middle.max(axis=1)
    near = np.abs(offs) <= 0.26
    top = int(np.flatnonzero(near)[depth[near].argmax()])
    if depth[top] < 0.2:
        return None
    color = middle[top]
    hue, tint = imaging._tint(color[None].astype(np.float32))
    if tint[0] < imaging.NEUTRAL:
        return None
    slot = min(hues, key=lambda k: abs((hues[k] - float(hue[0]) + 180) % 360 - 180))
    half = (
        depth >= (depth[top] + min(depth[max(0, top - 6)], depth[min(20, top + 6)])) / 2
    )
    a = b = top
    while a > 0 and half[a - 1]:
        a -= 1
    while b < len(half) - 1 and half[b + 1]:
        b += 1
    wide = math.sqrt(max(((b - a + 1) * 0.05 * pitch) ** 2 - 1.2**2, 1.0))
    # The outer lines of a grid run on to its corners.
    ends = spot(np.array([-0.5, count - 0.5]), offs[top])
    return Line(
        slot,
        (float(ends[0][0]), float(ends[0][1])),
        (float(ends[1][0]), float(ends[1][1])),
        float(min(wide, 1.1 * line)),
        axis,
        float(at + offs[top]),
        (-0.5, count - 0.5),
        tuple(float(v) for v in color),
    )


def clear(owner, absorbance, grids, black, up, line):
    """Take the pixels of the grids out of an enlarged owner map."""
    out = owner.copy()
    h, w = owner.shape
    for g in grids:
        corners = np.array([p for v in g.lines for p in (v.start, v.stop)])
        x0, y0 = np.maximum((corners.min(axis=0) - 3) * up, 0).astype(int)
        x1, y1 = ((corners.max(axis=0) + 4) * up).astype(int)
        part = out[y0:y1, x0:x1]
        yy, xx = np.mgrid[y0 : y0 + part.shape[0], x0 : x0 + part.shape[1]]
        px, py = (xx + 0.5) / up - 0.5, (yy + 0.5) / up - 0.5
        x = np.clip(px, 0, absorbance.shape[1] - 1.001)
        y = np.clip(py, 0, absorbance.shape[0] - 1.001)
        here = np.stack(
            [imaging.bilinear(absorbance[..., k], x, y) for k in range(3)], axis=-1
        )
        near = np.zeros(part.shape, dtype=bool)
        # What the picture would show without anything on top of the grid.
        clear_ = np.ones((*part.shape, 3), dtype=np.float32)
        for v in g.lines:
            p, q = np.array(v.start), np.array(v.stop)
            d = q - p
            size = float(np.hypot(*d))
            d = d / size
            along = (px - p[0]) * d[0] + (py - p[1]) * d[1]
            away = np.abs((px - p[0]) * d[1] - (py - p[1]) * d[0])
            on = (along > -1.5) & (along < size + 1.5) & (away < v.width / 2 + 1.5)
            near |= on
            fade = np.exp(-((away / (0.6 * math.hypot(v.width, 1.2))) ** 2))
            fade[(along < -1.5) | (along > size + 1.5)] = 0
            clear_ *= 1 - fade[..., None] * np.array(v.color, dtype=np.float32)
        # Black that crosses the grid is darker in every channel than any line there.
        dark = (here - (1 - clear_)).min(axis=-1) > 0.1
        dark = imaging.closing(dark, 1.3 * up) & (part >= 0)
        labels, counts = imaging.components(dark)
        long_ = counts > 4 * (line * up) ** 2
        long_[0] = False
        dark = long_[labels]
        part[near & ~dark] = -1
        part[near & dark] = black
        rest = (part >= 0) & ~dark
        labels, counts = imaging.components(rest)
        edge = np.bincount(labels.ravel(), near.ravel(), len(counts))
        crumb = (counts < 5 * (line * up) ** 2) & (edge > 0)
        crumb[0] = False
        part[crumb[labels]] = -1
    return out


def strokes(grid, slot):
    """Lines of one thread, cut at their crossings.

    Returns (key, key, start, stop, width) in source pixels. Equal keys are one node.
    """
    mine = [v for v in grid.lines if v.slot == slot]
    out = []
    for v in mine:
        cuts = {v.span[0]: None, v.span[1]: None}
        for o in mine:
            if o.axis != v.axis and v.span[0] - 0.3 <= o.at <= v.span[1] + 0.3:
                if o.span[0] - 0.3 <= v.at <= o.span[1] + 0.3:
                    cuts[o.at] = o
        # A crossing at the end of a line replaces that end.
        stops = sorted(
            c
            for c, o in cuts.items()
            if o is not None
            or not any(q is not None and abs(q.at - c) < 0.3 for q in cuts.values())
        )
        for a, b in zip(stops, stops[1:]):
            ends = [
                (round(v.at, 6), round(c, 6))
                if v.axis == 0
                else (round(c, 6), round(v.at, 6))
                for c in (a, b)
            ]
            out.append((*ends, grid.spot(*ends[0]), grid.spot(*ends[1]), v.width))
    return out
