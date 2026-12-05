"""Explicit pixel-boundary to centered, positive-Y-up millimeter transforms."""
from __future__ import annotations

from dataclasses import asdict, dataclass
import math
from typing import Literal

import numpy as np

BoundsMode = Literal["artwork", "canvas"]


@dataclass(frozen=True)
class CoordinateTransform:
    canvas_width_px: int
    canvas_height_px: int
    bounds_mode: BoundsMode
    source_bounds_px: tuple[float, float, float, float]
    mm_per_pixel: float
    target_width_mm: float | None = None
    target_height_mm: float | None = None
    scale_source: str = "unit_scale_1mm_per_px"

    def __post_init__(self):
        if (not isinstance(self.canvas_width_px, int) or isinstance(self.canvas_width_px, bool)
                or not isinstance(self.canvas_height_px, int) or isinstance(self.canvas_height_px, bool)
                or self.canvas_width_px < 1 or self.canvas_height_px < 1):
            raise ValueError("canvas dimensions must be positive integers")
        if self.bounds_mode not in ("artwork", "canvas"):
            raise ValueError("bounds_mode must be artwork or canvas")
        if len(self.source_bounds_px) != 4 or any(
            isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)
            for value in self.source_bounds_px
        ):
            raise ValueError("source_bounds_px must contain four finite numeric values")
        x, y, width, height = self.source_bounds_px
        if width <= 0 or height <= 0 or x < 0 or y < 0 or x + width > self.canvas_width_px or y + height > self.canvas_height_px:
            raise ValueError("source bounds must be positive and within the image canvas")
        if (isinstance(self.mm_per_pixel, bool) or not isinstance(self.mm_per_pixel, (int, float))
                or not math.isfinite(self.mm_per_pixel) or self.mm_per_pixel <= 0):
            raise ValueError("mm_per_pixel must be finite and positive")
        if self.scale_source not in (
            "requested_width_and_height", "requested_width", "requested_height", "unit_scale_1mm_per_px"
        ):
            raise ValueError("scale_source is invalid")
        for name, value in (("target_width_mm", self.target_width_mm), ("target_height_mm", self.target_height_mm)):
            if value is not None and (
                isinstance(value, bool) or not isinstance(value, (int, float))
                or not math.isfinite(value) or value <= 0
            ):
                raise ValueError(f"{name} must be finite and positive when specified")
        if self.target_width_mm is not None and not math.isclose(
            width * self.mm_per_pixel, self.target_width_mm, rel_tol=1e-6, abs_tol=1e-9
        ):
            raise ValueError("mm_per_pixel conflicts with target_width_mm")
        if self.target_height_mm is not None and not math.isclose(
            height * self.mm_per_pixel, self.target_height_mm, rel_tol=1e-6, abs_tol=1e-9
        ):
            raise ValueError("mm_per_pixel conflicts with target_height_mm")

    @classmethod
    def from_mask(
        cls,
        foreground_mask: np.ndarray,
        *,
        target_width_mm: float | None = None,
        target_height_mm: float | None = None,
        bounds_mode: BoundsMode = "artwork",
        aspect_tolerance: float = 1e-6,
    ) -> "CoordinateTransform":
        if not isinstance(foreground_mask, np.ndarray) or foreground_mask.ndim != 2:
            raise ValueError("foreground_mask must be a 2D NumPy array")
        if foreground_mask.dtype != np.bool_:
            raise ValueError("foreground_mask must have boolean dtype")
        height, width = foreground_mask.shape
        if width < 1 or height < 1:
            raise ValueError("foreground mask dimensions must be positive")
        if bounds_mode == "canvas":
            bounds = (0.0, 0.0, float(width), float(height))
        elif bounds_mode == "artwork":
            ys, xs = np.nonzero(foreground_mask)
            if len(xs) == 0:
                raise ValueError("artwork bounds cannot be derived from an empty foreground")
            bounds = (
                float(xs.min()), float(ys.min()),
                float(xs.max() - xs.min() + 1), float(ys.max() - ys.min() + 1),
            )
        else:
            raise ValueError("bounds_mode must be artwork or canvas")
        _, _, source_width, source_height = bounds
        if (isinstance(aspect_tolerance, bool) or not isinstance(aspect_tolerance, (int, float))
                or aspect_tolerance < 0 or not math.isfinite(aspect_tolerance)):
            raise ValueError("aspect_tolerance must be finite and non-negative")
        for name, value in (("target_width_mm", target_width_mm), ("target_height_mm", target_height_mm)):
            if value is not None and (
                isinstance(value, bool) or not isinstance(value, (int, float))
                or not math.isfinite(value) or value <= 0
            ):
                raise ValueError(f"{name} must be finite and positive")
        if target_width_mm is not None and target_height_mm is not None:
            width_scale = target_width_mm / source_width
            height_scale = target_height_mm / source_height
            if not math.isclose(width_scale, height_scale, rel_tol=aspect_tolerance, abs_tol=1e-12):
                raise ValueError("target width and height conflict with aspect-ratio preservation")
            scale = width_scale
            source = "requested_width_and_height"
        elif target_width_mm is not None:
            scale = target_width_mm / source_width
            source = "requested_width"
        elif target_height_mm is not None:
            scale = target_height_mm / source_height
            source = "requested_height"
        else:
            scale = 1.0
            source = "unit_scale_1mm_per_px"
        return cls(
            width, height, bounds_mode, bounds, float(scale),
            target_width_mm, target_height_mm, source,
        )

    @property
    def source_bounds_mm(self) -> tuple[float, float, float, float]:
        x, y, width, height = self.source_bounds_px
        left, bottom = self.image_to_mm((x, y + height))
        return left, bottom, width * self.mm_per_pixel, height * self.mm_per_pixel

    @staticmethod
    def _point(point, name: str) -> tuple[float, float]:
        if len(point) != 2 or any(
            isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)
            for value in point
        ):
            raise ValueError(f"{name} must contain two finite numeric coordinates")
        return float(point[0]), float(point[1])

    def image_to_mm(self, point_xy_px: tuple[float, float]) -> tuple[float, float]:
        x, y = self._point(point_xy_px, "pixel point")
        x0, y0, width, height = self.source_bounds_px
        center_x, center_y = x0 + width / 2.0, y0 + height / 2.0
        return ((x - center_x) * self.mm_per_pixel, (center_y - y) * self.mm_per_pixel)

    def mm_to_image(self, point_xy_mm: tuple[float, float]) -> tuple[float, float]:
        x_mm, y_mm = self._point(point_xy_mm, "millimeter point")
        x0, y0, width, height = self.source_bounds_px
        center_x, center_y = x0 + width / 2.0, y0 + height / 2.0
        return (
            x_mm / self.mm_per_pixel + center_x,
            center_y - y_mm / self.mm_per_pixel,
        )

    def bbox_to_mm(self, bbox_xywh_px: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
        if len(bbox_xywh_px) != 4 or any(
            isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)
            for value in bbox_xywh_px
        ):
            raise ValueError("pixel bounding box must contain four finite numeric values")
        x, y, width, height = bbox_xywh_px
        if width <= 0 or height <= 0:
            raise ValueError("pixel bounding-box dimensions must be positive")
        corners = (
            self.image_to_mm((x, y)),
            self.image_to_mm((x + width, y + height)),
        )
        left, right = sorted((corners[0][0], corners[1][0]))
        bottom, top = sorted((corners[0][1], corners[1][1]))
        return left, bottom, right - left, top - bottom

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, value: dict) -> "CoordinateTransform":
        data = dict(value)
        data["source_bounds_px"] = tuple(data["source_bounds_px"])
        return cls(**data)
