"""Run bounded tatami planning for explicitly selected artwork regions."""

import argparse
import hashlib
import json
import time
import tracemalloc
from pathlib import Path
from shapely.geometry import Polygon, MultiPolygon
from .image import load_image
from .segmentation import SegmentationConfig, segment_image
from .vectorization import vectorize_segmentation
from .vectorization_models import VectorizationConfig, VectorizationResult
from .tatami import generate_tatami
from .tatami_models import TatamiFillConfig
from .tatami_debug import OWNED, render, write_json


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    inp = p.add_mutually_exclusive_group(required=True)
    inp.add_argument("--input", type=Path)
    inp.add_argument("--vector-json", type=Path)
    p.add_argument("--region-id", action="append", default=[])
    p.add_argument("--list-regions", action="store_true")
    size = p.add_mutually_exclusive_group()
    size.add_argument("--width-mm", type=float)
    size.add_argument("--height-mm", type=float)
    angles = p.add_mutually_exclusive_group()
    angles.add_argument("--angle", type=float, default=0)
    angles.add_argument("--auto-angle", action="store_true")
    base = TatamiFillConfig()
    for k in (
        "row_spacing",
        "target_length",
        "minimum_length",
        "maximum_length",
        "minimum_coverage",
        "stagger_cycle",
        "max_rows",
        "max_intervals",
        "max_stitches",
        "max_vertices",
    ):
        v = getattr(base, k)
        p.add_argument("--" + k.replace("_", "-"), default=v, type=type(v))
    p.add_argument("--reverse", action="store_true")
    p.add_argument("--output", type=Path, default=Path("outputs/phase6"))
    args = p.parse_args(argv)
    try:
        if len(args.region_id) > 16:
            raise ValueError("select at most 16 regions per run")
        if not args.list_regions and not args.region_id:
            raise ValueError("specify --region-id or --list-regions")
        cfg = TatamiFillConfig(
            **{k: getattr(args, k) for k in vars(base) if k != "angle"},
            angle=None if args.auto_angle else args.angle,
        )
        original = None
        if args.vector_json:
            if args.vector_json.stat().st_size > 64 * 1024 * 1024:
                raise ValueError("vector JSON exceeds 64 MiB limit")
            if args.width_mm or args.height_mm:
                raise ValueError("vector JSON already defines millimeters")
            vectors = VectorizationResult.from_dict(
                json.loads(args.vector_json.read_text(encoding="utf-8"))
            )
        else:
            pre = load_image(args.input)
            original = pre.image
            seg = segment_image(
                pre, SegmentationConfig(max_colors=16, color_merge_delta_e=0)
            )
            vectors = vectorize_segmentation(
                seg,
                VectorizationConfig(
                    target_width_mm=args.width_mm,
                    target_height_mm=args.height_mm,
                    max_regions=1000,
                ),
            )
        by_id = {r.source_region_id: r for r in vectors.regions}
        if args.list_regions:
            for id_, r in by_id.items():
                print(id_, r.color_id)
            return 0
        if any(id_ not in by_id for id_ in args.region_id):
            raise ValueError("unknown selected region")
        dest = args.output
        dest.mkdir(parents=True, exist_ok=True)
        manifest = dest / ".tatami-manifest.json"
        new = set()
        statuses = {}
        batch = []
        for id_ in dict.fromkeys(args.region_id):
            region = by_id[id_]
            polys = [
                Polygon(c.exterior_mm, c.interior_rings_mm)
                for c in region.geometry.components
            ]
            geometry = polys[0] if len(polys) == 1 else MultiPolygon(polys)
            directory = (
                dest
                if len(args.region_id) == 1
                else dest / ("region-" + hashlib.sha256(id_.encode()).hexdigest()[:20])
            )
            tracing = tracemalloc.is_tracing()
            if not tracing:
                tracemalloc.start()
            start = time.perf_counter()
            try:
                stages = {}
                result = generate_tatami(
                    geometry,
                    cfg,
                    source_region_id=id_,
                    color_id=region.color_id,
                    timings=stages,
                    fragmented=region.quality_assessment.classification
                    == "potential_compression_artifact",
                )
                timing = dict(
                    stages=stages,
                    generation_and_validation_seconds=time.perf_counter() - start,
                    python_peak_bytes=tracemalloc.get_traced_memory()[1],
                )
            finally:
                if not tracing:
                    tracemalloc.stop()
            render(directory, geometry, result, original, timing)
            new.update((directory / n).relative_to(dest).as_posix() for n in OWNED)
            statuses[id_] = result.status
            batch.append(result.statistics)
        if len(batch) > 1:
            write_json(
                dest / "stitch_statistics.json",
                dict(
                    source_region_count=len(batch),
                    supported_region_count=sum(
                        v == "supported" for v in statuses.values()
                    ),
                    review_region_count=sum(v == "review" for v in statuses.values()),
                    unsupported_region_count=sum(
                        v == "unsupported" for v in statuses.values()
                    ),
                    movements=sum(s["movements"] for s in batch),
                    path_count=sum(s["path_count"] for s in batch),
                    regions=statuses,
                ),
            )
            new.add("stitch_statistics.json")
        if manifest.is_file():
            for rel in set(json.loads(manifest.read_text())) - new:
                path = dest / rel
                if (
                    path.name in OWNED
                    and path.resolve().is_relative_to(dest.resolve())
                    and path.is_file()
                ):
                    path.unlink()
        write_json(manifest, sorted(new))
        print(json.dumps(statuses, sort_keys=True))
        return 0 if all(v == "supported" for v in statuses.values()) else 2
    except (ValueError, KeyError, OSError) as exc:
        print(f"ERROR: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
