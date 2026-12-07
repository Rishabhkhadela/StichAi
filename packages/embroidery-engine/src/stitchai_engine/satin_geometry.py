"""Rail construction and deterministic cross-section correspondence."""
from __future__ import annotations

import math
from dataclasses import replace
from .satin_coverage import cell
from .satin_models import SatinEndpointExtension
from typing import Iterable

from shapely.geometry import GeometryCollection, LineString, MultiLineString, MultiPoint, Point, Polygon
from shapely.ops import unary_union

from .path_geometry import cumulative_lengths, interpolate_at, path_length
from .satin_centerline import tangents_and_normals
from .satin_models import RailCorrespondence, SatinCrossSection, SatinRail, SatinStitchConfig


class UnsupportedSatinGeometry(ValueError):
    """Raised when the source cannot be paired without guessing."""


def polygon_from_components(components) -> Polygon:
    polygons = []
    for component in components:
        polygon = Polygon(component.exterior_mm, component.interior_rings_mm)
        if not polygon.is_valid or polygon.is_empty:
            raise UnsupportedSatinGeometry("source polygon is invalid or empty")
        polygons.append(polygon)
    if not polygons:
        raise UnsupportedSatinGeometry("source region has no polygon components")
    return polygons[0] if len(polygons) == 1 else unary_union(polygons)


def _as_points(values: Iterable[Iterable[float]]) -> tuple[tuple[float, float], ...]:
    try:
        coords = tuple(tuple(p) for p in values)
        if any(len(p) != 2 or any(isinstance(v, bool) for v in p) for p in coords):
            raise ValueError("expected coordinate pairs")
        points = tuple((float(x), float(y)) for x,y in coords)
    except (TypeError,ValueError,OverflowError) as exc:
        raise UnsupportedSatinGeometry("invalid numeric coordinates") from exc
    if len(points) < 2 or any(not all(math.isfinite(v) for v in p) for p in points):
        raise UnsupportedSatinGeometry("rails need at least two finite points")
    cleaned = tuple(p for i, p in enumerate(points) if i == 0 or p != points[i - 1])
    if len(cleaned) < 2 or path_length(cleaned) <= 1e-12:
        raise UnsupportedSatinGeometry("rail has zero length")
    return cleaned


def make_rail(points, *, rail_id: str, source: str, source_region_id=None) -> SatinRail:
    return SatinRail(rail_id, _as_points(points), source, source_region_id)


def rail_length(points) -> float:
    return path_length(points)


def _orient_rails(a, b):
    direct = math.dist(a[0], b[0]) + math.dist(a[-1], b[-1])
    reverse = math.dist(a[0], b[-1]) + math.dist(a[-1], b[0])
    return a, (tuple(reversed(b)) if reverse < direct else b)


def _interpolate_at_fraction(points, fraction):
    return interpolate_at(points, cumulative_lengths(points)[-1] * fraction)


def _correspondence_id(rail_a, rail_b, strategy):
    import hashlib, json
    value = {"a": rail_a.points_mm, "b": rail_b.points_mm, "strategy": strategy}
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return "correspondence-" + hashlib.sha256(raw.encode()).hexdigest()[:16]


def _rail_crossing(rail_a, rail_b) -> bool:
    a, b = LineString(rail_a.points_mm), LineString(rail_b.points_mm)
    hit = a.intersection(b)
    if hit.is_empty:
        return False
    if a.crosses(b) or b.crosses(a) or hit.length > 1e-8:
        return True
    points = _collect_intersection_points(hit)
    allowed = ((rail_a.points_mm[0], rail_b.points_mm[0]),
               (rail_a.points_mm[-1], rail_b.points_mm[-1]))
    return any(not any(math.dist(p, q) <= 1e-7 and math.dist(p, r) <= 1e-7 for q, r in allowed) for p in points)


def _build_sections(rail_a, rail_b, stations, fractions, normals=None):
    sections = []
    for index, (station, fraction) in enumerate(zip(stations, fractions)):
        pa = _interpolate_at_fraction(rail_a.points_mm, fraction)
        pb = _interpolate_at_fraction(rail_b.points_mm, fraction)
        width = math.dist(pa, pb)
        if width <= 1e-9:
            raise UnsupportedSatinGeometry(f"degenerate rail cross-section at station {station:.6f} mm")
        sections.append(SatinCrossSection(index, float(station), pa, pb, width,
                                          None if normals is None else normals[index]))
    return tuple(sections)


def explicit_rail_correspondence(rail_a: SatinRail, rail_b: SatinRail, config: SatinStitchConfig) -> RailCorrespondence:
    if rail_a.source_region_id and rail_b.source_region_id and rail_a.source_region_id != rail_b.source_region_id:
        raise UnsupportedSatinGeometry("explicit rails reference different source regions")
    a, b = _orient_rails(rail_a.points_mm, rail_b.points_mm)
    a = make_rail(a, rail_id=rail_a.rail_id, source="explicit", source_region_id=rail_a.source_region_id)
    b = make_rail(b, rail_id=rail_b.rail_id, source="explicit", source_region_id=rail_b.source_region_id)
    if len(a.points_mm) + len(b.points_mm) > config.max_vertices:
        raise UnsupportedSatinGeometry("explicit rails exceed vertex limit")
    # A monotonic normalized arc-length map supports unequal lengths and vertex counts.
    dense_count = max(64, min(10_000, 4 * max(len(a.points_mm), len(b.points_mm))))
    fractions = tuple(i / dense_count for i in range(dense_count + 1))
    mids = tuple(((p[0] + q[0]) / 2.0, (p[1] + q[1]) / 2.0)
                 for p, q in ((_interpolate_at_fraction(a.points_mm, t), _interpolate_at_fraction(b.points_mm, t)) for t in fractions))
    if any(math.dist(p, q) <= 1e-9 for p, q in zip(mids, mids[1:])):
        raise UnsupportedSatinGeometry("rail correspondence midpoint path is degenerate or reverses")
    mid_cumulative = cumulative_lengths(mids); center_length = mid_cumulative[-1]
    count = max(1,
        int(math.ceil(center_length / config.alternating_progression_mm - 1e-12)),
        int(math.ceil(2.0 * max(rail_length(a.points_mm), rail_length(b.points_mm)) / config.same_rail_spacing_mm - 1e-12)),
    )
    if count + 1 > config.max_cross_sections or count > config.max_stitches:
        raise UnsupportedSatinGeometry("rail correspondence exceeds configured stitch/cross-section limits")
    # Map equal arc-length stations on the midpoint path back to each rail's normalized parameter.
    stations = []; paired_fractions = []
    for i in range(count + 1):
        d = center_length * i / count
        j = min(len(mids) - 2, max(0, next((k for k in range(len(mid_cumulative) - 1) if mid_cumulative[k + 1] >= d), len(mids) - 2)))
        span = mid_cumulative[j + 1] - mid_cumulative[j]
        local = 0.0 if span <= 1e-12 else (d - mid_cumulative[j]) / span
        fraction = fractions[j] + (fractions[j + 1] - fractions[j]) * local
        stations.append(d); paired_fractions.append(fraction)
    sections = _build_sections(a, b, stations, paired_fractions)
    crossing = _rail_crossing(a, b)
    if crossing:
        raise UnsupportedSatinGeometry("opposing explicit rails cross or touch")
    return RailCorrespondence(_correspondence_id(a, b, "normalized_arc_length"), a, b,
                              sections, "normalized_arc_length", True, crossing)


def _collect_intersection_points(geometry):
    points = []
    if geometry.is_empty:
        return points
    if geometry.geom_type == "Point":
        points.append((float(geometry.x), float(geometry.y)))
    elif geometry.geom_type == "LineString":
        coords = tuple(geometry.coords)
        if coords:
            points.extend((float(p[0]), float(p[1])) for p in (coords[0], coords[-1]))
    elif geometry.geom_type in ("MultiPoint", "GeometryCollection", "MultiLineString"):
        for part in geometry.geoms:
            points.extend(_collect_intersection_points(part))
    return points


def _automatic_cross_section(polygon, center, tangent, station, index, extent):
    tx, ty = tangent; nx, ny = -ty, tx
    a = (center[0] - nx * extent, center[1] - ny * extent)
    b = (center[0] + nx * extent, center[1] + ny * extent)
    line = LineString((a, b))
    clipped = polygon.intersection(line)
    intervals = []
    def collect_lines(geometry):
        if geometry.is_empty:
            return
        if geometry.geom_type == "LineString":
            if geometry.length > 1e-8:
                intervals.append(geometry)
        elif hasattr(geometry, "geoms"):
            for part in geometry.geoms:
                collect_lines(part)
    collect_lines(clipped)
    center_point = Point(center)
    containing = [segment for segment in intervals if segment.distance(center_point) <= 1e-7]
    if len(containing) != 1:
        raise UnsupportedSatinGeometry(f"ambiguous automatic cross-section at {station:.4f} mm: {len(containing)} polygon intervals contain the centerline")
    # When a concavity creates other intervals, retain only the unique interval containing
    # the validated centerline. This is a geometric criterion, not nearest-point pairing.
    coords = tuple(containing[0].coords)
    unique = [(float(coords[0][0]), float(coords[0][1])), (float(coords[-1][0]), float(coords[-1][1]))]
    unique.sort(key=lambda p: (p[0] - center[0]) * nx + (p[1] - center[1]) * ny)
    signed = [(p[0] - center[0]) * nx + (p[1] - center[1]) * ny for p in unique]
    if signed[0] >= 0 or signed[1] <= 0:
        raise UnsupportedSatinGeometry(f"centerline is not bracketed by the two boundaries at {station:.4f} mm")
    chord = LineString(unique)
    if not polygon.buffer(1e-8).covers(chord) or chord.distance(Point(center)) > 1e-7:
        raise UnsupportedSatinGeometry(f"cross-section exits the intended polygon at {station:.4f} mm")
    return SatinCrossSection(index, float(station), unique[0], unique[1], chord.length, (nx, ny))


def extend_endpoints(centerline, polygon, config):
    points = _as_points(centerline)
    if len(points)>config.max_vertices or points[0]==points[-1]:
        raise UnsupportedSatinGeometry("open centerline exceeds vertex limit or forms a loop")
    line = LineString(points)
    if polygon.geom_type != "Polygon" or polygon.interiors or not polygon.buffer(1e-9).covers(line) or not line.is_simple:
        raise UnsupportedSatinGeometry("extension requires one contained open centerline in a simple hole-free polygon")
    extended = list(points)
    decisions = []
    for side, ordered in (("start", points), ("end", points[::-1])):
        local = LineString(ordered)
        tip = ordered[0]
        window = min(config.normal_estimation_window_mm, local.length / 3)
        inner = local.interpolate(window)
        dx, dy = tip[0]-inner.x, tip[1]-inner.y
        norm = math.hypot(dx, dy)
        accepted = tip
        reason = "unstable terminal tangent"
        if norm >= 0.9 * window:
            reach = config.maximum_endpoint_extension_mm
            ray = LineString((tip, (tip[0]+reach*dx/norm, tip[1]+reach*dy/norm)))
            hits = _collect_intersection_points(ray.intersection(polygon.boundary))
            reason = "no end boundary within extension limit"
            if hits:
                hit = min(hits, key=lambda p: math.dist(tip, p))
                distance = math.dist(tip, hit)
                reason = "already at boundary"
                if distance > 1e-8:
                    segment = LineString((tip, hit))
                    reason = "ambiguous terminal extension"
                    if polygon.buffer(1e-9).covers(segment) and segment.intersection(line).length < 1e-8:
                        accepted = hit
                        extended.insert(0 if side == "start" else len(extended), hit)
                        reason = "first exterior boundary along terminal tangent"
        decisions.append(SatinEndpointExtension(side,tip,accepted,math.dist(tip,accepted),accepted!=tip,reason))
    if not LineString(extended).is_simple:
        raise UnsupportedSatinGeometry("extended centerline self-intersects")
    return tuple(extended), tuple(decisions)


def inset_section(section, distance):
    nx,ny = section.normal_xy
    a,b = section.rail_a_mm,section.rail_b_mm
    return replace(section, rail_a_mm=(a[0]+distance*nx,a[1]+distance*ny),
                   rail_b_mm=(b[0]-distance*nx,b[1]-distance*ny),width_mm=section.width_mm-2*distance)


def contain_cells(sections, polygon, config):
    # For a simple convex cell, moving either chord endpoint inward shrinks the cell.
    # Pick the smallest common inset that contains each edge pair, then revalidate.
    inset = [0.] * len(sections)
    guard = polygon.buffer(1e-9)
    for i,(l,r) in enumerate(zip(sections,sections[1:])):
        shape = cell(l,r)
        if not shape.is_valid or guard.covers(shape):
            continue
        hi = min(config.geometry_tolerance_mm, (min(l.width_mm,r.width_mm)-config.minimum_column_width_mm)/2)
        if hi <= 0 or not guard.covers(cell(inset_section(l,hi),inset_section(r,hi))):
            continue
        lo = 0.
        for _ in range(18):
            m = (lo+hi)/2
            if guard.covers(cell(inset_section(l,m),inset_section(r,m))):
                hi = m
            else:
                lo = m
        inset[i] = max(inset[i],hi)
        inset[i+1] = max(inset[i+1],hi)
    # Taper boundary clearance across adjacent stations to avoid abrupt rail jumps.
    for indices, step in ((range(1,len(inset)), -1), (range(len(inset)-2,-1,-1), 1)):
        for i in indices:
            j = i+step
            limit = max(0., (sections[i].width_mm-config.minimum_column_width_mm)/2)
            spacing = abs(sections[i].station_mm-sections[j].station_mm)
            inset[i] = max(inset[i], min(limit, inset[j] - 0.5*spacing))
    return [inset_section(s,d) if d else s for s,d in zip(sections,inset)]


def automatic_rail_correspondence(centerline, polygon, config: SatinStitchConfig,
                                 *, source_region_id: str | None = None) -> tuple[RailCorrespondence, tuple[tuple[float, float], ...]]:
    if polygon.geom_type != "Polygon" or len(polygon.interiors):
        raise UnsupportedSatinGeometry("automatic rails require one simple polygon without holes")
    points = _as_points(centerline)
    line = LineString(points)
    if not polygon.buffer(1e-8).covers(line):
        raise UnsupportedSatinGeometry("centerline leaves the intended polygon")
    length = line.length
    if length <= 1e-9:
        raise UnsupportedSatinGeometry("centerline has zero length")
    count = max(1, int(math.ceil(length / config.alternating_progression_mm - 1e-12)))
    if count + 1 > config.max_cross_sections or count > config.max_stitches:
        raise UnsupportedSatinGeometry("automatic rails exceed configured stitch/cross-section limits")
    sections = []
    extent = math.hypot(polygon.bounds[2] - polygon.bounds[0], polygon.bounds[3] - polygon.bounds[1]) * 2 + 1.0
    def sections_at(intervals, stations=None):
        result = []; failures = []
        tangent_span = min(config.normal_estimation_window_mm, length / 10.0)
        if stations is None:
            stations = [length * i / intervals for i in range(intervals + 1)]
        for i,station in enumerate(stations):
            d0, d1 = max(0.0, station - tangent_span), min(length, station + tangent_span)
            p0, p1 = line.interpolate(d0), line.interpolate(d1)
            dx, dy = p1.x - p0.x, p1.y - p0.y; norm = math.hypot(dx, dy)
            if norm <= 1e-10:
                raise UnsupportedSatinGeometry(f"ambiguous centerline tangent at {station:.4f} mm")
            try:
                result.append(_automatic_cross_section(polygon, (line.interpolate(station).x, line.interpolate(station).y),
                                                        (dx / norm, dy / norm), station, i, extent))
                failures.append(None)
            except UnsupportedSatinGeometry as exc:
                result.append(None); failures.append(str(exc))
        for edge in (range(len(result)), reversed(range(len(result)))):
            for i in edge:
                if result[i] and result[i].width_mm >= config.minimum_column_width_mm:
                    break
                result[i] = None
        valid = [i for i, section in enumerate(result) if section is not None]
        if len(valid) < 2:
            raise UnsupportedSatinGeometry("automatic rails have fewer than two valid cross-sections")
        first, last = valid[0], valid[-1]
        if any(result[i] is None for i in range(first, last + 1)):
            bad = next(i for i in range(first, last + 1) if result[i] is None)
            raise UnsupportedSatinGeometry(f"ambiguous internal cross-section at {length * bad / intervals:.4f} mm: {failures[bad]}")
        selected = [result[i] for i in range(first, last + 1)]
        selected = [SatinCrossSection(j, s.station_mm, s.rail_a_mm, s.rail_b_mm, s.width_mm, s.normal_xy)
                    for j, s in enumerate(selected)]
        oriented = []
        for section in selected:
            if oriented:
                old = oriented[-1]; oa = (old.rail_b_mm[0] - old.rail_a_mm[0], old.rail_b_mm[1] - old.rail_a_mm[1])
                na = (section.rail_b_mm[0] - section.rail_a_mm[0], section.rail_b_mm[1] - section.rail_a_mm[1])
                if oa[0] * na[0] + oa[1] * na[1] < 0:
                    normal = None if section.normal_xy is None else (-section.normal_xy[0], -section.normal_xy[1])
                    section = SatinCrossSection(section.index, section.station_mm, section.rail_b_mm,
                                                section.rail_a_mm, section.width_mm, normal)
            oriented.append(section)
        limit = config.same_rail_spacing_mm + config.geometry_tolerance_mm
        while len(oriented) >= 2 and max(math.dist(oriented[0].rail_a_mm, oriented[1].rail_a_mm),
                                         math.dist(oriented[0].rail_b_mm, oriented[1].rail_b_mm)) > limit:
            oriented.pop(0)
        while len(oriented) >= 2 and max(math.dist(oriented[-2].rail_a_mm, oriented[-1].rail_a_mm),
                                         math.dist(oriented[-2].rail_b_mm, oriented[-1].rail_b_mm)) > limit:
            oriented.pop()
        for left, right in zip(oriented, oriented[1:]):
            if max(math.dist(left.rail_a_mm, right.rail_a_mm), math.dist(left.rail_b_mm, right.rail_b_mm)) > limit:
                raise UnsupportedSatinGeometry(f"rail correspondence has an internal discontinuity near {right.station_mm:.4f} mm")
        if len(oriented) < 2:
            raise UnsupportedSatinGeometry("endpoint adjustment leaves fewer than two continuous cross-sections")
        return oriented, oriented[0].station_mm, length - oriented[-1].station_mm
    sections, trim_start, trim_end = sections_at(count)
    rail_a_length = path_length(tuple(s.rail_a_mm for s in sections))
    rail_b_length = path_length(tuple(s.rail_b_mm for s in sections))
    adaptive_count = max(count, int(math.ceil(2.0 * max(rail_a_length, rail_b_length) / config.same_rail_spacing_mm - 1e-12)))
    if adaptive_count + 1 > config.max_cross_sections or adaptive_count > config.max_stitches:
        raise UnsupportedSatinGeometry("adaptive automatic rails exceed configured complexity limits")
    if adaptive_count != count:
        sections, trim_start, trim_end = sections_at(adaptive_count)
    # Refine only abrupt rotations or excessive same-side travel. Near a pixel
    # step, subdivision may cease to help. The independent validator decides.
    for _ in range(3):
        extra = []
        for l, r in zip(sections, sections[1:]):
            dot = sum(x*y for x,y in zip(l.normal_xy, r.normal_xy))
            travel = max(math.dist(l.rail_a_mm,r.rail_a_mm), math.dist(l.rail_b_mm,r.rail_b_mm))
            if (dot < math.cos(math.radians(config.maximum_cross_section_angle_deg)) or
                    travel > (config.same_rail_spacing_mm + config.geometry_tolerance_mm)/2):
                if min(math.dist(l.rail_a_mm,r.rail_a_mm), math.dist(l.rail_b_mm,r.rail_b_mm)) > config.same_rail_spacing_mm/3:
                    extra.append((l.station_mm+r.station_mm)/2)
        if not extra:
            break
        stations = sorted([s.station_mm for s in sections]+extra)
        if len(stations) > min(config.max_cross_sections, config.max_stitches+1):
            raise UnsupportedSatinGeometry("local curvature refinement exceeds complexity limit")
        sections,trim_start,trim_end = sections_at(len(stations)-1,stations)
    sections = contain_cells(sections, polygon, config)
    a_points = tuple(s.rail_a_mm for s in sections); b_points = tuple(s.rail_b_mm for s in sections)
    if any(math.dist(p, q) <= 1e-9 for p, q in zip(a_points, a_points[1:])) or any(math.dist(p, q) <= 1e-9 for p, q in zip(b_points, b_points[1:])):
        raise UnsupportedSatinGeometry("automatic rails are not monotonic along the centerline")
    a = make_rail(a_points, rail_id="rail-automatic-a", source="automatic", source_region_id=source_region_id)
    b = make_rail(b_points, rail_id="rail-automatic-b", source="automatic", source_region_id=source_region_id)
    crossing = _rail_crossing(a, b)
    if crossing:
        raise UnsupportedSatinGeometry("automatic opposing rails cross")
    trim_warnings = []
    if trim_start > 1e-9:
        trim_warnings.append(f"automatic start endpoint adjusted inward by {trim_start:.4f} mm to meet terminal bracketing, minimum width and rail continuity constraints")
    if trim_end > 1e-9:
        trim_warnings.append(f"automatic end endpoint adjusted inward by {trim_end:.4f} mm to meet terminal bracketing, minimum width and rail continuity constraints")
    correspondence = RailCorrespondence(_correspondence_id(a, b, "centerline_normal"), a, b,
                                        tuple(sections), "centerline_normal", True, False, tuple(trim_warnings))
    start, end = trim_start, length - trim_end
    trimmed = [line.interpolate(start)]
    for point in points[1:-1]:
        station = line.project(Point(point))
        if start + 1e-9 < station < end - 1e-9:
            trimmed.append(Point(point))
    trimmed.append(line.interpolate(end))
    final_points = tuple((float(p.x), float(p.y)) for p in trimmed)
    return correspondence, final_points
