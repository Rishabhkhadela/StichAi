"""Offline development study only. No exporter, setting defaults or approval writes."""

import json
import math
import sys
import time
from collections import Counter
from dataclasses import replace
from itertools import combinations
from pathlib import Path
from statistics import mean

from shapely.geometry import shape
from stitchai_engine.layered import Settings, plan
from stitchai_engine.object_planner import build
from stitchai_engine.satin_generation import generate_satin_from_explicit_rails
from stitchai_engine.stai import read_json, verify

# Profile, fill foundation, inset, sparse pitch, length, symmetric allowance per side (mm).
TRIALS = {
    "cotton": ("woven", "EDGE_WALK", 0.5, 2.1, 2.5, 0.10),
    "polyester": ("woven", "EDGE_WALK", 0.4, 2.1, 2.5, 0.075),
    "denim": ("denim", "TATAMI", 0.5, 2.0, 3.0, 0.15),
    "knit": ("knit", "TATAMI", 0.6, 2.4, 2.5, 0.20),
}


def points(p):
    return [
        [(pt["x_mm"], pt["y_mm"]) for pt in path["needle_positions"]]
        for path in p["layers"][-1]["paths"]
    ]


def region_trial(p, g, neighbors, recipe, compensate, adaptive=False):
    family, kind, inset, spacing, length, allowance = recipe
    amount = allowance if compensate else 0.0
    cfg = replace(
        Settings(**p["profile"]),
        profile=family,
        inset=inset,
        spacing=spacing,
        length=length,
        left=amount,
        right=amount,
    )
    kw = {}
    if p["strategy"] == "satin":
        if not g.equals(g.envelope):
            raise ValueError("nonrectangular satin needs original validated rails")
        x, y, X, Y = g.bounds
        a, b = (
            ([(x, y), (x, Y)], [(X, y), (X, Y)])
            if X - x < Y - y
            else ([(x, y), (X, y)], [(x, Y), (X, Y)])
        )
        kw["satin"] = generate_satin_from_explicit_rails(
            a, b, polygon=g, source_region_id=p["region"], color_id=p["color"]
        )
        if adaptive and compensate:
            from shapely.geometry import LineString

            def cap(rail):
                gap = min(
                    (LineString(rail).distance(n) for n in neighbors),
                    default=2 * amount,
                )
                return min(amount, gap / 2)

            cfg = replace(cfg, left=cap(a), right=cap(b))
            if not (cfg.left or cfg.right):
                raise ValueError("satin boundaries have no clearance")
        kind = "CENTER_WALK"
    elif p["strategy"] == "tatami":
        if not compensate:
            top = p["coverage"]["top"]
            kw.update(
                retained_grid_paths=points(p),
                station_phase=top.get("grid_phase"),
                grid_rows={
                    "adaptive bands": "bands",
                    "variable chords": "variable",
                    "connected grid bands": "neck",
                }.get(top.get("method"), False),
            )
    else:
        raise ValueError("no foundation or width expansion on running outlines")

    def generate(settings):
        return plan(
            g,
            p["strategy"],
            region=p["region"],
            color=p["color"],
            cfg=settings,
            neighbors=neighbors,
            underlays=[kind],
            **kw,
        )

    result = generate(cfg)
    if (
        kw.get("retained_grid_paths")
        and not kw["grid_rows"]
        and kw["station_phase"] is None
    ):
        for mode in ("guarded", "lattice", True):
            if not any(
                "recovered top paths changed" in issue["message"]
                for issue in result["issues"]
            ):
                break
            kw["grid_rows"] = mode
            result = generate(cfg)
    if kind == "TATAMI" and any(
        issue["code"] == "underlay_fill" for issue in result["issues"]
    ):
        for angle in (45.0, 135.0, 0.0):
            alt = generate(replace(cfg, relative_angle=angle))
            if alt["status"] == "supported" and not alt["issues"]:
                return alt
    if (
        adaptive
        and p["strategy"] == "tatami"
        and (
            result["status"] != "supported"
            or result["issues"]
            or (coverage(result) or 0) < 0.95 - 1e-8
        )
    ):
        if compensate:
            kw = dict(grid_rows="bands", fabric_bands=True)
        # A direction change is local to this trial. Uncompensated tops
        # still require exactly the same coordinates as the source.
        retry = [
            ("EDGE_WALK", inset, 90),
            ("TATAMI", inset, 90),
            ("TATAMI", min(inset, 0.3), 0),
            ("EDGE_WALK", 0.25, 90),
        ]
        for index, (kind, depth, tilt) in enumerate(retry):
            settings = replace(cfg, inset=depth, relative_angle=tilt)
            if compensate and index >= 2:
                settings = replace(
                    settings,
                    top_angle=90 - cfg.top_angle,
                    left=min(0.1, amount),
                    right=min(0.1, amount),
                )
            trial = generate(settings)
            if (
                trial["status"] == "supported"
                and not trial["issues"]
                and (coverage(trial) or 0) >= 0.95 - 1e-8
            ):
                trial["selection"] += f" trial {index + 1}"
                return trial
    return result


def coverage(p):
    if p["strategy"] == "running" or not p.get("footprint"):
        return None
    g = shape(p["original"])
    return g.intersection(shape(p["footprint"])).area / g.area


def measures(d):
    v = d["validation"]
    delta = []
    angle_changes = []
    counts = Counter()
    prev = (0.0, 0.0)
    last = None
    axis = None
    for c in d["commands"]:
        counts[c["tag"]] += 1
        q = c["point"]
        if c["op"] == "STITCH":
            delta.append(math.dist(prev, q))
            if c["tag"] == "original":
                a = math.atan2(q[1] - prev[1], q[0] - prev[0])
                if axis is not None:
                    angle_changes.append(
                        abs(math.degrees(math.remainder(a - axis, math.pi)))
                    )
                axis = a
            else:
                axis = None
        else:
            axis = None
        if c["op"] == "JUMP" and last and last["color"] == c["color"]:
            counts["same_color_jumps"] += 1
            if last["region"] == c["region"] and last["layer"] != c["layer"]:
                counts["layer_jumps"] += 1
        if q is not None:
            prev = q
            last = c
    area = sum(shape(p["original"]).area for p in d["plans"])
    ratios = [r for p in d["plans"] if (r := coverage(p)) is not None]
    return dict(
        min_region_coverage=min(ratios, default=None),
        stitches=len(delta),
        stitches_per_source_mm2=len(delta) / area,
        minimum_mm=min(delta),
        mean_mm=mean(delta),
        maximum_mm=max(delta),
        jumps=v["command_counts"]["JUMP"],
        needle_up_mm=v["jump_mm"],
        longest_jump_mm=v["longest_jump_mm"],
        same_color_jumps=counts["same_color_jumps"],
        layer_jumps=counts["layer_jumps"],
        stitched_travel_mm=v["stitched_travel_mm"],
        underlay_movements=v["underlay_movements"],
        trims=v["command_counts"]["TRIM"],
        tie_in_stitches=counts["tie_in"],
        tie_off_stitches=counts["tie_off"],
        mean_axis_turn_deg=mean(angle_changes) if angle_changes else None,
        **v["combined_density"],
    )


def colors(d):
    return [d["commands"][0]["color"]] + [
        c["color"] for c in d["commands"] if c["op"] == "COLOR_CHANGE"
    ]


def safe_route(d, source):
    if (
        d["status"] != "supported"
        or d["excluded"]
        or d["validation"]["errors"]
        or colors(d) != colors(source)
    ):
        return False
    m = measures(d)
    required = 2 * (m["trims"] + 1)
    return (
        m["tie_in_stitches"] == m["tie_off_stitches"] == required
        and m["minimum_mm"] >= 0.5 - 1e-8
        and m["maximum_mm"] <= 7 + 1e-8
        and m["peak_per_half_mm_cell"]
        <= min(p["profile"]["density_limit"] for p in d["plans"])
    )


def movement_view(d):
    """Show only actual chronological movements in centered design coordinates."""
    layers = {"jump": [], "top": [], "foundation": [], "travel": [], "tie": []}
    x = y = 0.0
    xs = [x]
    ys = [y]
    for c in d["commands"]:
        if c["point"] is None:
            continue
        a, b = c["point"]
        if c["op"] == "JUMP":
            key = "jump"
        elif c["tag"].startswith("tie_"):
            key = "tie"
        elif c["tag"] != "original":
            key = "travel"
        else:
            key = "foundation" if c["layer"] == 0 else "top"
        layers[key].append(f"M{x:.5f} {-y:.5f}L{a:.5f} {-b:.5f}")
        xs.append(a)
        ys.append(b)
        x, y = a, b
    x0, y0 = min(xs) - 1, -max(ys) - 1
    w, h = max(xs) - min(xs) + 2, max(ys) - min(ys) + 2
    paths = []
    for key, color in zip(
        layers, ("#a8b1bb", "#1e3e68", "#d77800", "#078061", "#b32965"), strict=True
    ):
        style = 'stroke-dasharray="0.2 0.15"' if key == "jump" else ""
        paths.append(
            f'<path id="{key}" d="{" ".join(layers[key])}" stroke="{color}" {style}/>'
        )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="960" height="{960 * h / w:.1f}" viewBox="{x0} {y0} {w} {h}">'
        "<title>Native study only. Navy top, amber underlay, green sewn travel, pink ties, gray jumps.</title>"
        '<g fill="none" stroke-width=".061">' + "".join(paths) + "</g></svg>"
    )


def study(d, recipe, compensate, target=None, adaptive=False):
    shapes = [shape(p["original"]) for p in d["plans"]]
    out = {"status": "blocked", "regions": [], "reasons": []}
    plans = []
    for i, p in enumerate(d["plans"]):
        try:
            q = region_trial(
                p, shapes[i], shapes[:i] + shapes[i + 1 :], recipe, compensate, adaptive
            )
        except ValueError as exc:
            out["reasons"].append(str(exc))
            out["regions"].append(
                {"region": p["region"], "status": "blocked", "issues": [str(exc)]}
            )
            continue
        plans.append(q)
        s = q["statistics"]
        ratio = coverage(q)
        issues = [j["code"] + ": " + j["message"][:175] for j in q["issues"]]
        if ratio is None or ratio < 0.95 - 1e-8:
            issues.append("original region coverage below 95% or missing")
        if q["status"] != "supported" or issues or len(q["layers"]) != 2:
            out["reasons"].extend(issues or ["incomplete layer plan"])
        out["regions"].append(
            dict(
                region=p["region"],
                status=q["status"],
                issues=issues,
                underlay=q["strategies"],
                left=q["profile"]["left"],
                right=q["profile"]["right"],
                inset=q["profile"]["inset"],
                top_angle=q["profile"]["top_angle"],
                relative_angle=q["profile"]["relative_angle"],
                selection=q["selection"],
                retained_top=bool(q["layers"]) and points(p) == points(q),
                source_coverage=ratio,
                **{
                    k: s[k]
                    for k in (
                        "hole_intrusion",
                        "area_difference",
                        "boundary_displacement_mm",
                        "collision_area",
                        "underlay_movements",
                        "top_movements",
                        "peak_cell_count",
                    )
                },
            )
        )
    overlap = sum(
        shape(a["compensated"]).intersection(shape(b["compensated"])).area
        for a, b in combinations(plans, 2)
    )
    out["pair_overlap_mm2"] = overlap if len(plans) == len(shapes) else None
    if overlap > 1e-8:
        out["reasons"].append("compensated neighbors overlap")
    if out["reasons"]:
        return out

    def candidate(hidden):
        return build(
            dict(
                d,
                constraints=dict(d["constraints"], color_order=colors(d))
                if len(set(colors(d))) == len(colors(d))
                and not d["constraints"].get("color_order")
                else d["constraints"],
                settings=dict(
                    d["settings"],
                    reinforce=True,
                    hidden=hidden,
                    routed=hidden,
                    direct=False,
                ),
            ),
            plans,
        )

    base = candidate(False)
    if not safe_route(base, d):
        out["reasons"].extend(
            base.get("reasons") or ["sequence, density, color order or tie integrity"]
        )
        return out
    best = base
    m = measures(base)
    out["reference"] = m
    alt = candidate(True)
    if safe_route(alt, d):
        n = measures(alt)

        # Keep the same ordered cut anchors and do not trade short jumps for long sewn detours.
        def cuts(doc):
            return [
                (c["path"], c["color"]) for c in doc["commands"] if c["op"] == "TRIM"
            ]

        if (
            cuts(alt) == cuts(base)
            and n["needle_up_mm"] < m["needle_up_mm"]
            and n["needle_up_mm"] + n["stitched_travel_mm"]
            <= m["needle_up_mm"] + m["stitched_travel_mm"] + 1e-8
            and n["same_color_jumps"] <= m["same_color_jumps"]
        ):
            best = alt
    if target is not None:
        target.write_text(movement_view(best), encoding="utf8")
    out.update(
        status="native-study",
        selected=measures(best),
        hidden=best is alt,
        sha256=best["sha256"],
    )
    return out


def run(root, output, adaptive=False):
    output.mkdir(parents=True, exist_ok=False)
    rows = []
    for case in read_json(root / "qualified/qualification.json")["cases"]:
        if case["native"] != "supported":
            continue
        name = case["id"]
        path = root / "qualified/brother-pr1050x-j5" / name / "experimental.stai"
        d = verify(
            read_json(
                path if path.exists() else root / "current" / name / "design.stai"
            )
        )
        ref = measures(d)
        for label, recipe in TRIALS.items():
            for arm in (False, True):
                start = time.perf_counter()
                filename = f"{name}-{label}-{'combined' if arm else 'foundation'}.svg"
                result = study(d, recipe, arm, output / filename, adaptive=adaptive)
                result.update(
                    design=name,
                    material=label,
                    compensated=arm,
                    seconds=time.perf_counter() - start,
                    original=ref,
                    source_sha256=d["sha256"],
                )
                rows.append(result)
                print(
                    name,
                    label,
                    arm,
                    result["status"],
                    str(result["reasons"])[:80],
                    flush=True,
                )
    (output / "fabric.json").write_text(
        json.dumps({"trials": TRIALS, "rows": rows}, indent=2, allow_nan=False)
    )


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]), adaptive="--adaptive" in sys.argv[3:])
