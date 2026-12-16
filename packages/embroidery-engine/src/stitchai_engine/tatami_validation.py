"""Independent stitch checks and flat-ended row-band accounting."""

import math
import statistics
from collections import Counter, defaultdict

from shapely.affinity import rotate as rotate_shape
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

from .tatami import components, rotate


def coverage_shapes(polys, paths, spacing, *, merge_runs=True):
    """Coalesce only consecutive, collinear movements in one emitted interval."""
    bands = []
    for fill in paths:
        points = [p.as_tuple() for p in fill.path.needle_positions]
        run = []
        last = None

        def flush():
            if len(run) > 1:
                bands.append(
                    LineString(run).buffer(
                        spacing / 2, cap_style="flat", join_style="mitre"
                    )
                )

        for tag, a, b in zip(fill.intervals, points, points[1:]):
            if tag < 0 or tag != last or not merge_runs:
                flush()
                run = []
            if tag >= 0 and a != b:
                if not run:
                    run = [a]
                run.append(b)
            last = tag
        flush()
    raw = unary_union(bands)
    source = unary_union(polys)
    return (
        source,
        raw,
        source.intersection(raw),
        source.difference(raw),
        raw.difference(source),
    )


def assess(polys, paths, intervals, cfg, angle, region, color, *, phase=None):
    errors = set()
    warnings = []
    counts = Counter()
    guards = [p.buffer(1e-8) for p in polys]
    holes = [[Polygon(r) for r in p.interiors] for p in polys]
    lengths = []
    row_length = 0.0
    seen = set()
    observed = defaultdict(list)
    order = []
    # A small spatial hash measures close approaches across independently
    # emitted penetrations. Ordinary row neighbors lie outside this radius.
    occupied = defaultdict(list)
    radius = min(cfg.row_spacing, cfg.minimum_length) * 0.2
    levels = defaultdict(dict)
    expected_levels = []
    for polygon in polys:
        _, bottom, _, top = rotate_shape(polygon, -angle, origin=(0, 0)).bounds
        count = max(1, math.ceil((top - bottom) / cfg.row_spacing - 1e-10))
        first = (bottom + top - (count - 1) * cfg.row_spacing) / 2
        if phase is not None:
            from .lanes import stations

            first, count = stations(bottom, top, phase, cfg)
            if (
                not bottom < first <= bottom + cfg.row_spacing + 1e-10
                or not top - cfg.row_spacing - 1e-10
                <= first + (count - 1) * cfg.row_spacing
                < top + 1e-10
            ):
                errors.add("uncovered edge station")
        expected_levels.append((first, count))
    if phase is not None:
        from .lanes import chord
        from .tatami import scan

        raw, _ = scan(polys, angle, cfg, phase=phase)
        if len(raw) != len(intervals):
            errors.add("incomplete lattice")
        for source, actual in zip(raw, intervals):
            if (
                not source.filled
                or not actual.filled
                or (source.component, source.row, source.index, source.y)
                != (actual.component, actual.row, actual.index, actual.y)
                or not 0 <= actual.lo - source.lo <= cfg.row_spacing
                or not 0 <= source.hi - actual.hi <= cfg.row_spacing
                or not polys[source.component].covers(chord(actual, angle))
            ):
                errors.add("lost or displaced interval")
    for s in intervals:
        if not 0 <= s.component < len(polys):
            errors.add("unknown interval component")
        else:
            first, count = expected_levels[s.component]
            if (
                not 0 <= s.row < count
                or abs(s.y - first - s.row * cfg.row_spacing) > 1e-7
            ):
                errors.add("invalid cell-centered row station")
        levels[s.component][s.row] = s.y
    spacings = [
        b - a
        for comp in levels.values()
        for a, b in zip(sorted(comp.values()), sorted(comp.values())[1:])
    ]
    if any(len(levels[k]) != count for k, (_, count) in enumerate(expected_levels)):
        errors.add("missing scanline")
    if any(abs(v - cfg.row_spacing) > 1e-7 for v in spacings):
        errors.add("invalid row spacing")
    for fill in paths:
        path = fill.path
        pts = [p.as_tuple() for p in path.needle_positions]
        if not 0 <= fill.component < len(polys):
            errors.add("unknown component")
            continue
        guard = guards[fill.component]
        if (
            len(path.commands) != len(pts) - 1
            or len(fill.intervals) != len(path.commands)
            or path.source_region_id != region
            or path.color_id != color
            or path.stitch_type != "tatami"
        ):
            errors.add("command count, type or path provenance mismatch")
        for pos in pts:
            ix, iy = (math.floor(v / radius) for v in pos)
            if any(
                math.dist(pos, prior) < radius
                for dx in (-1, 0, 1)
                for dy in (-1, 0, 1)
                for prior in occupied.get((ix + dx, iy + dy), ())
            ):
                counts["close_penetrations"] += 1
            else:
                occupied[ix, iy].append(pos)
        counts["outside_points"] += sum(not guard.covers(Point(p)) for p in pts)
        for j, (a, b, cmd, tag) in enumerate(
            zip(pts, pts[1:], path.commands, fill.intervals)
        ):
            line = LineString((a, b))
            length = line.length
            lengths.append(length)
            key = tuple(sorted((a, b)))
            counts["duplicates"] += key in seen
            seen.add(key)
            counts["zero"] += length <= 1e-10
            counts["short"] += length < cfg.minimum_length - 1e-8
            counts["long"] += length > cfg.maximum_length + 1e-8
            outside = not guard.covers(line)
            counts["outside_segments"] += outside
            if outside:
                counts["hole_crossings"] += any(
                    line.relate_pattern(h, "T********") for h in holes[fill.component]
                )
            if (
                cmd.command_type != "STITCH"
                or cmd.point is None
                or cmd.point.as_tuple() != b
                or cmd.source_region_id != region
                or cmd.color_id != color
            ):
                errors.add("invalid stitch command or provenance")
            if tag == -1:
                counts["connectors"] += 1
                left = fill.intervals[j - 1] if j else -1
                right = fill.intervals[j + 1] if j + 1 < len(fill.intervals) else -1
                lawful = 0 <= left < len(intervals) and 0 <= right < len(intervals)
                if lawful:
                    before, after = intervals[left], intervals[right]
                    lawful = (
                        before.component == after.component == fill.component
                        and abs(before.row - after.row) == 1
                    )
                counts["invalid_connectors"] += int(
                    not lawful
                    or outside
                    or not cfg.minimum_length - 1e-8
                    <= length
                    <= cfg.maximum_length + 1e-8
                )
            elif 0 <= tag < len(intervals):
                s = intervals[tag]
                row_length += length
                u, v = rotate(*a, -angle)
                U, V = rotate(*b, -angle)
                if (
                    not s.filled
                    or s.component != fill.component
                    or min(u, U) < s.lo - 1e-7
                    or max(u, U) > s.hi + 1e-7
                    or max(abs(v - s.y), abs(V - s.y)) > 1e-7
                    or ((u > U) != (bool(s.row % 2) != cfg.reverse))
                ):
                    errors.add("invalid interval placement or direction")
                if not observed[tag]:
                    order.append(tag)
                observed[tag].append((min(u, U), max(u, U)))
            else:
                errors.add("invalid movement label")
    expected = sorted(
        (j for j, s in enumerate(intervals) if s.filled),
        key=lambda j: (
            intervals[j].component,
            intervals[j].row,
            (-1 if intervals[j].row % 2 else 1) * intervals[j].index,
        ),
        reverse=cfg.reverse,
    )
    if expected != order:
        errors.add("missing or out-of-order interval")
    for tag, moves in observed.items():
        spans = sorted(moves)
        s = intervals[tag]
        n = len(spans)
        step = (s.hi - s.lo) / n
        shift = max(
            0,
            min(
                (s.row % cfg.stagger_cycle) / cfg.stagger_cycle * cfg.target_length,
                step - cfg.minimum_length,
                cfg.maximum_length - step,
            ),
        )
        if (
            abs(spans[0][0] - s.lo) > 1e-7
            or abs(spans[-1][1] - s.hi) > 1e-7
            or any(
                abs(b - c) > 1e-7 or abs(b - (s.lo + k * step + shift)) > 1e-7
                for k, ((_, b), (c, _)) in enumerate(zip(spans, spans[1:]), 1)
            )
        ):
            errors.add("invalid interval endpoints or stagger")
    if any(
        counts[k]
        for k in (
            "zero",
            "short",
            "long",
            "outside_points",
            "outside_segments",
            "duplicates",
            "invalid_connectors",
        )
    ):
        errors.add("one or more movement constraints failed")
    if (
        len(lengths) > cfg.max_stitches
        or len(intervals) > cfg.max_intervals
        or sum(map(len, levels.values())) > cfg.max_rows
    ):
        errors.add("complexity limit exceeded")
    source, raw, inside, missing, overflow = coverage_shapes(
        polys, paths, cfg.row_spacing
    )
    pieces = [g.area for g in components(missing) if g.area > 1e-9]
    ratios = [min(1.0, raw.intersection(p).area / p.area) for p in polys]
    ratio = min(1.0, inside.area / source.area)
    incomplete = min(ratios, default=0.0) + 1e-9 < cfg.minimum_coverage
    if counts["close_penetrations"]:
        warnings.append("closely spaced penetrations need review")
    if incomplete:
        warnings.append("incomplete component coverage")
    if any(not s.filled for s in intervals):
        warnings.append("unfillable short intervals retained")
    if not paths:
        warnings.append("no feasible fill paths")
    if overflow.area / source.area > 1 - cfg.minimum_coverage + 1e-9:
        warnings.append("large modeled boundary overflow")
    coverage = dict(
        status="incomplete" if incomplete else "meets_target",
        source_area_mm2=source.area,
        raw_band_area_mm2=raw.area,
        covered_area_mm2=inside.area,
        uncovered_area_mm2=missing.area,
        overflow_area_mm2=overflow.area,
        area_ratio=ratio,
        uncovered_components=len(pieces),
        largest_uncovered_mm2=max(pieces, default=0.0),
        component_ratios=ratios,
        raw_band_hole_overlap_mm2=sum(
            raw.intersection(h).area for hh in holes for h in hh
        ),
        hole_crossings=counts["hole_crossings"],
        filled_intervals=len(observed),
        generated_rows=len(
            {(intervals[j].component, intervals[j].row) for j in observed}
        ),
    )
    for k in (
        "zero",
        "short",
        "long",
        "outside_points",
        "outside_segments",
        "hole_crossings",
        "duplicates",
        "connectors",
        "invalid_connectors",
    ):
        counts.setdefault(k, 0)
    stats = dict(
        component_count=len(polys),
        rows=sum(map(len, levels.values())),
        interval_count=len(intervals),
        path_count=len(paths),
        positions=sum(len(p.path.needle_positions) for p in paths),
        movements=len(lengths),
        row_movements=len(lengths) - counts["connectors"],
        row_length_mm=row_length,
        total_length_mm=sum(lengths),
        minimum_length_mm=min(lengths, default=0.0),
        maximum_length_mm=max(lengths, default=0.0),
        mean_length_mm=statistics.fmean(lengths) if lengths else 0.0,
        median_length_mm=statistics.median(lengths) if lengths else 0.0,
        min_spacing_mm=min(spacings, default=None),
        max_spacing_mm=max(spacings, default=None),
        fill_angle_deg=angle,
        **counts,
    )
    return (
        coverage,
        dict(passed=not errors, errors=sorted(errors), warnings=warnings),
        stats,
    )
