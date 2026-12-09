"""Labeled digital machine-export references. External reader is optional."""

from dataclasses import replace
from io import BytesIO
from time import perf_counter
import json
import tracemalloc
from pathlib import Path
from shapely.geometry import box
from benchmark_phase8 import path, region, references
from stitchai_engine.stai import make_document, canonical, parse, verify
from stitchai_engine.machine_export import Profile, compile_export, export
from stitchai_engine.dst_reader import decode

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/phase9"


def line(name, coords, geom=None, **settings):
    if geom is None:
        xs, ys = zip(*coords)
        geom = box(min(xs) - 1, min(ys) - 1, max(xs) + 1, max(ys) + 1)
    return make_document(
        name,
        [region([path("p", coords)], geom)],
        settings=settings,
        threads={"red": [215, 35, 65]},
    )


def cases():
    generic = Profile()
    trim = replace(generic, trim="three-jump")
    for name, pts in {
        "basic": [(0, 0), (3, 0)],
        "rounding": [(0, 0), (1.04, 0.06), (2.06, 0.14), (3.04, 0.26)],
        "asymmetric": [(-2, 1), (-2, 4), (1, 4)],
        "long-jump": [(30, 0), (31, 0)],
        "negative": [(-10, -3), (-9, -4)],
        "closed": [(0, 0), (3, 0), (3, 3), (0, 0)],
        "half-grid": [(0, 0), (1.05, -1.05)],
        "diagonal": [(0, 0), (4, 4)],
    }.items():
        yield name, "exported", line(name, pts, optimized=False), generic
    basic = line("basic", [(0, 0), (3, 0)])
    yield "hoop", "rejected", basic, replace(generic, width=4)
    yield "margin", "rejected", basic, replace(generic, width=8, margin=1.1)
    yield "origin", "rejected", basic, replace(generic, origin_x=50)
    yield "short-limit", "rejected", basic, replace(generic, minimum=4)
    yield "long-limit", "rejected", basic, replace(generic, maximum=2)
    yield "record-limit", "rejected", basic, replace(generic, records=1)
    yield "stop", "rejected", line("stop", [(0, 0), (2, 0)], stop=True), generic
    yield "tolerance", "rejected", line("q", [(0, 0), (1.04, 0)]), replace(
        generic, tolerance=0.01
    )
    yield "near-hole", "rejected", line(
        "near", [(1, 1.04), (4, 1.04)], box(0, 0, 5, 3).difference(box(2, 0.5, 3, 1.02))
    ), generic
    yield "overflow", "rejected", line(
        "edge", [(1, 1.04), (4, 1.04)], box(0, 1.02, 5, 3)
    ), generic
    _, colors = references()
    rgb = {"red": [255, 0, 0], "blue": [0, 0, 255]}
    revisit = make_document(
        "revisit",
        colors[:3],
        constraints={"region_order": ["0", "1", "2"]},
        threads=rgb,
    )
    yield "red-blue-red", "exported", revisit, trim
    yield "strict-trim", "rejected", revisit, generic
    yield "tiny-trim-limit", "rejected", revisit, replace(trim, jump_limit=1)
    yield "diagnostic-trim", "rejected", revisit, replace(trim, trim="diagnostic-omit")
    for name, status in [
        ("source-review", "review"),
        ("source-unsupported", "unsupported"),
    ]:
        p = region([path("A", [(0, 0), (1, 0)])])
        p["status"] = status
        yield name, "rejected", make_document(name, [p]), generic
    colors[1]["status"] = "unsupported"
    yield "partial", "rejected", make_document(
        "partial", colors[:2], settings={"partial": True}
    ), generic
    yield "dependency", "rejected", make_document(
        "bad", basic["plans"], constraints={"paths": [["missing", "p"]]}
    ), generic
    for name in (
        "center",
        "multiple-layers",
        "hole",
        "raster_hole",
        "sparse",
        "zigzag",
    ):
        p = json.loads(
            (ROOT / f"outputs/phase7/{name}/layered_stitch_plan.json").read_text()
        )
        yield name, (
            "exported" if name in ("center", "sparse", "zigzag") else "rejected"
        ), make_document(name, [p]), trim
    from benchmark_phase7 import cases as local_cases
    from stitchai_engine.layered import plan

    for name, _, g, strategy, opts in local_cases():
        if name in ("curve", "rounded", "variable", "islands", "fragmented-jpeg"):
            p = plan(g, strategy, **({"neighbors": []} | opts))
            yield name, "rejected", make_document(name, [p]), trim
    yield "large", "exported", line(
        "large", [(i % 2, i * 0.1) for i in range(1000)]
    ), replace(generic, height=250)


def external(data, decoded):
    try:
        from pyembroidery import EmbPattern
    except ImportError:
        return "unavailable"
    from pyembroidery.DstReader import read

    pattern = EmbPattern()
    read(BytesIO(data), pattern, {"trim_at": 1000000, "clipping": False})
    expected = [
        (x, -y, {"STITCH": 0, "JUMP": 1, "COLOR_CHANGE": 5, "END": 4}[op])
        for (op, _, _), (x, y) in zip(decoded["rows"], decoded["points"][1:])
    ]
    return "matched" if [tuple(s) for s in pattern.stitches] == expected else "mismatch"


def main():
    results = []
    for name, expected, doc, cfg in cases():
        t = perf_counter()
        tracemalloc.start()
        try:
            data, decoded, steps, chart, stats = compile_export(doc, cfg)
            interop = external(data, decoded)
            if interop == "mismatch":
                raise RuntimeError("external reader mismatch " + name)
            assert compile_export(verify(parse(canonical(doc))), cfg)[0] == data
            result = dict(
                actual="exported", external_reader=interop, roundtrip=True, **stats
            )
        except ValueError as exc:
            result = dict(actual="rejected", reason=str(exc))
        finally:
            peak = tracemalloc.get_traced_memory()[1]
            tracemalloc.stop()
        results.append(
            dict(
                name=name,
                expected=expected,
                input_commands=len(doc["commands"]),
                seconds=perf_counter() - t,
                traced_peak_bytes=peak,
                **result,
            )
        )
        artifact=export(doc,OUT/name,cfg)
        if artifact["status"]!=result["actual"]:
            raise RuntimeError("artifact and measured export status disagree: "+name)
    reference = compile_export(
        line("malformed reference", [(0, 0), (3, 0)]), Profile()
    )[0]
    for name, payload in [
        ("truncated-header", reference[:400]),
        ("missing-end", reference[:-3]),
        ("trailing-record", reference + reference[-3:]),
        ("reserved-control", reference[:514] + bytes([67]) + reference[515:]),
    ]:
        t = perf_counter()
        tracemalloc.start()
        try:
            decode(payload)
            result = dict(actual="accepted")
        except ValueError as exc:
            result = dict(actual="rejected", reason=str(exc))
        peak = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        results.append(
            dict(
                name=name,
                expected="rejected",
                input_bytes=len(payload),
                seconds=perf_counter() - t,
                traced_peak_bytes=peak,
                **result,
            )
        )
    (OUT / "benchmark_summary.json").write_bytes(canonical(results))
    for r in results:
        print(r["name"], r["expected"], r["actual"], r.get("reason", ""))


if __name__ == "__main__":
    main()
