"""Deterministic conversion of segmented raster regions to editable vector geometry."""
from __future__ import annotations

from dataclasses import replace
import math
from time import perf_counter

import numpy as np
from shapely import STRtree, simplify
from shapely.geometry import Polygon

from .coordinates import CoordinateTransform
from .geometry_analysis import analyze_skeleton_widths
from .geometry_metrics import metrics_for_region, ring_to_mm
from .segmentation import ConnectedRegion, SegmentationResult, _hole_count
from .vector_geometry import (
    GeometryConstructionError, build_pixel_geometry, geometry_from_polygon_parts,
    polygon_parts, rasterize_pixel_geometry, rings_from_geometry, validate_or_repair_geometry,
)
from .vectorization_models import (
    GeometryMetrics, GeometryValidationReport, GeometryWarning, PolygonComponent,
    PolygonGeometry, RegionQualityAssessment, RegionValidation, VectorRegion,
    VectorizationComplexityError, VectorizationConfig, VectorizationGeometryError,
    VectorizationResult, VectorizationStatistics,
)


def _iou(expected: np.ndarray, actual: np.ndarray) -> float:
    union = int(np.count_nonzero(expected | actual))
    return 1.0 if union == 0 else int(np.count_nonzero(expected & actual)) / union


def _component_model(geometry, transform: CoordinateTransform) -> tuple[PolygonComponent, ...]:
    parts = sorted(polygon_parts(geometry), key=lambda p: (round(p.bounds[1], 9), round(p.bounds[0], 9), -round(p.area, 9)))
    return tuple(PolygonComponent(
        ring_to_mm(part.exterior, transform),
        tuple(ring_to_mm(ring, transform) for ring in part.interiors),
    ) for part in parts)


def _geometry_type(geometry) -> str:
    parts = polygon_parts(geometry)
    return "Polygon" if len(parts) == 1 else "MultiPolygon"


def _holes_and_vertices(geometry) -> tuple[int, int]:
    parts = polygon_parts(geometry)
    return sum(len(part.interiors) for part in parts), sum(
        len(part.exterior.coords) + sum(len(ring.coords) for ring in part.interiors)
        for part in parts
    )


def _roundtrip_error(transform: CoordinateTransform) -> float:
    x, y, width, height = transform.source_bounds_px
    points = ((x, y), (x + width, y), (x, y + height), (x + width, y + height),
              (x + width / 2, y + height / 2))
    return max(math.dist(point, transform.mm_to_image(transform.image_to_mm(point))) for point in points)


def _adjacency(regions: list[ConnectedRegion], color_by_region: dict[str, str], shape_yx: tuple[int, int]):
    """Count 4-neighbor color boundaries without changing any source mask."""
    height, width = shape_yx
    if len(regions) >= 65535:
        raise VectorizationComplexityError("too_many_regions", "adjacency analysis supports at most 65,534 regions")
    owners = np.full((height, width), 65535, dtype=np.uint16)
    for index, region in enumerate(regions):
        x, y, w, h = region.bbox_xywh
        tile = owners[y:y + h, x:x + w]
        tile[region.mask] = index
    boundary_edges = {region.region_id: 0 for region in regions}
    adjacent_color_edges = {region.region_id: {} for region in regions}
    adjacent_regions = {region.region_id: set() for region in regions}
    for index, region in enumerate(regions):
        x, y, w, h = region.bbox_xywh
        mask = region.mask
        boundary_x: list[np.ndarray] = []
        boundary_y: list[np.ndarray] = []
        # Every exposed pixel side contributes one unit boundary edge.
        for ly in range(h):
            row = mask[ly, :]
            above = np.zeros(w, dtype=np.bool_) if ly == 0 else mask[ly - 1, :]
            local_x = np.flatnonzero(row & ~above)
            boundary_x.append(x + local_x)
            boundary_y.append(np.full(len(local_x), y + ly - 1, dtype=np.int64))
            below = np.zeros(w, dtype=np.bool_) if ly == h - 1 else mask[ly + 1, :]
            local_x = np.flatnonzero(row & ~below)
            boundary_x.append(x + local_x)
            boundary_y.append(np.full(len(local_x), y + ly + 1, dtype=np.int64))
        for lx in range(w):
            col = mask[:, lx]
            left = np.zeros(h, dtype=np.bool_) if lx == 0 else mask[:, lx - 1]
            local_y = np.flatnonzero(col & ~left)
            boundary_x.append(np.full(len(local_y), x + lx - 1, dtype=np.int64))
            boundary_y.append(y + local_y)
            right = np.zeros(h, dtype=np.bool_) if lx == w - 1 else mask[:, lx + 1]
            local_y = np.flatnonzero(col & ~right)
            boundary_x.append(np.full(len(local_y), x + lx + 1, dtype=np.int64))
            boundary_y.append(y + local_y)
        xs = np.concatenate(boundary_x) if boundary_x else np.empty(0, dtype=np.int64)
        ys = np.concatenate(boundary_y) if boundary_y else np.empty(0, dtype=np.int64)
        boundary_edges[region.region_id] = len(xs)
        valid = (ys >= 0) & (ys < height) & (xs >= 0) & (xs < width)
        neighbor_labels = np.full(len(xs), 65535, dtype=np.uint16)
        neighbor_labels[valid] = owners[ys[valid], xs[valid]]
        neighbor_labels = neighbor_labels[(neighbor_labels != 65535) & (neighbor_labels != index)]
        if not len(neighbor_labels):
            continue
        labels, counts = np.unique(neighbor_labels, return_counts=True)
        for neighbor_index, count in zip(labels, counts):
            other = regions[int(neighbor_index)]
            other_color = color_by_region[other.region_id]
            if other_color == color_by_region[region.region_id]:
                continue
            adjacent_regions[region.region_id].add(other.region_id)
            per_color = adjacent_color_edges[region.region_id]
            per_color[other_color] = per_color.get(other_color, 0) + int(count)
    return boundary_edges, adjacent_color_edges, adjacent_regions


def _quality(item: dict, all_items: list[dict], edges: dict, adjacent_color_edges: dict,
             adjacency: dict, color_for_region: dict[str, str], candidates: dict, scale: float,
             config: VectorizationConfig) -> RegionQualityAssessment:
    region = item["source"]
    region_id = region.region_id
    adjacent_ids = sorted(adjacency[region_id])
    edge_by_color = dict(adjacent_color_edges[region_id])
    adjacent_edges = tuple(sorted(edge_by_color.items()))
    adjacent_ratio = min(1.0, sum(edge_by_color.values()) / max(edges[region_id], 1))
    metric = item["metric_values"]
    area = metric["pixel_area"]
    compactness = metric["compactness"]
    nearest_distance = None
    nearest_delta = None
    larger = [other for other in all_items if other["source"].region_id != region_id
              and other["metric_values"]["pixel_area"] > area]
    if larger:
        closest = min(larger, key=lambda other: (
            item["pixel_geometry"].distance(other["pixel_geometry"]),
            other["source"].region_id,
        ))
        distance_px = item["pixel_geometry"].distance(closest["pixel_geometry"])
        nearest_distance = float(distance_px * scale)
        color_a = candidates[item["source"].color_id]
        color_b = candidates[closest["source"].color_id]
        nearest_delta = float(math.dist(color_a.lab, color_b.lab))
    area_signal = max(0.0, 1.0 - area / max(config.artifact_max_area_px, 1))
    shape_signal = max(0.0, min(1.0, 1.0 - compactness / max(config.artifact_max_compactness, 1e-9)))
    adjacency_signal = min(1.0, adjacent_ratio / max(config.artifact_min_boundary_adjacency, 1e-9))
    proximity_signal = 0.0
    if (nearest_distance is not None and nearest_distance <= config.artifact_near_larger_region_mm
            and nearest_delta is not None):
        proximity_signal = max(0.0, 1.0 - nearest_delta / 15.0)
    score = min(1.0, 0.35 * area_signal + 0.25 * shape_signal
                + 0.20 * adjacency_signal + 0.20 * proximity_signal)
    width = metric["local_width_min_mm"]
    if width is not None and width < config.minimum_detail_width_mm:
        classification = "potentially_unsewable"
    elif area <= config.artifact_max_area_px and score >= 0.55:
        classification = "potential_compression_artifact"
    elif score >= 0.35:
        classification = "review"
    else:
        classification = "normal"
    confidence = "low: geometry-only heuristic; review artwork source before cleanup"
    return RegionQualityAssessment(
        classification=classification,
        artifact_suspicion_score=score,
        area_px=area,
        area_mm2=metric["area_mm2"],
        compactness=compactness,
        local_width_min_mm=width,
        local_width_median_mm=metric["local_width_median_mm"],
        boundary_adjacency_ratio=adjacent_ratio,
        adjacent_color_ids=tuple(sorted(edge_by_color)),
        adjacent_boundary_edges=adjacent_edges,
        distance_to_larger_region_mm=nearest_distance,
        nearest_palette_delta_e76=nearest_delta,
        confidence_proxy=confidence,
        cleanup_applied=False,
    )


def _nesting(items: list[dict]) -> dict[str, tuple[str | None, int]]:
    shells = []
    for item in items:
        for part in polygon_parts(item["output_geometry"]):
            shells.append((item, Polygon(part.exterior.coords)))
    parents: dict[str, str | None] = {}
    for child in items:
        point = child["output_geometry"].representative_point()
        choices = [parent for parent, shell in shells
                   if parent["source"].region_id != child["source"].region_id
                   and parent["output_geometry"].area > child["output_geometry"].area
                   and shell.contains(point)]
        parent_item = min(choices, key=lambda item: (
            item["output_geometry"].area, item["source"].region_id
        )) if choices else None
        parents[child["source"].region_id] = None if parent_item is None else parent_item["source"].region_id
    result = {}
    for region_id in parents:
        depth = 0
        ancestor = parents[region_id]
        seen = {region_id}
        while ancestor is not None and ancestor not in seen:
            seen.add(ancestor)
            depth += 1
            ancestor = parents.get(ancestor)
        result[region_id] = (parents[region_id], depth)
    return result

def vectorize_segmentation(segmentation: SegmentationResult,
                          config: VectorizationConfig | None = None) -> VectorizationResult:
    """Convert every assigned color region to topology-preserving polygon geometry.

    Coordinates are pixel-cell boundaries until transformed into centered mm with +Y up.
    Quality diagnostics are advisory: no region is removed or merged by this function.
    """
    config = config or VectorizationConfig()
    if not isinstance(segmentation, SegmentationResult):
        raise TypeError("segmentation must be a SegmentationResult")
    height, width = segmentation.foreground_mask.shape
    total_pixels = width * height
    if total_pixels > config.max_pixels:
        raise VectorizationComplexityError(
            "pixel_limit_exceeded", f"image has {total_pixels} pixels; limit is {config.max_pixels}"
        )
    if not segmentation.supported:
        raise VectorizationComplexityError("unsupported_segmentation", "source segmentation is marked unsupported")
    all_regions = [region for color_mask in segmentation.color_masks for region in color_mask.regions]
    if not all_regions:
        raise VectorizationComplexityError("empty_foreground", "no assigned foreground regions are available to vectorize")
    if len(all_regions) > config.max_regions:
        raise VectorizationComplexityError(
            "region_limit_exceeded", f"segmentation has {len(all_regions)} regions; limit is {config.max_regions}"
        )
    transform = CoordinateTransform.from_mask(
        segmentation.foreground_mask,
        target_width_mm=config.target_width_mm,
        target_height_mm=config.target_height_mm,
        bounds_mode=config.bounds_mode,
        aspect_tolerance=config.aspect_tolerance,
    )
    candidates = {item.candidate.color_id: item.candidate for item in segmentation.color_masks}
    warnings: list[GeometryWarning] = [
        GeometryWarning(f"segmentation_{item.code}", item.message, item.severity,
                        tuple(item.affected_ids))
        for item in segmentation.warnings
    ]
    items: list[dict] = []
    total_vertices = 0
    total_boundary_edges = 0
    for region in sorted(all_regions, key=lambda item: (item.color_id, item.region_id)):
        x, y, region_width, region_height = region.bbox_xywh
        try:
            raw_geometry, traced_components = build_pixel_geometry(
                region.mask, offset_xy=(x, y), max_edges=config.max_boundary_edges
            )
            traced_geometry = raw_geometry
            repair_boundary_deviation = 0.0
            if not raw_geometry.is_valid:
                raw_geometry, repaired, repair_delta, discarded_parts = validate_or_repair_geometry(
                    raw_geometry, repair_invalid=config.repair_invalid_geometry
                )
                if repaired:
                    repair_boundary_deviation = float(traced_geometry.boundary.hausdorff_distance(raw_geometry.boundary))
                if not raw_geometry.is_valid:
                    raise VectorizationGeometryError(
                        region.region_id, "invalid_raw_geometry",
                        "raw pixel boundary is invalid and automatic repair is disabled",
                    )
            else:
                repaired, repair_delta, discarded_parts = False, 0.0, 0
        except VectorizationGeometryError:
            raise
        except GeometryConstructionError as exc:
            if "limit exceeded" in str(exc):
                raise VectorizationComplexityError("boundary_edge_limit_exceeded", str(exc)) from exc
            raise VectorizationGeometryError(region.region_id, "geometry_construction_failed", str(exc)) from exc
        except ValueError as exc:
            raise VectorizationGeometryError(region.region_id, "geometry_construction_failed", str(exc)) from exc
        if not raw_geometry.is_valid or raw_geometry.is_empty:
            raise VectorizationGeometryError(region.region_id, "unsupported_geometry", "geometry is empty or invalid")
        raw_components = traced_components
        boundary_edge_count = sum(
            len(component.exterior) - 1
            + sum(len(ring) - 1 for ring in component.holes)
            for component in traced_components
        )
        total_boundary_edges += boundary_edge_count
        if total_boundary_edges > config.max_boundary_edges:
            raise VectorizationComplexityError(
                "boundary_edge_limit_exceeded",
                f"vector input exceeds {config.max_boundary_edges} total boundary edges",
            )
        output_geometry = raw_geometry
        simplification_applied = False
        revert_reason = None
        simplification_iou = 1.0
        area_deviation = 0.0
        boundary_deviation = repair_boundary_deviation
        if config.compact_collinear:
            # Raw contours and edge charges stay intact. Only remove redundant
            # stations when both polygon sets and their boundaries coincide.
            candidate = simplify(raw_geometry, 0, preserve_topology=True)
            if (candidate.is_valid and candidate.equals(raw_geometry)
                    and candidate.boundary.equals(raw_geometry.boundary)
                    and len(polygon_parts(candidate)) == len(polygon_parts(raw_geometry))):
                output_geometry = candidate
        if config.simplify_tolerance_px > 0:
            candidate_geometry = simplify(
                raw_geometry, config.simplify_tolerance_px, preserve_topology=True
            )
            if not candidate_geometry.is_valid or candidate_geometry.is_empty:
                revert_reason = "simplification produced invalid or empty geometry"
            else:
                raw_holes, _ = _holes_and_vertices(raw_geometry)
                candidate_holes, _ = _holes_and_vertices(candidate_geometry)
                raw_parts = len(polygon_parts(raw_geometry))
                candidate_parts = len(polygon_parts(candidate_geometry))
                candidate_area_deviation = abs(candidate_geometry.area - raw_geometry.area) / max(raw_geometry.area, 1e-12)
                boundary_deviation = traced_geometry.boundary.hausdorff_distance(candidate_geometry.boundary)
                candidate_raster = rasterize_pixel_geometry(
                    candidate_geometry, (region_height, region_width), origin_xy=(x, y)
                )
                simplification_iou = _iou(region.mask, candidate_raster)
                if candidate_holes != raw_holes:
                    revert_reason = "simplification changed the hole count"
                elif candidate_parts != raw_parts:
                    revert_reason = "simplification changed the component count"
                elif candidate_area_deviation > config.max_area_deviation_ratio:
                    revert_reason = "simplification exceeded the area-deviation tolerance"
                elif boundary_deviation > config.maximum_boundary_deviation_px:
                    revert_reason = "simplification exceeded the boundary-deviation tolerance"
                elif simplification_iou < config.minimum_reconstruction_iou:
                    revert_reason = "simplification exceeded the raster-reconstruction tolerance"
                else:
                    output_geometry = candidate_geometry
                    area_deviation = candidate_area_deviation
                    simplification_applied = not candidate_geometry.equals(raw_geometry)
            if revert_reason:
                warnings.append(GeometryWarning(
                    "simplification_reverted", revert_reason, "info", (region.region_id,)
                ))
                output_geometry = raw_geometry
                area_deviation = 0.0
                boundary_deviation = repair_boundary_deviation
                simplification_iou = 1.0
        output_raster = rasterize_pixel_geometry(
            output_geometry, (region_height, region_width), origin_xy=(x, y)
        )
        reconstruction_iou = _iou(region.mask, output_raster)
        area_deviation = abs(output_geometry.area - region.pixel_count) / max(region.pixel_count, 1)
        boundary_deviation = float(traced_geometry.boundary.hausdorff_distance(output_geometry.boundary))
        raw_holes, _ = _holes_and_vertices(raw_geometry)
        output_holes, vertex_count = _holes_and_vertices(output_geometry)
        if raw_holes != output_holes:
            raise VectorizationGeometryError(region.region_id, "hole_count_changed", "output geometry lost a source hole")
        total_vertices += vertex_count
        if total_vertices > config.max_vertices:
            raise VectorizationComplexityError(
                "vertex_limit_exceeded", f"vector output exceeds {config.max_vertices} vertices"
            )
        skeleton = analyze_skeleton_widths(
            region.mask, transform, offset_xy=(x, y), max_iterations=config.max_skeleton_iterations
        )
        metric_values = metrics_for_region(output_geometry, region.mask, (x, y), transform, skeleton)
        geometry_id = "geometry-" + region.region_id.removeprefix("region-")
        output_components = rings_from_geometry(output_geometry)
        if repaired:
            warnings.append(GeometryWarning(
                "invalid_geometry_repaired",
                f"invalid source geometry repaired; area changed by {repair_delta:.9g} px²",
                "warning", (region.region_id,), True, float(repair_delta),
            ))
        if not skeleton.converged:
            warnings.append(GeometryWarning(
                "skeleton_iteration_limit", "skeleton thinning reached its iteration limit",
                "warning", (region.region_id,),
            ))
        items.append({
            "source": region,
            "pixel_geometry": raw_geometry,
            "output_geometry": output_geometry,
            "raw_components": raw_components,
            "output_components": output_components,
            "metric_values": metric_values,
            "repaired": repaired,
            "repair_delta": float(repair_delta),
            "discarded_parts": int(discarded_parts),
            "simplification_applied": simplification_applied,
            "revert_reason": revert_reason,
            "simplification_iou": float(simplification_iou),
            "area_deviation": float(area_deviation),
            "boundary_deviation": float(boundary_deviation),
            "reconstruction_iou": float(reconstruction_iou),
            "reconstruction_hole_count": int(_hole_count(output_raster)),
        })
    color_by_region = {item.region_id: item.color_id for item in all_regions}
    boundary_edges, adjacent_edge_counts, adjacent_regions = _adjacency(
        all_regions, color_by_region, (height, width)
    )
    nesting = _nesting(items)
    vector_regions: list[VectorRegion] = []
    quality_by_region: dict[str, RegionQualityAssessment] = {}
    for item in items:
        region = item["source"]
        quality = _quality(
            item, items, boundary_edges, adjacent_edge_counts, adjacent_regions, color_by_region,
            candidates, transform.mm_per_pixel, config,
        )
        if quality.classification == "potential_compression_artifact":
            warnings.append(GeometryWarning(
                "possible_compression_artifact",
                "small compact region has JPEG-artifact-like geometry; preserved for review",
                "warning", (region.region_id,),
            ))
        elif quality.classification == "potentially_unsewable":
            warnings.append(GeometryWarning(
                "minimum_width_review",
                "estimated local width is below the configured review threshold; region preserved",
                "warning", (region.region_id,),
            ))
        elif quality.classification == "review":
            warnings.append(GeometryWarning(
                "region_quality_review", "region has geometry-only artifact indicators; preserved",
                "info", (region.region_id,),
            ))
        parent_id, depth = nesting[region.region_id]
        metric_values = item["metric_values"]
        metrics = GeometryMetrics(**metric_values)
        geometry = PolygonGeometry(
            geometry_id= "geometry-" + region.region_id.removeprefix("region-"),
            geometry_type=_geometry_type(item["output_geometry"]),
            components=_component_model(item["output_geometry"], transform),
            raw_pixel_components=item["raw_components"],
            output_pixel_components=item["output_components"],
            valid=item["output_geometry"].is_valid,
            repaired=item["repaired"],
            repair_area_delta_px=item["repair_delta"],
            discarded_repair_parts=item["discarded_parts"],
            simplification_tolerance_px=config.simplify_tolerance_px,
            simplification_applied=item["simplification_applied"],
            simplification_reverted_reason=item["revert_reason"],
            raster_reconstruction_iou=item["reconstruction_iou"],
            area_deviation_ratio=max(
                item["area_deviation"],
                item["repair_delta"] / max(region.pixel_count, 1),
            ),
            boundary_deviation_px=item["boundary_deviation"],
        )
        status = "repaired" if item["repaired"] else ("valid" if geometry.valid else "invalid")
        vector_regions.append(VectorRegion(
            geometry_id=geometry.geometry_id,
            source_region_id=region.region_id,
            color_id=region.color_id,
            geometry=geometry,
            metrics=metrics,
            transform_metadata=transform.to_dict(),
            validation_status=status,
            quality_assessment=quality,
            warning_codes=tuple(sorted({
                warning.code for warning in warnings if region.region_id in warning.affected_region_ids
            })),
            nesting_parent_region_id=parent_id,
            nesting_depth=depth,
        ))
    overlap_area_by_index = [0.0] * len(items)
    overlap_pairs: set[tuple[int, int]] = set()
    if items:
        # Build physical geometries only for the spatial overlap check.
        millimeter_geometries = []
        from shapely.affinity import affine_transform
        scale = transform.mm_per_pixel
        x0, y0, source_width, source_height = transform.source_bounds_px
        center_x, center_y = x0 + source_width / 2.0, y0 + source_height / 2.0
        for item in items:
            millimeter_geometries.append(affine_transform(
                item["output_geometry"], [scale, 0.0, 0.0, -scale, -center_x * scale, center_y * scale]
            ))
        tree = STRtree(millimeter_geometries)
        pairs = tree.query(millimeter_geometries, predicate="intersects")
        if pairs.size:
            for left_index, right_index in pairs.T:
                left_index, right_index = int(left_index), int(right_index)
                if left_index >= right_index:
                    continue
                left, right = items[left_index], items[right_index]
                if left["source"].color_id == right["source"].color_id:
                    continue
                area = float(millimeter_geometries[left_index].intersection(
                    millimeter_geometries[right_index]
                ).area)
                if area > 1e-12:
                    overlap_pairs.add((left_index, right_index))
                    overlap_area_by_index[left_index] += area
                    overlap_area_by_index[right_index] += area
        if overlap_pairs:
            warnings.append(GeometryWarning(
                "cross_color_geometry_overlap",
                f"{len(overlap_pairs)} different-color polygon pairs overlap after vectorization",
                "error", tuple(sorted({items[i]["source"].region_id for pair in overlap_pairs for i in pair})),
            ))
    roundtrip_error = _roundtrip_error(transform)
    validations: list[RegionValidation] = []
    for index, item in enumerate(items):
        region = item["source"]
        actual_holes = item["reconstruction_hole_count"]
        validations.append(RegionValidation(
            source_region_id=region.region_id,
            geometry_valid=bool(item["output_geometry"].is_valid),
            expected_holes=region.hole_count,
            actual_holes=actual_holes,
            holes_preserved=region.hole_count == actual_holes,
            raster_reconstruction_iou=item["reconstruction_iou"],
            area_deviation_ratio=max(
                item["area_deviation"],
                item["repair_delta"] / max(region.pixel_count, 1),
            ),
            boundary_deviation_px=item["boundary_deviation"],
            coordinate_roundtrip_max_error_px=roundtrip_error,
            cross_color_overlap_area_mm2=overlap_area_by_index[index],
            repair_applied=item["repaired"],
            repair_area_delta_px=item["repair_delta"],
        ))
    ious = [item.raster_reconstruction_iou for item in validations]
    max_area_deviation = max(item.area_deviation_ratio for item in validations)
    max_boundary_deviation = max(item.boundary_deviation_px for item in validations)
    max_roundtrip = max(item.coordinate_roundtrip_max_error_px for item in validations)
    excluded_pixels = int(segmentation.statistics.excluded_pixels)
    if excluded_pixels:
        warnings.append(GeometryWarning(
            "unassigned_foreground_pixels",
            f"{excluded_pixels} source foreground pixels were excluded by segmentation and are not represented by vector regions",
            "error",
        ))
    passed = (
        all(item.geometry_valid and item.holes_preserved for item in validations)
        and min(ious) >= config.minimum_reconstruction_iou
        and max_area_deviation <= config.max_area_deviation_ratio
        and max_boundary_deviation <= config.maximum_boundary_deviation_px
        and max_roundtrip <= 1e-9
        and not overlap_pairs
        and excluded_pixels == 0
    )
    report = GeometryValidationReport(
        passed=passed,
        pixel_boundary_convention="pixel cell (x,y) occupies [x,x+1] × [y,y+1]; rings trace cell boundaries",
        physical_coordinate_convention="millimeters; artwork or canvas bounds centered at origin; positive Y upward",
        minimum_raster_reconstruction_iou=min(ious),
        mean_raster_reconstruction_iou=float(np.mean(ious)),
        maximum_area_deviation_ratio=max_area_deviation,
        maximum_boundary_deviation_px=max_boundary_deviation,
        maximum_coordinate_roundtrip_error_px=max_roundtrip,
        cross_color_overlap_count=len(overlap_pairs),
        regions=tuple(validations),
    )
    statistics = VectorizationStatistics(
        source_region_count=len(all_regions),
        vector_region_count=len(vector_regions),
        polygon_component_count=sum(item.metrics.polygon_component_count for item in vector_regions),
        hole_count=sum(item.metrics.hole_count for item in vector_regions),
        valid_region_count=sum(item.validation_status in ("valid", "repaired") for item in vector_regions),
        repaired_region_count=sum(item.validation_status == "repaired" for item in vector_regions),
        simplification_applied_count=sum(item.geometry.simplification_applied for item in vector_regions),
        simplification_reverted_count=sum(item.geometry.simplification_reverted_reason is not None for item in vector_regions),
        potential_compression_artifact_count=sum(
            item.quality_assessment.classification == "potential_compression_artifact" for item in vector_regions
        ),
        potentially_unsewable_count=sum(
            item.quality_assessment.classification == "potentially_unsewable" for item in vector_regions
        ),
        review_region_count=sum(item.quality_assessment.classification == "review" for item in vector_regions),
        source_foreground_pixels=int(np.count_nonzero(segmentation.foreground_mask)),
        raster_reconstruction_iou_min=min(ious),
        raster_reconstruction_iou_mean=float(np.mean(ious)),
        geometry_vertex_count=sum(item.metrics.vertex_count for item in vector_regions),
    )
    return VectorizationResult(
        coordinate_transform=transform,
        regions=tuple(vector_regions),
        warnings=tuple(warnings),
        statistics=statistics,
        validation_report=report,
        supported=excluded_pixels == 0,
    )
