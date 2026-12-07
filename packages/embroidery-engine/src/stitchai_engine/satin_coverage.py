"""Independent planar measurements on adjacent, ordered cross-sections (millimeters)."""

import math
from shapely.geometry import Polygon, LineString, Point
from shapely.ops import unary_union
from shapely.strtree import STRtree
from .satin_models import SatinCoverageAssessment


def cell(left, right):
    return Polygon((left.rail_a_mm, right.rail_a_mm, right.rail_b_mm, left.rail_b_mm))


def gap(source, point, neighbor):
    """Distance along the outward terminal tangent to the first polygon exit."""
    dx, dy = (p - q for p, q in zip(point, neighbor))
    norm = math.hypot(dx, dy)
    if norm <= 1e-10:
        return 0.0
    reach = 2 * math.hypot(
        source.bounds[2] - source.bounds[0], source.bounds[3] - source.bounds[1]
    )
    ray = LineString(
        (point, (point[0] + reach * dx / norm, point[1] + reach * dy / norm))
    )
    cut = source.intersection(ray)
    parts = getattr(cut, "geoms", [cut])
    return max(
        (
            g.length
            for g in parts
            if g.geom_type == "LineString" and g.distance(Point(point)) < 1e-8
        ),
        default=0.0,
    )


def measure_coverage(column, config, source=None):
    source = (
        source
        if source is not None
        else Polygon(column.polygon_exterior_mm, column.polygon_holes_mm)
    )
    sections = column.correspondence.cross_sections
    cells = [cell(l, r) for l, r in zip(sections, sections[1:])]
    valid = [c for c in cells if c.is_valid and c.area > 1e-12]
    invalid = len(cells) - len(valid)
    tree = STRtree(valid)
    overlaps = sum(
        1
        for i, c in enumerate(valid)
        for j in tree.query(c)
        if j > i and c.intersection(valid[j]).area > 1e-9
    )
    envelope = unary_union(valid)
    missing = source.difference(envelope)
    overflow = envelope.difference(source)
    intersection = source.intersection(envelope).area
    ratio = min(1.0, intersection / source.area)
    pieces = [g.area for g in getattr(missing, "geoms", [missing]) if g.area > 1e-9]
    mid = [
        ((s.rail_a_mm[0] + s.rail_b_mm[0]) / 2, (s.rail_a_mm[1] + s.rail_b_mm[1]) / 2)
        for s in sections
    ]
    start = gap(source, mid[0], mid[1])
    end = gap(source, mid[-1], mid[-2])
    line = LineString(mid)
    span = total = longitudinal = None
    # A common projection axis is defined only for collinear section midpoints.
    axis = LineString((mid[0], mid[-1]))
    if axis.length > 1e-8 and axis.hausdorff_distance(line) <= 1e-7:
        direction = [(b - a) / axis.length for a, b in zip(mid[0], mid[-1])]
        proj = lambda p: sum(a * b for a, b in zip(p, direction))
        extents = list(map(proj, source.exterior.coords))
        total = max(extents) - min(extents)
        start = max(0.0, proj(mid[0]) - min(extents))
        end = max(0.0, max(extents) - proj(mid[-1]))
        span = axis.length
        longitudinal = min(1.0, span / total)
    warnings = []
    if ratio + 1e-9 < config.minimum_geometric_coverage_ratio:
        warnings.append("envelope area coverage below configured target")
    if (
        longitudinal is not None
        and longitudinal + 1e-9 < config.minimum_geometric_coverage_ratio
    ):
        warnings.append("longitudinal coverage below configured target")
    if max(start, end) > config.geometry_tolerance_mm + 1e-8:
        warnings.append("terminal gap exceeds geometry tolerance")
    status = "incomplete" if warnings else "complete"
    if status == "complete" and missing.area > 1e-8:
        status = "meets_target"
        warnings.append(
            f"{missing.area:.6f} mm² of artwork remains outside the envelope"
        )
    if invalid or overlaps or overflow.area > 1e-8:
        status = "invalid"
    assessment = SatinCoverageAssessment(
        column.column_id,
        status,
        source.area,
        envelope.area,
        intersection,
        missing.area,
        overflow.area,
        ratio,
        config.minimum_geometric_coverage_ratio,
        longitudinal,
        total,
        span,
        start,
        end,
        len(pieces),
        max(pieces, default=0.0),
        invalid,
        overlaps,
        tuple(warnings),
    )
    return assessment, (source, envelope, missing, overflow)


def rail_profile(column, path, config):
    """Measure actual needle-to-needle chords between returns to each rail."""
    sections = list(column.correspondence.cross_sections)
    if config.reverse_path:
        sections.reverse()
    positions = [p.as_tuple() for p in path.needle_positions]
    mids = [
        ((s.rail_a_mm[0] + s.rail_b_mm[0]) / 2, (s.rail_a_mm[1] + s.rail_b_mm[1]) / 2)
        for s in sections
    ]
    rows = []
    for i in range(2, len(positions)):
        left, right = sections[i - 2], sections[i]
        a_side = (i % 2 == 0) == (config.start_side == "rail_a")
        d = math.dist(positions[i - 2], positions[i])
        a, b, c = mids[i - 2 : i + 1]
        dx, dy = c[0] - a[0], c[1] - a[1]
        turn = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])
        center_section = sections[i - 1]
        side_point = center_section.rail_a_mm if a_side else center_section.rail_b_mm
        side = dx * (side_point[1] - b[1]) - dy * (side_point[0] - b[0])
        curve_side = (
            "straight"
            if abs(turn) < 1e-9
            else ("inner" if turn * side > 0 else "outer")
        )
        rows.append(
            dict(
                curve_side=curve_side,
                station_mm=right.station_mm,
                rail="A" if a_side else "B",
                spacing_mm=d,
                deviation_mm=d - config.same_rail_spacing_mm,
                width_mm=right.width_mm,
            )
        )
    return rows


def section_angles(column):
    sections = column.correspondence.cross_sections
    vectors = [
        tuple((b - a) / s.width_mm for a, b in zip(s.rail_a_mm, s.rail_b_mm))
        for s in sections
    ]
    return [
        math.degrees(math.acos(max(-1.0, min(1.0, sum(x * y for x, y in zip(l, r))))))
        for l, r in zip(vectors, vectors[1:])
    ]
