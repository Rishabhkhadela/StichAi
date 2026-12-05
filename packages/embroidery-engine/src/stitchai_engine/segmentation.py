"""Deterministic, embroidery-oriented raster color segmentation.

Perceptual merges use CIE 1976 Delta E (Euclidean CIELAB, D65/2 degree).
Foreground components use 8-connectivity; enclosed background uses 4-connectivity.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from hashlib import sha256
from typing import Literal

import numpy as np
from PIL import Image

from .models import PreprocessResult


@dataclass(frozen=True)
class SegmentationConfig:
    alpha_threshold: int = 0
    max_colors: int = 8
    random_seed: int = 0
    minimum_color_coverage: float = 0.0
    color_merge_delta_e: float = 10.0
    exact_color_limit: int = 32
    kmeans_sample_size: int = 100_000
    kmeans_max_iterations: int = 50
    kmeans_tolerance: float = 0.05
    min_component_area: int = 0
    max_regions: int = 20_000
    max_scanline_runs: int = 250_000
    max_mask_bytes: int = 268_435_456
    max_pixels: int = 40_000_000

    def __post_init__(self):
        integer_fields = (
            "alpha_threshold", "max_colors", "random_seed", "exact_color_limit",
            "kmeans_sample_size", "kmeans_max_iterations", "min_component_area",
            "max_regions", "max_scanline_runs", "max_mask_bytes", "max_pixels",
        )
        for field in integer_fields:
            value = getattr(self, field)
            if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
                raise ValueError(f"{field} must be an integer")
        numeric_fields = ("minimum_color_coverage", "color_merge_delta_e", "kmeans_tolerance")
        for field in numeric_fields:
            value = getattr(self, field)
            if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, float, np.integer, np.floating)):
                raise ValueError(f"{field} must be numeric")
        if not 0 <= self.alpha_threshold <= 255:
            raise ValueError("alpha_threshold must be in 0..255")
        if not 1 <= self.max_colors <= 256:
            raise ValueError("max_colors must be in 1..256")
        if self.random_seed < 0:
            raise ValueError("random_seed must be non-negative")
        if not 0.0 <= self.minimum_color_coverage <= 1.0:
            raise ValueError("minimum_color_coverage must be in 0..1")
        if not np.isfinite(self.color_merge_delta_e) or self.color_merge_delta_e < 0:
            raise ValueError("color_merge_delta_e must be finite and non-negative")
        if not 1 <= self.exact_color_limit <= 256:
            raise ValueError("exact_color_limit must be in 1..256")
        if self.kmeans_sample_size < 1 or self.kmeans_max_iterations < 1:
            raise ValueError("K-means sample size and iteration count must be positive")
        if not np.isfinite(self.kmeans_tolerance) or self.kmeans_tolerance < 0:
            raise ValueError("kmeans_tolerance must be finite and non-negative")
        if (self.min_component_area < 0 or self.max_regions < 1
                or self.max_scanline_runs < 1 or self.max_mask_bytes < 1 or self.max_pixels < 1):
            raise ValueError("area and complexity limits are invalid")


@dataclass(frozen=True)
class ThreadColorCandidate:
    color_id: str
    rgb: tuple[int, int, int]
    lab: tuple[float, float, float]
    pixel_count: int
    coverage: float
    source: Literal["exact", "kmeans"]

    def __post_init__(self):
        if not isinstance(self.color_id, str) or not self.color_id.startswith("color-"):
            raise ValueError("invalid color candidate identifier")
        if self.source not in ("exact", "kmeans"):
            raise ValueError("invalid color candidate source")
        if len(self.rgb) != 3 or any(
            isinstance(value, (bool, np.bool_))
            or not isinstance(value, (int, np.integer))
            or not 0 <= value <= 255 for value in self.rgb
        ):
            raise ValueError("candidate RGB must contain three byte values")
        if len(self.lab) != 3 or not np.all(np.isfinite(self.lab)):
            raise ValueError("candidate Lab must contain three finite values")
        if (isinstance(self.pixel_count, (bool, np.bool_))
                or not isinstance(self.pixel_count, (int, np.integer)) or self.pixel_count <= 0):
            raise ValueError("candidate pixel_count must be a positive integer")
        if (isinstance(self.coverage, (bool, np.bool_))
                or not isinstance(self.coverage, (int, float, np.integer, np.floating))
                or not np.isfinite(self.coverage) or not 0 < self.coverage <= 1):
            raise ValueError("candidate coverage must be finite and in (0, 1]")


@dataclass(frozen=True, eq=False)
class ConnectedRegion:
    region_id: str
    color_id: str
    pixel_count: int
    bbox_xywh: tuple[int, int, int, int]
    centroid_xy: tuple[float, float]
    hole_count: int
    mask: np.ndarray

    def __post_init__(self):
        if (not isinstance(self.region_id, str) or not self.region_id.startswith("region-")
                or not isinstance(self.color_id, str) or not self.color_id.startswith("color-")):
            raise ValueError("invalid connected-region identifier")
        integer_values = (self.pixel_count, self.hole_count, *self.bbox_xywh)
        if any(isinstance(value, (bool, np.bool_))
               or not isinstance(value, (int, np.integer)) for value in integer_values):
            raise ValueError("region counts and bounds must be integers")
        if self.pixel_count <= 0 or self.hole_count < 0:
            raise ValueError("region area and hole count are invalid")
        if (len(self.bbox_xywh) != 4 or self.bbox_xywh[0] < 0 or self.bbox_xywh[1] < 0
                or self.bbox_xywh[2] < 1 or self.bbox_xywh[3] < 1):
            raise ValueError("region bounding box is invalid")
        if (not isinstance(self.mask, np.ndarray) or self.mask.dtype != np.bool_
                or self.mask.shape != (self.bbox_xywh[3], self.bbox_xywh[2])):
            raise ValueError("region mask must match its bounding box")
        if int(np.count_nonzero(self.mask)) != self.pixel_count:
            raise ValueError("region pixel_count does not match its mask")
        if len(self.centroid_xy) != 2 or not np.all(np.isfinite(self.centroid_xy)):
            raise ValueError("region centroid must be finite")
        self.mask.setflags(write=False)


@dataclass(frozen=True, eq=False)
class ColorMask:
    candidate: ThreadColorCandidate
    mask: np.ndarray
    regions: tuple[ConnectedRegion, ...]

    def __post_init__(self):
        if not isinstance(self.candidate, ThreadColorCandidate):
            raise ValueError("candidate must be a ThreadColorCandidate")
        if not isinstance(self.mask, np.ndarray) or self.mask.dtype != np.bool_ or self.mask.ndim != 2:
            raise ValueError("color mask must be a 2D boolean array")
        if any(not isinstance(region, ConnectedRegion) for region in self.regions):
            raise ValueError("regions must contain ConnectedRegion models")
        if int(np.count_nonzero(self.mask)) != self.candidate.pixel_count:
            raise ValueError("candidate pixel_count must match its color mask")
        if sum(region.pixel_count for region in self.regions) != self.candidate.pixel_count:
            raise ValueError("region areas must account for the color mask")
        if any(region.color_id != self.candidate.color_id for region in self.regions):
            raise ValueError("region color_id must match its color mask")
        covered = np.zeros(self.mask.shape, dtype=np.bool_)
        height, width = self.mask.shape
        for region in self.regions:
            x, y, region_width, region_height = region.bbox_xywh
            if x + region_width > width or y + region_height > height:
                raise ValueError("region bounds must fit within the color mask")
            tile = covered[y:y + region_height, x:x + region_width]
            if np.any(tile & region.mask):
                raise ValueError("connected region masks must be disjoint")
            tile |= region.mask
        if not np.array_equal(covered, self.mask):
            raise ValueError("connected regions must exactly cover the color mask")
        self.mask.setflags(write=False)


@dataclass(frozen=True)
class SegmentationStatistics:
    image_width: int
    image_height: int
    total_pixels: int
    foreground_pixels: int
    excluded_pixels: int
    assigned_pixels: int
    source_unique_color_count: int | None
    color_count: int
    region_count: int
    filtered_color_count: int
    filtered_component_count: int
    algorithm: Literal["exact", "kmeans"]
    connectivity: int = 8
    hole_connectivity: int = 4

    def __post_init__(self):
        if self.algorithm not in ("exact", "kmeans"):
            raise ValueError("algorithm must be exact or kmeans")
        values = (
            self.image_width, self.image_height, self.total_pixels, self.foreground_pixels,
            self.excluded_pixels, self.assigned_pixels, self.color_count, self.region_count,
            self.filtered_color_count, self.filtered_component_count,
            self.connectivity, self.hole_connectivity,
        )
        if any(isinstance(value, (bool, np.bool_))
               or not isinstance(value, (int, np.integer)) for value in values):
            raise ValueError("statistics values must be integers")
        if any(value < 0 for value in values) or self.image_width < 1 or self.image_height < 1:
            raise ValueError("statistics counts or dimensions are invalid")
        if self.total_pixels != self.image_width * self.image_height or self.foreground_pixels > self.total_pixels:
            raise ValueError("statistics dimensions and pixel counts are inconsistent")
        if self.assigned_pixels + self.excluded_pixels != self.foreground_pixels:
            raise ValueError("assigned and excluded pixels must account for foreground")
        if self.source_unique_color_count is not None:
            value = self.source_unique_color_count
            if (isinstance(value, (bool, np.bool_))
                    or not isinstance(value, (int, np.integer)) or value < 0):
                raise ValueError("unique color count must be a non-negative integer or None")
        if self.connectivity != 8 or self.hole_connectivity != 4:
            raise ValueError("this implementation uses 8/4 dual connectivity")


@dataclass(frozen=True)
class SegmentationWarning:
    code: str
    message: str
    severity: Literal["info", "warning", "error"] = "warning"
    affected_ids: tuple[str, ...] = ()
    pixel_count: int = 0

    def __post_init__(self):
        if (not isinstance(self.code, str) or not self.code.strip()
                or not isinstance(self.message, str) or not self.message.strip()
                or self.severity not in ("info", "warning", "error")):
            raise ValueError("warning code, message, or severity is invalid")
        if (isinstance(self.pixel_count, (bool, np.bool_))
                or not isinstance(self.pixel_count, (int, np.integer)) or self.pixel_count < 0):
            raise ValueError("warning pixel_count must be a non-negative integer")
        if any(not isinstance(item, str) for item in self.affected_ids):
            raise ValueError("warning affected_ids must be strings")


@dataclass(frozen=True, eq=False)
class SegmentationResult:
    foreground_mask: np.ndarray
    color_masks: tuple[ColorMask, ...]
    excluded_mask: np.ndarray
    statistics: SegmentationStatistics
    warnings: tuple[SegmentationWarning, ...]
    supported: bool = True

    def __post_init__(self):
        if (not isinstance(self.foreground_mask, np.ndarray)
                or self.foreground_mask.dtype != np.bool_ or self.foreground_mask.ndim != 2):
            raise ValueError("foreground_mask must be a 2D boolean array")
        if (not isinstance(self.excluded_mask, np.ndarray)
                or self.excluded_mask.dtype != np.bool_
                or self.excluded_mask.shape != self.foreground_mask.shape):
            raise ValueError("excluded_mask must match foreground dimensions")
        if not isinstance(self.statistics, SegmentationStatistics):
            raise ValueError("statistics must be SegmentationStatistics")
        if any(not isinstance(item, ColorMask) for item in self.color_masks):
            raise ValueError("color_masks must contain ColorMask models")
        if any(not isinstance(item, SegmentationWarning) for item in self.warnings):
            raise ValueError("warnings must contain SegmentationWarning models")
        if not isinstance(self.supported, bool):
            raise ValueError("supported must be boolean")
        if (self.statistics.image_width != self.foreground_mask.shape[1]
                or self.statistics.image_height != self.foreground_mask.shape[0]):
            raise ValueError("statistics dimensions must match masks")
        assigned = np.zeros(self.foreground_mask.shape, dtype=np.bool_)
        for color in self.color_masks:
            if color.mask.shape != self.foreground_mask.shape or np.any(assigned & color.mask):
                raise ValueError("color masks must match dimensions and be disjoint")
            assigned |= color.mask
        if (np.any(assigned & self.excluded_mask)
                or not np.array_equal(assigned | self.excluded_mask, self.foreground_mask)):
            raise ValueError("every foreground pixel must be assigned or explicitly excluded")
        if len(self.color_masks) != self.statistics.color_count:
            raise ValueError("statistics color_count must match masks")
        if (self.statistics.assigned_pixels != int(np.count_nonzero(assigned))
                or self.statistics.excluded_pixels != int(np.count_nonzero(self.excluded_mask))):
            raise ValueError("statistics pixel counts must match result masks")
        if self.statistics.region_count != sum(len(color.regions) for color in self.color_masks):
            raise ValueError("statistics region_count must match masks")
        self.foreground_mask.setflags(write=False)
        self.excluded_mask.setflags(write=False)

class SegmentationComplexityError(ValueError):
    """Artwork exceeded a configured safety or region-complexity limit."""
    def __init__(self, warning: SegmentationWarning):
        self.warning = warning
        super().__init__(warning.message)


def rgb_to_lab(rgb: np.ndarray) -> np.ndarray:
    """Convert sRGB (uint8 or float 0..255) to CIELAB, D65/2 degree."""
    values = np.asarray(rgb, dtype=np.float64)
    if values.ndim < 1 or values.shape[-1] != 3:
        raise ValueError("RGB input must have a final dimension of length 3")
    if not np.all(np.isfinite(values)) or np.any(values < 0) or np.any(values > 255):
        raise ValueError("RGB values must be finite and within 0..255")
    srgb = values / 255.0
    linear = np.where(srgb <= 0.04045, srgb / 12.92, ((srgb + 0.055) / 1.055) ** 2.4)
    matrix = np.array([[0.4124564, 0.3575761, 0.1804375],
                       [0.2126729, 0.7151522, 0.0721750],
                       [0.0193339, 0.1191920, 0.9503041]])
    xyz = linear @ matrix.T / np.array([0.95047, 1.0, 1.08883])
    delta = 6.0 / 29.0
    f = np.where(xyz > delta ** 3, np.cbrt(xyz), xyz / (3 * delta ** 2) + 4 / 29)
    fx, fy, fz = f[..., 0], f[..., 1], f[..., 2]
    return np.stack((116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)), axis=-1)


def _small_exact_palette(pixels: np.ndarray, limit: int) -> np.ndarray | None:
    colors: set[tuple[int, int, int]] = set()
    for start in range(0, len(pixels), 65_536):
        colors.update(tuple(int(v) for v in row)
                      for row in np.unique(pixels[start:start + 65_536], axis=0))
        if len(colors) > limit:
            return None
    return np.array(sorted(colors), dtype=np.uint8)


def _kmeans_centers(pixels: np.ndarray, config: SegmentationConfig) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(config.random_seed)
    size = min(len(pixels), config.kmeans_sample_size)
    sample = pixels if size == len(pixels) else pixels[rng.choice(len(pixels), size, replace=False)]
    unique, weights = np.unique(sample, axis=0, return_counts=True)
    labs = rgb_to_lab(unique)
    k = min(config.max_colors, len(labs))
    selected = [int(rng.choice(len(labs), p=weights / weights.sum()))]
    min_d2 = np.sum((labs - labs[selected[0]]) ** 2, axis=1)
    while len(selected) < k:
        scores = min_d2 * weights
        scores[selected] = 0
        if scores.sum() <= 0:
            choice = next(i for i in range(len(labs)) if i not in selected)
        else:
            choice = int(rng.choice(len(labs), p=scores / scores.sum()))
        selected.append(choice)
        min_d2 = np.minimum(min_d2, np.sum((labs - labs[choice]) ** 2, axis=1))
    centers = labs[selected].copy()
    for _ in range(config.kmeans_max_iterations):
        d2 = np.sum((labs[:, None, :] - centers[None, :, :]) ** 2, axis=2)
        labels = np.argmin(d2, axis=1)
        mass = np.bincount(labels, weights=weights, minlength=k)
        updated = centers.copy()
        residual = np.min(d2, axis=1) * weights
        for i in range(k):
            members = labels == i
            if mass[i]:
                updated[i] = np.average(labs[members], axis=0, weights=weights[members])
            else:
                updated[i] = labs[int(np.argmax(residual))]
        movement = float(np.max(np.linalg.norm(updated - centers, axis=1)))
        centers = updated
        if movement <= config.kmeans_tolerance:
            break
    labels = np.argmin(np.sum((labs[:, None, :] - centers[None, :, :]) ** 2, axis=2), axis=1)
    mass = np.bincount(labels, weights=weights, minlength=k)
    return centers[mass > 0], mass[mass > 0]


def _merge_centers(centers: np.ndarray, weights: np.ndarray, threshold: float) -> tuple[np.ndarray, np.ndarray]:
    groups = [(np.asarray(c, dtype=np.float64), float(weights[i]), (i,)) for i, c in enumerate(centers)]
    groups.sort(key=lambda g: tuple(float(v) for v in g[0]))
    while len(groups) > 1:
        best = None
        for i in range(len(groups)):
            for j in range(i + 1, len(groups)):
                distance = float(np.linalg.norm(groups[i][0] - groups[j][0]))
                key = (distance, i, j)
                if distance <= threshold and (best is None or key < best):
                    best = key
        if best is None:
            break
        _, i, j = best
        left, right = groups[i], groups[j]
        weight = left[1] + right[1]
        center = (left[0] * left[1] + right[0] * right[1]) / weight
        members = tuple(sorted(left[2] + right[2]))
        groups = [g for n, g in enumerate(groups) if n not in (i, j)]
        groups.append((center, weight, members))
        groups.sort(key=lambda g: tuple(float(v) for v in g[0]))
    centers_out = np.array([g[0] for g in groups], dtype=np.float64)
    mapping = np.empty(len(centers), dtype=np.int16)
    for new, group in enumerate(groups):
        for old in group[2]:
            mapping[old] = new
    return centers_out, mapping


def _assign_exact(pixels: np.ndarray, palette: np.ndarray) -> np.ndarray:
    labels = np.empty(len(pixels), dtype=np.int16)
    for start in range(0, len(pixels), 65_536):
        chunk = pixels[start:start + 65_536]
        matches = np.all(chunk[:, None, :] == palette[None, :, :], axis=2)
        labels[start:start + len(chunk)] = np.argmax(matches, axis=1)
    return labels


def _assign_labs(pixels: np.ndarray, centers: np.ndarray) -> np.ndarray:
    labels = np.empty(len(pixels), dtype=np.int16)
    for start in range(0, len(pixels), 65_536):
        lab = rgb_to_lab(pixels[start:start + 65_536])
        distance = np.sum((lab[:, None, :] - centers[None, :, :]) ** 2, axis=2)
        labels[start:start + len(lab)] = np.argmin(distance, axis=1)
    return labels

def _label_runs(mask: np.ndarray, connectivity: int, max_runs: int | None = None) -> dict[int, list[tuple[int, int, int]]]:
    """Return 8-connected foreground or 4-connected background scanline groups."""
    parents: list[int] = []
    ranks: list[int] = []
    runs: list[tuple[int, int, int]] = []
    previous: list[tuple[int, int, int]] = []

    def find(i: int) -> int:
        while parents[i] != i:
            parents[i] = parents[parents[i]]
            i = parents[i]
        return i

    def union(a: int, b: int):
        ra, rb = find(a), find(b)
        if ra == rb:
            return
        if ranks[ra] < ranks[rb]:
            ra, rb = rb, ra
        parents[rb] = ra
        if ranks[ra] == ranks[rb]:
            ranks[ra] += 1

    for y, row in enumerate(mask):
        edges = np.flatnonzero(np.diff(np.pad(row.astype(np.int8), (1, 1))))
        current = []
        previous_index = 0
        for a, b in zip(edges[::2], edges[1::2]):
            start, stop = int(a), int(b)
            label = len(runs)
            runs.append((y, start, stop))
            if max_runs is not None and len(runs) > max_runs:
                raise SegmentationComplexityError(SegmentationWarning(
                    "scanline_complexity_exceeded",
                    f"Artwork exceeds the configured limit of {max_runs} scanline runs.",
                    "error"))
            parents.append(label)
            ranks.append(0)
            current.append((start, stop, label))
            margin = 1 if connectivity == 8 else 0
            while previous_index < len(previous) and previous[previous_index][1] < start - margin:
                previous_index += 1
            scan = previous_index
            while scan < len(previous):
                ps, pe, plabel = previous[scan]
                if ps > stop - 1 + margin:
                    break
                overlap = pe >= start and ps <= stop if connectivity == 8 else pe > start and ps < stop
                if overlap:
                    union(label, plabel)
                scan += 1
        previous = current
    groups: dict[int, list[tuple[int, int, int]]] = {}
    for i, run in enumerate(runs):
        groups.setdefault(find(i), []).append(run)
    return groups


def _hole_count(mask: np.ndarray, max_runs: int | None = None) -> int:
    if min(mask.shape) < 3:
        return 0
    height, width = mask.shape
    groups = _label_runs(~mask, 4, max_runs)
    return sum(not any(y == 0 or y == height-1 or x0 == 0 or x1 == width
                       for y, x0, x1 in runs) for runs in groups.values())


def _make_region(color_id: str, runs: list[tuple[int, int, int]], max_runs: int) -> ConnectedRegion:
    ys = [r[0] for r in runs]
    x0, x1 = min(r[1] for r in runs), max(r[2] for r in runs)
    y0, y1 = min(ys), max(ys) + 1
    mask = np.zeros((y1-y0, x1-x0), dtype=np.bool_)
    area = sum(x1r-x0r for _, x0r, x1r in runs)
    sum_x = sum((x0r+x1r) * (x1r-x0r) / 2 for _, x0r, x1r in runs)
    sum_y = sum(y * (x1r-x0r) for y, x0r, x1r in runs)
    for y, start, stop in runs:
        mask[y-y0, start-x0:stop-x0] = True
    region_key = f"{y0:06x}-{x0:06x}-{area:08x}"
    return ConnectedRegion(
        region_id=f"region-{color_id[6:]}-{region_key}", color_id=color_id,
        pixel_count=area, bbox_xywh=(x0, y0, x1-x0, y1-y0),
        centroid_xy=(sum_x/area, sum_y/area), hole_count=_hole_count(mask, max_runs), mask=mask,
    )


def _stable_color_id(rgb: tuple[int, int, int]) -> str:
    return "color-" + sha256(bytes(rgb)).hexdigest()[:12]


def segment_image(image: Image.Image | PreprocessResult,
                  config: SegmentationConfig | None = None) -> SegmentationResult:
    """Segment an RGBA preprocessing result into deterministic color masks/regions.

    Transparent pixels never enter clustering. Opaque white is retained. Coverage
    is measured against foreground pixels; any threshold-filtered pixels are in
    excluded_mask. No morphology is applied.
    """
    cfg = config or SegmentationConfig()
    source = image.image if isinstance(image, PreprocessResult) else image
    if not isinstance(source, Image.Image):
        raise TypeError("image must be a PIL image or PreprocessResult")
    rgba = np.asarray(source.convert("RGBA"), dtype=np.uint8)
    height, width = rgba.shape[:2]
    total = width * height
    if total > cfg.max_pixels:
        warning = SegmentationWarning("pixel_limit_exceeded",
            f"Image has {total} pixels; configured limit is {cfg.max_pixels}.", "error",
            pixel_count=total)
        raise SegmentationComplexityError(warning)
    foreground = rgba[..., 3] > cfg.alpha_threshold
    foreground_count = int(np.count_nonzero(foreground))
    excluded = np.zeros((height, width), dtype=np.bool_)
    warnings_out: list[SegmentationWarning] = []
    if foreground_count == 0:
        warnings_out.append(SegmentationWarning("empty_foreground", "No pixels exceed alpha_threshold."))
        stats = SegmentationStatistics(width, height, total, 0, 0, 0, 0, 0, 0, 0, 0, "exact")
        return SegmentationResult(foreground, (), excluded, stats, tuple(warnings_out))

    fg_indices = np.flatnonzero(foreground.ravel())
    pixels = rgba[..., :3].reshape(-1, 3)[fg_indices]
    palette = _small_exact_palette(pixels, min(cfg.exact_color_limit, cfg.max_colors))
    if palette is not None and len(palette):
        algorithm: Literal["exact", "kmeans"] = "exact"
        centers = rgb_to_lab(palette)
        labels = _assign_exact(pixels, palette)
        palette_weights = np.bincount(labels, minlength=len(palette))
        merged, cluster_to_group = _merge_centers(centers, palette_weights, cfg.color_merge_delta_e)
        unique_count: int | None = len(palette)
    else:
        algorithm = "kmeans"
        centers, center_weights = _kmeans_centers(pixels, cfg)
        merged, cluster_to_group = _merge_centers(centers, center_weights, cfg.color_merge_delta_e)
        labels = _assign_labs(pixels, centers)
        unique_count = None
        warnings_out.append(SegmentationWarning(
            "colors_quantized",
            f"Artwork exceeded the exact-color limit and was quantized to at most {cfg.max_colors} colors.",
            "info"))
    group_labels = cluster_to_group[labels]
    group_count = len(merged)
    counts = np.bincount(group_labels, minlength=group_count)
    sums = np.stack([np.bincount(group_labels, weights=pixels[:, c], minlength=group_count)
                     for c in range(3)], axis=1)
    rgbs = np.rint(sums / np.maximum(counts[:, None], 1)).astype(np.uint8)
    candidates = []
    for i, rgb_array in enumerate(rgbs):
        rgb = tuple(int(v) for v in rgb_array)
        lab = tuple(float(v) for v in rgb_to_lab(rgb_array))
        candidates.append(ThreadColorCandidate(
            _stable_color_id(rgb), rgb, lab, int(counts[i]),
            float(counts[i] / foreground_count), algorithm))
    order = sorted(range(group_count), key=lambda i: candidates[i].color_id)
    remap = np.empty(group_count, dtype=np.int16)
    for new_index, old_index in enumerate(order):
        remap[old_index] = new_index
    group_labels = remap[group_labels]
    candidates = [candidates[i] for i in order]
    estimated_masks = sum(counts[i] / foreground_count + 1e-15 >= cfg.minimum_color_coverage for i in range(group_count))
    estimated_mask_bytes = estimated_masks * total
    if estimated_mask_bytes > cfg.max_mask_bytes:
        raise SegmentationComplexityError(SegmentationWarning(
            "mask_memory_limit_exceeded",
            f"Binary masks need about {estimated_mask_bytes} bytes; configured limit is {cfg.max_mask_bytes}.",
            "error", pixel_count=foreground_count))
    if len(centers) > len(merged):
        warnings_out.append(SegmentationWarning(
            "perceptually_merged_colors",
            f"Colors within CIE76 Delta E {cfg.color_merge_delta_e:g} were merged.", "info"))

    retained: list[ColorMask] = []
    total_regions_seen = 0
    filtered_color_count = filtered_component_count = 0
    for index, candidate in enumerate(candidates):
        original = np.zeros((height, width), dtype=np.bool_)
        original.ravel()[fg_indices[group_labels == index]] = True
        count = int(counts[order[index]])
        coverage = count / foreground_count
        if coverage + 1e-15 < cfg.minimum_color_coverage:
            excluded |= original
            filtered_color_count += 1
            warnings_out.append(SegmentationWarning(
                "color_below_minimum_coverage",
                f"{candidate.color_id} coverage {coverage:.6f} is below the configured minimum.",
                "warning", (candidate.color_id,), count))
            continue

        components = _label_runs(original, 8, cfg.max_scanline_runs)
        total_regions_seen += len(components)
        if total_regions_seen > cfg.max_regions:
            raise SegmentationComplexityError(SegmentationWarning(
                "region_complexity_exceeded",
                f"Artwork exceeds the configured limit of {cfg.max_regions} connected regions.",
                "error", (candidate.color_id,), count))
        clean = original.copy()
        regions = []
        removed = removed_pixels = 0
        for runs in components.values():
            region = _make_region(candidate.color_id, runs, cfg.max_scanline_runs)
            if region.pixel_count < cfg.min_component_area:
                x, y, w, h = region.bbox_xywh
                clean[y:y+h, x:x+w][region.mask] = False
                excluded[y:y+h, x:x+w][region.mask] = True
                removed += 1
                removed_pixels += region.pixel_count
            else:
                regions.append(region)
        filtered_component_count += removed
        if removed:
            warnings_out.append(SegmentationWarning(
                "small_components_filtered",
                f"{removed} regions below {cfg.min_component_area} pixels were explicitly excluded.",
                "warning", (candidate.color_id,), removed_pixels))
        kept = int(np.count_nonzero(clean))
        if kept:
            updated = replace(candidate, pixel_count=kept, coverage=kept / foreground_count)
            retained.append(ColorMask(updated, clean, tuple(regions)))

    assigned = sum(int(np.count_nonzero(c.mask)) for c in retained)
    excluded_count = int(np.count_nonzero(excluded))
    if not retained:
        warnings_out.append(SegmentationWarning(
            "no_colors_retained", "All foreground pixels were explicitly excluded.",
            "warning", pixel_count=excluded_count))
    stats = SegmentationStatistics(
        width, height, total, foreground_count, excluded_count, assigned,
        unique_count, len(retained), sum(len(c.regions) for c in retained),
        filtered_color_count, filtered_component_count, algorithm)
    return SegmentationResult(foreground, tuple(retained), excluded, stats, tuple(warnings_out))


class ColorSegmenter:
    """Reusable deterministic segmenter."""
    def __init__(self, config: SegmentationConfig | None = None):
        self.config = config or SegmentationConfig()

    def segment(self, image: Image.Image | PreprocessResult) -> SegmentationResult:
        return segment_image(image, self.config)
