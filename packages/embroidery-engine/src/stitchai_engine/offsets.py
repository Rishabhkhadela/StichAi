"""Enumerate feasible row translations between raster boundary events."""

import math
from dataclasses import dataclass

from shapely import get_num_coordinates

from .tatami import components


@dataclass(frozen=True)
class Offset:
    mm: float


def offsets(g, angle, minimum=0.5):
    """Sweep the even-odd crossing pairs. Exclude phases hitting any short chord."""
    if angle not in (0, 90) or get_num_coordinates(g) > 2048:
        return []
    events = {}
    for part in components(g):
        for ring in [part.exterior, *part.interiors]:
            pts = [(x, y) if angle == 0 else (y, -x) for x, y in ring.coords]
            for (x, y), (u, v) in zip(pts, pts[1:]):
                if y == v:
                    continue
                if x != u:
                    return []
                for level in (y, v):
                    events.setdefault(level, []).append(x)
    occupied = set()
    levels = sorted(events)
    forbidden = []
    pitch = 0.4
    for a, b in zip(levels, levels[1:]):
        for x in events[a]:
            if x in occupied:
                occupied.remove(x)
            else:
                occupied.add(x)
        xs = sorted(occupied)
        if len(xs) % 2 or len(xs) > 64:
            return []
        if any(hi - lo < minimum for lo, hi in zip(xs[::2], xs[1::2])):
            if b - a >= pitch:
                return []
            start = a % pitch
            end = start + b - a
            forbidden.append((start, min(end, pitch)))
            if end > pitch:
                forbidden.append((0, end - pitch))
    candidates = []
    start = 0
    for lo, hi in sorted(forbidden + [(pitch, pitch)]):
        if start + 1e-6 < lo:
            candidates.append((lo - start, (lo + start) / 2))
        start = max(hi, start)
    if not forbidden:
        candidates.extend([(0.1, 0.1), (0.1, 0.3)])
    return [Offset(x) for width, x in sorted(candidates, reverse=True)[:3]]


def schedule(bottom, top, phase):
    if not math.isfinite(phase.mm) or not 0 <= phase.mm < 0.4:
        raise ValueError("bad fill offset")
    first = phase.mm + (math.floor((bottom - phase.mm) / 0.4) + 1) * 0.4
    if first <= bottom:
        first += 0.4
    n = math.ceil((top - first) / 0.4)
    if n > 0 and first + (n - 1) * 0.4 >= top:
        n -= 1
    return first, n
