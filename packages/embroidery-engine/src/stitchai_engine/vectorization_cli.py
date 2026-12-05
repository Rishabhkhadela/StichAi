"""Command line and visual diagnostics for deterministic vectorization."""
from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import shutil
import time
import tracemalloc

import numpy as np
from PIL import Image, ImageDraw

from .geometry_analysis import analyze_skeleton_widths
from .image import ImageValidationError, load_image
from .models import PreprocessConfig
from .segmentation import SegmentationConfig, segment_image
from .vectorization import vectorize_segmentation
from .vectorization_models import VectorizationComplexityError, VectorizationConfig


def _write_json(path: Path, payload) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")


def _rgb_hex(rgb) -> str:
    return "#%02x%02x%02x" % tuple(int(value) for value in rgb)


def _svg_path(ring) -> str:
    if not ring:
        return ""
    commands = [f"M {ring[0][0]:.6f} {ring[0][1]:.6f}"]
    commands.extend(f"L {x:.6f} {y:.6f}" for x, y in ring[1:])
    commands.append("Z")
    return " ".join(commands)


def _write_svg(path: Path, result, segmentation) -> None:
    palette = {item.candidate.color_id: item.candidate.rgb for item in segmentation.color_masks}
    b = result.coordinate_transform.source_bounds_mm
    left, bottom, width, height = b
    lines = [
        '<svg xmlns="http://www.w3.org/2000/svg" version="1.1"',
        f' viewBox="{left:.6f} {-bottom-height:.6f} {width:.6f} {height:.6f}"',
        ' role="img" aria-label="StitchAI vectorized artwork">',
    ]
    for region in result.regions:
        path_data = []
        for component in region.geometry.components:
            path_data.append(_svg_path(tuple((x, -y) for x, y in component.exterior_mm)))
            path_data.extend(_svg_path(tuple((x, -y) for x, y in ring)) for ring in component.interior_rings_mm)
        color = _rgb_hex(palette[region.color_id])
        lines.append(
            f'  <path data-region="{region.source_region_id}" d="{" ".join(path_data)}" '
            f'fill="{color}" fill-rule="evenodd" stroke="none" />'
        )
    lines.append("</svg>")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _ring_xy(ring):
    return [(float(x), float(y)) for x, y in ring]


def _render_segmentation(path: Path, segmentation) -> None:
    height, width = segmentation.foreground_mask.shape
    image = np.zeros((height, width, 4), dtype=np.uint8)
    for color in segmentation.color_masks:
        image[color.mask, :3] = color.candidate.rgb
        image[color.mask, 3] = 255
    image[segmentation.excluded_mask] = (255, 0, 255, 255)
    Image.fromarray(image, "RGBA").save(path, optimize=False)
    for color in segmentation.color_masks:
        gray = np.zeros((height, width), dtype=np.uint8)
        gray[color.mask] = 255
        Image.fromarray(gray, "L").save(path.parent / f"color_mask_{color.candidate.color_id}.png", optimize=False)


def _render_contours(path: Path, base: Image.Image, result, *, raw: bool) -> None:
    image = base.convert("RGBA")
    draw = ImageDraw.Draw(image)
    line_color = (10, 15, 25, 255) if raw else (255, 0, 180, 255)
    for region in result.regions:
        components = region.geometry.raw_pixel_components if raw else region.geometry.output_pixel_components
        for component in components:
            draw.line(_ring_xy(component.exterior), fill=line_color, width=1, joint="curve")
            for hole in component.holes:
                draw.line(_ring_xy(hole), fill=(0, 180, 255, 255) if raw else (255, 120, 0, 255), width=1, joint="curve")
    image.save(path, optimize=False)


def _render_polygons(path: Path, size: tuple[int, int], result, segmentation) -> None:
    palette = {item.candidate.color_id: item.candidate.rgb for item in segmentation.color_masks}
    image = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    for region in sorted(result.regions, key=lambda item: (item.nesting_depth, item.source_region_id)):
        fill = (*palette[region.color_id], 255)
        for component in region.geometry.output_pixel_components:
            draw.polygon(_ring_xy(component.exterior), fill=fill)
            for hole in component.holes:
                draw.polygon(_ring_xy(hole), fill=(0, 0, 0, 0))
    image.save(path, optimize=False)


def _render_skeleton_and_widths(directory: Path, base: Image.Image, segmentation, result) -> None:
    skeleton_image = base.convert("RGBA")
    skeleton_draw = ImageDraw.Draw(skeleton_image)
    height, width = segmentation.foreground_mask.shape
    width_map = np.zeros((height, width, 4), dtype=np.uint8)
    region_by_id = {region.region_id: region for color in segmentation.color_masks for region in color.regions}
    for vector_region in result.regions:
        region = region_by_id[vector_region.source_region_id]
        x, y, region_width, region_height = region.bbox_xywh
        analysis = analyze_skeleton_widths(
            region.mask, result.coordinate_transform, offset_xy=(x, y)
        )
        for local_y, local_x in np.argwhere(analysis.skeleton):
            skeleton_draw.point((x + int(local_x), y + int(local_y)), fill=(0, 0, 0, 255))
        local_widths = analysis.diameter_map_mm
        # A fixed physical scale keeps colors comparable between regions/designs.
        normalized = np.clip(local_widths / 5.0, 0, 1)
        if np.any(normalized > 0):
            tile = width_map[y:y + region_height, x:x + region_width]
            tile[..., 0][region.mask] = (normalized[region.mask] * 255).astype(np.uint8)
            tile[..., 1][region.mask] = 0
            tile[..., 2][region.mask] = (255 - normalized[region.mask] * 255).astype(np.uint8)
            tile[..., 3][region.mask] = 255
    skeleton_image.save(directory / "skeleton_visualization.png", optimize=False)
    Image.fromarray(width_map, "RGBA").save(directory / "width_estimation.png", optimize=False)
    _write_json(directory / "width_estimation_scale.json", {
        "minimum_width_mm": 0.0,
        "maximum_width_mm": 5.0,
        "color_scale": "blue at 0 mm through violet to red at 5 mm or greater",
        "outside_foreground": "transparent",
        "warning": "Width values are approximate raster distance-transform estimates, not a sewability test.",
    })


def _render_quality(path: Path, base: Image.Image, result) -> None:
    image = base.convert("RGBA")
    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    colors = {
        "normal": (20, 190, 70, 100),
        "potential_compression_artifact": (255, 0, 220, 150),
        "potentially_unsewable": (255, 80, 0, 150),
        "review": (255, 200, 0, 120),
    }
    for region in result.regions:
        color = colors[region.quality_assessment.classification]
        for component in region.geometry.output_pixel_components:
            draw.polygon(_ring_xy(component.exterior), fill=color)
            for hole in component.holes:
                draw.polygon(_ring_xy(hole), fill=(0, 0, 0, 0))
    Image.alpha_composite(image, overlay).save(path, optimize=False)


def _process_peak_working_set() -> int | None:
    if os.name != "nt":
        return None
    class Counters(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
            ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
        ]
    counters = Counters(); counters.cb = ctypes.sizeof(counters)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    psapi = ctypes.WinDLL("psapi", use_last_error=True)
    kernel32.GetCurrentProcess.restype = ctypes.c_void_p
    get_process_memory = psapi.GetProcessMemoryInfo
    get_process_memory.argtypes = [ctypes.c_void_p, ctypes.POINTER(Counters), wintypes.DWORD]
    get_process_memory.restype = wintypes.BOOL
    ok = get_process_memory(kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb)
    return int(counters.PeakWorkingSetSize) if ok else None

def _prepare_output(directory: Path) -> list[str]:
    directory.mkdir(parents=True, exist_ok=True)
    manifest = directory / ".stitchai_phase3_manifest.json"
    if manifest.is_file():
        try:
            for name in json.loads(manifest.read_text(encoding="utf-8")).get("artifacts", []):
                target = (directory / name).resolve()
                target.relative_to(directory.resolve())
                if target.is_file() and target.name != manifest.name:
                    target.unlink()
        except (OSError, ValueError, TypeError):
            pass
    return []


def _compare_merge_thresholds(source: Path, output: Path, preprocessed) -> dict:
    from .segmentation import rgb_to_lab
    results = []
    for threshold in (0.0, 5.0, 10.0, 15.0):
        segmented = segment_image(preprocessed, SegmentationConfig(
            max_colors=16, random_seed=0, color_merge_delta_e=threshold,
            minimum_color_coverage=0.0, min_component_area=0,
        ))
        results.append({
            "cie76_delta_e_threshold": threshold,
            "color_count": segmented.statistics.color_count,
            "palette_rgb": [list(item.candidate.rgb) for item in segmented.color_masks],
            "source_unique_color_count": segmented.statistics.source_unique_color_count,
        })
    base = np.asarray(preprocessed.image.convert("RGBA"), dtype=np.uint8)
    colors = np.unique(base[base[..., 3] > 0, :3], axis=0)
    pair_delta = None
    if len(colors) == 2:
        pair_delta = float(np.linalg.norm(rgb_to_lab(colors[0]) - rgb_to_lab(colors[1])))
    payload = {
        "source_file": source.name,
        "metric": "CIE76 Euclidean distance in CIELAB (D65/2°)",
        "source_distinct_rgb_colors": int(len(colors)),
        "intentional_color_pair_delta_e76": pair_delta,
        "results": results,
        "production_cli_default_delta_e": 0.0,
        "interpretation": "Threshold zero preserves exact nearby intentional colors; nonzero thresholds may merge them when their CIE76 distance is within the threshold.",
    }
    _write_json(output, payload)
    return payload


def _audit_81_region_fixture(source: Path, output: Path, preprocessed) -> dict:
    """Re-run the documented Phase 2 default on its 81-region JPEG baseline."""
    from dataclasses import asdict
    from .segmentation import SegmentationConfig
    segmentation = segment_image(preprocessed, SegmentationConfig())
    result = vectorize_segmentation(segmentation)
    categories = {}
    for region in result.regions:
        key = region.quality_assessment.classification
        categories[key] = categories.get(key, 0) + 1
    payload = {
        "fixture": source.name,
        "baseline_configuration": "Phase 2 SegmentationConfig defaults (8 colors, CIE76 Delta E 10, no component filtering)",
        "expected_phase2_region_count": 81,
        "actual_phase2_region_count": segmentation.statistics.region_count,
        "vector_region_count": result.statistics.vector_region_count,
        "all_regions_retained": result.statistics.vector_region_count == segmentation.statistics.region_count,
        "raster_reconstruction_iou_min": result.validation_report.minimum_raster_reconstruction_iou,
        "validation_passed": result.validation_report.passed,
        "quality_classification_counts": categories,
        "cleanup_applied": False,
        "quality_warnings": [asdict(item) for item in result.warnings],
        "limitation": "Quality classes are geometry-only review heuristics. They do not identify JPEG provenance and do not remove regions.",
    }
    _write_json(output, payload)
    return payload


def _process_one(source: Path, directory: Path, args) -> dict:
    started = time.perf_counter()
    artifacts = _prepare_output(directory)
    errors = []
    try:
        extension = source.suffix.lower()
        original_name = "original_artwork" + extension
        shutil.copyfile(source, directory / original_name)
        artifacts.append(original_name)
        preprocessed = load_image(source, PreprocessConfig(max_pixels=args.max_pixels))
        preprocessed.image.save(directory / "preprocessed_artwork.png", optimize=False)
        artifacts.append("preprocessed_artwork.png")
        segmentation = segment_image(preprocessed, SegmentationConfig(
            alpha_threshold=args.alpha_threshold,
            max_colors=args.max_colors,
            random_seed=0,
            minimum_color_coverage=0.0,
            color_merge_delta_e=args.merge_delta_e,
            min_component_area=0,
            max_regions=args.max_regions,
            max_pixels=args.max_pixels,
        ))
        result = vectorize_segmentation(segmentation, VectorizationConfig(
            target_width_mm=args.width_mm,
            target_height_mm=args.height_mm,
            bounds_mode=args.bounds_mode,
            simplify_tolerance_px=args.simplify_tolerance_px,
            max_area_deviation_ratio=args.max_area_deviation_ratio,
            minimum_reconstruction_iou=args.minimum_reconstruction_iou,
            maximum_boundary_deviation_px=args.maximum_boundary_deviation_px,
            minimum_detail_width_mm=args.minimum_detail_width_mm,
            repair_invalid_geometry=not args.no_repair,
            max_pixels=args.max_pixels,
            max_regions=args.max_regions,
            max_boundary_edges=args.max_boundary_edges,
            max_vertices=args.max_vertices,
        ))
        _render_segmentation(directory / "segmentation_visualization.png", segmentation)
        artifacts.append("segmentation_visualization.png")
        artifacts.extend(f"color_mask_{item.candidate.color_id}.png" for item in segmentation.color_masks)
        base = preprocessed.image
        _render_contours(directory / "raw_contours.png", base, result, raw=True)
        _render_contours(directory / "simplified_contours.png", base, result, raw=False)
        _render_polygons(directory / "polygon_and_holes_visualization.png", base.size, result, segmentation)
        _render_skeleton_and_widths(directory, base, segmentation, result)
        _render_quality(directory / "region_quality_visualization.png", base, result)
        _write_svg(directory / "vector_preview.svg", result, segmentation)
        artifacts.extend((
            "raw_contours.png", "simplified_contours.png", "polygon_and_holes_visualization.png",
            "skeleton_visualization.png", "width_estimation.png", "width_estimation_scale.json",
            "region_quality_visualization.png",
            "vector_preview.svg",
        ))
        from dataclasses import asdict
        geometry_summary = {
            "coordinate_transform": result.coordinate_transform.to_dict(),
            "statistics": asdict(result.statistics),
            "regions": [{
                "geometry_id": item.geometry_id,
                "source_region_id": item.source_region_id,
                "color_id": item.color_id,
                "metrics": asdict(item.metrics),
                "quality_assessment": asdict(item.quality_assessment),
                "nesting_parent_region_id": item.nesting_parent_region_id,
                "nesting_depth": item.nesting_depth,
            } for item in result.regions],
            "warnings": [asdict(item) for item in result.warnings],
        }
        _write_json(directory / "geometry_metrics.json", geometry_summary)
        _write_json(directory / "vector_regions.json", result.to_dict())
        _write_json(directory / "validation_report.json", asdict(result.validation_report))
        _write_json(directory / "segmentation_statistics.json", asdict(segmentation.statistics))
        artifacts.extend(("geometry_metrics.json", "vector_regions.json", "validation_report.json", "segmentation_statistics.json"))
        if "similar_intentional_colors" in source.stem.casefold():
            _compare_merge_thresholds(source, directory / "color_merge_threshold_comparison.json", preprocessed)
            artifacts.append("color_merge_threshold_comparison.json")
        if source.name.casefold() == "synthetic_logo.jpg":
            _audit_81_region_fixture(source, directory / "jpeg_region_quality_81_fixture.json", preprocessed)
            artifacts.append("jpeg_region_quality_81_fixture.json")
        if tracemalloc.is_tracing():
            _, peak_traced = tracemalloc.get_traced_memory()
            tracemalloc.reset_peak()
        else:
            peak_traced = None
        performance = {
            "elapsed_seconds": time.perf_counter() - started,
            "python_tracemalloc_peak_bytes": peak_traced,
            "process_peak_working_set_bytes": _process_peak_working_set(),
            "working_set_scope": "whole CLI process peak; includes Python, NumPy, and GEOS native allocations" if os.name == "nt" else "unavailable on this platform",
            "tracemalloc_scope": ("Python-traced allocations only; native buffers may not be counted"
                                  if peak_traced is not None else "not enabled; pass --trace-python-memory"),
        }
        _write_json(directory / "performance.json", performance)
        artifacts.append("performance.json")
        status = "passed" if result.validation_report.passed else "validation_failed"
        entry = {
            "source_file": str(source),
            "output_directory": str(directory),
            "status": status,
            "segmentation_color_count": segmentation.statistics.color_count,
            "vector_region_count": result.statistics.vector_region_count,
            "hole_count": result.statistics.hole_count,
            "repair_count": result.statistics.repaired_region_count,
            "raster_reconstruction_iou_min": result.validation_report.minimum_raster_reconstruction_iou,
            "warnings": len(result.warnings),
            "elapsed_seconds": performance["elapsed_seconds"],
            "artifacts": sorted(artifacts),
        }
        _write_json(directory / ".stitchai_phase3_manifest.json", {"artifacts": entry["artifacts"]})
        return entry
    except Exception as exc:
        if isinstance(exc, VectorizationComplexityError):
            warning = {
                "code": exc.warning.code,
                "message": exc.warning.message,
                "severity": exc.warning.severity,
                "affected_region_ids": list(exc.warning.affected_region_ids),
            }
        else:
            warning = None
        error_payload = {
            "source_file": str(source),
            "error_type": type(exc).__name__,
            "message": str(exc),
            "complexity_warning": warning,
        }
        _write_json(directory / "error.json", error_payload)
        artifacts.append("error.json")
        _write_json(directory / ".stitchai_phase3_manifest.json", {"artifacts": artifacts})
        return {"source_file": str(source), "output_directory": str(directory), "status": "error", **error_payload}

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="stitchai-vectorize",
        description="Convert PNG/JPEG color regions to deterministic editable SVG and geometry reports.",
    )
    parser.add_argument("--input", required=True, help="PNG/JPEG file or directory tree")
    parser.add_argument("--output", default="outputs/phase3", help="diagnostic artifact directory")
    parser.add_argument("--width-mm", type=float, default=None, help="target artwork width; preserves aspect ratio")
    parser.add_argument("--height-mm", type=float, default=None, help="target artwork height; preserves aspect ratio")
    parser.add_argument("--bounds-mode", choices=("artwork", "canvas"), default="artwork")
    parser.add_argument("--alpha-threshold", type=int, default=0)
    parser.add_argument("--max-colors", type=int, default=16)
    parser.add_argument("--merge-delta-e", type=float, default=0.0,
                        help="CIE76 merge threshold; zero preserves exact nearby colors")
    parser.add_argument("--simplify-tolerance-px", type=float, default=0.0)
    parser.add_argument("--max-area-deviation-ratio", type=float, default=0.01)
    parser.add_argument("--minimum-reconstruction-iou", type=float, default=0.995)
    parser.add_argument("--maximum-boundary-deviation-px", type=float, default=0.5)
    parser.add_argument("--minimum-detail-width-mm", type=float, default=0.75)
    parser.add_argument("--max-pixels", type=int, default=40_000_000)
    parser.add_argument("--max-regions", type=int, default=1_000)
    parser.add_argument("--max-boundary-edges", type=int, default=250_000)
    parser.add_argument("--max-vertices", type=int, default=2_000_000)
    parser.add_argument("--no-repair", action="store_true", help="reject any invalid self-touching boundary")
    parser.add_argument("--trace-python-memory", action="store_true",
                        help="also trace Python allocations (adds runtime overhead; native allocations are excluded)")
    parser.add_argument("--no-recursive", action="store_true", help="scan only the input directory's top level")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    source_path = Path(args.input).expanduser().resolve()
    output_root = Path(args.output).expanduser().resolve()
    if not source_path.exists():
        print(f"Input does not exist: {source_path}")
        return 2
    if source_path.is_file():
        sources = [source_path]
        is_directory = False
    elif source_path.is_dir():
        iterator = source_path.glob("*") if args.no_recursive else source_path.rglob("*")
        sources = sorted(
            item.resolve() for item in iterator
            if item.is_file() and item.suffix.lower() in (".png", ".jpg", ".jpeg")
            and output_root not in item.resolve().parents
        )
        is_directory = True
    else:
        print(f"Input is not a file or directory: {source_path}")
        return 2
    if not sources:
        print(f"No PNG or JPEG inputs found under: {source_path}")
        return 2
    output_root.mkdir(parents=True, exist_ok=True)
    if args.trace_python_memory and not tracemalloc.is_tracing():
        tracemalloc.start()
    entries = []
    for source in sources:
        if is_directory:
            relative = source.relative_to(source_path)
            directory = output_root / relative.parent / relative.stem
        else:
            directory = output_root / source.stem
        entry = _process_one(source, directory, args)
        entries.append(entry)
        print(f"{entry['status']}: {source.name} -> {entry['output_directory']}", flush=True)
    passed = sum(item["status"] == "passed" for item in entries)
    failed = len(entries) - passed
    summary = {
        "input": str(source_path),
        "output": str(output_root),
        "source_count": len(entries),
        "passed_count": passed,
        "failed_count": failed,
        "results": entries,
        "next_phase_implemented": False,
    }
    _write_json(output_root / "phase3_run_summary.json", summary)
    print(f"Phase 3 vectorization: {passed}/{len(entries)} validation reports passed; artifacts: {output_root}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
