"""Labeled synthetic tatami benchmark. Run from an installed StitchAI checkout."""

import json
import math
import statistics
import time
import tracemalloc
from pathlib import Path
from dataclasses import asdict
from shapely.geometry import (
    box,
    Point,
    Polygon,
    MultiPolygon,
    LineString,
    GeometryCollection,
)
from shapely.affinity import rotate, scale
from stitchai_engine.tatami import generate_tatami, components
from stitchai_engine.tatami_models import TatamiFillConfig
from stitchai_engine.tatami_validation import coverage_shapes
from stitchai_engine.tatami_debug import render
from stitchai_engine.image import load_image
from stitchai_engine.segmentation import segment_image, SegmentationConfig
from stitchai_engine.vectorization import vectorize_segmentation
from stitchai_engine.vectorization_models import VectorizationConfig

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/phase6"


def fixtures():
    rect = box(-15, -10, 15, 10)
    circle = Point(0, 0).buffer(8, quad_segs=32)
    star = Polygon(
        [
            (
                (9 if i % 2 == 0 else 4) * math.cos(i * math.pi / 5),
                (9 if i % 2 == 0 else 4) * math.sin(i * math.pi / 5),
            )
            for i in range(10)
        ]
    )
    return [
        ("reference", rect, dict(stagger_cycle=1), "supported"),
        ("staggered", rect, {}, "supported"),
        ("rotated", rotate(rect, 37), dict(angle=37), "supported"),
        ("disk", circle, {}, "supported"),
        ("ellipse", scale(circle, 1.4, 0.65), dict(angle=None), "supported"),
        ("triangle", Polygon([(0, 0), (18, 0), (9, 14)]), {}, "review"),
        ("L-shape", box(0, 0, 12, 12).difference(box(4, 4, 13, 13)), {}, "supported"),
        ("U-shape", box(0, 0, 16, 14).difference(box(4, 4, 12, 15)), {}, "supported"),
        ("star", star, {}, "review"),
        ("donut", circle.difference(Point(0, 0).buffer(3)), {}, "supported"),
        (
            "rectangular-hole",
            rect.difference(box(-3, -2, 3, 2)),
            dict(stagger_cycle=1),
            "supported",
        ),
        (
            "two-holes",
            rect.difference(box(-9, -4, -5, 4).union(box(3, -2, 7, 2))),
            {},
            "supported",
        ),
        (
            "islands",
            MultiPolygon([box(0, 0, 8, 4), box(10, 1, 15, 5)]),
            {},
            "supported",
        ),
        (
            "narrow-neck",
            box(0, 0, 6, 4).union(box(6, 1.96, 10, 2.04)).union(box(10, 0, 16, 4)),
            {},
            "review",
        ),
        ("tiny-island", MultiPolygon([rect, box(18, 0, 18.2, 0.2)]), {}, "review"),
        ("thin-strip", box(0, 0, 8, 0.12), {}, "unsupported"),
        (
            "self-intersection",
            Polygon([(0, 0), (3, 3), (0, 3), (3, 0)]),
            {},
            "unsupported",
        ),
        ("complexity-limit", rect, dict(max_stitches=100), "unsupported"),
        (
            "logo",
            box(0, 0, 16, 8).union(box(4, 8, 12, 11)).difference(box(3, 2, 6, 5)),
            dict(angle=None),
            "supported",
        ),
    ]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    extra = {}
    tests = fixtures()
    old = ROOT / "datasets/synthetic/phase5/fragmented_jpeg.jpg"
    t = time.perf_counter()
    seg = segment_image(
        load_image(old), SegmentationConfig(max_colors=16, color_merge_delta_e=0)
    )
    v = vectorize_segmentation(
        seg, VectorizationConfig(target_width_mm=40, max_regions=1000)
    )
    region = v.regions[0]
    arr = [
        Polygon(c.exterior_mm, c.interior_rings_mm) for c in region.geometry.components
    ]
    tests.append(
        ("fragmented-jpeg", MultiPolygon(arr) if len(arr) > 1 else arr[0], {}, "review")
    )
    extra.update(
        jpeg_source=str(old.relative_to(ROOT)),
        jpeg_selected=region.source_region_id,
        jpeg_vector_region_count=len(v.regions),
        jpeg_preprocess_seconds=time.perf_counter() - t,
    )
    for name, geom, overrides, expected in tests:
        cfg = TatamiFillConfig(**overrides)
        kwargs = (
            {}
            if name != "fragmented-jpeg"
            else dict(
                source_region_id=region.source_region_id,
                color_id=region.color_id,
                fragmented=len(v.regions) > 16,
            )
        )
        tracemalloc.start()
        t = time.perf_counter()
        try:
            r = generate_tatami(geom, cfg, **kwargs)
            dt = time.perf_counter() - t
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        row = dict(
            case=name,
            expected=expected,
            actual=r.status,
            angle=r.angle,
            coverage=r.coverage,
            statistics=r.statistics,
            validation=r.validation,
            seconds=dt,
            python_peak_bytes=peak,
            correct=r.status == expected,
        )
        rows.append(row)
        if name in ("reference", "rectangular-hole", "logo", "staggered"):
            render(
                OUT / name,
                geom,
                r,
                None,
                dict(generation_and_validation_seconds=dt, python_peak_bytes=peak),
            )
        if name == "staggered":
            records = []
            for flag in (False, True):
                times = []
                for _ in range(3):
                    start = time.perf_counter()
                    _, raw, *_ = coverage_shapes(
                        components(geom), r.paths, cfg.row_spacing, merge_runs=flag
                    )
                    times.append(time.perf_counter() - start)
                records.append(
                    dict(
                        merged=flag,
                        median_seconds=statistics.median(times),
                        raw_area_mm2=raw.area,
                    )
                )
            extra["coverage_union_comparison"] = records
    (OUT / "benchmark_summary.json").write_text(
        json.dumps(dict(cases=rows, **extra), indent=2, allow_nan=False)
    )
    print([(r["case"], r["actual"], r["correct"]) for r in rows])


if __name__ == "__main__":
    main()
