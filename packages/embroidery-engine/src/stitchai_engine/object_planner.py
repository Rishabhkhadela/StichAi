"""Bounded planning alternatives for automatic local digitizing."""

import math
from dataclasses import replace

from shapely import get_num_coordinates, union_all
from shapely.geometry import LineString, shape

from .decomposition import cuts
from .grid_planning import compile_planned
from .layered import Settings, plan
from .recovery import exact_segments
from .stai import make_document
from .tatami import Limit, components, scan
from .tatami_models import TatamiFillConfig


def compiled_score(doc, profile, g):
    """Require a full strict compile. Check the decoded thread footprint too."""
    data, actual, steps, _, stats = compile_planned(doc, profile)
    lines = []
    for i, (op, _, _) in enumerate(actual["rows"]):
        if op == "STITCH":
            leg = LineString([(x / 10, y / 10) for x, y in actual["points"][i : i + 2]])
            if not g.covers(leg):
                raise ValueError("decoded segment outside original")
            lines.append(leg.buffer(0.2, cap_style="flat"))
    if not data or not lines or not steps:
        raise ValueError("empty grid trial")
    ratio = g.intersection(union_all(lines)).area / g.area
    if ratio < 0.9747:
        raise ValueError("decoded thread coverage below retained baseline")
    return ratio, stats["decoded_jump_mm"]


def build(doc, plans):
    return make_document(
        doc["name"],
        plans,
        doc["settings"],
        constraints=doc["constraints"],
        threads=doc["threads"],
        artwork=doc["artwork"],
    )


def origins(g, p, cfg, record, budget):
    """Screen before building paths. Never ignore an interval on a proposed grid."""
    candidates = []
    for angle in (0, 90):
        for phase in range(4):
            if budget[0] <= 0:
                return candidates
            budget[0] -= 1
            entry = dict(angle=angle, phase=phase)
            record["trials"].append(entry)
            try:
                spans, stats = scan(
                    components(g),
                    angle,
                    TatamiFillConfig(angle=angle, max_intervals=384, max_rows=240),
                    phase=phase,
                )
            except Limit as error:
                entry["declined"] = str(error)
                continue
            entry.update(short=stats["short"], rows=stats["rows"], intervals=len(spans))
            if not spans or stats["short"]:
                continue
            if any(math.floor(s.hi * 10) - math.ceil(s.lo * 10) < 5 for s in spans):
                entry["declined"] = "below grid minimum"
                continue
            candidates.append((stats["score"], phase, entry))
    return sorted(candidates, key=lambda row: (row[0], row[1]))


def assess_trial(g, q):
    if q["status"] != "supported" or q["issues"] or not exact_segments(g, q):
        return None
    coverage = q["coverage"]["top"]
    if coverage["area_ratio"] < 0.95:
        return None
    paths = q["layers"][-1]["paths"]
    pts = [[(p["x_mm"], p["y_mm"]) for p in path["needle_positions"]] for path in paths]
    moves = [math.dist(a, b) for path in pts for a, b in zip(path, path[1:])]
    travel = sum(math.dist(a[-1], b[0]) for a, b in zip(pts, pts[1:]))
    return dict(
        coverage=coverage["area_ratio"],
        density_error=abs(sum(moves) * 0.4 / g.area - 1),
        overrun=coverage["overflow_area_mm2"] / g.area,
        travel=travel,
        minimum=min(moves),
        maximum=max(moves),
        path_count=len(paths),
    )


def recover(doc, shapes, choices, profile, limit, satin_config):
    if doc["constraints"] or doc["settings"]["trim_before"] or len(shapes) > 96:
        return doc
    single = len(shapes) == 1
    if doc["status"] == "supported" and not cuts(doc):
        try:
            compile_planned(doc, profile)
            return doc
        except ValueError:
            pass
    budget = [240]
    native_budget = 48
    plans = doc["plans"].copy()
    changed = []
    total = sum(
        len(path["commands"])
        for p in plans
        for layer in p["layers"]
        for path in layer["paths"]
    )
    for i, (g, p, ch) in enumerate(zip(shapes, plans, choices, strict=True)):
        if p["status"] == "supported" and (not single or p["strategy"] != "tatami"):
            continue
        if p["strategy"] not in ("tatami", "satin", "unsupported") or ch.get("tip"):
            continue
        if (
            g.area < 4
            or get_num_coordinates(g) > 2048
            or len(components(g)) > 6
            or any(v.area < 1 for v in components(g))
        ):
            continue
        if p["status"] == "review" and any(
            j["code"] != "original_top" for j in p["issues"]
        ):
            continue
        cfg = Settings(**p["profile"])
        if (
            cfg.left
            or cfg.right
            or p["strategies"] != ["NONE"]
            or not g.equals(shape(p["original"]))
        ):
            continue
        record = ch["recovery"] = dict(
            previous=p["strategy"],
            previous_status=p["status"],
            prior=p["issues"],
            trials=[],
            selected=None,
        )
        old_count = sum(
            len(path["commands"]) for layer in p["layers"] for path in layer["paths"]
        )
        best = None
        if (
            p["strategy"] in ("satin", "unsupported")
            and g.geom_type == "Polygon"
            and get_num_coordinates(g) <= 512
            and budget[0] >= 2
        ):
            from .branches import rails, sections

            for axis in (0, 1):
                budget[0] -= 1
                option = dict(axis=axis, method="branch")
                record["trials"].append(option)
                try:
                    cells = sections(g, axis)
                except ValueError as error:
                    option["declined"] = str(error)
                    continue
                option["objects"] = len(cells)
                if len(cells) == 1:
                    col = rails(
                        g, cells[0][1], axis, satin_config, p["region"], p["color"]
                    )
                    if not col:
                        option["declined"] = "Unstable or subminimum rail pairing"
                        continue
                    mode = "satin"
                else:
                    mode = "mixed"
                    col = satin_config
                trial = plan(
                    g,
                    mode,
                    cfg=cfg,
                    region=p["region"],
                    color=p["color"],
                    neighbors=shapes[:i] + shapes[i + 1 :],
                    underlays=["NONE"],
                    satin=col,
                    branch_axis=axis,
                )
                if (
                    trial["status"] != "supported"
                    or trial["issues"]
                    or not exact_segments(g, trial)
                ):
                    option["declined"] = trial["issues"] or "invalid path"
                    continue
                cov = trial["coverage"]["top"]
                option["coverage"] = cov.get(
                    "area_ratio", cov.get("geometric_area_coverage_ratio")
                )
                count = sum(
                    len(path["commands"]) for path in trial["layers"][-1]["paths"]
                )
                if option["coverage"] < 0.95 or total - old_count + count > limit:
                    continue
                if single:
                    try:
                        option["decoded_coverage"], option["decoded_travel"] = (
                            compiled_score(build(doc, [trial]), profile, g)
                        )
                    except ValueError as error:
                        option["declined"] = str(error)
                        continue
                best = (1 - option["coverage"], trial, count, option)
                break
        for _, phase, entry in [] if best else origins(g, p, cfg, record, budget):
            q = plan(
                g,
                "tatami",
                cfg=replace(cfg, top_angle=entry["angle"]),
                region=p["region"],
                color=p["color"],
                neighbors=shapes[:i] + shapes[i + 1 :],
                underlays=["NONE"],
                station_phase=phase,
            )
            numbers = assess_trial(g, q)
            if not numbers:
                entry["declined"] = q["issues"] or "coverage or segment containment"
                continue
            entry.update(numbers)
            count = sum(len(path["commands"]) for path in q["layers"][-1]["paths"])
            if total - old_count + count > limit:
                entry["declined"] = "document stitch cap"
                continue
            penalty = (
                (1 - numbers["coverage"])
                + numbers["overrun"]
                + 0.2 * numbers["density_error"]
                + 0.001 * numbers["travel"]
            )
            if single:
                if count + numbers["path_count"] > 3000:
                    continue
                proposal = build(doc, [q])
                try:
                    entry["decoded_coverage"], entry["decoded_travel"] = compiled_score(
                        proposal, profile, g
                    )
                except ValueError as error:
                    entry["declined"] = str(error)
                    continue
                penalty += 0.002 * entry["decoded_travel"]
            if best is None or penalty < best[0]:
                best = (penalty, q, count, entry)
        if not best and not single and native_budget and g.geom_type == "Polygon":
            from .offsets import offsets

            for angle in (0, 90):
                for offset in offsets(g, angle):
                    if not native_budget:
                        break
                    native_budget -= 1
                    option = dict(
                        method="edge events", angle=angle, origin_mm=offset.mm
                    )
                    record["trials"].append(option)
                    q = plan(
                        g,
                        "tatami",
                        cfg=replace(cfg, top_angle=angle),
                        region=p["region"],
                        color=p["color"],
                        neighbors=shapes[:i] + shapes[i + 1 :],
                        underlays=["NONE"],
                        station_phase=offset,
                    )
                    numbers = assess_trial(g, q)
                    if not numbers:
                        option["declined"] = q["issues"] or "source containment"
                        continue
                    option.update(numbers)
                    count = sum(
                        len(path["commands"]) for path in q["layers"][-1]["paths"]
                    )
                    if total - old_count + count > limit:
                        continue
                    loss = (
                        1
                        - numbers["coverage"]
                        + numbers["overrun"]
                        + 0.2 * numbers["density_error"]
                        + 0.001 * numbers["travel"]
                    )
                    if not best or loss < best[0]:
                        best = (loss, q, count, option)
        if best:
            _, q, count, entry = best
            total += count - old_count
            plans[i] = q
            changed.append((i, entry))
    if not changed:
        return doc
    candidate = build(doc, plans)
    if candidate["status"] == "invalid" or (
        doc["status"] == "supported" and candidate["status"] != "supported"
    ):
        return doc
    for i, entry in changed:
        ch = choices[i]
        ch["recovery"]["selected"] = entry
        cov = plans[i]["coverage"]["top"]
        strategy = plans[i]["strategy"]
        reason = (
            "Verified cross-section ownership and rail coverage."
            if "axis" in entry
            else "Complete native fill between edge events at %d degrees. Machine rounding pending."
            % entry["angle"]
            if "origin_mm" in entry
            else "Complete grid-aligned fill at %d degrees, origin %d tenths. All intervals preserved."
            % (entry["angle"], entry["phase"])
        )
        ch.update(
            strategy=strategy,
            status="supported",
            issues=[],
            coverage=entry["coverage"],
            residual=cov.get(
                "uncovered_area_mm2", cov.get("uncovered_polygon_area_mm2")
            ),
            reason=reason,
        )
        if ch["partition"]:
            ch["partition"]["production_strategy"] = strategy
    return candidate
