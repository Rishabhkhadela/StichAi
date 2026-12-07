"""Deterministic satin needle paths from validated opposing rails."""
from __future__ import annotations

from dataclasses import asdict, replace
import math
import statistics
import time

from shapely.geometry import Polygon

from .path_geometry import path_length, stable_path_id
from .satin_analysis import assess_satin_suitability
from .satin_centerline import SkeletonGraph, smooth_centerline
from .satin_geometry import (UnsupportedSatinGeometry, automatic_rail_correspondence,
                             extend_endpoints, explicit_rail_correspondence, make_rail, polygon_from_components)
from .satin_models import (RailCorrespondence, SatinColumn, SatinGenerationWarning, SatinRail,
                           SatinStitchConfig, SatinStitchResult, SatinStitchStatistics,
                           SatinSuitabilityAssessment, SatinValidationReport, stable_satin_id)
from .satin_coverage import rail_profile, section_angles
from .satin_validation import validate_satin_geometry
from .stitch_models import StitchCommand, StitchPath, StitchPathStatistics, StitchPoint


def _empty_stats(*, unsupported=0, error_count=0):
    return SatinStitchStatistics(0, 0, 0, 0, 0.0, 0.0, 0.0, 0.0, 0.0,
        0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0, 0, 0, 0, 0, 0.0,
        unsupported, error_count, 0)


def unsupported_satin_result(config: SatinStitchConfig, reason: str, *, source_region_id=None,
                             assessment: SatinSuitabilityAssessment | None = None,
                             code="unsupported_geometry") -> SatinStitchResult:
    warning = SatinGenerationWarning(code, reason, "error", source_region_id)
    validation = SatinValidationReport(passed=False, errors=(reason,), deterministic=True, stitch_path_valid=False)
    return SatinStitchResult((), (), () if assessment is None else (assessment,), (warning,),
                             _empty_stats(unsupported=1, error_count=1), validation, config, "unsupported")


def _width_measurements(correspondence: RailCorrespondence):
    return tuple(float(section.width_mm) for section in correspondence.cross_sections)


def _make_path(column: SatinColumn, config: SatinStitchConfig) -> StitchPath:
    sections = column.correspondence.cross_sections
    order = list(range(len(sections)))
    if config.reverse_path:
        order.reverse()
    first_a = config.start_side == "rail_a"
    positions = []
    for sequence_index, section_index in enumerate(order):
        section = sections[section_index]
        use_a = first_a if sequence_index % 2 == 0 else not first_a
        positions.append(section.rail_a_mm if use_a else section.rail_b_mm)
    lengths = tuple(math.dist(a, b) for a, b in zip(positions, positions[1:]))
    if not lengths:
        raise UnsupportedSatinGeometry("satin sequence must contain at least one needle movement")
    points = tuple(StitchPoint(x, y) for x, y in positions)
    commands = tuple(StitchCommand("STITCH", p, column.source_region_id, column.color_id) for p in points[1:])
    entry, exit = points[0], points[-1]
    stat = StitchPathStatistics(
        len(points), len(commands), math.fsum(lengths), min(lengths), max(lengths),
        statistics.fmean(lengths), statistics.median(lengths), (("satin", len(lengths)),),
        sum(x < config.minimum_stitch_length_mm - 1e-9 for x in lengths),
        sum(x > config.maximum_stitch_length_mm + 1e-9 for x in lengths),
        sum(x <= 1e-12 for x in lengths), 0.0, False, entry, exit,
    )
    path_id = stable_path_id(positions, closed=False, source_region_id=column.source_region_id,
                             color_id=column.color_id,
                             provenance=f"satin:{column.column_id}:start={config.start_side}:reverse={int(config.reverse_path)}")
    centerline = column.centerline_mm or tuple(
        ((section.rail_a_mm[0] + section.rail_b_mm[0]) / 2,
         (section.rail_a_mm[1] + section.rail_b_mm[1]) / 2) for section in sections
    )
    return StitchPath(path_id, "satin", column.source_region_id, column.color_id,
                      f"satin:{column.correspondence.strategy}", tuple(centerline), False, points, commands, stat)


def _summarize(columns, paths, validation, config, started, warnings, unsupported=0):
    lengths = [math.dist(a.as_tuple(), b.as_tuple()) for path in paths for a, b in zip(path.needle_positions, path.needle_positions[1:])]
    widths = [s.width_mm for c in columns for s in c.correspondence.cross_sections]
    rails_a = [path_length(c.correspondence.rail_a.points_mm) for c in columns]
    rails_b = [path_length(c.correspondence.rail_b.points_mm) for c in columns]
    same = [math.dist(path.needle_positions[i].as_tuple(), path.needle_positions[i + 2].as_tuple())
            for path in paths for i in range(max(0, len(path.needle_positions) - 2))]
    turn_angles = []
    for path in paths:
        vecs = []
        pts = [p.as_tuple() for p in path.needle_positions]
        for a, b in zip(pts, pts[1:]):
            dx, dy = b[0] - a[0], b[1] - a[1]; norm = math.hypot(dx, dy)
            if norm:
                vecs.append((dx / norm, dy / norm))
        for a, b in zip(vecs, vecs[1:]):
            turn_angles.append(math.degrees(math.acos(max(-1.0, min(1.0, a[0] * b[0] + a[1] * b[1])))))
    stats = SatinStitchStatistics(
        len(columns), len(paths), sum(len(p.commands) for p in paths), sum(len(p.needle_positions) for p in paths),
        math.fsum(lengths), min(lengths, default=0.0), max(lengths, default=0.0),
        statistics.fmean(lengths) if lengths else 0.0, statistics.median(lengths) if lengths else 0.0,
        min(widths, default=0.0), max(widths, default=0.0), statistics.fmean(widths) if widths else 0.0,
        math.fsum(rails_a), math.fsum(rails_b), statistics.fmean(same) if same else 0.0,
        sum(x < config.minimum_stitch_length_mm - 1e-9 for x in lengths),
        sum(x > config.maximum_stitch_length_mm + 1e-9 for x in lengths),
        sum(not c.correspondence.cross_sections[i].width_mm > 0 for c in columns for i in range(len(c.correspondence.cross_sections))),
        validation.out_of_region_stitch_count, validation.stitch_crossing_count, max(turn_angles, default=0.0), unsupported,
        len(validation.errors), sum(w.severity == "warning" for w in warnings) + len(validation.warnings),
    )
    rows = [row for c,p in zip(columns,paths) for row in rail_profile(c,p,config)]
    extra = dict(minimum_same_rail_spacing_mm=min(same,default=0.), maximum_same_rail_spacing_mm=max(same,default=0.),
                 maximum_cross_section_angle_change_deg=max((a for c in columns for a in section_angles(c)), default=0.))
    for side in ("A","B"):
        values = [r["spacing_mm"] for r in rows if r["rail"]==side]
        suffix = f"_rail_{side.lower()}_spacing_mm"
        extra.update({"minimum"+suffix:min(values,default=0.), "maximum"+suffix:max(values,default=0.),
                      "mean"+suffix:statistics.fmean(values) if values else 0.})
    return replace(stats,**extra)


def _result(columns, config, polygons, assessments=(), warnings=(), unsupported=0, started=None, timings=None):
    started = time.perf_counter() if started is None else started
    generation_started = time.perf_counter()
    paths = tuple(_make_path(column, config) for column in columns)
    if timings is not None:
        timings["stitch_generation_seconds"] = time.perf_counter() - generation_started
    validation_started = time.perf_counter()
    validation, coverage = validate_satin_geometry(tuple(columns), paths, config, polygons)
    if timings is not None:
        timings["validation_seconds"] = time.perf_counter() - validation_started
    warnings = tuple(warnings)
    if not validation.passed and not any(w.severity == "error" for w in warnings):
        warnings += tuple(SatinGenerationWarning("validation_failed", item, "error") for item in validation.errors)
    stats = _summarize(columns, paths, validation, config, started, warnings, unsupported)
    if not paths and unsupported:
        status = "unsupported"
    elif validation.passed and not unsupported and all(c.status in ("complete", "meets_target") for c in coverage):
        status = "supported"
    else:
        status = "review"
    return SatinStitchResult(tuple(columns), paths, tuple(assessments), warnings, stats, validation, config, status, coverage)


def generate_satin_from_explicit_rails(rail_a_points, rail_b_points, *, polygon,
                                       config: SatinStitchConfig | None = None,
                                       source_region_id: str | None = None,
                                       color_id: str | None = None,
                                       centerline=(), timings: dict[str, float] | None = None) -> SatinStitchResult:
    """Generate from user-provided millimeter rails; polygon containment is mandatory."""
    cfg = config or SatinStitchConfig(); started = time.perf_counter()
    if polygon is None or polygon.geom_type != "Polygon" or polygon.is_empty or not polygon.is_valid:
        return unsupported_satin_result(cfg, "a valid source polygon is required for segment containment checks",
                                        source_region_id=source_region_id, code="missing_source_polygon")
    try:
        rail_started = time.perf_counter()
        a = make_rail(rail_a_points, rail_id="rail-explicit-a", source="explicit", source_region_id=source_region_id)
        b = make_rail(rail_b_points, rail_id="rail-explicit-b", source="explicit", source_region_id=source_region_id)
        corr = explicit_rail_correspondence(a, b, cfg)
        if timings is not None:
            timings["rail_extraction_seconds"] = time.perf_counter() - rail_started
        mid = tuple(centerline) or tuple(((s.rail_a_mm[0] + s.rail_b_mm[0]) / 2.0,
                                          (s.rail_a_mm[1] + s.rail_b_mm[1]) / 2.0) for s in corr.cross_sections)
        exterior = tuple((float(x), float(y)) for x, y in polygon.exterior.coords) if polygon.geom_type == "Polygon" else None
        holes = tuple(tuple((float(x), float(y)) for x, y in ring.coords) for ring in polygon.interiors) if polygon.geom_type == "Polygon" else ()
        column = SatinColumn(stable_satin_id(source_region_id, color_id, corr.correspondence_id), source_region_id,
                             color_id, corr, mid, exterior, holes)
        return _result((column,), cfg, {source_region_id: polygon} if source_region_id else {}, started=started, timings=timings)
    except (ValueError, TypeError) as exc:
        return unsupported_satin_result(cfg, str(exc), source_region_id=source_region_id, code="invalid_explicit_rails")


def generate_satin_from_centerline(centerline_mm, *, polygon, config: SatinStitchConfig | None = None,
                                   source_region_id: str | None = None,
                                   color_id: str | None = None,
                                   timings: dict[str, float] | None = None) -> SatinStitchResult:
    """Generate automatic opposing rails from a validated, ordered centerline."""
    cfg = config or SatinStitchConfig(); started = time.perf_counter()
    if polygon is None or polygon.geom_type != "Polygon" or polygon.is_empty or not polygon.is_valid:
        return unsupported_satin_result(cfg, "a valid source polygon is required for automatic rails",
                                        source_region_id=source_region_id, code="invalid_source_polygon")
    try:
        rail_started = time.perf_counter()
        centerline_mm = tuple(map(tuple, centerline_mm))
        extended, decisions = extend_endpoints(centerline_mm, polygon, cfg)
        correspondence, final_centerline = automatic_rail_correspondence(
            extended, polygon, cfg, source_region_id=source_region_id
        )
        if timings is not None:
            timings["rail_extraction_seconds"] = time.perf_counter() - rail_started
        exterior = tuple((float(x), float(y)) for x, y in polygon.exterior.coords)
        holes = tuple(tuple((float(x), float(y)) for x, y in ring.coords) for ring in polygon.interiors)
        column = SatinColumn(stable_satin_id(source_region_id, color_id, correspondence.correspondence_id),
                             source_region_id, color_id, correspondence, final_centerline, exterior, holes, None, centerline_mm, extended, decisions)
        warnings = tuple(SatinGenerationWarning("endpoint_adjusted", message, "warning", source_region_id)
                         for message in correspondence.warnings)
        return _result((column,), cfg, {source_region_id: polygon} if source_region_id else {}, warnings=warnings,
                       started=started, timings=timings)
    except (ValueError, TypeError) as exc:
        return unsupported_satin_result(cfg, str(exc), source_region_id=source_region_id,
                                        code="automatic_rails_unsupported")


def generate_satin_for_region(region, skeleton_graph: SkeletonGraph | None, *,
                              observed_widths_mm=(), config: SatinStitchConfig | None = None,
                              timings: dict[str, float] | None = None) -> SatinStitchResult:
    """Automatic satin path for one selected Phase 3 region, or structured rejection."""
    cfg = config or SatinStitchConfig(); started = time.perf_counter()
    suitability_started = time.perf_counter()
    assessment = assess_satin_suitability(region, skeleton_graph, observed_widths_mm=observed_widths_mm, config=cfg)
    if timings is not None:
        timings["suitability_analysis_seconds"] = time.perf_counter() - suitability_started
    if not assessment.supported:
        return unsupported_satin_result(cfg, "; ".join(assessment.reasons),
                                        source_region_id=region.source_region_id, assessment=assessment)
    try:
        rail_started = time.perf_counter()
        polygon = polygon_from_components(region.geometry.components)
        if polygon.geom_type != "Polygon" or len(polygon.interiors):
            raise UnsupportedSatinGeometry("automatic satin mode requires one hole-free polygon")
        if skeleton_graph is None:
            raise UnsupportedSatinGeometry("raster skeleton graph is required for automatic rails")
        centerline = next(c.centerline_mm for c in skeleton_graph.components if c.ordered and not c.is_cycle)
        smooth, deviation, smoothed = smooth_centerline(centerline, radius_mm=cfg.centerline_smoothing_mm,
                                                        tolerance_mm=cfg.geometry_tolerance_mm, polygon=polygon)
        window = cfg.normal_estimation_window_mm
        half_width = 0.5 * (assessment.local_width_median_mm or 0.0)
        raster_cfg = replace(cfg, normal_estimation_window_mm=window * max(1, math.ceil(half_width / window)))
        extended, decisions = extend_endpoints(smooth, polygon, raster_cfg)
        correspondence, final_centerline = automatic_rail_correspondence(extended, polygon, raster_cfg,
                                                                           source_region_id=region.source_region_id)
        if timings is not None:
            timings["rail_extraction_seconds"] = time.perf_counter() - rail_started
        from .satin_models import stable_satin_id
        warning_items = []
        if cfg.centerline_smoothing_mm and not smoothed:
            warning_items.append(SatinGenerationWarning("smoothing_rejected", f"centerline smoothing deviation {deviation:.6f} mm exceeded tolerance or left the polygon; original centerline retained", "warning", region.source_region_id))
        warning_items.extend(SatinGenerationWarning("endpoint_adjusted", message, "warning", region.source_region_id)
                             for message in correspondence.warnings)
        warnings = tuple(warning_items)
        exterior = tuple((float(x), float(y)) for x, y in polygon.exterior.coords)
        column = SatinColumn(stable_satin_id(region.source_region_id, region.color_id, correspondence.correspondence_id),
                             region.source_region_id, region.color_id, correspondence, final_centerline,
                             exterior, (), assessment, tuple(centerline), extended, decisions)
        return _result((column,), cfg, {region.source_region_id: polygon}, (assessment,), warnings,
                       started=started, timings=timings)
    except (ValueError, TypeError, StopIteration) as exc:
        return unsupported_satin_result(cfg, str(exc), source_region_id=region.source_region_id,
                                        assessment=assessment, code="automatic_rails_unsupported")
