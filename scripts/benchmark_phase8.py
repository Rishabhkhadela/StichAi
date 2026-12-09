"""Labeled synthetic sequencing benchmarks. Run from the repository root."""

from dataclasses import replace
from copy import deepcopy
import json
from pathlib import Path
from statistics import median
from time import perf_counter
import tracemalloc
from shapely.geometry import box, mapping
from stitchai_engine.sequencing import SequencingConfig, sequence
from stitchai_engine.sequence_cli import dump, diagnostics

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/phase8"


def path(key, coords, region="R", color="red"):
    pts = [dict(x_mm=x, y_mm=y) for x, y in coords]
    return dict(
        path_id=key,
        source_region_id=region,
        color_id=color,
        closed=pts[0] == pts[-1],
        needle_positions=pts,
        commands=[
            dict(
                command_type="STITCH", point=p, source_region_id=region, color_id=color
            )
            for p in pts[1:]
        ],
    )


def region(paths, geom=None, strategy="running"):
    geom = mapping(geom if geom is not None else box(-1, -1, 41, 1))
    return dict(
        region=paths[0]["source_region_id"],
        color=paths[0]["color_id"],
        status="supported",
        footprint=geom,
        original=geom,
        compensated=geom,
        profile=dict(minimum=0.5, maximum=10.0, max_compensation=0, left=0, right=0),
        layers=[
            dict(
                order=0,
                role="TOP_STITCH",
                strategy=strategy,
                permitted_geometry=geom,
                paths=paths,
            )
        ],
    )


def references():
    straight = region(
        [path(k, [(a, 0), (a + 10, 0)]) for k, a in zip("ABC", (0, 30, 12))]
    )
    colors = [
        region(
            [
                path(
                    str(i), [(i * 2, 0), (i * 2 + 1, 0)], str(i), ("red", "blue")[i % 2]
                )
            ],
            box(i * 2, -1, i * 2 + 1, 1),
        )
        for i in range(6)
    ]
    return straight, colors


def cases():
    a, colors = references()
    single = [a]
    travel = dict(trim_weight=0, trim_policy="explicit-only")
    yield "same-color-routing", "supported", single, travel, {
        "paths": [("A", "B"), ("A", "C")]
    }
    yield "alternating-colors", "supported", colors, dict(color_weight=100), {}
    yield "required-revisit", "supported", colors[:3], {}, dict(
        region_order=["0", "1", "2"]
    )
    yield "locked-group", "supported", single, {}, dict(groups=[["A", "B"]])
    yield "cycle", "invalid", single, {}, dict(
        paths=[("A", "B"), ("B", "C"), ("C", "A")]
    )
    yield "missing-node", "invalid", single, {}, dict(paths=[("A", "unknown")])
    yield "complexity-limit", "invalid", single, dict(max_paths=2), {}
    dup = deepcopy(a)
    dup["layers"][0]["paths"][1]["path_id"] = "A"
    yield "duplicate-path", "invalid", [dup], {}, {}
    yield "reinforcement", "supported", single, dict(reinforce=True), {}
    yield "short-long-distance-trims", "supported", single, dict(
        trim_policy="distance", threshold=5
    ), {}
    yield "explicit-color-order", "supported", colors, {}, dict(
        color_order=["blue", "red"]
    )
    g = box(0, 0, 10, 8).difference(box(4, 2, 6, 6))
    hole = region([path("L", [(1, 4), (3, 4)]), path("R", [(7, 4), (9, 4)])], g)
    yield "protected-hole", "supported", [hole], dict(direct=True), {}
    f = deepcopy(hole)
    under = deepcopy(f["layers"][0])
    under.update(strategy="CENTER_WALK", role="UNDERLAY")
    for p in under["paths"]:
        p["path_id"] += "u"
    f["layers"][0]["order"] = 1
    f["layers"].insert(0, under)
    yield "unsafe-hidden", "supported", [f], dict(hidden=True), {}
    safe = deepcopy(f)
    safe["layers"][0]["paths"] = [
        path("U1", [(1, 1), (3, 1)]),
        path("U2", [(5, 1), (8, 1)]),
    ]
    yield "future-covered-travel", "supported", [safe], dict(hidden=True), {}
    yield "visible-connector", "supported", [a], dict(direct=True), {}
    for n in ("center", "multiple-layers", "hole", "raster_hole", "collision"):
        p = json.loads(
            (ROOT / f"outputs/phase7/{n}/layered_stitch_plan.json").read_text()
        )
        yield n, p["status"], [p], dict(include_review=True), {}
    from benchmark_phase7 import cases as local_cases
    from stitchai_engine.layered import plan

    for n, status, g, strategy, args in local_cases():
        if n in ("curve", "concave", "islands", "tiny", "fragmented-jpeg"):
            p = plan(g, strategy, **({"neighbors": []} | args))
            yield n, status, [p], {}, {}
    data = ROOT / "outputs/phase6/reference"
    paths = [p["path"] for p in json.loads((data / "stitch_paths.json").read_text())]
    ref = region(paths, box(-15, -10, 15, 10), "tatami")
    ref["profile"].update(minimum=0.5, maximum=4.0)
    yield "tatami-rectangle", "supported", [ref], dict(direct=True), {}
    satin = json.loads(
        (ROOT / "outputs/phase7/center/layered_stitch_plan.json").read_text()
    )
    running = region(
        [path("border", [(33, 0), (35, 0)], "border", "blue")], box(32, -1, 36, 1)
    )
    yield "mixed-strategies", "supported", [ref, satin, running], {}, dict(
        regions=[(ref["region"], satin["region"])]
    )
    p = deepcopy(colors[1])
    p["compensated"] = p["original"] = mapping(box(0, -1, 4, 1))
    yield "overlap", "review", [colors[0], p], {}, {}
    p = deepcopy(colors[1])
    p["status"] = "unsupported"
    yield "partial-unsupported", "review", [colors[0], p], dict(partial=True), {}
    yield "complete-unsupported", "unsupported", [colors[0], p], {}, {}
    # A nontrivial cap on candidate evaluations for an intentionally fragmented design.
    paths = [path(f"P{i}", [(i, 0), (i + 0.5, 0)]) for i in range(200)]
    yield "200-paths", "supported", [region(paths, box(-1, -1, 201, 1))], dict(
        candidates=8
    ), {}

    threads = [
        region(
            [path(f"T{i}", [(i * 2, 0), (i * 2 + 1, 0)], f"R{i}", f"thread-{i}")],
            box(i * 2, 0, i * 2 + 1, 1),
        )
        for i in range(64)
    ]
    yield "64-threads", "supported", threads, dict(candidates=8), {}
    yield "edge-budget", "invalid", colors, dict(max_edges=2), dict(
        color_order=["red", "blue"]
    )


def main():
    OUT.mkdir(exist_ok=True)
    records = []
    for name, expected, plans, kw, constraints in cases():
        cfg = SequencingConfig(**kw)
        baseline_start = perf_counter()
        sequence(plans, replace(cfg, optimized=False), constraints)
        baseline_seconds = perf_counter() - baseline_start
        optimized_start = perf_counter()
        untraced = sequence(plans, cfg, constraints)
        optimized_seconds = perf_counter() - optimized_start
        tracemalloc.start()
        begin = perf_counter()
        r = sequence(plans, cfg, constraints)
        elapsed = perf_counter() - begin
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        b = r.get("baseline", {}).get("validation", {})
        v = r.get("validation", {})
        reduction = (
            (1 - v["objective"] / b["objective"]) if b.get("objective") else None
        )
        records.append(
            dict(
                case=name,
                expected=expected,
                status=r["status"],
                regions=len(plans),
                paths=sum(len(l["paths"]) for p in plans for l in p["layers"]),
                baseline=b,
                optimized=v,
                order=r.get("order", []),
                objective_reduction=reduction,
                seconds=elapsed,
                baseline_only_untraced_seconds=baseline_seconds,
                optimized_untraced_seconds=optimized_seconds,
                deterministic=untraced == r,
                traced_python_peak_bytes=peak,
                reasons=r.get("errors", []) + r.get("reviews", []),
                exclusions=r.get("excluded", []),
            )
        )
        if name in (
            "same-color-routing",
            "alternating-colors",
            "future-covered-travel",
            "reinforcement",
            "multiple-layers",
            "tatami-rectangle",
        ):
            diagnostics(OUT / name, plans, r)
    friendly = {"same-color-routing", "alternating-colors"}
    dump(
        OUT / "benchmark_summary.json",
        dict(
            cases=records,
            agreement=sum(c["expected"] == c["status"] for c in records) / len(records),
            designated_cases=sorted(friendly),
            median_objective_reduction=median(
                c["objective_reduction"] for c in records if c["case"] in friendly
            ),
        ),
    )


if __name__ == "__main__":
    main()
