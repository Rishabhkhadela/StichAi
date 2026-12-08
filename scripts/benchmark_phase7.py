"""Synthetic, labeled Phase 7 measurements including intentional rejection cases."""

import json, time, tracemalloc, math
from pathlib import Path
from shapely.geometry import Polygon, MultiPolygon, box, Point, LineString
from stitchai_engine.layered import plan, profile
from stitchai_engine.layered_debug import render
from stitchai_engine.satin_generation import (
    generate_satin_from_explicit_rails,
    generate_satin_from_centerline,
)
from stitchai_engine.image import load_image
from stitchai_engine.segmentation import segment_image, SegmentationConfig
from stitchai_engine.vectorization import vectorize_segmentation
from stitchai_engine.vectorization_models import VectorizationConfig
from benchmark_phase5 import _parallel_polygon

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/phase7"


def cases():
    rect = box(0, 0, 30, 20)
    col = box(0, -2, 30, 2)
    hole = rect.difference(box(8, 4, 12, 12))

    def satin(g, a, b):
        return generate_satin_from_explicit_rails(
            a, b, polygon=g, source_region_id="region-layer", color_id="color-fill"
        )

    straight = satin(col, [(0, -2), (30, -2)], [(0, 2), (30, 2)])
    for n, k in [("center", "CENTER_WALK"), ("zigzag", "ZIGZAG")]:
        yield (
            n,
            "supported",
            col,
            "satin",
            dict(satin=straight, underlays=[k], cfg=profile(left=0.2, right=0.2)),
        )
    for n, line, g in [
        (
            "curve",
            [(20 * math.cos(i / 100), 20 * math.sin(i / 100)) for i in range(101)],
            None,
        ),
        ("rounded", [(2, 0), (28, 0)], LineString(((2, 0), (28, 0))).buffer(2)),
    ]:
        g = g if g is not None else _parallel_polygon(line, 1.5)
        s = generate_satin_from_centerline(
            line, polygon=g, source_region_id="region-layer", color_id="color-fill"
        )
        yield (
            n,
            "supported",
            g,
            "satin",
            dict(satin=s, underlays=["CENTER_WALK"], cfg=profile(left=0.1, right=0.1)),
        )
    for n, b in [
        ("taper", [(0, 2), (30, 1)]),
        ("variable", [(0, 1), (15, 3), (30, 1)]),
    ]:
        a = [(0, -1), (30, -1)]
        g = Polygon(a + b[::-1])
        yield (
            n,
            "supported",
            g,
            "satin",
            dict(
                satin=satin(g, a, b),
                cfg=profile(left=0.1, right=0.1),
                underlays=["ZIGZAG"],
            ),
        )
    yield "edge", "supported", rect, "tatami", dict(underlays=["EDGE_WALK"])
    yield (
        "sparse",
        "supported",
        rect,
        "tatami",
        dict(underlays=["TATAMI"], cfg=profile(inset=0, length=3, relative_angle=0)),
    )
    yield "disk", "supported", Point(0, 0).buffer(8), "tatami", dict(underlays=["NONE"])
    yield (
        "concave",
        "supported",
        rect.difference(box(12, 8, 31, 21)),
        "tatami",
        dict(underlays=["EDGE_WALK"]),
    )
    yield (
        "hole",
        "supported",
        hole,
        "tatami",
        dict(underlays=["EDGE_WALK"], cfg=profile(left=0.2, right=0.2, holes=True)),
    )
    yield (
        "multiple-holes",
        "supported",
        hole.difference(box(16, 4, 20, 12)),
        "tatami",
        dict(underlays=["NONE"]),
    )
    yield (
        "islands",
        "supported",
        MultiPolygon([rect, box(35, 0, 45, 10)]),
        "tatami",
        dict(underlays=["EDGE_WALK"]),
    )
    yield (
        "corridor",
        "review",
        box(0, 0, 6, 4).union(box(6, 1.96, 10, 2.04)).union(box(10, 0, 16, 4)),
        "tatami",
        dict(underlays=["EDGE_WALK"]),
    )
    yield "tiny", "unsupported", box(0, 0, 0.1, 0.1), "tatami", {}
    for n, x, status in [("adjacent", 31, "supported"), ("collision", 30.1, "review")]:
        yield (
            n,
            status,
            rect,
            "tatami",
            dict(
                underlays=["NONE"],
                cfg=profile(right=0.2),
                neighbors=[box(x, 0, x + 3, 20)],
            ),
        )
    yield "excessive", "unsupported", rect, "tatami", dict(cfg=profile(right=2))
    yield "branched", "unsupported", rect.union(box(12, -8, 16, 25)), "satin", {}
    yield (
        "multiple-layers",
        "supported",
        rect,
        "tatami",
        dict(underlays=["EDGE_WALK", "TATAMI"]),
    )
    yield "complexity", "unsupported", rect, "tatami", dict(cfg=profile(max_stitches=5))
    yield "running", "supported", rect, "running", {}
    img = load_image(ROOT / "datasets/synthetic/phase5/fragmented_jpeg.jpg")
    v = vectorize_segmentation(
        segment_image(img, SegmentationConfig(max_colors=16, color_merge_delta_e=0)),
        VectorizationConfig(target_width_mm=40),
    )
    region = v.regions[0]
    parts = [
        Polygon(c.exterior_mm, c.interior_rings_mm) for c in region.geometry.components
    ]
    yield (
        "fragmented-jpeg",
        "review",
        parts[0] if len(parts) == 1 else MultiPolygon(parts),
        "tatami",
        dict(
            fragmented=True,
            region=region.source_region_id,
            color=region.color_id,
            underlays=["NONE"],
        ),
    )


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for name, expected, g, kind, kw in cases():
        start = time.perf_counter()
        tracemalloc.start()
        try:
            r = plan(g, kind, **({"neighbors": []} | kw))
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        timing = dict(seconds=time.perf_counter() - start, python_peak_bytes=peak)
        rows.append(
            dict(
                case=name,
                expected=expected,
                actual=r["status"],
                top=kind,
                strategies=r["strategies"],
                profile=r["profile"],
                coverage=r["coverage"],
                stats={k: v for k, v in r["statistics"].items() if k != "density_grid"},
                issues=r["issues"],
                **timing,
            )
        )
        if name in (
            "center",
            "edge",
            "sparse",
            "multiple-layers",
            "collision",
            "zigzag",
            "hole",
        ):
            render(OUT / name, r, neighbors=kw.get("neighbors", []), timing=timing)
    (OUT / "benchmark_summary.json").write_text(
        json.dumps(rows, indent=2, allow_nan=False)
    )
    print(
        [
            (r["case"], r["actual"], r["issues"])
            for r in rows
            if r["actual"] != r["expected"]
        ]
    )


if __name__ == "__main__":
    main()
