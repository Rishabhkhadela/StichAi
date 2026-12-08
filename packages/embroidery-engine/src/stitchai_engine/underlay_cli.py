import argparse, json, time, tracemalloc
from pathlib import Path
from shapely.geometry import Polygon, MultiPolygon
from .image import load_image
from .segmentation import segment_image, SegmentationConfig
from .vectorization import vectorize_segmentation
from .vectorization_models import VectorizationResult, VectorizationConfig
from .satin_cli import _source_region, _raster_skeleton
from .satin_generation import (
    generate_satin_for_region,
    generate_satin_from_explicit_rails,
)
from .layered import profile, plan
from .layered_debug import render


def main(argv=None):
    p = argparse.ArgumentParser()
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--input", type=Path)
    src.add_argument("--vector-json", type=Path)
    p.add_argument("--region-id")
    p.add_argument("--list-regions", action="store_true")
    size = p.add_mutually_exclusive_group()
    size.add_argument("--width-mm", type=float)
    size.add_argument("--height-mm", type=float)
    p.add_argument("--top", choices=["running", "satin", "tatami"], default="tatami")
    p.add_argument("--rails-json", type=Path)
    p.add_argument(
        "--underlay",
        action="append",
        choices=["NONE", "CENTER_WALK", "EDGE_WALK", "ZIGZAG", "TATAMI"],
    )
    p.add_argument("--profile", default="neutral")
    p.add_argument("--compensation", type=float)
    for k in (
        "length",
        "spacing",
        "inset",
        "direction",
        "top_angle",
        "relative_angle",
        "zigzag_spacing",
        "left",
        "right",
        "max_stitches",
        "max_vertices",
    ):
        p.add_argument(
            "--" + k.replace("_", "-"), type=int if k.startswith("max") else float
        )
    p.add_argument("--output", type=Path, default=Path("outputs/phase7"))
    a = p.parse_args(argv)
    try:
        seg = None
        original = None
        if a.input:
            pre = load_image(a.input)
            original = pre.image
            seg = segment_image(
                pre, SegmentationConfig(max_colors=16, color_merge_delta_e=0)
            )
            v = vectorize_segmentation(
                seg,
                VectorizationConfig(
                    target_width_mm=a.width_mm, target_height_mm=a.height_mm
                ),
            )
        else:
            if a.width_mm is not None or a.height_mm is not None:
                raise ValueError("vector input already has scale")
            v = VectorizationResult.from_dict(json.loads(a.vector_json.read_text()))
        if a.list_regions:
            for reg in v.regions:
                print(reg.source_region_id, reg.color_id)
            return 0
        reg = next((r for r in v.regions if r.source_region_id == a.region_id), None)
        if reg is None:
            raise ValueError("select a valid --region-id")

        def geometry(r):
            parts = [
                Polygon(c.exterior_mm, c.interior_rings_mm)
                for c in r.geometry.components
            ]
            return parts[0] if len(parts) == 1 else MultiPolygon(parts)

        g = geometry(reg)
        neighbors = [geometry(r) for r in v.regions if r is not reg]
        options = {
            k: v
            for k, v in vars(a).items()
            if k in vars(profile()) and k != "profile" and v is not None
        }
        if a.compensation is not None:
            options.setdefault("left", a.compensation)
            options.setdefault("right", a.compensation)
        cfg = profile(a.profile, **options)
        satin = None
        if a.top == "satin":
            if a.rails_json:
                rails = json.loads(a.rails_json.read_text())
                satin = generate_satin_from_explicit_rails(
                    rails["rail_a_mm"],
                    rails["rail_b_mm"],
                    polygon=g,
                    source_region_id=a.region_id,
                    color_id=reg.color_id,
                )
            elif seg is not None:
                graph, widths, _ = _raster_skeleton(
                    _source_region(seg, a.region_id), v.coordinate_transform
                )
                satin = generate_satin_for_region(reg, graph, observed_widths_mm=widths)
        tracemalloc.start()
        start = time.perf_counter()
        try:
            result = plan(
                g,
                a.top,
                cfg=cfg,
                underlays=a.underlay,
                satin=satin,
                neighbors=neighbors,
                region=a.region_id,
                color=reg.color_id,
                fragmented=reg.quality_assessment.classification
                == "potential_compression_artifact",
            )
            timing = dict(
                seconds=time.perf_counter() - start,
                python_peak_bytes=tracemalloc.get_traced_memory()[1],
            )
        finally:
            tracemalloc.stop()
        render(a.output, result, original, neighbors, timing)
        print(result["status"])
        return 0 if result["status"] == "supported" else 2
    except (ValueError, KeyError, OSError) as exc:
        print(str(exc))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
