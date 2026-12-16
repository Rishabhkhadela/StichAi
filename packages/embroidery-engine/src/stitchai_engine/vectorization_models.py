"""Validated, JSON-safe vectorization domain models."""
from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import math
from typing import Any, Literal

from .coordinates import CoordinateTransform
from .vector_geometry import PolygonPixelComponent


def _closed(points):
    if len(points) < 4 or points[0] != points[-1]:
        raise ValueError("polygon rings must be closed and contain at least four points")
    if any(not math.isfinite(float(v)) for point in points for v in point):
        raise ValueError("polygon ring coordinates must be finite")


@dataclass(frozen=True)
class VectorizationConfig:
    target_width_mm: float | None = None
    target_height_mm: float | None = None
    bounds_mode: Literal["artwork", "canvas"] = "artwork"
    aspect_tolerance: float = 1e-6
    simplify_tolerance_px: float = 0.0
    max_area_deviation_ratio: float = 0.01
    minimum_reconstruction_iou: float = 0.995
    maximum_boundary_deviation_px: float = 0.5
    repair_invalid_geometry: bool = True
    max_pixels: int = 40_000_000
    max_regions: int = 1_000
    max_boundary_edges: int = 250_000
    max_vertices: int = 2_000_000
    max_skeleton_iterations: int = 1000
    minimum_detail_width_mm: float = 0.75
    artifact_max_area_px: int = 48
    artifact_max_compactness: float = 0.18
    artifact_min_boundary_adjacency: float = 0.20
    artifact_near_larger_region_mm: float = 1.5
    compact_collinear: bool = False

    def __post_init__(self):
        for name in ("max_pixels", "max_regions", "max_boundary_edges", "max_vertices",
                     "max_skeleton_iterations", "artifact_max_area_px"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError(f"{name} must be a positive integer")
        for name in ("aspect_tolerance", "simplify_tolerance_px", "max_area_deviation_ratio",
                     "minimum_reconstruction_iou", "maximum_boundary_deviation_px",
                     "minimum_detail_width_mm", "artifact_max_compactness",
                     "artifact_min_boundary_adjacency", "artifact_near_larger_region_mm"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError(f"{name} must be finite and numeric")
        if self.bounds_mode not in ("artwork", "canvas"):
            raise ValueError("bounds_mode must be artwork or canvas")
        if self.max_regions > 65_534:
            raise ValueError("max_regions cannot exceed the uint16 adjacency-label capacity")
        if self.aspect_tolerance < 0 or self.simplify_tolerance_px < 0:
            raise ValueError("aspect and simplification tolerances cannot be negative")
        if self.max_area_deviation_ratio < 0 or not 0 < self.minimum_reconstruction_iou <= 1:
            raise ValueError("area and raster reconstruction tolerances are invalid")
        if self.maximum_boundary_deviation_px < 0 or self.minimum_detail_width_mm < 0:
            raise ValueError("boundary deviation and minimum detail width cannot be negative")
        if not 0 <= self.artifact_max_compactness <= 1:
            raise ValueError("artifact_max_compactness must be in 0..1")
        if not 0 <= self.artifact_min_boundary_adjacency <= 1:
            raise ValueError("artifact_min_boundary_adjacency must be in 0..1")
        if self.artifact_near_larger_region_mm < 0:
            raise ValueError("artifact distance cannot be negative")
        if type(self.compact_collinear) is not bool or (self.compact_collinear and self.simplify_tolerance_px):
            raise ValueError('exact compaction requires zero simplification tolerance')
        if not isinstance(self.repair_invalid_geometry, bool):
            raise ValueError("repair_invalid_geometry must be boolean")
        for name in ("target_width_mm", "target_height_mm"):
            value = getattr(self, name)
            if value is not None and (
                isinstance(value, bool) or not isinstance(value, (int, float))
                or not math.isfinite(value) or value <= 0
            ):
                raise ValueError(f"{name} must be finite and positive when specified")


@dataclass(frozen=True)
class PolygonComponent:
    exterior_mm: tuple[tuple[float, float], ...]
    interior_rings_mm: tuple[tuple[tuple[float, float], ...], ...] = ()

    def __post_init__(self):
        for ring in (self.exterior_mm, *self.interior_rings_mm):
            _closed(ring)


@dataclass(frozen=True)
class PolygonGeometry:
    geometry_id: str
    geometry_type: Literal["Polygon", "MultiPolygon"]
    components: tuple[PolygonComponent, ...]
    raw_pixel_components: tuple[PolygonPixelComponent, ...]
    output_pixel_components: tuple[PolygonPixelComponent, ...]
    valid: bool
    repaired: bool
    repair_area_delta_px: float
    discarded_repair_parts: int
    simplification_tolerance_px: float
    simplification_applied: bool
    simplification_reverted_reason: str | None
    raster_reconstruction_iou: float
    area_deviation_ratio: float
    boundary_deviation_px: float

    def __post_init__(self):
        if not self.geometry_id.startswith("geometry-"):
            raise ValueError("geometry_id must start with geometry-")
        if self.geometry_type not in ("Polygon", "MultiPolygon"):
            raise ValueError("geometry_type must be Polygon or MultiPolygon")
        if self.valid and not self.components:
            raise ValueError("valid geometry requires polygon components")
        if min(self.repair_area_delta_px, self.simplification_tolerance_px,
               self.area_deviation_ratio, self.boundary_deviation_px) < 0:
            raise ValueError("geometry change metrics cannot be negative")
        if self.discarded_repair_parts < 0 or not 0 <= self.raster_reconstruction_iou <= 1:
            raise ValueError("geometry repair count or IoU is invalid")


@dataclass(frozen=True)
class GeometryMetrics:
    pixel_area: int
    polygon_area_px: float
    area_mm2: float
    perimeter_mm: float
    bbox_xywh_mm: tuple[float, float, float, float]
    centroid_xy_mm: tuple[float, float]
    representative_point_xy_mm: tuple[float, float]
    minimum_rotated_rectangle_mm: tuple[tuple[float, float], ...]
    principal_orientation_deg: float | None
    aspect_ratio: float
    compactness: float
    hole_count: int
    polygon_component_count: int
    vertex_count: int
    local_width_min_mm: float | None
    local_width_mean_mm: float | None
    local_width_median_mm: float | None
    local_width_max_mm: float | None
    width_estimate_is_approximate: bool
    skeleton_pixel_count: int
    centerline_endpoints_mm: tuple[tuple[float, float], ...]
    centerline_branch_points_mm: tuple[tuple[float, float], ...]
    centerline_reliability: Literal["low", "moderate", "high"]
    skeleton_iterations: int
    skeleton_converged: bool

    def __post_init__(self):
        numeric = (self.polygon_area_px, self.area_mm2, self.perimeter_mm, self.aspect_ratio,
                   self.compactness, *self.bbox_xywh_mm, *self.centroid_xy_mm,
                   *self.representative_point_xy_mm, *[v for point in self.minimum_rotated_rectangle_mm for v in point])
        numeric += tuple(value for value in (self.principal_orientation_deg,
            self.local_width_min_mm, self.local_width_mean_mm, self.local_width_median_mm,
            self.local_width_max_mm) if value is not None)
        if any(not math.isfinite(value) for value in numeric):
            raise ValueError("geometry metrics must be finite")
        if self.pixel_area < 1 or min(self.polygon_area_px, self.area_mm2, self.perimeter_mm) < 0:
            raise ValueError("geometry area and perimeter values are invalid")
        if min(self.hole_count, self.vertex_count, self.skeleton_pixel_count,
               self.skeleton_iterations) < 0 or self.polygon_component_count < 1:
            raise ValueError("geometry counts are invalid")
        if self.vertex_count < 4:
            raise ValueError("geometry must contain at least four vertices")
        if any(value is not None and value < 0 for value in (
            self.local_width_min_mm, self.local_width_mean_mm,
            self.local_width_median_mm, self.local_width_max_mm
        )):
            raise ValueError("local widths cannot be negative")
        if self.aspect_ratio < 1 or not 0 <= self.compactness <= 1 + 1e-9:
            raise ValueError("aspect ratio or compactness is invalid")
        if self.centerline_reliability not in ("low", "moderate", "high"):
            raise ValueError("invalid centerline reliability")
        if not self.width_estimate_is_approximate:
            raise ValueError("raster-derived widths must be marked approximate")


@dataclass(frozen=True)
class GeometryWarning:
    code: str
    message: str
    severity: Literal["info", "warning", "error"] = "warning"
    affected_region_ids: tuple[str, ...] = ()
    changed_geometry: bool = False
    area_delta_px: float = 0.0

    def __post_init__(self):
        if not self.code.strip() or not self.message.strip():
            raise ValueError("geometry warning code and message are required")
        if self.severity not in ("info", "warning", "error"):
            raise ValueError("invalid geometry warning severity")
        if self.area_delta_px < 0:
            raise ValueError("warning area change cannot be negative")


@dataclass(frozen=True)
class RegionQualityAssessment:
    classification: Literal[
        "normal", "potential_compression_artifact", "potentially_unsewable", "review"
    ]
    artifact_suspicion_score: float
    area_px: int
    area_mm2: float
    compactness: float
    local_width_min_mm: float | None
    local_width_median_mm: float | None
    boundary_adjacency_ratio: float
    adjacent_color_ids: tuple[str, ...]
    adjacent_boundary_edges: tuple[tuple[str, int], ...]
    distance_to_larger_region_mm: float | None
    nearest_palette_delta_e76: float | None
    confidence_proxy: str
    cleanup_applied: bool = False

    def __post_init__(self):
        if self.classification not in (
            "normal", "potential_compression_artifact", "potentially_unsewable", "review"
        ):
            raise ValueError("invalid region quality classification")
        if not 0 <= self.artifact_suspicion_score <= 1:
            raise ValueError("artifact score must be in 0..1")
        if self.area_px < 1 or self.area_mm2 < 0 or not 0 <= self.compactness <= 1 + 1e-9:
            raise ValueError("quality area or compactness is invalid")
        if not 0 <= self.boundary_adjacency_ratio <= 1:
            raise ValueError("boundary adjacency ratio must be in 0..1")
        if self.cleanup_applied:
            raise ValueError("quality analysis never removes or merges artwork")


@dataclass(frozen=True)
class VectorRegion:
    geometry_id: str
    source_region_id: str
    color_id: str
    geometry: PolygonGeometry
    metrics: GeometryMetrics
    transform_metadata: dict[str, Any]
    validation_status: Literal["valid", "repaired", "invalid"]
    quality_assessment: RegionQualityAssessment
    warning_codes: tuple[str, ...] = ()
    nesting_parent_region_id: str | None = None
    nesting_depth: int = 0

    def __post_init__(self):
        if not self.geometry_id.startswith("geometry-") or self.geometry.geometry_id != self.geometry_id:
            raise ValueError("vector region and geometry identifiers must match")
        if not self.source_region_id.startswith("region-") or not self.color_id.startswith("color-"):
            raise ValueError("invalid source region or color identifier")
        if self.validation_status not in ("valid", "repaired", "invalid") or self.nesting_depth < 0:
            raise ValueError("vector region status or nesting depth is invalid")


@dataclass(frozen=True)
class RegionValidation:
    source_region_id: str
    geometry_valid: bool
    expected_holes: int
    actual_holes: int
    holes_preserved: bool
    raster_reconstruction_iou: float
    area_deviation_ratio: float
    boundary_deviation_px: float
    coordinate_roundtrip_max_error_px: float
    cross_color_overlap_area_mm2: float
    repair_applied: bool
    repair_area_delta_px: float

    def __post_init__(self):
        if min(self.expected_holes, self.actual_holes) < 0:
            raise ValueError("hole counts cannot be negative")
        if not 0 <= self.raster_reconstruction_iou <= 1:
            raise ValueError("reconstruction IoU must be in 0..1")
        if min(self.area_deviation_ratio, self.boundary_deviation_px,
               self.coordinate_roundtrip_max_error_px, self.cross_color_overlap_area_mm2,
               self.repair_area_delta_px) < 0:
            raise ValueError("validation deviations cannot be negative")


@dataclass(frozen=True)
class GeometryValidationReport:
    passed: bool
    pixel_boundary_convention: str
    physical_coordinate_convention: str
    minimum_raster_reconstruction_iou: float
    mean_raster_reconstruction_iou: float
    maximum_area_deviation_ratio: float
    maximum_boundary_deviation_px: float
    maximum_coordinate_roundtrip_error_px: float
    cross_color_overlap_count: int
    regions: tuple[RegionValidation, ...]

    def __post_init__(self):
        if not 0 <= self.minimum_raster_reconstruction_iou <= 1 or not 0 <= self.mean_raster_reconstruction_iou <= 1:
            raise ValueError("report IoU values must be in 0..1")
        if min(self.maximum_area_deviation_ratio, self.maximum_boundary_deviation_px,
               self.maximum_coordinate_roundtrip_error_px, self.cross_color_overlap_count) < 0:
            raise ValueError("report measures cannot be negative")


@dataclass(frozen=True)
class VectorizationStatistics:
    source_region_count: int
    vector_region_count: int
    polygon_component_count: int
    hole_count: int
    valid_region_count: int
    repaired_region_count: int
    simplification_applied_count: int
    simplification_reverted_count: int
    potential_compression_artifact_count: int
    potentially_unsewable_count: int
    review_region_count: int
    source_foreground_pixels: int
    raster_reconstruction_iou_min: float
    raster_reconstruction_iou_mean: float
    geometry_vertex_count: int

    def __post_init__(self):
        counts = (
            self.source_region_count, self.vector_region_count, self.polygon_component_count,
            self.hole_count, self.valid_region_count, self.repaired_region_count,
            self.simplification_applied_count, self.simplification_reverted_count,
            self.potential_compression_artifact_count, self.potentially_unsewable_count,
            self.review_region_count, self.source_foreground_pixels, self.geometry_vertex_count,
        )
        if any(value < 0 for value in counts):
            raise ValueError("statistics counts cannot be negative")
        if not 0 <= self.raster_reconstruction_iou_min <= 1 or not 0 <= self.raster_reconstruction_iou_mean <= 1:
            raise ValueError("statistics IoU must be in 0..1")


@dataclass(frozen=True)
class VectorizationResult:
    coordinate_transform: CoordinateTransform
    regions: tuple[VectorRegion, ...]
    warnings: tuple[GeometryWarning, ...]
    statistics: VectorizationStatistics
    validation_report: GeometryValidationReport
    supported: bool

    def __post_init__(self):
        if len({item.source_region_id for item in self.regions}) != len(self.regions):
            raise ValueError("source region IDs must be unique")
        if self.statistics.vector_region_count != len(self.regions):
            raise ValueError("vector region count must match result")
        if self.validation_report.passed and not self.supported:
            raise ValueError("unsupported result cannot have a passing report")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_json(self, *, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent, sort_keys=True, allow_nan=False)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "VectorizationResult":
        data = dict(payload)
        data["coordinate_transform"] = CoordinateTransform.from_dict(data["coordinate_transform"])
        data["regions"] = tuple(_parse_region(value) for value in data["regions"])
        data["warnings"] = tuple(_warning(value) for value in data["warnings"])
        data["statistics"] = VectorizationStatistics(**data["statistics"])
        report = dict(data["validation_report"])
        report["regions"] = tuple(RegionValidation(**value) for value in report["regions"])
        data["validation_report"] = GeometryValidationReport(**report)
        return cls(**data)


class VectorizationComplexityError(ValueError):
    def __init__(self, code: str, message: str):
        self.warning = GeometryWarning(code, message, "error")
        super().__init__(message)


class VectorizationGeometryError(ValueError):
    def __init__(self, region_id: str, code: str, message: str):
        self.warning = GeometryWarning(code, message, "error", (region_id,))
        super().__init__(message)


def _parse_pixel_component(value):
    return PolygonPixelComponent(
        tuple((float(x), float(y)) for x, y in value["exterior"]),
        tuple(tuple((float(x), float(y)) for x, y in ring) for ring in value.get("holes", ())),
    )


def _parse_region(value):
    data = dict(value)
    geometry = dict(data["geometry"])
    geometry["components"] = tuple(
        PolygonComponent(
            tuple((float(x), float(y)) for x, y in part["exterior_mm"]),
            tuple(tuple((float(x), float(y)) for x, y in ring) for ring in part["interior_rings_mm"]),
        )
        for part in geometry["components"]
    )
    for name in ("raw_pixel_components", "output_pixel_components"):
        geometry[name] = tuple(_parse_pixel_component(item) for item in geometry[name])
    data["geometry"] = PolygonGeometry(**geometry)
    metrics = dict(data["metrics"])
    for name in ("bbox_xywh_mm", "centroid_xy_mm", "representative_point_xy_mm",
                 "minimum_rotated_rectangle_mm", "centerline_endpoints_mm", "centerline_branch_points_mm"):
        if metrics.get(name) is not None:
            metrics[name] = tuple(tuple(v) if isinstance(v, list) else v for v in metrics[name])
    data["metrics"] = GeometryMetrics(**metrics)
    quality = dict(data["quality_assessment"])
    quality["adjacent_color_ids"] = tuple(quality["adjacent_color_ids"])
    quality["adjacent_boundary_edges"] = tuple(tuple(value) for value in quality["adjacent_boundary_edges"])
    data["quality_assessment"] = RegionQualityAssessment(**quality)
    data["warning_codes"] = tuple(data.get("warning_codes", ()))
    return VectorRegion(**data)


def _warning(value):
    data = dict(value)
    data["affected_region_ids"] = tuple(data.get("affected_region_ids", ()))
    return GeometryWarning(**data)
