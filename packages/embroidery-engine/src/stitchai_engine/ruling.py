"""Straighten ruled drawings.

A thinned pixel line bends slightly near every joint. In freehand ornament that is
invisible, but a ruled square then looks shaky. Straight strokes are fitted through
their middle part, and each joint moves to the point where its fitted lines meet. The
move is bounded by about one source pixel. Curved strokes keep their own shape,
unless they lie on a circle. Rings around one center then share that center.
"""

import math
from collections import defaultdict

import numpy as np

from .object_graph import Stroke

RULED_SHARE = 0.55
# With circles recognized as well, a mixed drawing needs less proof.
RULED_ARCS = 0.4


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


def _circle(q):
    m = np.column_stack([q, np.ones(len(q))])
    sol, *_ = np.linalg.lstsq(m, (q**2).sum(axis=1), rcond=None)
    center = sol[:2] / 2
    return center, math.sqrt(max(0.0, float(sol[2] + center @ center)))


def _sweep(q, center):
    turn = np.unwrap(np.arctan2(*(q - center).T[::-1]))
    return abs(float(turn[-1] - turn[0]))


def _arcs(paths, fits, pixel):
    """Circle for every stroke that lies on one, as {index: (center, radius)}.

    Only a long arc proposes a circle. A short piece may join a known circle, but it
    cannot define one.
    """
    long = []
    for i, p in enumerate(paths):
        if fits[i] or _length(p) < 12 * pixel:
            continue
        d = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])
        trim = 0 if np.hypot(*(p[0] - p[-1])) < 1e-6 else min(0.1 * d[-1], 2 * pixel)
        s = np.linspace(trim, d[-1] - trim, max(12, int(d[-1] / (0.5 * pixel))))
        q = np.stack([np.interp(s, d, p[:, k]) for k in (0, 1)], axis=1)
        center, r = _circle(q)
        off = np.hypot(*(q - center).T) - r
        turn = _sweep(q, center)
        if r < 3 * pixel or turn < math.radians(50):
            continue
        if np.sqrt((off**2).mean()) > 0.4 * pixel or np.abs(off).max() > 1.1 * pixel:
            continue
        long.append((r * turn, i, center, r))
    out, families = {}, []
    for weight, i, center, r in sorted(long, key=lambda v: (-v[0], v[1])):
        home = next(
            (f for f in families if np.hypot(*(f[0] - center)) < 1.6 * pixel), None
        )
        if home is None:
            families.append([center, weight, [i]])
        else:
            total = home[1] + weight
            home[0] = (home[0] * home[1] + center * weight) / total
            home[1] = total
            home[2].append(i)
    own = {i: (center, r) for _, i, center, r in long}
    for center, _, members in families:
        for i in members:
            far = np.hypot(*(paths[i] - center).T)
            r = float(np.median(far))
            shared = np.abs(far - r).max() <= 1.3 * pixel
            out[i] = (center, r) if shared else own[i]
    circles = sorted({(*map(float, c), r) for c, r in out.values()})
    for i, p in enumerate(paths):
        if fits[i] or i in out or _length(p) < 2.5 * pixel:
            continue
        for x, y, r in circles:
            if np.abs(np.hypot(*(p - (x, y)).T) - r).max() < 0.8 * pixel:
                out[i] = (np.array([x, y]), r)
                break
    return out


def _on_circle(p, p0, p1, center, r, pixel):
    """Exact arc from p0 to p1 that turns the same way as the traced stroke."""
    turn = np.unwrap(np.arctan2(*(p - center).T[::-1]))
    first = math.atan2(*(p0 - center)[::-1])
    last = math.atan2(*(p1 - center)[::-1])
    first += round((turn[0] - first) / (2 * math.pi)) * 2 * math.pi
    last += round((turn[-1] - last) / (2 * math.pi)) * 2 * math.pi
    size = abs(last - first) * r
    n = max(3, int(size / 0.3) + 1)
    t = np.linspace(0, 1, n)
    reach = max(1e-6, min(4 * pixel, size / 2))
    head = np.clip(1 - t * size / reach, 0, 1)
    tail = np.clip(1 - (1 - t) * size / reach, 0, 1)
    far = (
        r
        + head * (np.hypot(*(p0 - center)) - r)
        + tail * (np.hypot(*(p1 - center)) - r)
    )
    angle = first + t * (last - first)
    q = center + far[:, None] * np.stack([np.cos(angle), np.sin(angle)], axis=1)
    q[0], q[-1] = p0, p1
    return q, t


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


def straighten(strokes, pixel, *, arcs=False):
    """Return (strokes, report). Unchanged when the drawing is not ruled.

    With `arcs`, strokes that lie on a circle count as ruled and become true arcs.
    """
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
    rounds = _arcs([p for _, _, p, _ in parts], fits, pixel) if arcs else {}
    straight = sum(f[2] for f in fits if f)
    straight += sum(_length(parts[i][2]) for i in rounds)
    report = dict(straight_share=round(straight / max(total, 1e-9), 3), applied=False)
    if straight < (RULED_ARCS if arcs else RULED_SHARE) * total:
        return tuple(strokes), report
    at = defaultdict(list)
    home = {}
    for i, (a, b, p, _) in enumerate(parts):
        home.setdefault(a, p[0])
        home.setdefault(b, p[-1])
        if fits[i]:
            at[a].append(fits[i])
            at[b].append(fits[i])
        elif i in rounds and a != b:
            center, r = rounds[i]
            for node in (a, b):
                v = home[node] - center
                v = v / max(1e-9, float(np.hypot(*v)))
                at[node].append((center + r * v, v, _length(p)))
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
        elif i in rounds:
            center, r = rounds[i]
            if a == b and a not in moved:
                v = p0 - center
                p0 = p1 = center + r * v / max(1e-9, float(np.hypot(*v)))
            q, t = _on_circle(p, p0, p1, center, r, pixel)
            w = np.interp(t * (len(w) - 1), np.arange(len(w)), w)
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
        circle_strokes=len(rounds),
        largest_shift_mm=round(
            max((float(np.hypot(*(v - home[k]))) for k, v in moved.items()), default=0),
            3,
        ),
    )
    return tuple(out), report
