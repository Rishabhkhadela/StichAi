from collections import Counter
import math
from shapely.geometry import Polygon, LineString, shape
from shapely.ops import unary_union
from .tatami import components


def validate(
    original, geom, layers, cfg, region, color, neighbors, bounds, *, repeats=1
):
    """Check layers. `repeats` is the declared pass count of a multi-pass technique."""
    errors = []
    st = Counter()
    density = Counter()
    exact = Counter()
    micro = {}
    feature_cells = set()
    satin_ends = set()
    transitions = set()
    corners = set()
    near = 0
    radius = cfg.density_cell / 10
    cell = lambda p: (
        math.floor(p[0] / cfg.density_cell),
        math.floor(p[1] / cfg.density_cell),
    )
    if original.is_empty or not original.is_valid:
        return {}, ["invalid artwork"]
    for p in components(original):
        for ring in (p.exterior, *p.interiors):
            v = list(ring.coords)[:-1]
            for j, b in enumerate(v):
                a, c = v[j - 1], v[(j + 1) % len(v)]
                norm = math.dist(a, b) * math.dist(b, c)
                if (
                    norm
                    and sum((a[k] - b[k]) * (c[k] - b[k]) for k in (0, 1)) / norm
                    >= -1e-8
                ):
                    corners.add(cell(b))
    holes = unary_union([Polygon(r) for p in components(original) for r in p.interiors])
    hole = geom.intersection(holes).area
    # GEOS approximates round buffer corners with inscribed chords. Certify
    # each residual against an actual source-centered disk before counting it.
    from shapely.ops import nearest_points

    radius_limit = min(cfg.max_compensation, max(cfg.left, cfg.right)) + 1e-8
    residual = geom.difference(original.buffer(radius_limit))
    overflow = 0.0
    for patch in components(residual):
        if patch.is_empty:
            continue
        anchor = nearest_points(original, patch.representative_point())[0].coords[0]
        if any(math.dist(anchor, p) > radius_limit for p in patch.exterior.coords):
            overflow += patch.area
    if hole > 1e-8 or overflow > 1e-8:
        errors.append("protected hole or compensation bound violated")
    signature = lambda g: sorted(len(p.interiors) for p in components(g))
    if signature(original) != signature(geom):
        errors.append("compensation changed topology")
    collision = (
        None if neighbors is None else geom.intersection(unary_union(neighbors)).area
    )
    if collision and collision > 1e-8:
        errors.append("neighbor collision")
    if bounds is not None and not bounds.buffer(1e-8).covers(geom):
        errors.append("design bounds exceeded")
    if not layers or [l.role for l in layers] != ["UNDERLAY"] * (len(layers) - 1) + [
        "TOP_STITCH"
    ]:
        errors.append("incomplete layer order")
    for i, l in enumerate(layers):
        guard = shape(l.permitted_geometry).intersection(geom).buffer(1e-8)
        seen = Counter()
        if i != l.order:
            errors.append("incorrect layer order")
        key = "top" if l.role == "TOP_STITCH" else "underlay"
        st[key + "_paths"] += len(l.paths)
        for path in l.paths:
            if path.source_region_id != region or path.color_id != color:
                errors.append("path provenance mismatch")
            pts = [p.as_tuple() for p in path.needle_positions]
            if l.strategy == "satin":
                satin_ends.update((cell(pts[0]), cell(pts[-1])))
            if l.strategy.lower() == "tatami":
                transitions.update((cell(pts[0]), cell(pts[-1])))
                for a, b, c in zip(pts, pts[1:], pts[2:]):
                    if (
                        abs(
                            (b[0] - a[0]) * (c[1] - b[1])
                            - (b[1] - a[1]) * (c[0] - b[0])
                        )
                        > 1e-8
                    ):
                        transitions.add(cell(b))
            feature_cells.update((cell(pts[0]), cell(pts[-1])))
            if len(pts) != len(path.commands) + 1 or any(
                cmd.command_type != "STITCH"
                or cmd.point.as_tuple() != b
                or cmd.source_region_id != region
                or cmd.color_id != color
                for cmd, b in zip(path.commands, pts[1:])
            ):
                errors.append("invalid stitch commands")
            for x, y in pts:
                k = (math.floor(x / radius), math.floor(y / radius))
                near += any(
                    0 < math.dist((x, y), p) <= radius
                    for i in (-1, 0, 1)
                    for j in (-1, 0, 1)
                    if (p := micro.get((k[0] + i, k[1] + j))) is not None
                )
                micro.setdefault(k, (x, y))
                exact[(x, y)] += 1
                density[
                    (math.floor(x / cfg.density_cell), math.floor(y / cfg.density_cell))
                ] += 1
            for a, b in zip(pts, pts[1:]):
                length = math.dist(a, b)
                st[key + "_movements"] += 1
                st[key + "_length_mm"] += length
                seg = LineString((a, b))
                if not guard.covers(seg):
                    st["outside"] += 1
                if length < cfg.minimum - 1e-8:
                    st["short"] += 1
                if length > cfg.maximum + 1e-8:
                    st["long"] += 1
                if length <= 1e-10:
                    st["zero"] += 1
                pair = tuple(sorted((a, b)))
                st["duplicate_segments"] += seen[pair] >= repeats
                seen[pair] += 1
    for k in ("outside", "short", "long", "zero", "duplicate_segments"):
        if st[k]:
            errors.append(k)
    if max(density.values(), default=0) > cfg.density_limit:
        errors.append("penetration concentration advisory")
    if (
        st["top_movements"] + st["underlay_movements"] > cfg.max_stitches
        or sum(len(l.paths) for l in layers) > cfg.max_paths
    ):
        errors.append("combined complexity limit")
    stats = {
        k: st[k]
        for k in (
            "top_movements",
            "underlay_movements",
            "top_paths",
            "underlay_paths",
            "top_length_mm",
            "underlay_length_mm",
            "zero",
            "short",
            "long",
            "outside",
            "duplicate_segments",
        )
    }
    stats.update(
        original_area=original.area,
        compensated_area=geom.area,
        area_difference=geom.area - original.area,
        boundary_displacement_mm=original.boundary.hausdorff_distance(geom.boundary),
        hole_intrusion=hole,
        unauthorized_overflow=overflow,
        collision_area=collision,
        near_duplicate_observations_lower_bound=near,
        path_endpoint_cell_peak=max((density[k] for k in feature_cells), default=0),
        sharp_corner_cell_peak=max((density[k] for k in corners), default=0),
        satin_endpoint_cell_peak=max((density[k] for k in satin_ends), default=0),
        tatami_turn_cell_peak=max((density[k] for k in transitions), default=0),
        peak_cell_count=max(density.values(), default=0),
        duplicate_positions=sum(n - 1 for n in exact.values()),
        density_grid=sorted((x, y, n) for (x, y), n in density.items()),
    )
    stats.update(
        total_movements=st["underlay_movements"] + st["top_movements"],
        underlay_to_top_ratio=st["underlay_movements"] / st["top_movements"]
        if st["top_movements"]
        else None,
        underlay_layers=sum(l.role == "UNDERLAY" for l in layers),
        top_layers=sum(l.role == "TOP_STITCH" for l in layers),
        source_regions=1,
        original_bbox_mm=list(original.bounds),
        compensated_bbox_mm=list(geom.bounds),
    )
    return stats, sorted(set(errors))
