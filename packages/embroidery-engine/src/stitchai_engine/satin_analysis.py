"""Deterministic, rule-based satin suitability assessment."""
from __future__ import annotations

import math
import statistics

from .satin_centerline import SkeletonGraph, maximum_turn_degrees
from .satin_models import SatinStitchConfig, SatinSuitabilityAssessment


def assess_satin_suitability(region, skeleton_graph: SkeletonGraph | None = None,
                             *, observed_widths_mm=(), config: SatinStitchConfig | None = None) -> SatinSuitabilityAssessment:
    """Classify a vector region; local raster width values remain advisory estimates.

    Rules are ordered: source artifact label, topology, centerline reliability, width,
    then width variation/curvature. No confidence score is synthesized.
    """
    cfg = config or SatinStitchConfig()
    metrics = region.metrics; reasons = []; warnings = []
    widths = tuple(float(x) for x in observed_widths_mm if math.isfinite(float(x)) and float(x) >= 0)
    if not widths:
        widths = tuple(x for x in (metrics.local_width_min_mm, metrics.local_width_median_mm,
                                   metrics.local_width_max_mm) if x is not None)
    lo = min(widths) if widths else metrics.local_width_min_mm
    hi = max(widths) if widths else metrics.local_width_max_mm
    med = statistics.median(widths) if widths else metrics.local_width_median_mm
    mean = statistics.fmean(widths) if widths else metrics.local_width_mean_mm
    cv = (statistics.pstdev(widths) / mean) if len(widths) > 1 and mean and mean > 0 else None
    graph = skeleton_graph
    components = 0 if graph is None else len(graph.components)
    endpoints = 0 if graph is None else graph.endpoint_count
    branches = 0 if graph is None else graph.branch_point_count
    cycles = 0 if graph is None else graph.cycle_count
    centerline = next((c.centerline_mm for c in graph.components if c.ordered and not c.is_cycle), ()) if graph else ()
    curvature = maximum_turn_degrees(centerline) if len(centerline) > 2 else None
    left, bottom, width_mm, height_mm = metrics.bbox_xywh_mm
    aspect = max(width_mm, height_mm) / max(min(width_mm, height_mm), 1e-12)
    artifact = region.quality_assessment.classification == "potential_compression_artifact"
    if not metrics.skeleton_converged:
        warnings.append("source skeleton thinning did not converge")
    if metrics.width_estimate_is_approximate:
        warnings.append("local widths are raster-derived approximations, not measured sew-out widths")
    if artifact:
        classification = "potential_artwork_artifact"; reasons.append("Phase 3 quality heuristics flagged possible compression-artifact geometry")
    elif branches or (graph is not None and any(c.branch_pixels for c in graph.components)):
        classification = "branched_geometry"; reasons.append("skeleton has branch points; a single opposing-rail column is ambiguous")
    elif cycles:
        classification = "unsupported_topology"; reasons.append("closed-loop centerlines are not supported in Phase 5")
    elif metrics.polygon_component_count != 1 or metrics.hole_count > 0:
        classification = "potentially_suitable_with_explicit_rails"
        reasons.append("automatic rails require one simple hole-free polygon; use explicit rails and containment validation")
    elif graph is None or components != 1 or endpoints != 2 or not centerline:
        classification = "ambiguous_centerline"; reasons.append("a single ordered unbranched centerline could not be established")
    elif metrics.centerline_reliability == "low":
        classification = "ambiguous_centerline"; reasons.append("Phase 3 centerline reliability is low")
    elif hi is not None and hi + 1e-9 < cfg.minimum_column_width_mm:
        classification = "too_narrow"; reasons.append("estimated width is below the configured minimum candidate width")
    elif hi is not None and hi > cfg.maximum_satin_width_mm + 1e-9:
        classification = "too_wide"; reasons.append("estimated width exceeds maximum satin width; tatami or explicit decomposition is a future task")
    elif lo is not None and lo + 1e-9 < cfg.minimum_column_width_mm:
        classification = "potentially_suitable_with_explicit_rails"; reasons.append("narrow sections need explicit rail review")
    elif cv is not None and cv >= 0.20:
        classification = "suitable_variable_width_column"; reasons.append("estimated local width coefficient of variation is at least 0.20")
    elif curvature is not None and curvature >= 12.0:
        classification = "suitable_curved_column"; reasons.append("ordered centerline has measurable direction changes")
    else:
        classification = "suitable_straight_column"; reasons.append("single simple region with an ordered centerline and widths within configured range")
    return SatinSuitabilityAssessment(
        region.source_region_id, classification, classification.startswith("suitable_"), tuple(reasons), tuple(warnings),
        None if lo is None else float(lo), None if hi is None else float(hi), None if med is None else float(med),
        None if cv is None else float(cv), components, endpoints, branches, cycles,
        metrics.polygon_component_count, metrics.hole_count, aspect, curvature, metrics.vertex_count,
        float(width_mm), float(height_mm), artifact, True,
    )
