"""Deterministic raster skeleton and Euclidean distance analysis."""
from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np

from .coordinates import CoordinateTransform


@dataclass(frozen=True)
class SkeletonWidthAnalysis:
    skeleton: np.ndarray
    diameter_map_mm: np.ndarray
    widths_mm: tuple[float, ...]
    endpoints_mm: tuple[tuple[float, float], ...]
    branch_points_mm: tuple[tuple[float, float], ...]
    iterations: int
    converged: bool

    def __post_init__(self):
        if self.skeleton.dtype != np.bool_ or self.skeleton.ndim != 2:
            raise ValueError("skeleton must be a 2D boolean array")
        if self.diameter_map_mm.shape != self.skeleton.shape:
            raise ValueError("diameter map must match skeleton dimensions")
        self.skeleton.setflags(write=False)
        self.diameter_map_mm.setflags(write=False)


def _edt_1d(values: np.ndarray) -> np.ndarray:
    """Felzenszwalb-Huttenlocher exact squared 1D Euclidean distance transform."""
    n = len(values)
    sites = np.empty(n, dtype=np.int64)
    boundaries = np.empty(n + 1, dtype=np.float64)
    output = np.empty(n, dtype=np.float64)
    k = 0
    sites[0] = 0
    boundaries[0], boundaries[1] = -np.inf, np.inf
    for q in range(1, n):
        intersection = (
            (values[q] + q * q) - (values[sites[k]] + sites[k] * sites[k])
        ) / (2.0 * (q - sites[k]))
        while intersection <= boundaries[k]:
            k -= 1
            intersection = (
                (values[q] + q * q) - (values[sites[k]] + sites[k] * sites[k])
            ) / (2.0 * (q - sites[k]))
        k += 1
        sites[k] = q
        boundaries[k] = intersection
        boundaries[k + 1] = np.inf
    k = 0
    for q in range(n):
        while boundaries[k + 1] < q:
            k += 1
        delta = q - sites[k]
        output[q] = delta * delta + values[sites[k]]
    return output


def distance_to_pixel_boundary(mask: np.ndarray) -> np.ndarray:
    """Approximate center-to-boundary radius in pixels using exact Euclidean EDT.

    Foreground/background pixel centers are one pixel apart, so the boundary
    lies half a pixel from either center. The image exterior is padded as background.
    """
    if not isinstance(mask, np.ndarray) or mask.dtype != np.bool_ or mask.ndim != 2:
        raise ValueError("mask must be a 2D boolean array")
    if not np.any(mask):
        return np.zeros(mask.shape, dtype=np.float64)
    padded = np.pad(mask, 1, constant_values=False)
    large = float((max(padded.shape) + 1) ** 2 * 4)
    costs = np.where(padded, large, 0.0)
    vertical = np.empty_like(costs)
    for x in range(costs.shape[1]):
        vertical[:, x] = _edt_1d(costs[:, x])
    squared = np.empty_like(vertical)
    for y in range(vertical.shape[0]):
        squared[y, :] = _edt_1d(vertical[y, :])
    center_distance = np.sqrt(squared[1:-1, 1:-1])
    radius = np.maximum(center_distance - 0.5, 0.5)
    return np.where(mask, radius, 0.0)


def zhang_suen_skeletonize(mask: np.ndarray, *, max_iterations: int = 1000) -> tuple[np.ndarray, int, bool]:
    """Project-owned Zhang-Suen two-subiteration thinning for binary masks."""
    if not isinstance(mask, np.ndarray) or mask.dtype != np.bool_ or mask.ndim != 2:
        raise ValueError("mask must be a 2D boolean array")
    if max_iterations < 1:
        raise ValueError("max_iterations must be positive")
    skeleton = mask.copy()
    for iteration in range(1, max_iterations + 1):
        changed = False
        for phase in (0, 1):
            padded = np.pad(skeleton, 1, constant_values=False)
            p2 = padded[:-2, 1:-1]
            p3 = padded[:-2, 2:]
            p4 = padded[1:-1, 2:]
            p5 = padded[2:, 2:]
            p6 = padded[2:, 1:-1]
            p7 = padded[2:, :-2]
            p8 = padded[1:-1, :-2]
            p9 = padded[:-2, :-2]
            neighbors = (p2, p3, p4, p5, p6, p7, p8, p9)
            count = sum(item.astype(np.uint8) for item in neighbors)
            transitions = np.zeros(mask.shape, dtype=np.uint8)
            for first, second in zip(neighbors, (*neighbors[1:], neighbors[0])):
                transitions += (~first & second).astype(np.uint8)
            if phase == 0:
                condition_a = ~(p2 & p4 & p6)
                condition_b = ~(p4 & p6 & p8)
            else:
                condition_a = ~(p2 & p4 & p8)
                condition_b = ~(p2 & p6 & p8)
            remove = (
                skeleton & (count >= 2) & (count <= 6) & (transitions == 1)
                & condition_a & condition_b
            )
            if np.any(remove):
                skeleton[remove] = False
                changed = True
        if not changed:
            return skeleton, iteration, True
    return skeleton, max_iterations, False


def analyze_skeleton_widths(
    mask: np.ndarray,
    transform: CoordinateTransform,
    *,
    offset_xy: tuple[int, int] = (0, 0),
    max_iterations: int = 1000,
) -> SkeletonWidthAnalysis:
    skeleton, iterations, converged = zhang_suen_skeletonize(mask, max_iterations=max_iterations)
    radii = distance_to_pixel_boundary(mask)
    diameters = radii * (2.0 * transform.mm_per_pixel)
    ys, xs = np.nonzero(skeleton)
    points = tuple(
        transform.image_to_mm((float(x + offset_xy[0]) + 0.5, float(y + offset_xy[1]) + 0.5))
        for y, x in zip(ys, xs)
    )
    if len(xs):
        padded = np.pad(skeleton, 1, constant_values=False)
        neighbors = (
            padded[:-2, 1:-1], padded[:-2, 2:], padded[1:-1, 2:], padded[2:, 2:],
            padded[2:, 1:-1], padded[2:, :-2], padded[1:-1, :-2], padded[:-2, :-2],
        )
        degree = sum(item.astype(np.uint8) for item in neighbors)
        endpoints_yx = np.argwhere(skeleton & (degree == 1))
        branch_yx = np.argwhere(skeleton & (degree >= 3))
        endpoints = tuple(
            transform.image_to_mm((float(x + offset_xy[0]) + 0.5, float(y + offset_xy[1]) + 0.5))
            for y, x in endpoints_yx
        )
        branches = tuple(
            transform.image_to_mm((float(x + offset_xy[0]) + 0.5, float(y + offset_xy[1]) + 0.5))
            for y, x in branch_yx
        )
        widths = tuple(float(diameters[y, x]) for y, x in zip(ys, xs))
    else:
        endpoints, branches, widths = (), (), ()
    if not np.all(np.isfinite(diameters)):
        raise ValueError("distance transform produced non-finite widths")
    diameters.setflags(write=False)
    return SkeletonWidthAnalysis(
        skeleton, diameters, widths, endpoints, branches, iterations, converged
    )
