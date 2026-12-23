"""Straighten ruled drawings.

A thinned pixel line bends slightly near every joint. In freehand ornament that is
invisible, but a ruled square then looks shaky. Straight strokes are fitted through
their middle part, and each joint moves to the point where its fitted lines meet. The
move is bounded by about one source pixel. Curved strokes keep their own shape.
"""

import math
from collections import defaultdict

import numpy as np

from .object_graph import Stroke

RULED_SHARE = 0.55


def _length(p):
    return float(np.hypot(*np.diff(p, axis=0).T).sum())


def _fit(p, pixel):
    """Line through the middle of a stroke, or None when it is not straight."""
    total = _length(p)
    if total < 6 * pixel:
        return None
    d = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])
    margin = min(0.15 * total, 2.5 * pixel)
    s = np.linspace(margin, total - margin, max(8, int(total / (0.5 * pixel))))
    q = np.stack([np.interp(s, d, p[:, k]) for k in (0, 1)], axis=1)
    center = q.mean(axis=0)
    _, _, axes = np.linalg.svd(q - center, full_matrices=False)
    along, across = axes
    off = (q - center) @ across
    x = (q - center) @ along
    half = max(1e-6, np.abs(x).max())
    bow = abs(np.polyfit(x / half, off, 2)[0])
    if np.abs(off).max() > 0.7 * pixel or bow > 0.22 * pixel:
        return None
    if np.abs((p - center) @ across).max() > 2.2 * pixel:
        return None
    return center, across, total


def _corners(p, pixel):
    """Indices of sharp bends between two long straight parts."""
    keep = {0, len(p) - 1}
    stack = [(0, len(p) - 1)]
    while stack:
        a, b = stack.pop()
        if b - a < 2:
            continue
        v = p[b] - p[a]
        n = np.hypot(*v)
        w = p[a : b + 1] - p[a]
        off = np.abs(w @ np.array([-v[1], v[0]])) / n if n > 1e-9 else np.hypot(*w.T)
        k = int(off.argmax())
        if off[k] > 0.8 * pixel:
            keep.add(a + k)
            stack += [(a, a + k), (a + k, b)]
    spots = sorted(keep)
    out = []
    for a, b, c in zip(spots, spots[1:], spots[2:]):
        u, v = p[b] - p[a], p[c] - p[b]
        if min(np.hypot(*u), np.hypot(*v)) < 5 * pixel:
            continue
        turn = math.degrees(abs(math.atan2(u[0] * v[1] - u[1] * v[0], u @ v)))
        if turn > 28:
            out.append(b)
    return out


def straighten(strokes, pixel):
    """Return (strokes, report). Unchanged when the drawing is not ruled."""
    parts = []
    fresh = 1 + max([max(s.a, s.b) for s in strokes], default=0)
    for s in strokes:
        p, w = np.array(s.points, dtype=float), np.array(s.widths, dtype=float)
        start, node = 0, s.a
        for i in _corners(p, pixel):
            parts.append([node, fresh, p[start : i + 1], w[start : i + 1]])
            start, node, fresh = i, fresh, fresh + 1
        parts.append([node, s.b, p[start:], w[start:]])
    fits = [_fit(p, pixel) for _, _, p, _ in parts]
    total = sum(_length(p) for _, _, p, _ in parts)
    straight = sum(f[2] for f in fits if f)
    report = dict(straight_share=round(straight / max(total, 1e-9), 3), applied=False)
    if straight < RULED_SHARE * total:
        return tuple(strokes), report
    at = defaultdict(list)
    home = {}
    for i, (a, b, p, _) in enumerate(parts):
        home.setdefault(a, p[0])
        home.setdefault(b, p[-1])
        if fits[i]:
            at[a].append(fits[i])
            at[b].append(fits[i])
    moved = {}
    for node, lines in at.items():
        old = home[node]
        # The faint pull toward the old joint decides only what the lines leave open.
        m, y = 0.02 * np.eye(2), 0.02 * old
        for center, across, size in lines:
            weight = min(size / (10 * pixel), 3.0)
            m = m + weight * np.outer(across, across)
            y = y + weight * across * (across @ center)
        new = np.linalg.solve(m, y)
        step = np.hypot(*(new - old))
        if step > 1.6 * pixel:
            new = old + (new - old) * 1.6 * pixel / step
        moved[node] = new
    out = []
    for i, (a, b, p, w) in enumerate(parts):
        p0, p1 = moved.get(a, p[0]), moved.get(b, p[-1])
        if fits[i] and a != b:
            n = max(2, int(_length(p) / 0.5) + 1)
            t = np.linspace(0, 1, n)
            s = np.linspace(0, len(w) - 1, n)
            q = p0 + t[:, None] * (p1 - p0)
            w = np.interp(s, np.arange(len(w)), w)
        else:
            # A curve follows its moved ends and returns to its own shape.
            d = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])
            reach = max(1e-6, min(4 * pixel, d[-1] / 2))
            head = np.clip(1 - d / reach, 0, 1)[:, None]
            tail = np.clip(1 - (d[-1] - d) / reach, 0, 1)[:, None]
            q = p + head * (p0 - p[0]) + tail * (p1 - p[-1])
        points = tuple(tuple(round(float(v), 4) for v in x) for x in q)
        out.append(Stroke(a, b, points, tuple(round(float(v), 4) for v in w)))
    report.update(
        applied=True,
        straight_strokes=sum(f is not None for f in fits),
        largest_shift_mm=round(
            max((float(np.hypot(*(v - home[k]))) for k, v in moved.items()), default=0),
            3,
        ),
    )
    return tuple(out), report
