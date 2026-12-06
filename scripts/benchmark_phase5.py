"""Deterministic synthetic satin benchmark; writes review data under outputs/phase5."""
from __future__ import annotations

import io
import json
import math
import time
import tracemalloc
from dataclasses import asdict
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from shapely.geometry import Polygon

from stitchai_engine.geometry_analysis import analyze_skeleton_widths
from stitchai_engine.image import load_image
from stitchai_engine.satin_centerline import build_skeleton_graph
from stitchai_engine.satin_generation import generate_satin_for_region, generate_satin_from_centerline, generate_satin_from_explicit_rails
from stitchai_engine.satin_models import SatinStitchConfig
from stitchai_engine.segmentation import SegmentationConfig, segment_image
from stitchai_engine.vectorization import vectorize_segmentation
from stitchai_engine.vectorization_cli import _process_peak_working_set
from stitchai_engine.vectorization_models import VectorizationConfig
from stitchai_engine.satin_cli import main as satin_cli

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "datasets" / "synthetic" / "phase5"
OUT = ROOT / "outputs" / "phase5"


def measure(name, mode, operation, *, metadata=None):
    tracemalloc.start(); tracemalloc.reset_peak(); started = time.perf_counter()
    measured = operation()
    elapsed = time.perf_counter() - started; _, peak = tracemalloc.get_traced_memory(); tracemalloc.stop()
    result, measured_metadata = measured if isinstance(measured, tuple) else (measured, {})
    metadata = {**(metadata or {}), **(measured_metadata or {})}
    return {
        "case": name, "mode": mode, "status": result.status,
        "runtime_seconds": elapsed, "python_tracemalloc_peak_bytes": peak,
        "process_peak_working_set_bytes": _process_peak_working_set(),
        "source_region_count": len(result.assessments) or result.statistics.unsupported_region_count or len(result.columns),
        "satin_column_count": result.statistics.satin_column_count,
        "unsupported_region_count": result.statistics.unsupported_region_count,
        "stitch_movement_count": result.statistics.stitch_movement_count,
        "needle_position_count": result.statistics.needle_position_count,
        "geometric_path_length_mm": result.statistics.total_geometric_path_length_mm,
        "same_rail_spacing_mean_mm": result.statistics.mean_same_rail_spacing_mm,
        "width_min_max_mm": [result.statistics.minimum_column_width_mm, result.statistics.maximum_column_width_mm],
        "validation_passed": result.validation.passed,
        "validation_errors": list(result.validation.errors),
        "warnings": [asdict(w) for w in result.warnings], "metadata": metadata or {},
    }


def _json_fixture(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def _poly(payload):
    p = payload["polygon"]
    return Polygon(p["exterior_mm"], p.get("holes_mm", ()))


def _sine_centerline():
    return tuple((float(x), float(4.0 * math.sin(2 * math.pi * x / 30.0))) for x in np.linspace(0, 30, 151))


def _parallel_polygon(centerline, half_width=2.0):
    normal = []
    for i in range(len(centerline)):
        a, b = centerline[max(0, i - 1)], centerline[min(len(centerline) - 1, i + 1)]
        dx, dy = b[0] - a[0], b[1] - a[1]; length = math.hypot(dx, dy)
        normal.append((-dy / length, dx / length))
    a = tuple((p[0] + half_width * n[0], p[1] + half_width * n[1]) for p, n in zip(centerline, normal))
    b = tuple((p[0] - half_width * n[0], p[1] - half_width * n[1]) for p, n in zip(centerline, normal))
    return Polygon(a + tuple(reversed(b)))


def _raster_case(path: Path, *, width_mm=40.0):
    pre = load_image(path)
    segmentation = segment_image(pre, SegmentationConfig(max_colors=16, color_merge_delta_e=0.0))
    vectorization = vectorize_segmentation(segmentation, VectorizationConfig(target_width_mm=width_mm, max_regions=1000))
    if not vectorization.regions:
        raise RuntimeError(f"no vector regions extracted from {path.name}")
    region = vectorization.regions[0]
    source = next(r for color in segmentation.color_masks for r in color.regions if r.region_id == region.source_region_id)
    x, y, width, height = source.bbox_xywh
    mask = np.zeros((pre.image.height, pre.image.width), dtype=np.bool_); mask[y:y + height, x:x + width] = source.mask
    analysis = analyze_skeleton_widths(mask, vectorization.coordinate_transform)
    graph = build_skeleton_graph(analysis.skeleton, vectorization.coordinate_transform)
    timings = {}
    result = generate_satin_for_region(region, graph, observed_widths_mm=analysis.widths_mm, timings=timings)
    return result, {"input": str(path.relative_to(ROOT)), "selected_region_id": region.source_region_id,
                    "vector_region_count": len(vectorization.regions), "quality_class": region.quality_assessment.classification,
                    "skeleton_endpoints": graph.endpoint_count, "skeleton_branches": graph.branch_point_count,
                    "suitability_classification": result.assessments[0].classification if result.assessments else None,
                    "stage_timings_seconds": timings}


def _explicit_case(payload):
    timings = {}
    result = generate_satin_from_explicit_rails(payload["rail_a_mm"], payload["rail_b_mm"],
        polygon=_poly(payload), timings=timings)
    return result, {"fixture": payload.get("description"), "stage_timings_seconds": timings}


def _sine_case(centerline, polygon):
    timings = {}
    result = generate_satin_from_centerline(centerline, polygon=polygon, timings=timings)
    return result, {"centerline_vertices": len(centerline), "synthetic_exact_geometry": True,
                    "stage_timings_seconds": timings}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    straight = _json_fixture("straight_reference.json")
    rows.append(measure("straight-reference", "explicit", lambda: _explicit_case(straight),
        metadata={"fixture": "straight_reference.json", "expected_positions": 151, "expected_movements": 150}))
    tapered = _json_fixture("tapered_column.json")
    rows.append(measure("tapered-variable-width", "explicit", lambda: _explicit_case(tapered), metadata={"fixture": "tapered_column.json"}))
    hole = _json_fixture("hole_crossing.json")
    rows.append(measure("hole-crossing-rejection", "explicit", lambda: _explicit_case(hole), metadata={"fixture": "hole_crossing.json"}))
    centerline = _sine_centerline(); curved_polygon = _parallel_polygon(centerline)
    rows.append(measure("sinusoidal-variable-column", "automatic-centerline", lambda: _sine_case(centerline, curved_polygon)))
    for name in ("straight_column.png", "curved_border.png", "tapered_variable_column.png", "simple_letter_stroke_I.png",
                 "branched_letter_A.png", "letter_O_hole.png", "wide_region.png", "fragmented_jpeg.jpg"):
        rows.append(measure(name, "automatic-raster", lambda path=FIXTURES / name: _raster_case(path)))

    # Produce the full installed-CLI artifact set for the straight source fixture.
    pre = load_image(FIXTURES / "straight_column.png")
    segmentation = segment_image(pre, SegmentationConfig(max_colors=16, color_merge_delta_e=0.0))
    vectors = vectorize_segmentation(segmentation, VectorizationConfig(target_width_mm=30.0))
    region_id = vectors.regions[0].source_region_id
    cli_dir = OUT / "straight_column"
    cli_status = satin_cli(["--input", str(FIXTURES / "straight_column.png"), "--region-id", region_id,
                            "--width-mm", "30", "--segmentation-profile", "vectorization", "--output", str(cli_dir)])
    report = {
        "phase": 5, "baseline_commit": "918192e", "python_version": "3.11.7",
        "license_and_dependency_note": "No runtime dependency added; existing Pillow, NumPy and Shapely only.",
        "process_memory_scope": "Windows peak working set is process high-water mark, not isolated per-case memory; Python tracemalloc is reset per case and excludes native allocations.",
        "cases": rows,
        "cli_diagnostic_run": {"status_code": cli_status, "output_directory": str(cli_dir.relative_to(ROOT)),
                               "artifact_files": sorted(p.name for p in cli_dir.iterdir() if p.is_file())},
        "summary": {
            "case_count": len(rows),
            "validated_cases": sum(x["validation_passed"] for x in rows),
            "review_or_unsupported_cases": sum(not x["validation_passed"] for x in rows),
            "explicit_cases": sum(x["mode"] == "explicit" for x in rows),
            "automatic_cases": sum(x["mode"].startswith("automatic") for x in rows),
            "all_cases_reported_including_unsupported": True,
        },
    }
    (OUT / "benchmark_report.json").write_text(json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")
    print(f"Phase 5 benchmark: {len(rows)} cases; {report['summary']['validated_cases']} passed validation; report: {OUT / 'benchmark_report.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
