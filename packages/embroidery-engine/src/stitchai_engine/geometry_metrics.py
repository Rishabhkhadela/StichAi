"""Geometry metrics derived from exact raster boundaries and skeleton samples."""
from __future__ import annotations

import math

import numpy as np
from shapely.geometry import Polygon
from shapely.geometry.base import BaseGeometry

from .coordinates import CoordinateTransform
from .geometry_analysis import SkeletonWidthAnalysis


def ring_to_mm(ring, transform: CoordinateTransform) -> tuple[tuple[float, float], ...]:
    return tuple(transform.image_to_mm((float(x), float(y))) for x, y in ring.coords)


def metrics_for_region(geometry: BaseGeometry, local_mask: np.ndarray,
                       offset_xy: tuple[int, int], transform: CoordinateTransform,
                       skeleton: SkeletonWidthAnalysis) -> dict:
    area_px = int(np.count_nonzero(local_mask))
    parts = (geometry,) if geometry.geom_type == "Polygon" else tuple(geometry.geoms)
    area = float(geometry.area)
    perimeter_px = float(geometry.length)
    perimeter_mm = perimeter_px * transform.mm_per_pixel
    left, top, right, bottom = geometry.bounds
    bbox_mm = transform.bbox_to_mm((left, top, right - left, bottom - top))
    centroid = transform.image_to_mm((geometry.centroid.x, geometry.centroid.y))
    representative = geometry.representative_point()
    representative_mm = transform.image_to_mm((representative.x, representative.y))
    rectangle = geometry.minimum_rotated_rectangle
    rectangle_mm = tuple(transform.image_to_mm((x, y)) for x, y in rectangle.exterior.coords)
    eigen_angle = None
    count = int(np.count_nonzero(local_mask))
    if count >= 2:
        sum_x = sum_y = sum_xx = sum_yy = sum_xy = 0.0
        for local_y, row in enumerate(local_mask):
            xs = np.flatnonzero(row).astype(np.float64) + offset_xy[0] + 0.5
            if not len(xs):
                continue
            physical_y = -(local_y + offset_xy[1] + 0.5)
            sum_x += float(np.sum(xs, dtype=np.float64))
            sum_y += physical_y * len(xs)
            sum_xx += float(np.dot(xs, xs))
            sum_yy += physical_y * physical_y * len(xs)
            sum_xy += physical_y * float(np.sum(xs, dtype=np.float64))
        mean_x, mean_y = sum_x / count, sum_y / count
        covariance = np.array([
            [sum_xx / count - mean_x * mean_x, sum_xy / count - mean_x * mean_y],
            [sum_xy / count - mean_x * mean_y, sum_yy / count - mean_y * mean_y],
        ])
        values, vectors = np.linalg.eigh(covariance)
        if values[-1] > 1e-12:
            vector = vectors[:, -1]
            eigen_angle = math.degrees(math.atan2(float(vector[1]), float(vector[0])))
            while eigen_angle >= 90:
                eigen_angle -= 180
            while eigen_angle < -90:
                eigen_angle += 180
    width_mm = [float(value) for value in skeleton.widths_mm]
    polygon_components = len(parts)
    hole_count = sum(len(part.interiors) for part in parts)
    vertices = sum(len(part.exterior.coords) + sum(len(ring.coords) for ring in part.interiors) for part in parts)
    aspect = max(bbox_mm[2], bbox_mm[3]) / min(bbox_mm[2], bbox_mm[3])
    compactness = 4.0 * math.pi * area / max(perimeter_px * perimeter_px, 1e-15)
    if len(skeleton.widths_mm) <= 2:
        reliability = "low"
    elif skeleton.branch_points_mm:
        reliability = "moderate"
    elif skeleton.converged and polygon_components == 1:
        reliability = "high"
    else:
        reliability = "moderate"
    return {
        "pixel_area": area_px,
        "polygon_area_px": area,
        "area_mm2": area * transform.mm_per_pixel ** 2,
        "perimeter_mm": perimeter_mm,
        "bbox_xywh_mm": bbox_mm,
        "centroid_xy_mm": centroid,
        "representative_point_xy_mm": representative_mm,
        "minimum_rotated_rectangle_mm": rectangle_mm,
        "principal_orientation_deg": eigen_angle,
        "aspect_ratio": aspect,
        "compactness": min(1.0, compactness),
        "hole_count": hole_count,
        "polygon_component_count": polygon_components,
        "vertex_count": vertices,
        "local_width_min_mm": min(width_mm) if width_mm else None,
        "local_width_mean_mm": float(np.mean(width_mm)) if width_mm else None,
        "local_width_median_mm": float(np.median(width_mm)) if width_mm else None,
        "local_width_max_mm": max(width_mm) if width_mm else None,
        "width_estimate_is_approximate": True,
        "skeleton_pixel_count": len(width_mm),
        "centerline_endpoints_mm": skeleton.endpoints_mm,
        "centerline_branch_points_mm": skeleton.branch_points_mm,
        "centerline_reliability": reliability,
        "skeleton_iterations": skeleton.iterations,
        "skeleton_converged": skeleton.converged,
    }
