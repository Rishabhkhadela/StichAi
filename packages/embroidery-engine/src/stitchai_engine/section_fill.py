"""Bounded fill partitions at a split in the inward offset of a contour."""

from dataclasses import replace

from shapely import get_num_coordinates, union_all
from shapely.geometry import LineString, box, mapping

from .decomposition import verify_partition
from .offsets import Offset, offsets
from .tatami import components, generate_tatami
from .tatami_validation import coverage_shapes


def partitions(g, pitch):
    """Cut parallel to rows, so no two sections penetrate a shared row end."""
    if g.geom_type != "Polygon" or get_num_coordinates(g) > 512 or pitch != 0.4:
        return
    cores = sorted(components(g.buffer(-pitch / 2)), key=lambda p: p.area)
    if len(cores) != 2 or cores[0].area >= pitch**2:
        return
    x, y, u, v = g.bounds
    for axis in (0, 1):
        cut = cores[0].centroid.coords[0][axis]
        half = box(x, y, cut, v) if axis == 0 else box(x, y, u, cut)
        cells = [g.intersection(half), g.difference(half)]
        if any(
            c.geom_type != "Polygon"
            or c.area < 4
            or len(components(c.buffer(-pitch / 2))) != 1
            for c in cells
        ):
            continue
        if verify_partition(g, cells):
            yield cells, 90 if axis == 0 else 0, cores[0], cut


def section_paths(g, region, color, cfg):
    """Keep the pitch inside each section. Bound the single join overlap separately."""
    for cells, angle, tip, cut in partitions(g, cfg.row_spacing):
        settings = replace(
            cfg,
            angle=angle,
            max_rows=min(240, cfg.max_rows),
            max_intervals=min(384, cfg.max_intervals),
        )
        phases = [(o, o) for o in offsets(g, angle, settings.minimum_length)]
        sign = 1 if angle == 0 else -1
        pitch = settings.row_spacing
        # Anchor terminal bands to the seam. A single overlap is limited
        # to 10% of pitch and 0.5% of the complete area.
        for left, right in (
            (0.5, 0.5),
            (0.5, 0.45),
            (0.45, 0.5),
            (0.5, 0.425),
            (0.425, 0.5),
        ):
            phases.append(
                tuple(
                    Offset((sign * (cut + d * pitch)) % pitch) for d in (-left, right)
                )
            )
        for pair in phases:
            paths, owners, bands, groups = [], [], [], []
            for i, cell in enumerate(cells):
                result = generate_tatami(
                    cell,
                    settings,
                    phase=pair[i],
                    source_region_id=region,
                    color_id=color,
                )
                if result.status != "supported" or not result.paths:
                    break
                rows = [line.path for line in result.paths]
                if any(
                    not cell.covers(
                        LineString([p.as_tuple() for p in row.needle_positions])
                    )
                    for row in rows
                ):
                    break
                owners.append(
                    {
                        "cell": i,
                        "parent": region,
                        "color": color,
                        "strategy": "tatami",
                        "polygon": mapping(cell),
                        "bounds": cell.bounds,
                        "paths": [row.path_id for row in rows],
                        "coverage": result.coverage["area_ratio"],
                        "details": result.coverage,
                        "adjacent": [1 - i],
                    }
                )
                groups.append(result.paths)
                paths.extend(rows)
                bands.append(coverage_shapes([cell], result.paths, cfg.row_spacing)[1])
            if (
                len(owners) != 2
                or sum(len(p.commands) for p in paths) > cfg.max_stitches
            ):
                continue
            footprint = union_all(bands)
            if not footprint.covers(tip):
                continue
            centers = [
                [
                    path.path.needle_positions[0].as_tuple()[int(angle == 0)]
                    for path in rows
                ]
                for rows in groups
            ]
            separation = min(centers[1]) - max(centers[0])
            overlap = bands[0].intersection(bands[1]).area
            if (
                separation < 0.9 * pitch - 1e-9
                or separation > pitch + 1e-9
                or overlap > 0.005 * g.area
            ):
                continue
            seam = cells[0].boundary.intersection(cells[1].boundary)
            if seam.difference(footprint).length > 1e-8:
                continue
            ratio = g.intersection(footprint).area / g.area
            if (
                ratio < max(0.95, cfg.minimum_coverage)
                or footprint.difference(g).area / g.area
                > 1 - cfg.minimum_coverage + 1e-9
            ):
                continue
            return (
                tuple(paths),
                footprint,
                {
                    "area_ratio": ratio,
                    "uncovered_area_mm2": g.difference(footprint).area,
                    "overflow_area_mm2": footprint.difference(g).area,
                    "partition_axis": int(angle == 0),
                    "ownership": owners,
                    "cut_mm": cut,
                    "angle": angle,
                    "origins_mm": [o.mm for o in pair],
                    "seam_spacing_mm": separation,
                    "seam_overlap_mm2": overlap,
                    "tip_covered": True,
                    "seam_length_mm": seam.length,
                },
            )
    raise ValueError("no complete section fill with covered neck and seam")
