"""Deterministic, component-local tatami planning in a rotated millimeter frame."""

import math
import statistics
import time

from shapely import affinity, get_num_coordinates
from shapely.geometry import LineString

from .path_geometry import stable_path_id
from .stitch_models import StitchCommand, StitchPath, StitchPathStatistics, StitchPoint
from .tatami_models import FillPath, RowInterval, TatamiFillConfig, TatamiFillResult


class Limit(ValueError):
    pass


def components(geometry):
    if geometry.geom_type == "Polygon":
        return [geometry]
    if geometry.geom_type in ("MultiPolygon", "GeometryCollection"):
        return [p for part in geometry.geoms for p in components(part)]
    return []


def lines(geometry):
    if geometry.geom_type == "LineString" and geometry.length > 1e-10:
        yield geometry
    elif hasattr(geometry, "geoms"):
        for part in geometry.geoms:
            yield from lines(part)


def rotate(x, y, angle):
    if angle == 90:
        return (-y, x)
    if angle == -90:
        return (y, -x)
    t = math.radians(angle)
    return (x * math.cos(t) - y * math.sin(t), x * math.sin(t) + y * math.cos(t))


def feasible(length, cfg):
    return max(1, math.ceil((length - 1e-10) / cfg.maximum_length)) <= math.floor(
        (length + 1e-10) / cfg.minimum_length
    )


def scan(polys, angle, cfg, *, phase=None):
    intervals = []
    rows = 0
    movements = 0
    for component, polygon in enumerate(polys):
        rotated = affinity.rotate(polygon, -angle, origin=(0, 0))
        x, y, X, Y = rotated.bounds
        if (Y - y) / cfg.row_spacing > cfg.max_rows - rows + 1e-9:
            raise Limit("scanline limit")
        n = max(1, math.ceil((Y - y) / cfg.row_spacing - 1e-10))
        first = (y + Y - (n - 1) * cfg.row_spacing) / 2
        if phase is not None:
            from .lanes import stations

            first, n = stations(y, Y, phase, cfg)
        if rows + n > cfg.max_rows:
            raise Limit("scanline limit")
        rows += n
        for row in range(n):
            level = first + row * cfg.row_spacing
            if type(phase) is int:
                level = round(level * 10) / 10
            cut = rotated.intersection(LineString(((x - 1, level), (X + 1, level))))
            spans = sorted((s.bounds[0], s.bounds[2]) for s in lines(cut))
            # GEOS may split one continuous interval at a collinear boundary vertex.
            merged = []
            for lo, hi in spans:
                if merged and lo <= merged[-1][1]:
                    merged[-1] = (merged[-1][0], max(merged[-1][1], hi))
                else:
                    merged.append((lo, hi))
            if len(intervals) + len(merged) > cfg.max_intervals:
                raise Limit("row interval limit")
            for index, (lo, hi) in enumerate(merged):
                ok = feasible(hi - lo, cfg)
                if ok:
                    movements += max(
                        1, math.ceil((hi - lo - 1e-10) / cfg.maximum_length)
                    )
                if movements > cfg.max_stitches:
                    raise Limit("stitch limit")
                intervals.append(
                    RowInterval(
                        component,
                        row,
                        index,
                        level,
                        lo,
                        hi,
                        ok,
                        "" if ok else "interval cannot meet stitch lengths",
                    )
                )
    short = sum(not s.filled for s in intervals)
    return intervals, dict(
        angle=angle,
        rows=rows,
        intervals=len(intervals),
        short=short,
        minimum_movements=movements,
        score=(
            short,
            len(intervals) - len({(s.component, s.row) for s in intervals}),
            len(intervals),
            movements,
            angle,
        ),
    )


def subdivide(s, cfg, budget):
    length = s.hi - s.lo
    low = max(1, math.ceil((length - 1e-10) / cfg.maximum_length))
    high = math.floor((length + 1e-10) / cfg.minimum_length)
    phase = (s.row % cfg.stagger_cycle) / cfg.stagger_cycle
    n = max(low, min(high, round(length / cfg.target_length)))
    if phase and n + 1 <= high and length / (n + 1) >= cfg.minimum_length:
        n += 1
    if n > budget:
        raise Limit("stitch limit")
    step = length / n
    # A shifted interior lattice with fixed endpoints. Only the first and last
    # movements change length. Clamp displacement to both length constraints.
    delta = min(
        phase * cfg.target_length, step - cfg.minimum_length, cfg.maximum_length - step
    )
    return [s.lo] + [s.lo + j * step + max(0.0, delta) for j in range(1, n)] + [s.hi]


def make_path(coords, tags, comp, region, color):
    pts = tuple(StitchPoint(*p) for p in coords)
    commands = tuple(StitchCommand("STITCH", p, region, color) for p in pts[1:])
    lengths = list(map(math.dist, coords, coords[1:]))
    stats = StitchPathStatistics(
        len(pts),
        len(commands),
        sum(lengths),
        min(lengths),
        max(lengths),
        statistics.mean(lengths),
        statistics.median(lengths),
        (("tatami", len(commands)),),
        0,
        0,
        0,
        0,
        False,
        pts[0],
        pts[-1],
    )
    provenance = f"tatami:component={comp}"
    ident = stable_path_id(
        coords,
        closed=False,
        source_region_id=region,
        color_id=color,
        provenance=provenance,
    )
    return FillPath(
        StitchPath(
            ident,
            "tatami",
            region,
            color,
            provenance,
            tuple(coords),
            False,
            pts,
            commands,
            stats,
        ),
        comp,
        tuple(tags),
    )


def route(intervals, polys, angle, cfg, region, color):
    order = sorted(
        enumerate(intervals),
        key=lambda z: (
            z[1].component,
            z[1].row,
            -z[1].index if z[1].row % 2 else z[1].index,
        ),
        reverse=cfg.reverse,
    )
    paths = []
    coords = []
    tags = []
    previous = None
    total = 0
    # A connector is optional. Split the path if exact containment fails.
    for index, s in order:
        if not s.filled:
            continue
        xs = subdivide(s, cfg, cfg.max_stitches - total)
        if bool(s.row % 2) != cfg.reverse:
            xs.reverse()
        points = [rotate(x, s.y, angle) for x in xs]
        connector = False
        if (
            previous
            and previous.component == s.component
            and abs(previous.row - s.row) == 1
        ):
            leg = LineString((coords[-1], points[0]))
            connector = (
                cfg.minimum_length - 1e-9 <= leg.length <= cfg.maximum_length + 1e-9
                and polys[s.component].covers(leg)
            )
        if coords and not connector:
            paths.append(make_path(coords, tags, previous.component, region, color))
            coords = []
            tags = []
        total += len(points) - 1 + int(connector)
        if total > cfg.max_stitches:
            raise Limit("stitch limit with local connectors")
        if connector:
            tags.append(-1)
        coords.extend(points)
        tags.extend([index] * (len(points) - 1))
        previous = s
    if coords:
        paths.append(make_path(coords, tags, previous.component, region, color))
    return tuple(paths)


def generate_tatami(
    geometry,
    config=None,
    *,
    source_region_id="region-tatami",
    color_id="color-fill",
    fragmented=False,
    timings=None,
    phase=None,
):
    from .tatami_validation import assess

    cfg = config or TatamiFillConfig()
    start = time.perf_counter()
    if not source_region_id.startswith("region-") or not color_id.startswith("color-"):
        raise ValueError("invalid source region or color identifier")
    info = {"fragmentation_advisory": bool(fragmented)}
    candidates = []

    def reject(reason):
        return TatamiFillResult(
            source_region_id,
            color_id,
            cfg,
            "unsupported",
            None,
            tuple(candidates),
            info,
            (),
            (),
            {},
            dict(
                passed=False,
                errors=[reason],
                warnings=[],
                issues=[
                    dict(code="unsupported_geometry", severity="error", message=reason)
                ],
            ),
            dict(
                path_count=0,
                movements=0,
                source_region_count=1,
                unsupported_region_count=1,
                review_region_count=0,
                supported_region_count=0,
                connectors=0,
                rows=0,
                positions=0,
            ),
        )

    if (
        geometry is None
        or geometry.is_empty
        or get_num_coordinates(geometry) > cfg.max_vertices
    ):
        return reject("empty source or vertex limit")
    if not geometry.is_valid or not math.isfinite(geometry.area) or geometry.area <= 0:
        return reject("invalid or degenerate polygon")
    polys = components(geometry)

    def polygonal(g):
        return (
            g.is_empty
            or g.geom_type in ("Polygon", "MultiPolygon")
            or (
                g.geom_type == "GeometryCollection"
                and all(polygonal(part) for part in g.geoms)
            )
        )

    if not polygonal(geometry):
        return reject("mixed collection contains non-polygon artwork")
    if not polys or sum(p.area for p in polys) - geometry.area > 1e-8:
        return reject("invalid polygon components")
    from shapely.ops import unary_union

    if len(polys) > 1 and (sum(p.area for p in polys) - unary_union(polys).area > 1e-8):
        return reject("overlapping polygon components")
    x, y, X, Y = geometry.bounds
    widths = []
    for p in polys:
        ring = list(p.minimum_rotated_rectangle.exterior.coords)
        widths.append(min(math.dist(a, b) for a, b in zip(ring, ring[1:])))
    info.update(
        area_mm2=geometry.area,
        bounds_mm=geometry.bounds,
        width_mm=X - x,
        height_mm=Y - y,
        aspect_ratio=max(X - x, Y - y) / min(X - x, Y - y),
        component_count=len(polys),
        hole_count=sum(len(p.interiors) for p in polys),
        vertices=int(get_num_coordinates(geometry)),
        oriented_component_widths_mm=widths,
        approximate_mean_width_mm=[2 * p.area / p.length for p in polys],
    )
    if all(
        w < cfg.row_spacing - 1e-9 or p.area < cfg.minimum_length * cfg.row_spacing
        for p, w in zip(polys, widths)
    ):
        return reject("all components below usable fill width or area")
    necks = [
        i
        for i, p in enumerate(polys)
        if len(components(p.buffer(-cfg.row_spacing / 2))) > 1
    ]
    info["narrow_corridor_components"] = necks
    if timings is not None:
        timings["suitability_seconds"] = time.perf_counter() - start
    start = time.perf_counter()
    best = None
    for angle in [cfg.angle % 180] if cfg.angle is not None else range(0, 180, 15):
        try:
            spans, metrics = scan(polys, angle, cfg, phase=phase)
        except Limit as exc:
            candidates.append(dict(angle=angle, reason=str(exc)))
            continue
        candidates.append(metrics)
        if best is None or metrics["score"] < best[0]:
            best = (metrics["score"], angle, spans)
    if best is None:
        return reject("all candidate angles exceed complexity limits")
    if timings is not None:
        timings["angle_and_clipping_seconds"] = time.perf_counter() - start
    start = time.perf_counter()
    _, angle, spans = best
    try:
        if phase is None:
            paths = route(spans, polys, angle, cfg, source_region_id, color_id)
        else:
            from .lanes import fit, lines_for_grid

            raw_spans = spans
            if any(not s.filled for s in raw_spans):
                raise Limit("short interval")
            if type(phase) is int:
                spans = fit(raw_spans, polys, angle, cfg)
            paths = lines_for_grid(spans, angle, cfg, source_region_id, color_id)
    except Limit as exc:
        return reject(str(exc))
    if timings is not None:
        timings["routing_seconds"] = time.perf_counter() - start
    start = time.perf_counter()
    coverage, validation, stats = assess(
        polys, paths, spans, cfg, angle, source_region_id, color_id, phase=phase
    )
    if phase is not None:
        coverage.update(
            grid_phase=phase if type(phase) is int else None,
            native_offset_mm=getattr(phase, "mm", None),
            unclipped=[(s.lo, s.hi) for s in raw_spans],
        )
    if timings is not None:
        timings["validation_and_coverage_seconds"] = time.perf_counter() - start
    if necks:
        validation["warnings"].append(
            "sub-row-width corridor separates usable fill areas"
        )
    if any(w < cfg.row_spacing - 1e-9 for w in widths):
        validation["warnings"].append("component narrower than one row spacing")
    if fragmented:
        validation["warnings"].append("source region has fragmentation advisory")
    status = (
        "supported" if validation["passed"] and not validation["warnings"] else "review"
    )
    validation["issues"] = [
        dict(
            severity=severity,
            code=message.split(":")[0].replace(" ", "_"),
            message=message,
        )
        for severity, key in [("error", "errors"), ("warning", "warnings")]
        for message in validation[key]
    ]
    stats.update(
        source_region_count=1,
        supported_region_count=int(status == "supported"),
        review_region_count=int(status == "review"),
        unsupported_region_count=0,
    )
    return TatamiFillResult(
        source_region_id,
        color_id,
        cfg,
        status,
        angle,
        tuple(candidates),
        info,
        tuple(spans),
        paths,
        coverage,
        validation,
        stats,
    )
