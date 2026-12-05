"""Pixel-boundary tracing and JSON-safe polygon utilities."""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Iterable

import numpy as np
from shapely import make_valid
from shapely.geometry import GeometryCollection, MultiPolygon, Polygon
from shapely.geometry.base import BaseGeometry
from shapely.geometry.polygon import orient


Point2 = tuple[float, float]


class GeometryConstructionError(ValueError):
    """A raster boundary could not be represented as supported polygon geometry."""


@dataclass(frozen=True)
class PolygonPixelComponent:
    exterior: tuple[Point2, ...]
    holes: tuple[tuple[Point2, ...], ...] = ()

    def __post_init__(self):
        for ring in (self.exterior, *self.holes):
            if len(ring) < 4 or ring[0] != ring[-1]:
                raise ValueError("pixel-boundary rings must be closed and contain at least four points")
            if any(not math.isfinite(value) for point in ring for value in point):
                raise ValueError("ring coordinates must be finite")


def signed_ring_area(ring: Iterable[Point2]) -> float:
    points = tuple(ring)
    return 0.5 * sum(
        points[index][0] * points[index + 1][1]
        - points[index + 1][0] * points[index][1]
        for index in range(len(points) - 1)
    )


def _direction(start: tuple[int, int], end: tuple[int, int]) -> int:
    delta = (end[0] - start[0], end[1] - start[1])
    directions = {(1, 0): 0, (0, 1): 1, (-1, 0): 2, (0, -1): 3}
    try:
        return directions[delta]
    except KeyError as exc:
        raise GeometryConstructionError("boundary edge is not a unit grid edge") from exc


def trace_pixel_boundary_rings(mask: np.ndarray, *, max_edges: int = 5_000_000) -> tuple[tuple[Point2, ...], ...]:
    """Trace exact pixel-cell edges; diagonal contacts stay separate valid loops.

    Pixel coordinates address cell boundaries: cell (x,y) occupies
    [x,x+1] x [y,y+1]. Raster Y points down here; the physical transform flips it.
    """
    if not isinstance(mask, np.ndarray) or mask.dtype != np.bool_ or mask.ndim != 2:
        raise ValueError("mask must be a 2D boolean array")
    if max_edges < 1:
        raise ValueError("max_edges must be positive")
    height, width = mask.shape
    edges: set[tuple[tuple[int, int], tuple[int, int]]] = set()
    for y, x in np.argwhere(mask):
        y, x = int(y), int(x)
        if y == 0 or not mask[y - 1, x]:
            edges.add(((x, y), (x + 1, y)))
        if x == width - 1 or not mask[y, x + 1]:
            edges.add(((x + 1, y), (x + 1, y + 1)))
        if y == height - 1 or not mask[y + 1, x]:
            edges.add(((x + 1, y + 1), (x, y + 1)))
        if x == 0 or not mask[y, x - 1]:
            edges.add(((x, y + 1), (x, y)))
        if len(edges) > max_edges:
            raise GeometryConstructionError(f"boundary edge limit exceeded ({max_edges})")
    if not edges:
        return ()

    outgoing: dict[tuple[int, int], list[tuple[int, int]]] = {}
    for start, end in edges:
        outgoing.setdefault(start, []).append(end)
    for values in outgoing.values():
        values.sort()

    remaining = set(edges)
    rings: list[tuple[Point2, ...]] = []
    while remaining:
        first = min(remaining)
        start, current_end = first
        ring = [start]
        current_start = start
        steps = 0
        while True:
            edge = (current_start, current_end)
            if edge not in remaining:
                raise GeometryConstructionError("boundary traversal encountered a reused edge")
            remaining.remove(edge)
            ring.append(current_end)
            steps += 1
            if steps > len(edges):
                raise GeometryConstructionError("boundary traversal did not close")
            if current_end == start:
                break
            options = [
                end for end in outgoing.get(current_end, ())
                if (current_end, end) in remaining
            ]
            if not options:
                raise GeometryConstructionError("open pixel boundary encountered")
            incoming_direction = _direction(current_start, current_end)
            rank = {
                (incoming_direction + 1) % 4: 0,  # right turn separates diagonal cells
                incoming_direction: 1,
                (incoming_direction - 1) % 4: 2,
                (incoming_direction + 2) % 4: 3,
            }
            current_start = current_end
            current_end = min(options, key=lambda end: (rank[_direction(current_start, end)], end))
        closed = tuple((float(x), float(y)) for x, y in ring)
        if abs(signed_ring_area(closed)) <= 0:
            raise GeometryConstructionError("degenerate zero-area boundary ring")
        rings.append(closed)
    return tuple(sorted(rings, key=lambda ring: (
        0 if signed_ring_area(ring) > 0 else 1,
        min(point[1] for point in ring),
        min(point[0] for point in ring),
        -abs(signed_ring_area(ring)),
    )))


def build_pixel_geometry(
    mask: np.ndarray,
    *,
    offset_xy: tuple[int, int] = (0, 0),
    max_edges: int = 5_000_000,
) -> tuple[BaseGeometry, tuple[PolygonPixelComponent, ...]]:
    """Build Polygon/MultiPolygon from grid-edge rings, retaining nested holes."""
    rings = trace_pixel_boundary_rings(mask, max_edges=max_edges)
    if not rings:
        return Polygon(), ()
    dx, dy = offset_xy
    shifted = tuple(tuple((x + dx, y + dy) for x, y in ring) for ring in rings)
    outer_rings = [ring for ring in shifted if signed_ring_area(ring) > 0]
    hole_rings = [ring for ring in shifted if signed_ring_area(ring) < 0]
    if not outer_rings:
        raise GeometryConstructionError("boundary contains holes without an exterior ring")
    shells = [Polygon(ring) for ring in outer_rings]
    assigned_holes: list[list[tuple[Point2, ...]]] = [[] for _ in shells]
    for hole in hole_rings:
        hole_shape = Polygon(hole)
        sample = hole_shape.representative_point()
        containers = [i for i, shell in enumerate(shells) if shell.contains(sample)]
        if not containers:
            raise GeometryConstructionError("interior contour has no containing exterior")
        parent_index = min(containers, key=lambda i: (shells[i].area, i))
        assigned_holes[parent_index].append(hole)
    polygons = [
        Polygon(outer, holes=assigned_holes[index])
        for index, outer in enumerate(outer_rings)
    ]
    geometry: BaseGeometry = polygons[0] if len(polygons) == 1 else MultiPolygon(polygons)
    components = tuple(
        PolygonPixelComponent(
            tuple((float(x), float(y)) for x, y in polygon.exterior.coords),
            tuple(tuple((float(x), float(y)) for x, y in ring.coords) for ring in polygon.interiors),
        )
        for polygon in polygons
    )
    return geometry, components


def polygon_parts(geometry: BaseGeometry) -> tuple[Polygon, ...]:
    if isinstance(geometry, Polygon):
        return (geometry,)
    if isinstance(geometry, MultiPolygon):
        return tuple(geometry.geoms)
    if isinstance(geometry, GeometryCollection):
        parts = []
        for child in geometry.geoms:
            parts.extend(polygon_parts(child))
        return tuple(parts)
    return ()


def geometry_from_polygon_parts(parts: Iterable[Polygon]) -> BaseGeometry:
    polygons = tuple(parts)
    if not polygons:
        return Polygon()
    return polygons[0] if len(polygons) == 1 else MultiPolygon(polygons)


def validate_or_repair_geometry(
    geometry: BaseGeometry,
    *,
    repair_invalid: bool = False,
) -> tuple[BaseGeometry, bool, float, int]:
    """Return geometry, repaired flag, absolute area change, discarded non-area parts."""
    if geometry.is_valid:
        return geometry, False, 0.0, 0
    if not repair_invalid:
        return geometry, False, 0.0, 0
    repaired = make_valid(geometry)
    polygons = polygon_parts(repaired)
    if not polygons:
        raise GeometryConstructionError("repair produced no polygonal area")
    repaired_geometry = geometry_from_polygon_parts(polygons)
    if not repaired_geometry.is_valid:
        raise GeometryConstructionError("repair did not produce valid polygon geometry")
    discarded = max(0, len(getattr(repaired, "geoms", ())) - len(polygons))
    return repaired_geometry, True, abs(repaired_geometry.area - geometry.area), discarded


def rings_from_geometry(geometry: BaseGeometry) -> tuple[PolygonPixelComponent, ...]:
    """Return deterministic closed rings from Polygon/MultiPolygon geometry."""
    parts = sorted(
        polygon_parts(geometry),
        key=lambda polygon: (
            round(polygon.bounds[1], 9), round(polygon.bounds[0], 9),
            round(polygon.area, 9),
        ),
    )
    return tuple(
        PolygonPixelComponent(
            tuple((float(x), float(y)) for x, y in polygon.exterior.coords),
            tuple(tuple((float(x), float(y)) for x, y in ring.coords) for ring in polygon.interiors),
        )
        for polygon in parts
    )


def _scanline_intersections(ring: Iterable[tuple[float, float]], y: float) -> list[float]:
    points = tuple(ring)
    xs = []
    for (x0, y0), (x1, y1) in zip(points[:-1], points[1:]):
        if (y0 <= y < y1) or (y1 <= y < y0):
            xs.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
    return xs


def rasterize_pixel_geometry(
    geometry: BaseGeometry,
    shape_yx: tuple[int, int],
    *,
    origin_xy: tuple[int, int] = (0, 0),
) -> np.ndarray:
    """Rasterize polygons at pixel centers using even/odd ring filling."""
    height, width = shape_yx
    result = np.zeros((height, width), dtype=np.bool_)
    ox, oy = origin_xy
    for polygon in polygon_parts(geometry):
        rings = (polygon.exterior, *polygon.interiors)
        min_y, max_y = polygon.bounds[1], polygon.bounds[3]
        row_start = max(0, math.floor(min_y - oy))
        row_end = min(height, math.ceil(max_y - oy))
        for row in range(row_start, row_end):
            y = oy + row + 0.5
            intersections = sorted(
                x for ring in rings for x in _scanline_intersections(ring.coords, y)
            )
            for left, right in zip(intersections[::2], intersections[1::2]):
                x_start = max(0, math.ceil(left - ox - 0.5 - 1e-10))
                x_stop = min(width, math.ceil(right - ox - 0.5 - 1e-10))
                if x_stop > x_start:
                    result[row, x_start:x_stop] = True
    return result
