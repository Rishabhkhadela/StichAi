"""Orthogonal fill trials on the integer machine grid for bounded flat artwork."""

import math
from dataclasses import replace
from itertools import pairwise

from shapely import get_num_coordinates, union_all
from shapely.geometry import LineString

from .layered import Settings, plan
from .object_planner import build
from .recovery import exact_segments
from .tatami import Limit, make_path, rotate, scan


def stations(g, cfg):
    # Retain every interval of any accepted cross-section. No clipping out
    # short islands. A different station must cover them or the trial fails.
    if (
        g.geom_type != "Polygon"
        or get_num_coordinates(g) > 5000
        or not 1 <= g.area <= 5000
    ):
        raise ValueError("adaptive region budget")
    lo, hi = (
        (g.bounds[1], g.bounds[3]) if not cfg.angle else (-g.bounds[2], -g.bounds[0])
    )
    valid = {}
    for phase in range(4):
        try:
            spans, _ = scan(
                [g],
                cfg.angle,
                replace(
                    cfg,
                    max_rows=min(256, cfg.max_rows),
                    max_intervals=min(640, cfg.max_intervals),
                ),
                phase=phase,
            )
        except Limit:
            continue
        for s in spans:
            y = round(s.y * 10)
            a, b = math.ceil(s.lo * 10), math.floor(s.hi * 10)
            valid.setdefault(y, []).append((a, b))
    valid = {
        y: spans for y, spans in valid.items() if all(b - a >= 5 for a, b in spans)
    }
    paths = {}
    for y in sorted(valid):
        choices = []
        if 0 < y - 10 * lo <= 5:
            choices.append((abs(y - 10 * lo - 2), [y]))
        for gap in (4, 3, 5):
            if y - gap in paths:
                cost, levels = paths[y - gap]
                choices.append((cost + abs(gap - 4), levels + [y]))
        if choices:
            paths[y] = min(choices)
    options = [
        (cost + abs(10 * hi - y - 2), levels)
        for y, (cost, levels) in paths.items()
        if 0 < 10 * hi - y <= 5
    ]
    if not options:
        raise ValueError("no continuous set of legal levels")
    return valid, min(options)[1]


def bands(g, cfg, region, color):
    valid, levels = stations(g, cfg)
    paths = []
    strips = []
    length = 0.0
    total = 0
    for n, y in enumerate(levels):
        intervals = valid[y]
        for a, b in intervals[::-1] if n % 2 else intervals:
            count = max(
                1,
                math.ceil(
                    (b - a) / min(10 * cfg.target_length, 10 * cfg.maximum_length)
                ),
            )
            total += count
            if total > cfg.max_stitches or len(paths) >= min(640, cfg.max_intervals):
                raise ValueError("adaptive command budget")
            pts = [
                rotate(round(a + (b - a) * j / count) / 10, y / 10, cfg.angle)
                for j in range(count + 1)
            ]
            if n % 2:
                pts.reverse()
            line = LineString(pts)
            if not g.covers(line) or any(
                not cfg.minimum_length - 1e-9
                <= math.dist(u, v)
                <= cfg.maximum_length + 1e-9
                for u, v in pairwise(pts)
            ):
                raise ValueError("invalid adaptive chord")
            paths.append(make_path(pts, [len(paths)] * count, 0, region, color).path)
            strips.append(line.buffer(0.2, cap_style="flat"))
            length += line.length
    footprint = union_all(strips)
    ratio = g.intersection(footprint).area / g.area
    density = 0.4 * length / g.area
    overflow = footprint.difference(g).area
    if (
        ratio < max(cfg.minimum_coverage, 0.95)
        or overflow > g.area * (1 - cfg.minimum_coverage) + 1e-9
        or not 0.95 <= density <= 1.10
    ):
        raise ValueError(f"band coverage or density {ratio:.4f}/{density:.4f}")
    return (
        tuple(paths),
        footprint,
        dict(
            method="adaptive bands",
            area_ratio=ratio,
            overflow_area_mm2=overflow,
            relative_density=density,
            uncovered_area_mm2=g.difference(footprint).area,
            stations_units=levels,
            angle=cfg.angle,
        ),
    )


def proposal(p, g, neighbors, log):
    cfg = Settings(**p["profile"])
    eligible = []
    for angle in (0, 90):
        for mode in ("bands", "variable") if g.area <= 40 else ("bands",):
            q = plan(
                g,
                "tatami",
                cfg=replace(cfg, top_angle=angle),
                region=p["region"],
                color=p["color"],
                neighbors=neighbors,
                grid_rows=mode,
                underlays=["NONE"],
            )
            rec = dict(
                mode=mode, angle=angle, status=q["status"], issues=q["issues"][:1]
            )
            log.append(rec)
            if q["status"] != "supported" or q["issues"] or not exact_segments(g, q):
                continue
            cov = q["coverage"]["top"]
            rec.update(coverage=cov["area_ratio"], density=cov["relative_density"])
            cost = (
                1
                - rec["coverage"]
                + 0.1 * abs(1 - rec["density"])
                + len(q["layers"][0]["paths"]) * 0.00005
            )
            eligible.append((cost, q, rec))
            if mode == "bands":
                break
    if eligible:
        _, q, rec = min(eligible, key=lambda x: x[0])
        rec["selected"] = True
        return q


def recover(d, shapes, choices, limit):
    if (
        not 2 <= len(shapes) <= 16
        or d["constraints"]
        or d["settings"]["trim_before"]
        or sum(get_num_coordinates(g) for g in shapes) > 16000
    ):
        return d
    plans = []
    for i, p in enumerate(d["plans"]):
        log = []
        choices[i]["adaptive_trials"] = log
        q = (
            proposal(p, shapes[i], shapes[:i] + shapes[i + 1 :], log)
            if p["strategy"] != "running"
            else None
        )
        plans.append(q or p)
    if sum(len(p["layers"][-1]["paths"]) for p in plans if p["layers"]) > 1500:
        return d
    variants = []
    for seq in [plans, d["plans"]]:
        if not all(p["status"] == "supported" for p in seq):
            continue
        candidate = build(
            dict(d, settings=dict(d["settings"], search="contour-7", trim_weight=50.0)),
            seq,
        )
        if (
            candidate["status"] != "supported"
            or candidate["excluded"]
            or len(candidate["commands"]) > limit
        ):
            continue
        v = candidate["validation"]
        if v["errors"]:
            continue
        if d["status"] == "supported" and order(candidate) != order(d):
            continue
        variants.append(candidate)
    if d["status"] == "supported":
        variants.append(d)
    if not variants:
        return d
    win = min(variants, key=rank)
    if win is not d:
        for c, p in zip(choices, win["plans"], strict=True):
            cov = p["coverage"].get("top") or {}
            c.update(
                strategy=p["strategy"],
                status=p["status"],
                issues=p["issues"],
                coverage=cov.get("area_ratio", c["coverage"]),
                residual=cov.get("uncovered_area_mm2", c["residual"]),
                reason="Full region replay with cut-aware ordering and validated complete paths.",
            )
    return win


def order(d):
    return [d["commands"][0]["color"]] + [
        c["color"] for c in d["commands"] if c["op"] == "COLOR_CHANGE"
    ]


def rank(d):
    v = d["validation"]
    return (
        v["command_counts"]["COLOR_CHANGE"],
        v["command_counts"]["TRIM"],
        v["jump_mm"],
    )
