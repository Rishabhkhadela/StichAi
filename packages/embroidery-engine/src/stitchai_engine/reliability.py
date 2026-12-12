"""Bounded raster and geometry diagnostics. Source geometry always remains authoritative."""

import math
from dataclasses import replace

import numpy as np
from PIL import Image, ImageFilter
from shapely import get_num_coordinates
from shapely.geometry import LineString

from .satin_generation import generate_satin_from_centerline


def preprocess(pre):
    im = pre.image
    meta = dict(
        version="alpha-v1",
        method="Original colors retained",
        changed_pixels=0,
        foreground_iou=1.0,
        max_premultiplied_delta=0,
    )
    if im.width * im.height > 2_000_000:
        return pre, meta
    z = np.array(im)
    a = z[:, :, 3]
    solid = a == 255
    edge = (a > 0) & ~solid
    if solid.any() and edge.any():
        rgb = z[:, :, :3]
        ref = rgb[solid][0]
        if np.all(rgb[solid] == ref):
            delta = np.abs(rgb[edge].astype(float) - ref) * a[edge][:, None] / 255
            if delta.max() <= 1.0:
                # Only repair partially transparent pixels adjacent to the same solid pigment.
                adjacent = np.array(
                    Image.fromarray(solid).filter(ImageFilter.MaxFilter(5))
                )
                use = edge & adjacent & (rgb != ref).any(axis=2)
                if use.any():
                    meta.update(
                        method="Single pigment alpha-edge color correction",
                        changed_pixels=int(use.sum()),
                        max_premultiplied_delta=float(delta.max()),
                    )
                    rgb[use] = ref
                    return replace(pre, image=Image.fromarray(z)), meta
    return pre, meta


def parts(g):
    return [g] if g.geom_type == "Polygon" else list(g.geoms)


def topology(g):
    return [len(parts(g)), sum(len(p.interiors) for p in parts(g))]


def simplify(g, tolerance=0.04):
    if not math.isfinite(tolerance) or not 0 <= tolerance <= 0.1:
        raise ValueError("simplification tolerance")
    v = int(get_num_coordinates(g))
    candidate = g.simplify(tolerance, preserve_topology=True) if v <= 4096 else g
    before = topology(g)
    delta = g.symmetric_difference(candidate).area
    displacement = g.boundary.hausdorff_distance(candidate.boundary) if v <= 4096 else 0
    # Only lossless simplifications may replace the geometry used for planning.
    ok = g.equals(candidate) and before == topology(candidate)
    chosen = candidate if ok else g
    return chosen, dict(
        tolerance_mm=tolerance,
        lossless=ok,
        source_vertices=v,
        vertices=int(get_num_coordinates(chosen)),
        candidate_vertices=int(get_num_coordinates(candidate)),
        candidate_symmetric_difference_mm2=delta,
        candidate_boundary_mm=displacement,
        components=before[0],
        holes=before[1],
        component_change=0,
        hole_change=0,
        region_change=0,
        area_change_mm2=0,
        boundary_displacement_mm=0,
        raster_iou=1.0,
    )


def features(g, graph=None, widths=()):
    rect = list(g.minimum_rotated_rectangle.exterior.coords)
    a, b = max(zip(rect, rect[1:]), key=lambda e: math.dist(*e))
    w = math.dist(a, b)
    widths = np.asarray(widths if widths is not None else []).ravel()
    turns = []
    if graph:
        for c in graph.components:
            pts = c.centerline_mm
            for p, q, r in zip(pts, pts[1:], pts[2:]):
                v = complex(*q) - complex(*p)
                u = complex(*r) - complex(*q)
                if v and u:
                    z = u / v
                    turns.append(abs(math.degrees(math.atan2(z.imag, z.real))))
    hull = g.convex_hull
    cc, holes = topology(g)
    return dict(
        schema="geometry-1",
        area_mm2=g.area,
        perimeter_mm=g.length,
        bounds_mm=g.bounds,
        aspect=w * w / g.minimum_rotated_rectangle.area,
        compactness=4 * math.pi * g.area / g.length**2,
        convexity=hull.length / g.length,
        solidity=g.area / hull.area,
        components=cc,
        holes=holes,
        vertices=int(get_num_coordinates(g)),
        orientation_deg=math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 180,
        skeleton_mm=sum(
            math.dist(graph.nodes_mm[i], graph.nodes_mm[j]) for i, j in graph.edges
        )
        if graph
        else None,
        branches=graph.branch_point_count if graph else None,
        endpoints=graph.endpoint_count if graph else None,
        width_min_median_max_mm=np.percentile(widths, [0, 50, 100]).tolist()
        if widths.size
        else None,
        turn_min_median_max_deg=np.percentile(turns, [0, 50, 100]).tolist()
        if turns
        else None,
        narrow=bool(widths.min() < 0.5) if widths.size else None,
    )


def arc_candidate(g, graph, region, color, cfg):
    if (
        not graph
        or graph.endpoint_count != 2
        or graph.branch_point_count
        or graph.cycle_count
        or len(graph.components) != 1
        or g.geom_type != "Polygon"
        or g.interiors
    ):
        return
    pts = np.array(graph.components[0].centerline_mm)
    if len(pts) < 10 or len(pts) > 4096:
        return
    mat = np.column_stack([2 * pts, np.ones(len(pts))])
    x, y, k = np.linalg.lstsq(mat, (pts**2).sum(axis=1), rcond=None)[0]
    r = math.sqrt(max(0, k + x * x + y * y))
    rel = pts - [x, y]
    if (
        r < 1
        or np.max(abs(np.linalg.norm(rel, axis=1) - r)) > cfg.geometry_tolerance_mm
    ):
        return
    angles = np.unwrap(np.arctan2(rel[:, 1], rel[:, 0]))
    if not 0.35 < abs(angles[-1] - angles[0]) < math.pi * 1.5:
        return
    t = np.linspace(angles[0], angles[-1], len(pts))
    curve = np.column_stack([x + r * np.cos(t), y + r * np.sin(t)])
    if (
        not g.covers(LineString(curve))
        or LineString(pts).hausdorff_distance(LineString(curve))
        > cfg.geometry_tolerance_mm
    ):
        return
    return generate_satin_from_centerline(
        curve.tolist(), polygon=g, config=cfg, source_region_id=region, color_id=color
    )


def flat_arch(g, pts, smooth, config):
    """Two disjoint flat bottom caps, each facing an existing skeleton end."""
    from shapely.ops import linemerge

    left, bottom, right, _ = g.bounds
    cut = g.intersection(LineString([(left, bottom), (right, bottom)]))
    if cut.geom_type != "MultiLineString":
        return
    caps = linemerge(cut)
    if caps.geom_type != "MultiLineString" or len(caps.geoms) != 2:
        return
    caps = sorted(
        caps.geoms, key=lambda c: c.centroid.x, reverse=pts[0][0] > pts[-1][0]
    )
    ends = []
    for cap, point, inner in zip(caps, [pts[0], pts[-1]], [pts[3], pts[-4]]):
        x = cap.centroid.x
        if (
            not config.minimum_column_width_mm
            <= cap.length
            <= config.maximum_satin_width_mm
            or abs(x - point[0]) > config.geometry_tolerance_mm
            or not 0
            < point[1] - bottom
            <= min(config.maximum_endpoint_extension_mm, cap.length)
            or inner[1] <= point[1]
        ):
            return
        ends.append([(x, bottom), (x, inner[1])])
    trial = ends[0] + smooth[4:-4] + ends[1][::-1]
    line = LineString(trial)
    if line.is_simple and g.covers(line):
        return trial


def select_satin(base, g, graph, region, color):
    options = [("raster", base)]
    if (
        base.status != "supported"
        and graph
        and graph.endpoint_count == 2
        and not graph.branch_point_count
        and not graph.cycle_count
        and len(graph.components) == 1
        and g.geom_type == "Polygon"
        and not g.interiors
    ):
        pts = graph.components[0].centerline_mm
        if 10 <= len(pts) <= 2048 and base.columns:
            for radius in (3, 7):
                smooth = (
                    [pts[0]]
                    + [
                        tuple(np.mean(pts[max(0, i - radius) : i + radius + 1], axis=0))
                        if radius <= i < len(pts) - radius
                        else pts[i]
                        for i in range(1, len(pts) - 1)
                    ]
                    + [pts[-1]]
                )
                if radius == 3:
                    anchored = flat_arch(g, pts, smooth, base.config)
                    if anchored:
                        options.append(
                            (
                                "flat-cap",
                                generate_satin_from_centerline(
                                    anchored,
                                    polygon=g,
                                    config=base.config,
                                    source_region_id=region,
                                    color_id=color,
                                ),
                            )
                        )
                curve = LineString(smooth)
                if (
                    curve.is_simple
                    and g.covers(curve)
                    and curve.hausdorff_distance(LineString(pts))
                    <= base.config.geometry_tolerance_mm
                ):
                    other = generate_satin_from_centerline(
                        smooth,
                        polygon=g,
                        config=base.config,
                        source_region_id=region,
                        color_id=color,
                    )
                    options.append((f"window-{radius}", other))
        arc = arc_candidate(g, graph, region, color, base.config)
        if arc:
            options.append(("circle-fit", arc))
    records = []
    for label, result in options:
        records.append(
            dict(
                candidate=label,
                status=result.status,
                eligible=result.status == "supported" and result.validation.passed,
                coverage=result.coverage_assessments[0].geometric_area_coverage_ratio
                if result.coverage_assessments
                else None,
                uncovered_mm2=result.coverage_assessments[0].uncovered_polygon_area_mm2
                if result.coverage_assessments
                else None,
                terminal_gaps_mm=[
                    result.coverage_assessments[0].start_uncovered_distance_mm,
                    result.coverage_assessments[0].end_uncovered_distance_mm,
                ]
                if result.coverage_assessments
                else None,
                errors=list(result.validation.errors),
                warnings=[w.message for w in result.warnings][:5],
                invalid_segments=result.validation.out_of_region_stitch_count,
                crossings=result.validation.stitch_crossing_count,
            )
        )
    eligible = [i for i, r in enumerate(records) if r["eligible"]]
    i = max(eligible, key=lambda i: records[i]["coverage"] or 0, default=0)
    for j, item in enumerate(records):
        item["selected"] = j == i and item["eligible"]
    return options[i][1], records
