"""Measured simulation cases. Historical fixtures are shipped in the project archive."""

import hashlib, json, tracemalloc, time
from pathlib import Path
from time import perf_counter
from stitchai_engine.simulation import build, load_scene
from stitchai_engine.simulation_render import render
from stitchai_engine.simulation_cli import generate, viewer
from stitchai_engine.stai import canonical, make_document
from benchmark_phase8 import references

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "outputs/phase9"
OUT = ROOT / "outputs/phase10"


def fixture(p):
    return (
        dict(
            stai=p / "design.stai",
            dst=p / "design.dst",
            chart=p / "thread_chart.json",
            manifest=p / "export_manifest.json",
        )
        if (p / "design.dst").exists()
        else dict(stai=p / "design.stai")
    )


def synthetic(n):
    return build(
        f"{n:,} stitch reference",
        "synthetic",
        (
            dict(
                op="STITCH",
                point=[
                    ((i // 100) % 200) * 0.35
                    + ((i % 100) if (i // 100) % 2 == 0 else 99 - i % 100) * 0.04,
                    (i % 2) * 2 + (i // 20000) * 2,
                ],
                color="A",
            )
            for i in range(1, n + 1)
        ),
        {"A": [72, 100, 163]},
    )


def main():
    OUT.mkdir(exist_ok=True)
    records = []
    cases = [
        (p.name, fixture(p), "inspectable")
        for p in sorted(SRC.iterdir())
        if (p / "design.stai").exists() and p.name != "cli-center"
    ]
    cases.extend(
        [
            ("standalone", dict(dst=SRC / "red-blue-red/design.dst"), "inspectable"),
            (
                "resource-limit",
                dict(dst=SRC / "long-jump/design.dst", limit=1),
                "rejected",
            ),
        ]
    )
    for label, name in [
        ("reinforcement", "reinforcement"),
        ("hidden", "future-covered-travel"),
    ]:
        from benchmark_phase8 import cases as upstream

        for case, _, plans, kw, constraints in upstream():
            if case == name:
                native = OUT / (label + ".stai")
                native.write_bytes(
                    canonical(make_document(label, plans, kw, constraints))
                )
                cases.append((label, dict(stai=native), "inspectable"))
                break
    for name, args, expected in cases:
        tracemalloc.start()
        start = perf_counter()
        try:
            scene = load_scene(**args)
            built = perf_counter() - start
            timings = {}
            identical = True
            for mode in ("technical", "realistic"):
                t = perf_counter()
                im = render(scene, mode, 256)
                timings[mode] = perf_counter() - t
                identical &= im.tobytes() == render(scene, mode, 256).tobytes()
            record = dict(
                actual="inspectable",
                input=scene["kind"],
                source_status=scene["source_status"],
                export_status=scene["export_status"],
                commands=len(scene["events"]),
                stats=scene["stats"],
                blocks=len(scene["blocks"]),
                seconds=timings,
                build_seconds=built,
                resolution=256,
                deterministic=identical,
                warnings=scene["warnings"],
                source_geometry=bool(scene["regions"]),
            )
        except ValueError as exc:
            record = dict(actual="rejected", reason=str(exc))
        record["peak_python_bytes"] = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        records.append(dict(name=name, expected=expected, **record))
        if name in (
            "multiple-layers",
            "red-blue-red",
            "asymmetric",
            "basic",
            "hole",
            "near-hole",
            "rounding",
            "standalone",
            "long-jump",
            "hidden",
            "reinforcement",
        ):
            generate(scene, OUT / name, size=768)
    (OUT / "benchmark_summary.json").write_bytes(canonical(records))
    performance = []
    for n in (1000, 10000, 50000, 100000):
        tracemalloc.start()
        t = perf_counter()
        scene = synthetic(n)
        elapsed = perf_counter() - t
        peak = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        timings = {}
        for size in (1024, 2048):
            for mode in ("technical", "realistic"):
                t = perf_counter()
                render(scene, mode, size)
                timings[f"{size}_{mode}_seconds"] = perf_counter() - t
        performance.append(
            dict(
                stitches=n,
                build_seconds=elapsed,
                scene_bytes=len(canonical(scene)),
                scene_peak_python_bytes=peak,
                **timings,
            )
        )
        if n == 10000:
            (OUT / "interactive-10000.html").write_text(viewer(scene))
    (OUT / "performance.json").write_bytes(canonical(performance))


if __name__ == "__main__":
    main()
