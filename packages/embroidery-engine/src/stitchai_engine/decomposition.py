"""Exact partitions and bounded grid-aligned columns for orthogonal raster contours."""

from math import ceil, dist, floor

from shapely import get_num_coordinates, union_all
from shapely.geometry import LineString, box

from .satin_generation import _result
from .satin_models import (
    RailCorrespondence,
    SatinColumn,
    SatinCrossSection,
    SatinRail,
    stable_satin_id,
)


def partition(g, region, color, maximum=48):
    evidence = dict(
        version="slabs-1", source=region, color=color, verified=False, cells=[]
    )
    if (
        g.geom_type != "Polygon"
        or not g.is_valid
        or g.is_empty
        or get_num_coordinates(g) > 512
    ):
        return dict(evidence, reason="complex or disconnected")
    pts = [p for ring in [g.exterior, *g.interiors] for p in ring.coords]
    candidates = []
    min_x, b, r, t = g.bounds
    for axis in [1, 0]:
        steps = sorted({p[axis] for p in pts})
        if len(steps) > maximum + 1:
            continue
        pieces = []
        for x, y in zip(steps, steps[1:]):
            cut = g.intersection(box(min_x, x, r, y) if axis else box(x, b, y, t))
            for part in getattr(cut, "geoms", [cut]):
                if part.geom_type == "Polygon" and part.area > 0:
                    pieces.append(part)
            if len(pieces) > maximum:
                break
        if 0 < len(pieces) <= maximum and verify_partition(g, pieces):
            candidates.append((len(pieces), axis, pieces))
    if (
        not candidates
        and len(pts) <= maximum + 2
        and any(x != u and y != v for (x, y), (u, v) in zip(pts, pts[1:]))
    ):
        # A diagonal crossing a slab can introduce non-representable intersections.
        # Use original vertices only and still require exact union and containment.
        import shapely

        triangulate = getattr(shapely, "constrained_delaunay_triangles", None)
        if triangulate is not None and shapely.geos_version >= (3, 10, 0):
            triangles = list(triangulate(g).geoms)
            if len(triangles) <= maximum and verify_partition(g, triangles):
                candidates.append((len(triangles), None, triangles))
    if not candidates:
        return dict(evidence, reason="partition budget or topology")
    _, axis, pieces = min(candidates, key=lambda q: q[:2])
    pieces.sort(key=lambda p: p.bounds)
    cells = []
    for i, p in enumerate(pieces):
        x, y, u, v = p.bounds
        w = min(u - x, v - y)
        kind = (
            "satin"
            if 1 <= w <= 6 and p.equals(p.envelope) and max(u - x, v - y) > 2 * w
            else ("tatami" if w >= 1 else "review")
        )
        cells.append(
            dict(
                id=f"{region}/{i + 1}",
                area=p.area,
                bounds=p.bounds,
                candidate=kind,
                exterior=list(p.exterior.coords),
                adjacent=[
                    j + 1
                    for j, q in enumerate(pieces)
                    if j != i and p.boundary.intersection(q.boundary).length > 1e-9
                ],
            )
        )
    return dict(
        evidence,
        verified=True,
        axis=axis,
        cells=cells,
        ownership="disjoint interiors, shared edges; stitch once on source",
    )


def verify_partition(g, parts):
    return bool(
        parts
        and all(p.is_valid and p.area > 0 and g.covers(p) for p in parts)
        and abs(sum(p.area for p in parts) - g.area) < 1e-8
        and union_all(parts).equals(g)
    )


def column(g, region, color, cfg):
    """Intersect adjacent open slabs, then bound slope in grid units on both sides."""
    if (
        g.geom_type != "Polygon"
        or g.interiors
        or not g.is_valid
        or get_num_coordinates(g) > 512
    ):
        return
    source = g
    min_x, b, r, t = g.bounds
    vertical = t - b > r - min_x
    if vertical:
        from shapely.affinity import rotate

        g = rotate(g, -90, origin=(0, 0))
        min_x, b, r, t = g.bounds
    if (
        r - min_x < 3 * (t - b)
        or t - b > cfg.maximum_satin_width_mm
        or t - b < cfg.minimum_column_width_mm
    ):
        return
    points = list(g.exterior.coords)
    if any(x != u and y != v for (x, y), (u, v) in zip(points, points[1:])):
        return
    cuts = sorted({x for x, y in points})
    # Probe every open raster interval, including narrow terminal residuals.
    bands = []
    for x, y in zip(cuts, cuts[1:]):
        m = (x + y) / 2
        c = g.intersection(LineString([(m, b - 1), (m, t + 1)]))
        if c.geom_type != "LineString" or c.length < cfg.minimum_column_width_mm - 1e-8:
            return
        bands.append(
            (
                x,
                y,
                max(c.bounds[1] * 10, ceil(c.bounds[1] * 10 - 1e-8) - 0.70),
                min(c.bounds[3] * 10, floor(c.bounds[3] * 10 + 1e-8) + 0.70),
            )
        )
    a, z = ceil(min_x * 10 - 1e-8), floor(r * 10 + 1e-8)
    n = ceil((z - a) / (10 * cfg.alternating_progression_mm))
    if not 3 <= n <= min(2048, cfg.max_stitches):
        return
    xs = [round(a + i * (z - a) / n) for i in range(n + 1)]
    ys = []
    for i, x in enumerate(xs):
        lo = xs[max(0, i - 1)] / 10
        hi = xs[min(n, i + 1)] / 10
        spans = [(p, q) for u, v, p, q in bands if u < hi - 1e-9 and v > lo + 1e-9]
        if not spans:
            return
        ys.append([max(p for p, q in spans), min(q for p, q in spans)])
    for order in [range(1, n + 1), range(n - 1, -1, -1)]:
        for i in order:
            prev = ys[i - order.step]
            ys[i][0] = max(ys[i][0], prev[0] - 2)
            ys[i][1] = min(ys[i][1], prev[1] + 2)
    if any((q - p) / 10 < cfg.minimum_column_width_mm for p, q in ys):
        return
    left, right = [tuple((x / 10, y[k] / 10) for x, y in zip(xs, ys)) for k in [0, 1]]
    if vertical:
        left, right = [tuple((-y, x) for x, y in rail) for rail in (left, right)]
    axis = int(vertical)
    sections = tuple(
        SatinCrossSection(
            i,
            p[axis] - left[0][axis],
            p,
            q,
            dist(p, q),
            (-1, 0) if vertical else (0, 1),
        )
        for i, (p, q) in enumerate(zip(left, right))
    )
    corr = RailCorrespondence(
        "correspondence-grid",
        SatinRail("rail-grid-a", left, "automatic", region),
        SatinRail("rail-grid-b", right, "automatic", region),
        sections,
        "centerline_normal",
        True,
        False,
    )
    mid = tuple(((x + u) / 2, (y + v) / 2) for (x, y), (u, v) in zip(left, right))
    g = source
    col = SatinColumn(
        stable_satin_id(region, color, left, right),
        region,
        color,
        corr,
        mid,
        tuple(g.exterior.coords),
        (),
    )
    return _result((col,), cfg, {region: g})


def taper(g):
    if g.geom_type != "Polygon" or g.interiors or get_num_coordinates(g) > 512:
        return
    min_x, b, r, t = g.bounds
    if r - min_x < 2 * (t - b):
        return
    xs = sorted({x for x, _ in g.exterior.coords})
    spans = []
    for x, y in zip(xs, xs[1:]):
        m = (x + y) / 2
        sec = g.intersection(LineString([(m, b), (m, t)]))
        if sec.geom_type != "LineString":
            return
        spans.append((sec.length, y - x))
    area = sum(w * d for w, d in spans if w < 1 - 1e-8)
    if area:
        return dict(
            below_minimum_mm2=area,
            minimum_mm=min(w for w, d in spans),
            decision="Retain for review. No automatic conversion to a line.",
        )


def split_junction(paths, region, color):
    """Split a wide row at an existing vertex above the stem; preserve all edges."""
    from .tatami import make_path

    if not 3 <= len(paths) <= 128:
        return paths
    lines = [p.source_polyline_mm for p in paths]
    if any(len({round(p[1], 7) for p in row}) != 1 for row in lines):
        return paths
    for i in range(1, len(lines) - 1):
        stem = lines[i - 1]
        wide = lines[i]
        min_x, r = sorted((stem[0][0], stem[-1][0]))
        u, v = sorted((wide[0][0], wide[-1][0]))
        if min_x - u <= 8 or v - r <= 8 or len(wide) < 3:
            continue
        index = min(
            range(1, len(wide) - 1), key=lambda k: abs(wide[k][0] - (min_x + r) / 2)
        )
        if not min_x <= wide[index][0] <= r:
            continue
        a, b = [
            make_path(seq, [], 0, region, color).path
            for seq in (wide[: index + 1], wide[index:])
        ]
        if a.source_polyline_mm + b.source_polyline_mm[1:] != tuple(wide):
            raise ValueError("junction provenance")
        return paths[:i] + (a,) + paths[i + 1 :] + (b,)
    return paths


def cuts(doc):
    rows = []
    cmds = doc["commands"]
    for i, c in enumerate(cmds):
        if c["op"] != "TRIM":
            continue
        nxt = cmds[i + 1]
        code = (
            "thread change"
            if nxt["op"] == "COLOR_CHANGE"
            else "separate regions"
            if c["region"] != nxt["region"]
            else "layer change"
            if c["layer"] != nxt["layer"]
            else "split row or exposed travel"
        )
        rows.append(dict(index=i, at=cmds[i - 1]["point"], reason=code))
    return rows
