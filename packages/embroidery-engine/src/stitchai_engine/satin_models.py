"""Validated, JSON-compatible domain models for deterministic satin paths."""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
import math
from typing import Any, Literal

from .stitch_models import StitchPath

Suitability = Literal[
    "suitable_straight_column", "suitable_curved_column", "suitable_variable_width_column",
    "potentially_suitable_with_explicit_rails", "too_narrow", "too_wide", "branched_geometry",
    "ambiguous_centerline", "unsupported_topology", "potential_artwork_artifact",
]


def _point(value, name="point"):
    if len(value) != 2 or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in value):
        raise ValueError(f"{name} must be a finite millimeter coordinate pair")
    return float(value[0]), float(value[1])


def _polyline(value, name, minimum=2):
    points = tuple(_point(p, name) for p in value)
    if len(points) < minimum or len(set(points)) < minimum:
        raise ValueError(f"{name} requires at least {minimum} distinct points")
    return points


def stable_satin_id(*parts: Any) -> str:
    payload = json.dumps(parts, sort_keys=True, separators=(",", ":"), allow_nan=False, default=list)
    return "satin-" + hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


@dataclass(frozen=True)
class SatinStitchConfig:
    same_rail_spacing_mm: float = 0.4
    alternating_progression_mm: float = 0.2
    minimum_stitch_length_mm: float = 0.5
    maximum_stitch_length_mm: float = 7.0
    maximum_satin_width_mm: float = 7.0
    minimum_column_width_mm: float = 1.0
    geometry_tolerance_mm: float = 0.25
    centerline_smoothing_mm: float = 0.0
    start_side: Literal["rail_a", "rail_b"] = "rail_a"
    reverse_path: bool = False
    max_stitches: int = 100_000
    max_cross_sections: int = 100_001
    max_vertices: int = 250_000

    minimum_geometric_coverage_ratio: float = 0.95
    maximum_endpoint_extension_mm: float = 12.0
    normal_estimation_window_mm: float = 1.0
    maximum_cross_section_angle_deg: float = 20.0

    def __post_init__(self):
        names = ("same_rail_spacing_mm", "alternating_progression_mm", "minimum_stitch_length_mm",
                 "maximum_stitch_length_mm", "maximum_satin_width_mm", "minimum_column_width_mm",
                 "geometry_tolerance_mm", "centerline_smoothing_mm", "minimum_geometric_coverage_ratio",
                 "maximum_endpoint_extension_mm", "normal_estimation_window_mm",
                 "maximum_cross_section_angle_deg")
        for name in names:
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError(f"{name} must be finite")
        if min(self.same_rail_spacing_mm, self.alternating_progression_mm, self.minimum_stitch_length_mm,
               self.maximum_stitch_length_mm, self.maximum_satin_width_mm, self.minimum_column_width_mm) <= 0:
            raise ValueError("spacing, stitch lengths, and width limits must be positive")
        if self.minimum_stitch_length_mm > self.maximum_stitch_length_mm:
            raise ValueError("minimum stitch length exceeds maximum")
        if self.minimum_column_width_mm > self.maximum_satin_width_mm:
            raise ValueError("minimum column width exceeds maximum satin width")
        if self.geometry_tolerance_mm < 0 or self.centerline_smoothing_mm < 0:
            raise ValueError("geometry tolerance and smoothing cannot be negative")
        if not 0.0 <= self.minimum_geometric_coverage_ratio <= 1.0:
            raise ValueError("minimum geometric coverage ratio must be between zero and one")
        if self.maximum_endpoint_extension_mm <= 0 or self.normal_estimation_window_mm <= 0:
            raise ValueError("endpoint extension and normal-estimation limits must be positive")
        if not 0.0 < self.maximum_cross_section_angle_deg <= 90.0:
            raise ValueError("maximum cross-section angle must be in (0, 90]")
        if self.start_side not in ("rail_a", "rail_b") or not isinstance(self.reverse_path, bool):
            raise ValueError("invalid start side or reversal flag")
        for name in ("max_stitches", "max_cross_sections", "max_vertices"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError(f"{name} must be a positive integer")
        if self.max_cross_sections < 2:
            raise ValueError("max_cross_sections must be at least two")


@dataclass(frozen=True)
class SatinSuitabilityAssessment:
    source_region_id: str
    classification: Suitability
    supported: bool
    reasons: tuple[str, ...]
    warnings: tuple[str, ...]
    local_width_min_mm: float | None
    local_width_max_mm: float | None
    local_width_median_mm: float | None
    width_coefficient_of_variation: float | None
    skeleton_component_count: int
    skeleton_endpoint_count: int
    skeleton_branch_point_count: int
    skeleton_cycle_count: int
    polygon_component_count: int
    hole_count: int
    aspect_ratio: float
    curvature_max_deg: float | None
    boundary_vertex_count: int
    physical_width_mm: float
    physical_height_mm: float
    potential_artifact: bool
    width_estimates_approximate: bool = True

    def __post_init__(self):
        if not self.source_region_id.startswith("region-"):
            raise ValueError("invalid source region ID")
        if self.classification not in Suitability.__args__:
            raise ValueError("invalid suitability classification")
        if self.supported != self.classification.startswith("suitable_"):
            raise ValueError("supported flag conflicts with suitability classification")
        numbers = [self.physical_width_mm, self.physical_height_mm, self.aspect_ratio]
        numbers += [v for v in (self.local_width_min_mm, self.local_width_max_mm, self.local_width_median_mm,
                                self.width_coefficient_of_variation, self.curvature_max_deg) if v is not None]
        if any(not math.isfinite(v) or v < 0 for v in numbers):
            raise ValueError("suitability metrics must be finite and non-negative")
        if min(self.skeleton_component_count, self.skeleton_endpoint_count, self.skeleton_branch_point_count,
               self.skeleton_cycle_count, self.polygon_component_count, self.hole_count,
               self.boundary_vertex_count) < 0:
            raise ValueError("suitability counts cannot be negative")


@dataclass(frozen=True)
class SatinRail:
    rail_id: str
    points_mm: tuple[tuple[float, float], ...]
    source: Literal["explicit", "automatic"]
    source_region_id: str | None = None

    def __post_init__(self):
        if not self.rail_id.startswith("rail-"):
            raise ValueError("rail ID must start with rail-")
        if self.source not in ("explicit", "automatic"):
            raise ValueError("rail source must be explicit or automatic")
        if self.source_region_id is not None and not self.source_region_id.startswith("region-"):
            raise ValueError("invalid rail source region ID")
        _polyline(self.points_mm, "rail")


@dataclass(frozen=True)
class SatinCrossSection:
    index: int
    station_mm: float
    rail_a_mm: tuple[float, float]
    rail_b_mm: tuple[float, float]
    width_mm: float
    normal_xy: tuple[float, float] | None = None

    def __post_init__(self):
        if self.index < 0 or not math.isfinite(self.station_mm) or self.station_mm < 0:
            raise ValueError("cross-section index or station is invalid")
        _point(self.rail_a_mm, "rail A point"); _point(self.rail_b_mm, "rail B point")
        if not math.isfinite(self.width_mm) or self.width_mm <= 0:
            raise ValueError("cross-section width must be finite and positive")
        if self.normal_xy is not None:
            nx, ny = _point(self.normal_xy, "cross-section normal")
            if not math.isclose(math.hypot(nx, ny), 1.0, abs_tol=1e-6):
                raise ValueError("cross-section normal must be unit length")


@dataclass(frozen=True)
class RailCorrespondence:
    correspondence_id: str
    rail_a: SatinRail
    rail_b: SatinRail
    cross_sections: tuple[SatinCrossSection, ...]
    strategy: Literal["normalized_arc_length", "centerline_normal"]
    monotonic: bool
    rail_crossing_detected: bool
    warnings: tuple[str, ...] = ()

    def __post_init__(self):
        if not self.correspondence_id.startswith("correspondence-"):
            raise ValueError("invalid correspondence ID")
        if self.strategy not in ("normalized_arc_length", "centerline_normal"):
            raise ValueError("unsupported correspondence strategy")
        if len(self.cross_sections) < 2:
            raise ValueError("correspondence requires at least two cross-sections")
        stations = [x.station_mm for x in self.cross_sections]
        if any(b <= a for a, b in zip(stations, stations[1:])):
            raise ValueError("cross-section stations must increase strictly")


@dataclass(frozen=True)
class SatinColumn:
    column_id: str
    source_region_id: str | None
    color_id: str | None
    correspondence: RailCorrespondence
    centerline_mm: tuple[tuple[float, float], ...]
    polygon_exterior_mm: tuple[tuple[float, float], ...] | None = None
    polygon_holes_mm: tuple[tuple[tuple[float, float], ...], ...] = ()
    suitability: SatinSuitabilityAssessment | None = None
    original_centerline_mm: tuple[tuple[float, float], ...] = ()
    extended_centerline_mm: tuple[tuple[float, float], ...] = ()
    endpoint_extensions: tuple["SatinEndpointExtension", ...] = ()

    def __post_init__(self):
        if not self.column_id.startswith("satin-"):
            raise ValueError("invalid satin column ID")
        if self.source_region_id is not None and not self.source_region_id.startswith("region-"):
            raise ValueError("invalid column region ID")
        if self.color_id is not None and not self.color_id.startswith("color-"):
            raise ValueError("invalid column color ID")
        if self.centerline_mm:
            _polyline(self.centerline_mm, "centerline")
        if self.original_centerline_mm:
            _polyline(self.original_centerline_mm, "original centerline")
        if self.extended_centerline_mm:
            _polyline(self.extended_centerline_mm, "extended centerline")
        if self.polygon_exterior_mm is not None:
            _polyline(self.polygon_exterior_mm, "polygon exterior", 4)
            if self.polygon_exterior_mm[0] != self.polygon_exterior_mm[-1]:
                raise ValueError("polygon exterior ring must be closed")
        for hole in self.polygon_holes_mm:
            _polyline(hole, "polygon hole", 4)
            if hole[0] != hole[-1]:
                raise ValueError("polygon hole ring must be closed")


@dataclass(frozen=True)
class SatinEndpointExtension:
    side: Literal["start", "end"]
    original_point_mm: tuple[float, float]
    extended_point_mm: tuple[float, float]
    distance_mm: float
    applied: bool
    reason: str

    def __post_init__(self):
        if self.side not in ("start", "end"):
            raise ValueError("endpoint side must be start or end")
        _point(self.original_point_mm, "original endpoint")
        _point(self.extended_point_mm, "extended endpoint")
        if not math.isfinite(self.distance_mm) or self.distance_mm < 0:
            raise ValueError("extension distance must be finite and non-negative")
        if not math.isclose(self.distance_mm, math.dist(self.original_point_mm, self.extended_point_mm), abs_tol=1e-7):
            raise ValueError("extension distance does not match endpoint coordinates")
        if not isinstance(self.applied, bool) or not self.reason.strip():
            raise ValueError("endpoint decision requires a boolean outcome and reason")


@dataclass(frozen=True)
class SatinCoverageAssessment:
    column_id: str
    status: Literal["complete", "meets_target", "incomplete", "invalid"]
    source_polygon_area_mm2: float
    valid_satin_envelope_area_mm2: float
    envelope_intersection_area_mm2: float
    uncovered_polygon_area_mm2: float
    envelope_overflow_area_mm2: float
    geometric_area_coverage_ratio: float
    required_area_coverage_ratio: float
    longitudinal_coverage_ratio: float | None
    source_longitudinal_span_mm: float | None
    generated_longitudinal_span_mm: float | None
    start_uncovered_distance_mm: float
    end_uncovered_distance_mm: float
    uncovered_region_count: int
    maximum_uncovered_component_area_mm2: float
    invalid_cell_count: int = 0
    overlapping_cell_count: int = 0
    warnings: tuple[str, ...] = ()

    def __post_init__(self):
        if not self.column_id.startswith("satin-") or self.status not in ("complete", "meets_target", "incomplete", "invalid"):
            raise ValueError("coverage assessment has an invalid column or status")
        values = (self.source_polygon_area_mm2, self.valid_satin_envelope_area_mm2,
                  self.envelope_intersection_area_mm2, self.uncovered_polygon_area_mm2,
                  self.envelope_overflow_area_mm2, self.start_uncovered_distance_mm,
                  self.end_uncovered_distance_mm, self.maximum_uncovered_component_area_mm2)
        if any(not math.isfinite(x) or x < 0 for x in values):
            raise ValueError("coverage areas and distances must be finite and non-negative")
        for name in ("geometric_area_coverage_ratio", "required_area_coverage_ratio"):
            value = getattr(self, name)
            if not math.isfinite(value) or not 0 <= value <= 1:
                raise ValueError(f"{name} must be between zero and one")
        optional = (self.longitudinal_coverage_ratio, self.source_longitudinal_span_mm,
                    self.generated_longitudinal_span_mm)
        if any(x is not None and (not math.isfinite(x) or x < 0) for x in optional):
            raise ValueError("optional longitudinal metrics must be finite and non-negative")
        if min(self.uncovered_region_count, self.invalid_cell_count, self.overlapping_cell_count) < 0:
            raise ValueError("coverage counts must be non-negative")


@dataclass(frozen=True)
class SatinGenerationWarning:
    code: str
    message: str
    severity: Literal["info", "warning", "error"] = "warning"
    source_region_id: str | None = None

    def __post_init__(self):
        if not self.code.strip() or not self.message.strip():
            raise ValueError("warning code and message are required")
        if self.severity not in ("info", "warning", "error"):
            raise ValueError("invalid warning severity")


@dataclass(frozen=True)
class SatinStitchStatistics:
    satin_column_count: int
    stitch_path_count: int
    stitch_movement_count: int
    needle_position_count: int
    total_geometric_path_length_mm: float
    minimum_stitch_length_mm: float
    maximum_stitch_length_mm: float
    mean_stitch_length_mm: float
    median_stitch_length_mm: float
    minimum_column_width_mm: float
    maximum_column_width_mm: float
    mean_column_width_mm: float
    rail_a_length_mm: float
    rail_b_length_mm: float
    mean_same_rail_spacing_mm: float
    short_stitch_count: int
    long_stitch_count: int
    invalid_cross_section_count: int
    out_of_region_stitch_count: int
    stitch_crossing_count: int
    maximum_direction_change_deg: float
    unsupported_region_count: int
    validation_error_count: int
    validation_warning_count: int
    minimum_same_rail_spacing_mm: float = 0.0
    maximum_same_rail_spacing_mm: float = 0.0
    minimum_rail_a_spacing_mm: float = 0.0
    maximum_rail_a_spacing_mm: float = 0.0
    mean_rail_a_spacing_mm: float = 0.0
    minimum_rail_b_spacing_mm: float = 0.0
    maximum_rail_b_spacing_mm: float = 0.0
    mean_rail_b_spacing_mm: float = 0.0
    maximum_cross_section_angle_change_deg: float = 0.0

    def __post_init__(self):
        count_names = ("satin_column_count", "stitch_path_count", "stitch_movement_count", "needle_position_count",
                       "short_stitch_count", "long_stitch_count", "invalid_cross_section_count",
                       "out_of_region_stitch_count", "stitch_crossing_count", "unsupported_region_count", "validation_error_count",
                       "validation_warning_count")
        if any(isinstance(getattr(self, n), bool) or not isinstance(getattr(self, n), int) or getattr(self, n) < 0 for n in count_names):
            raise ValueError("statistics counts must be non-negative integers")
        value_names = ("total_geometric_path_length_mm", "minimum_stitch_length_mm", "maximum_stitch_length_mm",
                       "mean_stitch_length_mm", "median_stitch_length_mm", "minimum_column_width_mm",
                       "maximum_column_width_mm", "mean_column_width_mm", "rail_a_length_mm", "rail_b_length_mm",
                        "mean_same_rail_spacing_mm", "maximum_direction_change_deg", "minimum_same_rail_spacing_mm",
                        "maximum_same_rail_spacing_mm", "minimum_rail_a_spacing_mm", "maximum_rail_a_spacing_mm",
                        "mean_rail_a_spacing_mm", "minimum_rail_b_spacing_mm", "maximum_rail_b_spacing_mm",
                        "mean_rail_b_spacing_mm", "maximum_cross_section_angle_change_deg")
        if any(not math.isfinite(getattr(self, n)) or getattr(self, n) < 0 for n in value_names):
            raise ValueError("statistics values must be finite and non-negative")


@dataclass(frozen=True)
class SatinValidationReport:
    passed: bool
    errors: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    checked_positions: int = 0
    checked_segments: int = 0
    out_of_region_stitch_count: int = 0
    hole_crossing_count: int = 0
    rail_crossing_count: int = 0
    stitch_crossing_count: int = 0
    zero_length_movement_count: int = 0
    short_stitch_count: int = 0
    long_stitch_count: int = 0
    deterministic: bool = True
    invalid_envelope_cell_count: int = 0
    overlapping_envelope_cell_count: int = 0
    envelope_overflow_area_mm2: float = 0.0
    incomplete_coverage_count: int = 0
    endpoint_concentration_count: int = 0
    stitch_path_valid: bool | None = None

    def __post_init__(self):
        if self.passed and self.errors:
            raise ValueError("passing satin validation cannot contain errors")
        counts = (self.checked_positions, self.checked_segments, self.out_of_region_stitch_count,
                  self.hole_crossing_count, self.rail_crossing_count, self.stitch_crossing_count, self.zero_length_movement_count,
                  self.short_stitch_count, self.long_stitch_count, self.invalid_envelope_cell_count,
                  self.overlapping_envelope_cell_count, self.incomplete_coverage_count,
                  self.endpoint_concentration_count)
        if any(isinstance(x, bool) or not isinstance(x, int) or x < 0 for x in counts):
            raise ValueError("validation counts must be non-negative integers")
        if not math.isfinite(self.envelope_overflow_area_mm2) or self.envelope_overflow_area_mm2 < 0:
            raise ValueError("envelope overflow area must be finite and non-negative")


@dataclass(frozen=True)
class SatinStitchResult:
    columns: tuple[SatinColumn, ...]
    stitch_paths: tuple[StitchPath, ...]
    assessments: tuple[SatinSuitabilityAssessment, ...]
    warnings: tuple[SatinGenerationWarning, ...]
    statistics: SatinStitchStatistics
    validation: SatinValidationReport
    config: SatinStitchConfig
    status: Literal["supported", "review", "unsupported"]
    coverage_assessments: tuple[SatinCoverageAssessment, ...] = ()

    def __post_init__(self):
        if self.status not in ("supported", "review", "unsupported"):
            raise ValueError("invalid satin result status")
        if len(self.stitch_paths) != self.statistics.stitch_path_count:
            raise ValueError("stitch path statistics mismatch")
        if self.status == "supported" and (not self.validation.passed or not self.stitch_paths):
            raise ValueError("supported result requires passing generated stitch paths")
        if self.status == "supported" and any(c.status not in ("complete", "meets_target") for c in self.coverage_assessments):
            raise ValueError("supported result cannot have incomplete or invalid coverage")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_json(self, *, indent=2) -> str:
        return json.dumps(self.to_dict(), sort_keys=True, indent=indent, allow_nan=False)

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "SatinStitchResult":
        from .stitch_models import StitchCommand, StitchPoint, StitchPathStatistics
        d = dict(value); d["config"] = SatinStitchConfig(**d["config"])
        d["assessments"] = tuple(SatinSuitabilityAssessment(**{**a, "reasons": tuple(a["reasons"]), "warnings": tuple(a["warnings"])}) for a in d["assessments"])
        d["warnings"] = tuple(SatinGenerationWarning(**w) for w in d["warnings"])
        d["coverage_assessments"] = tuple(SatinCoverageAssessment(**{**c, "warnings": tuple(c.get("warnings", ()))})
                                           for c in d.get("coverage_assessments", ()))
        d["validation"] = SatinValidationReport(**{**d["validation"], "errors": tuple(d["validation"]["errors"]), "warnings": tuple(d["validation"]["warnings"])})
        columns = []
        for raw in d["columns"]:
            x = dict(raw); c = dict(x["correspondence"])
            c["rail_a"] = SatinRail(**{**c["rail_a"], "points_mm": tuple(map(tuple, c["rail_a"]["points_mm"]))})
            c["rail_b"] = SatinRail(**{**c["rail_b"], "points_mm": tuple(map(tuple, c["rail_b"]["points_mm"]))})
            c["cross_sections"] = tuple(SatinCrossSection(**{**s, "rail_a_mm": tuple(s["rail_a_mm"]), "rail_b_mm": tuple(s["rail_b_mm"]), "normal_xy": None if s["normal_xy"] is None else tuple(s["normal_xy"])}) for s in c["cross_sections"])
            c["warnings"] = tuple(c["warnings"]); x["correspondence"] = RailCorrespondence(**c)
            x["centerline_mm"] = tuple(map(tuple, x["centerline_mm"]))
            x["original_centerline_mm"] = tuple(map(tuple, x.get("original_centerline_mm", ())))
            x["extended_centerline_mm"] = tuple(map(tuple, x.get("extended_centerline_mm", ())))
            x["endpoint_extensions"] = tuple(SatinEndpointExtension(**{**e, "original_point_mm": tuple(e["original_point_mm"]),
                "extended_point_mm": tuple(e["extended_point_mm"])}) for e in x.get("endpoint_extensions", ()))
            x["polygon_exterior_mm"] = None if x["polygon_exterior_mm"] is None else tuple(map(tuple, x["polygon_exterior_mm"]))
            x["polygon_holes_mm"] = tuple(tuple(map(tuple, h)) for h in x["polygon_holes_mm"])
            x["suitability"] = None if x["suitability"] is None else next(a for a in d["assessments"] if a.source_region_id == x["suitability"]["source_region_id"])
            columns.append(SatinColumn(**x))
        d["columns"] = tuple(columns)
        paths = []
        for raw in d["stitch_paths"]:
            x = dict(raw); x["needle_positions"] = tuple(StitchPoint(**p) for p in x["needle_positions"])
            x["commands"] = tuple(StitchCommand(c["command_type"], None if c["point"] is None else StitchPoint(**c["point"]), c.get("source_region_id"), c.get("color_id")) for c in x["commands"])
            s = dict(x["statistics"]); s["entry_point"] = StitchPoint(**s["entry_point"]); s["exit_point"] = StitchPoint(**s["exit_point"])
            s["length_distribution"] = tuple(tuple(p) for p in s["length_distribution"]); x["statistics"] = StitchPathStatistics(**s)
            x["source_polyline_mm"] = tuple(map(tuple, x["source_polyline_mm"])); paths.append(StitchPath(**x))
        d["stitch_paths"] = tuple(paths)
        stats = dict(d["statistics"]); d["statistics"] = SatinStitchStatistics(**stats)
        return cls(**d)
