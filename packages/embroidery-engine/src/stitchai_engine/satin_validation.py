"""Independent checks for satin rails, needle points, and complete movements."""
from __future__ import annotations

import math
from shapely.geometry import LineString, Point
from shapely.strtree import STRtree

from .satin_coverage import measure_coverage
from .satin_models import SatinColumn, SatinStitchConfig, SatinValidationReport


def validate_satin_paths(columns: tuple[SatinColumn, ...], stitch_paths, config: SatinStitchConfig,
                         polygons: dict[str, object] | None = None) -> SatinValidationReport:
    return validate_satin_geometry(columns, stitch_paths, config, polygons)[0]


def validate_satin_geometry(columns, stitch_paths, config, polygons):
    polygons = polygons or {}; errors = []; warnings = []
    checked_positions = checked_segments = out_count = hole_count = rail_crossings = stitch_crossings = zero = short = long = 0
    concentration = 0
    for column, path in zip(columns, stitch_paths):
        correspondence = column.correspondence
        if not correspondence.monotonic:
            errors.append(f"{column.column_id}: rail correspondence is not monotonic")
        if correspondence.rail_crossing_detected:
            errors.append(f"{column.column_id}: opposing rails cross")
            rail_crossings += 1
        sections = correspondence.cross_sections
        if len(sections) != len(path.needle_positions):
            errors.append(f"{column.column_id}: cross-section and needle-position counts differ")
        if any(s.width_mm < config.minimum_column_width_mm - 1e-9 or s.width_mm > config.maximum_satin_width_mm + 1e-9 for s in sections):
            errors.append(f"{column.column_id}: one or more widths violate configured satin width limits")
        if any(b.station_mm <= a.station_mm for a, b in zip(sections, sections[1:])):
            errors.append(f"{column.column_id}: station order is not strictly monotonic")
        polygon = polygons.get(column.source_region_id) if column.source_region_id else None
        if polygon is None and column.polygon_exterior_mm is not None:
            polygon = __import__("shapely.geometry", fromlist=["Polygon"]).Polygon(
                column.polygon_exterior_mm, column.polygon_holes_mm
            )
        if polygon is None:
            errors.append(f"{column.column_id}: source polygon is required for containment validation")
        positions = [p.as_tuple() for p in path.needle_positions]
        checked_positions += len(positions)
        for pos in positions:
            if polygon is not None and not polygon.buffer(1e-8).covers(Point(pos)):
                out_count += 1
        lengths = []
        segments = []
        for a, b in zip(positions, positions[1:]):
            checked_segments += 1; length = math.dist(a, b); lengths.append(length)
            segments.append(LineString((a, b)))
            if length <= 1e-12:
                zero += 1
            if length + 1e-9 < config.minimum_stitch_length_mm:
                short += 1
            if length > config.maximum_stitch_length_mm + 1e-9:
                long += 1
            if polygon is not None:
                segment = LineString((a, b))
                if not polygon.buffer(1e-8).covers(segment):
                    out_count += 1
                    if any(not LineString((a, b)).disjoint(__import__("shapely.geometry", fromlist=["Polygon"]).Polygon(hole))
                           for hole in column.polygon_holes_mm):
                        hole_count += 1
        # Every second penetration returns to the same rail. Measure the actual path spacing.
        same_rail = [math.dist(positions[i], positions[i + 2]) for i in range(max(0, len(positions) - 2))]
        if same_rail:
            terminal = [d for i, d in enumerate(same_rail) if i < 2 or i >= len(same_rail) - 2]
            concentration += sum(d < 0.25 * config.same_rail_spacing_mm for d in terminal)
            maximum = max(same_rail)
            if maximum > config.same_rail_spacing_mm + config.geometry_tolerance_mm + 1e-8:
                errors.append(f"{column.column_id}: same-rail spacing {maximum:.4f} mm exceeds configured tolerance")
        if zero:
            errors.append(f"{column.column_id}: zero-length needle movement")
        if short:
            errors.append(f"{column.column_id}: movement below minimum stitch length")
        if long:
            errors.append(f"{column.column_id}: movement above maximum stitch length")
        if out_count:
            errors.append(f"{column.column_id}: needle position or full stitch segment leaves source polygon")
        if hole_count:
            errors.append(f"{column.column_id}: one or more stitch segments cross a polygon hole")
        if len(segments) > 2:
            tree = STRtree(segments); local_crossings = 0
            for i, segment in enumerate(segments[:-2]):
                for match in tree.query(segment, predicate="intersects"):
                    j = int(match)
                    if j <= i + 1:
                        continue
                    local_crossings += 1
            if local_crossings:
                stitch_crossings += local_crossings
                errors.append(f"{column.column_id}: {local_crossings} non-adjacent satin stitch segment crossing(s)")
    if len(columns) != len(stitch_paths):
        errors.append("column and stitch path counts differ")
    if not stitch_paths:
        errors.append("no stitch paths were generated")
    if concentration:
        errors.append("excessive terminal same-rail penetration concentration")
    path_valid = not errors
    assessments = [measure_coverage(c, config, polygons.get(c.source_region_id))[0] for c in columns if c.polygon_exterior_mm or c.source_region_id in polygons]
    for a in assessments:
        if a.status == "invalid":
            errors.append(f"{a.column_id}: invalid, overlapping or overflowing cross-section envelope")
        warnings.extend(a.warnings)
    return SatinValidationReport(not errors, tuple(dict.fromkeys(errors)), tuple(warnings), checked_positions,
                                checked_segments, out_count, hole_count, rail_crossings, stitch_crossings,
                                zero, short, long, True, sum(a.invalid_cell_count for a in assessments),
                                sum(a.overlapping_cell_count for a in assessments),sum(a.envelope_overflow_area_mm2 for a in assessments),
                                sum(a.status=="incomplete" for a in assessments), concentration, path_valid), tuple(assessments)
