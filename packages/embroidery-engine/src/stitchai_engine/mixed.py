"""Exact slab ownership, with one immutable parent and no implicit inter-cell moves."""

from shapely.geometry import Polygon
from shapely.ops import unary_union
from .decomposition import partition, verify_partition
from .satin_generation import generate_satin_from_explicit_rails
from .satin_coverage import measure_coverage
from .tatami import generate_tatami
from .tatami_validation import coverage_shapes


def mixed_paths(g, region, color, fill_cfg, satin_cfg):
    record = partition(g, region, color)
    if not record["verified"] or not 2 <= len(record["cells"]) <= 12:
        raise ValueError("No small verified partition")
    cells = record["cells"]
    parts = [Polygon(c["exterior"]) for c in cells]
    if not verify_partition(g, parts) or not all(p.equals(p.envelope) for p in parts):
        raise ValueError("Mixed planning requires exact rectangular cells")
    paths = []
    bands = []
    ownership = []
    count = 0
    # When every cell is slender, give the longest crossbar to fill.
    # This retains a staggered junction instead of concentrating rail ends.
    crossbar = (
        max(parts, key=lambda p: p.area)
        if all(c["candidate"] == "satin" for c in cells)
        else None
    )
    for cell, p in zip(cells, parts):
        l, b, r, t = p.bounds
        w, h = r - l, t - b
        if min(w, h) < 1:
            raise ValueError("Narrow junction")
        if (
            p is not crossbar
            and cell["candidate"] == "satin"
            and min(w, h) <= satin_cfg.maximum_satin_width_mm
        ):
            # Inset toward a representable point inside the exact owned slab.
            # Keep the original cell and all its area in the coverage denominator.
            import math

            l, b = (max(x, math.ceil(x * 10 - 1e-8) / 10 - 0.048) for x in (l, b))
            r, t = (min(x, math.floor(x * 10 + 1e-8) / 10 + 0.048) for x in (r, t))
            a, d = (
                ([(l, b), (r, b)], [(l, t), (r, t)])
                if w >= h
                else ([(l, b), (l, t)], [(r, b), (r, t)])
            )
            result = generate_satin_from_explicit_rails(
                a,
                d,
                polygon=p,
                config=satin_cfg,
                source_region_id=region,
                color_id=color,
            )
            if result.status != "supported" or len(result.columns) != 1:
                raise ValueError("Unresolved satin slab")
            footprint = measure_coverage(result.columns[0], satin_cfg)[1][1]
            emitted = result.stitch_paths
            kind = "satin"
        else:
            result = generate_tatami(
                p, fill_cfg, source_region_id=region, color_id=color
            )
            if result.status != "supported":
                raise ValueError("Unresolved fill slab")
            footprint = coverage_shapes([p], result.paths, fill_cfg.row_spacing)[1]
            emitted = [f.path for f in result.paths]
            kind = "tatami"
        ratio = min(1.0, p.intersection(footprint).area / p.area)
        if ratio + 1e-9 < fill_cfg.minimum_coverage or not emitted:
            raise ValueError("Uncovered cell")
        count += sum(len(q.commands) for q in emitted)
        if count > fill_cfg.max_stitches:
            raise ValueError("Mixed plan budget")
        ownership.append(
            dict(
                parent=region,
                cell=cell["id"],
                bounds=p.bounds,
                color=color,
                strategy=kind,
                paths=[q.path_id for q in emitted],
                coverage=ratio,
            )
        )
        paths.extend(emitted)
        bands.append(footprint.intersection(p))
    if len({row["strategy"] for row in ownership}) != 2:
        raise ValueError("Single strategy only")
    footprint = unary_union(bands)
    return (
        tuple(paths),
        footprint,
        dict(
            area_ratio=min(1.0, footprint.area / g.area),
            uncovered_area_mm2=g.difference(footprint).area,
            ownership=ownership,
        ),
    )
