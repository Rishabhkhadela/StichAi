"""Split orthogonal contours at changes in cross-section connectivity."""

from dataclasses import asdict

from shapely import get_num_coordinates, union_all
from shapely.geometry import LineString, box, mapping, shape

from .decomposition import column, verify_partition
from .satin_coverage import measure_coverage
from .satin_generation import generate_satin_from_centerline
from .tatami import components, generate_tatami
from .tatami_validation import coverage_shapes


def sections(g, axis):
    """Connected chains of open slabs. Forks and joins are ownership boundaries."""
    if (
        axis not in (0, 1)
        or g.geom_type != "Polygon"
        or not g.is_valid
        or g.is_empty
        or get_num_coordinates(g) > 512
    ):
        raise ValueError("cross-section budget or topology")
    rings = [g.exterior, *g.interiors]
    if any(
        a[0] != b[0] and a[1] != b[1]
        for ring in rings
        for a, b in zip(ring.coords, list(ring.coords)[1:])
    ):
        raise ValueError("requires orthogonal input")
    levels = sorted({p[axis] for ring in rings for p in ring.coords})
    if len(levels) > 160:
        raise ValueError("station budget")
    x, y, u, v = g.bounds
    chains = []
    prev = []
    for a, b in zip(levels, levels[1:]):
        slabs = components(g.intersection(box(x, a, u, b) if axis else box(a, y, b, v)))
        if not slabs or len(slabs) > 12 or any(not s.equals(s.envelope) for s in slabs):
            raise ValueError("invalid cross section")

        def span(s):
            bounds = s.bounds
            return bounds[1 - axis], bounds[3 - axis]

        current = sorted(slabs, key=span)
        links = [
            [
                j
                for j, (p, _) in enumerate(prev)
                if max(span(p)[0], span(c)[0]) < min(span(p)[1], span(c)[1])
            ]
            for c in current
        ]
        following = []
        for c, incoming in zip(current, links, strict=True):
            if (
                len(incoming) == 1
                and sum(incoming[0] in parents for parents in links) == 1
            ):
                chain = prev[incoming[0]][1]
            else:
                chain = []
                chains.append(chain)
                if len(chains) > 12:
                    raise ValueError("junction budget")
            chain.append(c)
            following.append((c, chain))
        prev = following
    cells = [union_all(chain) for chain in chains]
    if not verify_partition(g, cells):
        raise ValueError("inexact partition")
    return list(zip(cells, chains, strict=True))


def rails(g, chain, axis, cfg, region, color):
    """Use local midpoints when an ordered centerline survives every slab."""
    widths = [p.bounds[3 - axis] - p.bounds[1 - axis] for p in chain]
    if (
        min(widths) < cfg.minimum_column_width_mm
        or max(widths) > cfg.maximum_satin_width_mm
    ):
        return
    length = g.bounds[axis + 2] - g.bounds[axis]
    if length < 2 * max(widths):
        return
    result = column(g, region, color, cfg)
    if not result or result.status != "supported":
        pts = [(s.centroid.x, s.centroid.y) for s in chain]
        if len(pts) < 2 or not g.covers(LineString(pts)):
            return
        center = LineString(pts).simplify(0.10)
        if not g.covers(center):
            return
        result = generate_satin_from_centerline(
            center.coords,
            polygon=g,
            config=cfg,
            source_region_id=region,
            color_id=color,
        )
    if (
        result.status != "supported"
        or not result.validation.passed
        or len(result.columns) != 1
    ):
        return
    if any(
        not g.covers(LineString([x.as_tuple() for x in path.needle_positions]))
        for path in result.stitch_paths
    ):
        return
    return result


def branch_paths(g, region, color, tg, satin_cfg, axis):
    collection = sections(g, axis)
    if not 2 <= len(collection) <= 12:
        raise ValueError("no verified junction split")
    owners = []
    paths = []
    bands = []
    total = 0
    for index, (part, chain) in enumerate(collection):
        col = rails(part, chain, axis, satin_cfg, region, color)
        if col:
            kind = "satin"
            emitted = col.stitch_paths
            footprint = measure_coverage(col.columns[0], satin_cfg)[1][1]
            detail = asdict(col.coverage_assessments[0])
        else:
            kind = "tatami"
            if part.area < 4:
                raise ValueError("junction too small")
            fill = generate_tatami(part, tg, source_region_id=region, color_id=color)
            if fill.status != "supported":
                raise ValueError("incomplete junction fill")
            emitted = [p.path for p in fill.paths]
            footprint = coverage_shapes([part], fill.paths, tg.row_spacing)[1]
            detail = fill.coverage
        clipped = part.intersection(footprint)
        ratio = clipped.area / part.area
        if (
            not emitted
            or ratio < max(0.95, tg.minimum_coverage)
            or any(
                not part.covers(LineString([v.as_tuple() for v in p.needle_positions]))
                for p in emitted
            )
        ):
            raise ValueError("cell coverage or containment")
        total += sum(len(q.commands) for q in emitted)
        if total > tg.max_stitches:
            raise ValueError("cell stitch limit")
        owners.append(
            dict(
                cell=index,
                parent=region,
                color=color,
                strategy=kind,
                bounds=part.bounds,
                polygon=mapping(part),
                paths=[q.path_id for q in emitted],
                coverage=ratio,
                details=detail,
                stations=len(chain),
                adjacent=[
                    j
                    for j, (other, _) in enumerate(collection)
                    if j != index
                    and other.boundary.intersection(part.boundary).length > 0
                ],
            )
        )
        paths.extend(emitted)
        bands.append(clipped)
    if not any(o["strategy"] == "satin" for o in owners):
        raise ValueError("no supported branch column")
    footprint = union_all(bands)
    return (
        tuple(paths),
        footprint,
        dict(
            area_ratio=footprint.area / g.area,
            uncovered_area_mm2=g.difference(footprint).area,
            ownership=owners,
            partition_axis=axis,
        ),
    )


def validate_cells(original, coverage, paths):
    owners = coverage["ownership"]
    if not 2 <= len(owners) <= 12:
        raise ValueError("cell count")
    regions = [shape(o["polygon"]) for o in owners]
    keys = [pid for o in owners for pid in o["paths"]]
    if (
        any(not o["paths"] or not 0.95 <= o["coverage"] <= 1 + 1e-9 for o in owners)
        or sorted(keys) != sorted(p["path_id"] for p in paths)
        or len(set(keys)) != len(keys)
        or not verify_partition(original, regions)
    ):
        raise ValueError("cell coverage, partition or assignment mismatch")
    return {pid: g for o, g in zip(owners, regions, strict=True) for pid in o["paths"]}
