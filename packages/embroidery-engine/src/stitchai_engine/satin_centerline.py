"""Project-owned skeleton graph and bounded centerline utilities."""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Iterable

import numpy as np
from shapely.geometry import LineString

from .coordinates import CoordinateTransform
from .path_geometry import path_deviation_mm

Point = tuple[float, float]
Pixel = tuple[int, int]  # (row, column)


@dataclass(frozen=True)
class SkeletonComponent:
    component_id: str
    pixel_nodes: tuple[Pixel, ...]
    centerline_mm: tuple[Point, ...]
    endpoint_pixels: tuple[Pixel, ...]
    branch_pixels: tuple[Pixel, ...]
    is_cycle: bool
    ordered: bool


@dataclass(frozen=True)
class SkeletonGraph:
    nodes_mm: tuple[Point, ...]
    edges: tuple[tuple[int, int], ...]
    components: tuple[SkeletonComponent, ...]
    endpoint_count: int
    branch_point_count: int
    cycle_count: int


def _neighbors(point: Pixel, nodes: set[Pixel]) -> tuple[Pixel, ...]:
    y, x = point; found = []
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if not (dx or dy):
                continue
            q = (y + dy, x + dx)
            if q not in nodes:
                continue
            # Prevent a diagonal shortcut where an orthogonal skeleton edge exists.
            if dx and dy and ((y, x + dx) in nodes or (y + dy, x) in nodes):
                continue
            found.append(q)
    return tuple(sorted(found))


def _order_component(component: set[Pixel], adjacency: dict[Pixel, tuple[Pixel, ...]]):
    degree = {p: sum(q in component for q in adjacency[p]) for p in component}
    endpoints = tuple(sorted(p for p, d in degree.items() if d == 1))
    branches = tuple(sorted(p for p, d in degree.items() if d > 2))
    cycle = bool(component) and not endpoints and not branches and all(d == 2 for d in degree.values())
    if branches or len(endpoints) not in (0, 2) or not (cycle or len(endpoints) == 2):
        return (), endpoints, branches, cycle, False
    start = min(endpoints) if endpoints else min(component)
    chain = [start]; previous = None
    while len(chain) < len(component):
        choices = [p for p in adjacency[chain[-1]] if p in component and p != previous and p not in chain]
        if not choices:
            return tuple(chain), endpoints, branches, cycle, False
        nxt = min(choices); previous = chain[-1]; chain.append(nxt)
    if cycle:
        if start not in adjacency[chain[-1]]:
            return tuple(chain), endpoints, branches, cycle, False
    elif degree[chain[-1]] != 1:
        return tuple(chain), endpoints, branches, cycle, False
    return tuple(chain), endpoints, branches, cycle, True


def build_skeleton_graph(skeleton: np.ndarray, transform: CoordinateTransform) -> SkeletonGraph:
    if not isinstance(skeleton, np.ndarray) or skeleton.dtype != np.bool_ or skeleton.ndim != 2:
        raise ValueError("skeleton must be a 2D boolean array")
    if skeleton.shape != (transform.canvas_height_px, transform.canvas_width_px):
        raise ValueError("skeleton and coordinate transform dimensions differ")
    pixels = {(int(y), int(x)) for y, x in np.argwhere(skeleton)}
    adjacency = {p: _neighbors(p, pixels) for p in sorted(pixels)}
    unseen = set(pixels); raw = []
    while unseen:
        seed = min(unseen); stack = [seed]; comp = set()
        while stack:
            p = stack.pop()
            if p in comp:
                continue
            comp.add(p); stack.extend(adjacency[p])
        unseen.difference_update(comp)
        chain, ends, branches, cycle, ordered = _order_component(comp, adjacency)
        coords = tuple(transform.image_to_mm((x + 0.5, y + 0.5)) for y, x in chain)
        raw.append((tuple(sorted(comp)), coords, ends, branches, cycle, ordered))
    raw.sort(key=lambda item: item[0][0] if item[0] else (-1, -1))
    flat = tuple(transform.image_to_mm((x + 0.5, y + 0.5)) for y, x in sorted(pixels))
    index = {p: i for i, p in enumerate(sorted(pixels))}
    edges = tuple(sorted((min(index[p], index[q]), max(index[p], index[q]))
                         for p in pixels for q in adjacency[p] if index[p] < index[q]))
    components = tuple(SkeletonComponent(
        f"skeleton-{i:04d}", pixels_i, chain, ends, branches, cycle, ordered
    ) for i, (pixels_i, chain, ends, branches, cycle, ordered) in enumerate(raw))
    return SkeletonGraph(flat, edges, components, sum(len(c.endpoint_pixels) for c in components),
                         sum(len(c.branch_pixels) for c in components), sum(c.is_cycle for c in components))


def tangents_and_normals(points: Iterable[Point]) -> tuple[tuple[Point, ...], tuple[Point, ...]]:
    pts = tuple((float(x), float(y)) for x, y in points)
    if len(pts) < 2:
        raise ValueError("centerline needs at least two points")
    tangents = []; normals = []
    for i in range(len(pts)):
        a, b = (pts[0], pts[1]) if i == 0 else ((pts[-2], pts[-1]) if i == len(pts) - 1 else (pts[i - 1], pts[i + 1]))
        dx, dy = b[0] - a[0], b[1] - a[1]; length = math.hypot(dx, dy)
        if length <= 1e-12:
            raise ValueError("centerline has a degenerate tangent")
        tx, ty = dx / length, dy / length
        tangents.append((tx, ty)); normals.append((-ty, tx))
    return tuple(tangents), tuple(normals)


def smooth_centerline(points: Iterable[Point], *, radius_mm: float, tolerance_mm: float,
                      polygon=None) -> tuple[tuple[Point, ...], float, bool]:
    """Apply Gaussian arc-length smoothing only when deviation and containment pass."""
    from .path_geometry import cumulative_lengths, interpolate_at
    pts = tuple((float(x), float(y)) for x, y in points)
    if len(pts) < 3 or radius_mm <= 0:
        return pts, 0.0, False
    cum = cumulative_lengths(pts); smoothed = [pts[0]]
    sigma = max(radius_mm / 2.0, 1e-9)
    for i in range(1, len(pts) - 1):
        station = cum[i]; left = max(0.0, station - radius_mm); right = min(cum[-1], station + radius_mm)
        samples = max(3, int(math.ceil((right - left) / max(radius_mm / 4.0, 1e-6))) + 1)
        weighted = [0.0, 0.0, 0.0]
        for j in range(samples):
            d = left + (right - left) * j / (samples - 1)
            p = interpolate_at(pts, d); w = math.exp(-0.5 * ((d - station) / sigma) ** 2)
            weighted[0] += p[0] * w; weighted[1] += p[1] * w; weighted[2] += w
        smoothed.append((weighted[0] / weighted[2], weighted[1] / weighted[2]))
    smoothed.append(pts[-1]); candidate = tuple(smoothed)
    deviation = path_deviation_mm(pts, candidate)
    if deviation > tolerance_mm + 1e-9:
        return pts, deviation, False
    line = LineString(candidate)
    if polygon is not None and not polygon.buffer(1e-9).covers(line):
        return pts, deviation, False
    return candidate, deviation, True


def maximum_turn_degrees(points: Iterable[Point]) -> float:
    pts = tuple(points)
    if len(pts) < 3:
        return 0.0
    line = LineString(pts); total = line.length
    # Compare tangents over a tenth of the total arc length to suppress pixel stair-step noise.
    window = max(1e-6, total * 0.05); maximum = 0.0
    for station in np.linspace(window, max(window, total - window), num=min(1000, max(3, len(pts)))):
        p0, p, p1 = line.interpolate(max(0.0, station - window)), line.interpolate(station), line.interpolate(min(total, station + window))
        u = (p.x - p0.x, p.y - p0.y); v = (p1.x - p.x, p1.y - p.y)
        den = math.hypot(*u) * math.hypot(*v)
        if den:
            maximum = max(maximum, math.degrees(math.acos(max(-1.0, min(1.0, (u[0] * v[0] + u[1] * v[1]) / den)))))
    return maximum
