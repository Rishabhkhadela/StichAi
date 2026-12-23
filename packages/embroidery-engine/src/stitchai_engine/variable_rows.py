"""Bounded, opt-in grid fills for small monotone lobes and proven offset splits."""

import math
from itertools import pairwise

from shapely import affinity, get_num_coordinates, union_all
from shapely.geometry import LineString

from .lanes import fit, lines_for_grid
from .section_fill import partitions
from .tatami import components, make_path, scan
from .tatami_validation import assess, coverage_shapes


def chords(g, levels, cfg):
    """Dynamic program over ordered pairs of rail heights in tenths of a mm."""
    x, _, u, _ = g.bounds
    ends = {}
    for j in range(min(levels) - 2, max(levels) + 3):
        cut = g.intersection(LineString(((x - 1, j / 10), (u + 1, j / 10))))
        if cut.is_empty:
            continue
        if cut.geom_type != "LineString":
            return None
        ends[j] = (
            math.ceil(cut.bounds[0] * 10) / 10,
            math.floor(cut.bounds[2] * 10) / 10,
        )
    last = []
    for index, j in enumerate(levels):
        current = []
        for l in range(j - 2, j + 3):
            for r in range(j - 2, j + 3):
                if l not in ends or r not in ends:
                    continue
                start, end = (ends[l][0], l / 10), (ends[r][1], r / 10)
                line = LineString((start, end))
                if (
                    start[0] >= end[0]
                    or line.length < cfg.minimum_length
                    or not g.covers(line)
                ):
                    continue
                inside = line.buffer(0.2, cap_style="flat").intersection(g)
                choices = (
                    [(0, [])]
                    if index == 0
                    else [
                        (s - inside.intersection(b).area, seq)
                        for s, seq, b, ll, rr in last
                        if 3 <= l - ll <= 5
                        and 3 <= r - rr <= 5
                        and seq[-1].distance(line) >= 0.28 - 1e-9
                    ]
                )
                if choices:
                    s, seq = max(choices, key=lambda item: item[0])
                    current.append((s + inside.area, seq + [line], inside, l, r))
        if not current:
            return None
        last = current
    return max(last, key=lambda item: item[0])[1]


def variable(g, cfg, region, color):
    if (
        g.interiors
        or not 4 <= g.area <= 40
        or get_num_coordinates(g) > 128
        or len(components(g.buffer(-0.2))) != 1
    ):
        raise ValueError("requires a compact hole-free lobe")
    turned = affinity.rotate(g, -cfg.angle, origin=(0, 0))
    x, y, u, v = turned.bounds
    if max(v - y, u - x) > 13 or min(v - y, u - x) < 1:
        raise ValueError("lobe dimensions")
    # A single interval must represent the full interior of every slab.
    ys = sorted({p[1] for p in turned.exterior.coords})
    if any(
        turned.intersection(
            LineString([(x - 1, (a + b) / 2), (u + 1, (a + b) / 2)])
        ).geom_type
        != "LineString"
        for a, b in pairwise(ys)
    ):
        raise ValueError("nonmonotone lobe")
    schedules = [
        [j for j in range(math.ceil(10 * y), math.floor(10 * v) + 1) if j % 4 == phase]
        for phase in range(4)
    ]
    n = math.ceil((v - y) / 0.4)
    schedules.append([round(10 * y + (i + 0.5) * 10 * (v - y) / n) for i in range(n)])
    trials = []
    for levels in schedules:
        sequence = chords(turned, levels, cfg)
        if not sequence:
            continue
        paths = []
        for j, line in enumerate(sequence):
            count = math.ceil(line.length / cfg.maximum_length)
            pts = [
                line.interpolate(t / count, normalized=True).coords[0]
                for t in range(count + 1)
            ]
            pts = [
                (round(-b, 1), round(a, 1)) if cfg.angle else (round(a, 1), round(b, 1))
                for a, b in pts
            ]
            if j % 2:
                pts.reverse()
            paths.append(make_path(pts, [j] * count, 0, region, color).path)
        rows = [
            LineString([p.as_tuple() for p in path.needle_positions]) for path in paths
        ]
        segments = [LineString((a, b)) for row in rows for a, b in pairwise(row.coords)]
        if any(
            not g.covers(s)
            or not cfg.minimum_length - 1e-9 <= s.length <= cfg.maximum_length + 1e-9
            for s in segments
        ):
            continue
        minimum = min(a.distance(b) for i, a in enumerate(rows) for b in rows[i + 1 :])
        if minimum < 0.28 - 1e-9 or len(segments) > cfg.max_stitches:
            continue
        footprint = union_all([s.buffer(0.2, cap_style="flat") for s in segments])
        density = sum(s.length for s in segments) * 0.4 / g.area
        ratio = footprint.intersection(g).area / g.area
        overflow = footprint.difference(g).area
        if (
            ratio < max(0.95, cfg.minimum_coverage)
            or overflow > g.area * (1 - cfg.minimum_coverage) + 1e-9
            or not 0.95 <= density <= 1.10
        ):
            continue
        detail = dict(
            method="variable chords",
            angle=cfg.angle,
            area_ratio=ratio,
            overflow_area_mm2=overflow,
            uncovered_area_mm2=g.difference(footprint).area,
            minimum_row_distance_mm=minimum,
            relative_density=density,
            stations_units=levels,
        )
        trials.append(
            (ratio - 0.15 * abs(1 - density), tuple(paths), footprint, detail)
        )
    if not trials:
        raise ValueError("no complete variable fill")
    return max(trials, key=lambda t: t[0])[1:]


def neck(g, cfg, region, color):
    # Independently construct rows across the small split. Validate the entire
    # eroded tip, its connection and both partition areas, including holes.
    parts = list(partitions(g, 0.4))
    if not parts:
        raise ValueError("no bounded terminal split")
    phase = 0
    raw, _ = scan([g], cfg.angle, cfg, phase=phase)
    spans = fit(raw, [g], cfg.angle, cfg)
    rows = lines_for_grid(spans, cfg.angle, cfg, region, color)
    cov, check, _ = assess([g], rows, spans, cfg, cfg.angle, region, color, phase=phase)
    if not check["passed"] or check["warnings"]:
        raise ValueError("incomplete bridge fill")
    # Use exact tenths for adjacent edges. Binary additions of 0.2
    # to neighboring stations otherwise create false disconnected slivers.
    from shapely.geometry import box

    bands = []
    for span in spans:
        level = round(span.y * 10)
        band = box(span.lo, (level - 2) / 10, span.hi, (level + 2) / 10)
        bands.append(affinity.rotate(band, cfg.angle, origin=(0, 0)))
    footprint = union_all(bands)
    if footprint.symmetric_difference(coverage_shapes([g], rows, 0.4)[1]).area > 1e-8:
        raise ValueError("band geometry mismatch")
    core = max(components(g.buffer(-0.2)), key=lambda p: p.area)
    for cells, _, tip, _ in parts:
        ratios = [footprint.intersection(c).area / c.area for c in cells]
        covered = footprint.intersection(g)
        if min(ratios) >= max(0.95, cfg.minimum_coverage) and any(
            c.covers(tip) and c.intersection(core).area >= 0.95 * core.area
            for c in components(covered)
        ):
            cov.update(
                method="connected grid bands",
                area_by_section=ratios,
                tip_covered=True,
                phase=phase,
                angle=cfg.angle,
            )
            return tuple(row.path for row in rows), footprint, cov
    raise ValueError("uncovered terminal split")


def grid_fill(g, cfg, region, color, method):
    if g.geom_type != "Polygon" or cfg.row_spacing != 0.4 or cfg.angle not in (0, 90):
        raise ValueError("unsupported experimental row settings")
    if method == "bands":
        from .adaptive_fill import bands

        return bands(g, cfg, region, color)
    return (neck if method == "neck" else variable)(g, cfg, region, color)
