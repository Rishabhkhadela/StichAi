"""Command-line satin geometry analysis and coordinate-accurate diagnostics."""
from __future__ import annotations

import argparse
import json
import math
import time
import tracemalloc
from dataclasses import asdict
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from shapely.geometry import Polygon

from .geometry_analysis import analyze_skeleton_widths
from .image import load_image
from .models import PreprocessConfig
from .satin_centerline import build_skeleton_graph
from .satin_generation import (generate_satin_for_region, generate_satin_from_explicit_rails,
                               unsupported_satin_result)
from .satin_diagnostics import FILES, render
from .satin_models import SatinStitchConfig
from .segmentation import SegmentationConfig, segment_image
from .vectorization import vectorize_segmentation
from .vectorization_cli import _process_peak_working_set
from .vectorization_models import VectorizationConfig, VectorizationResult

_MANIFEST = ".stitchai_phase5_manifest.json"
_ARTIFACTS = (
    "original.png", "vector_preview.svg", "satin_suitability.png", "centerlines.svg",
    "skeleton_graph.png", "boundary_rails.svg", "cross_sections.svg", "rail_correspondence.svg",
    "satin_stitches.svg", "needle_points.png", "stitch_directions.png", "stitch_length_heatmap.png",
    "rail_spacing_heatmap.png", "unsupported_regions.png", "satin_columns.json", "stitch_paths.json",
    "stitch_statistics.json", "validation_report.json",
) + FILES


def build_parser():
    p = argparse.ArgumentParser(description="Generate deterministic satin needle paths from validated columns.")
    p.add_argument("--input", type=Path, required=True, help="PNG/JPEG source artwork")
    p.add_argument("--vector-json", type=Path, help="existing Phase 3 vectorization result")
    p.add_argument("--rails-json", type=Path, help="explicit opposing rails and optional millimeter polygon JSON")
    p.add_argument("--mode", choices=("automatic", "explicit"), default="automatic")
    p.add_argument("--region-id", help="required stable Phase 3 source region identifier")
    p.add_argument("--list-regions", action="store_true")
    p.add_argument("--segmentation-profile", choices=("phase2", "vectorization"), default=None,
                   help="phase2: 8 colors/DeltaE10; vectorization: 16 colors/DeltaE0")
    p.add_argument("--width-mm", type=float); p.add_argument("--height-mm", type=float)
    p.add_argument("--bounds-mode", choices=("artwork", "canvas"), default="artwork")
    p.add_argument("--alpha-threshold", type=int, default=0); p.add_argument("--max-colors", type=int)
    p.add_argument("--merge-delta-e", type=float); p.add_argument("--seed", type=int, default=0)
    p.add_argument("--same-rail-spacing-mm", type=float, default=0.4)
    p.add_argument("--alternating-progression-mm", type=float, default=0.2)
    p.add_argument("--min-stitch-mm", type=float, default=0.5); p.add_argument("--max-stitch-mm", type=float, default=7.0)
    p.add_argument("--min-column-width-mm", type=float, default=1.0); p.add_argument("--max-satin-width-mm", type=float, default=7.0)
    p.add_argument("--geometry-tolerance-mm", type=float, default=0.25); p.add_argument("--centerline-smoothing-mm", type=float, default=0.0)
    p.add_argument("--minimum-coverage", type=float, default=0.95)
    p.add_argument("--start-side", choices=("rail_a", "rail_b"), default="rail_a"); p.add_argument("--reverse-path", action="store_true")
    p.add_argument("--max-stitches", type=int, default=100_000); p.add_argument("--max-cross-sections", type=int, default=100_001)
    p.add_argument("--max-vertices", type=int, default=250_000); p.add_argument("--max-pixels", type=int, default=40_000_000)
    p.add_argument("--output", type=Path, default=Path("outputs/phase5_1"))
    return p


def _json(path: Path, value):
    path.write_text(json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def _cleanup(directory: Path):
    manifest = directory / _MANIFEST
    if not manifest.is_file():
        return
    try:
        names = json.loads(manifest.read_text(encoding="utf-8")).get("artifacts", [])
    except (OSError, ValueError, AttributeError):
        return
    root = directory.resolve()
    for name in names:
        if not isinstance(name, str) or Path(name).name != name or name == _MANIFEST:
            continue
        target = (directory / name).resolve()
        try:
            target.relative_to(root)
        except ValueError:
            continue
        if target.is_file():
            target.unlink()


def _svg_header(bounds, label):
    left, bottom, right, top = bounds
    width, height = max(right - left, 1e-6), max(top - bottom, 1e-6)
    return [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{left:.6f} {-top:.6f} {width:.6f} {height:.6f}" role="img" aria-label="{label}">']


def _svg_line(points, color, width=0.12, extra=""):
    if len(points) < 2:
        return ""
    coords = " ".join(f"{x:.6f},{-y:.6f}" for x, y in points)
    return f'<polyline points="{coords}" fill="none" stroke="{color}" stroke-width="{width:.6f}" {extra}/>'


def _write_svg(path, bounds, lines):
    path.write_text("\n".join((*_svg_header(bounds, path.stem.replace("_", " ")), *[x for x in lines if x], "</svg>", "")), encoding="utf-8")


def _region_svg_lines(vectors, *, color="#4c6a86"):
    lines = []
    for region in vectors.regions:
        commands = []
        for component in region.geometry.components:
            for ring in (component.exterior_mm, *component.interior_rings_mm):
                commands.append("M " + " L ".join(f"{x:.6f} {-y:.6f}" for x, y in ring) + " Z")
        lines.append(f'<path data-region="{region.source_region_id}" d="{" ".join(commands)}" fill="none" stroke="{color}" stroke-width="0.10" fill-rule="evenodd"/>')
    return lines


def _draw_mm_paths(image, transform, paths, *, color=(245, 70, 50, 255), width=2, points=False):
    draw = ImageDraw.Draw(image, "RGBA")
    for path in paths:
        pixels = [transform.mm_to_image(p) for p in path]
        if len(pixels) > 1 and not points:
            draw.line(pixels, fill=color, width=width, joint="curve")
        for x, y in pixels if points else ():
            r = max(1, width)
            draw.ellipse((x - r, y - r, x + r, y + r), fill=color)


def _render_diagnostics(directory, original, vectors, result, transform, config, graph=None):
    bounds = transform.source_bounds_mm
    _write_svg(directory / "vector_preview.svg", bounds, _region_svg_lines(vectors))
    assessed = {a.source_region_id: a for a in result.assessments}
    selected_ids = set(assessed) | {c.source_region_id for c in result.columns if c.source_region_id}
    green = []; red = []
    for region in vectors.regions:
        if region.source_region_id not in selected_ids:
            continue
        assessment = assessed.get(region.source_region_id)
        target = green if (assessment and assessment.supported) or (assessment is None and result.status == "supported") else red
        for component in region.geometry.components:
            target.append(component.exterior_mm)
    suitability = original.copy(); _draw_mm_paths(suitability, transform, green, color=(20, 190, 90, 230), width=2)
    _draw_mm_paths(suitability, transform, red, color=(230, 45, 40, 230), width=2)
    suitability.save(directory / "satin_suitability.png", optimize=False)
    unsupported = original.copy(); _draw_mm_paths(unsupported, transform, red, color=(250, 20, 30, 255), width=3)
    unsupported.save(directory / "unsupported_regions.png", optimize=False)
    centerlines = []; rail_a = []; rail_b = []; cross_sections = []; correspondence = []; stitches = []
    if graph is not None:
        centerlines.extend(_svg_line(c.centerline_mm, "#2457d6", 0.14) for c in graph.components if c.ordered and c.centerline_mm)
    for column in result.columns:
        if column.centerline_mm:
            centerlines.append(_svg_line(column.centerline_mm, "#2457d6", 0.14))
        rail_a.append(_svg_line(column.correspondence.rail_a.points_mm, "#e03a3e", 0.12))
        rail_b.append(_svg_line(column.correspondence.rail_b.points_mm, "#2575d0", 0.12))
        for section in column.correspondence.cross_sections:
            line = (section.rail_a_mm, section.rail_b_mm)
            visual = _svg_line(line, "#38a45a" if section.width_mm > 0 else "#e33b32", 0.06)
            cross_sections.append(visual); correspondence.append(visual)
    for path in result.stitch_paths:
        stitches.append(_svg_line(tuple(p.as_tuple() for p in path.needle_positions), "#292929", 0.08))
    _write_svg(directory / "centerlines.svg", bounds, centerlines)
    _write_svg(directory / "boundary_rails.svg", bounds, rail_a + rail_b)
    _write_svg(directory / "cross_sections.svg", bounds, cross_sections)
    _write_svg(directory / "rail_correspondence.svg", bounds, correspondence)
    _write_svg(directory / "satin_stitches.svg", bounds, stitches)
    skeleton_img = Image.new("RGBA", original.size, (255, 255, 255, 0))
    if graph is not None:
        _draw_mm_paths(skeleton_img, transform, (tuple(graph.nodes_mm[i] for i in edge) for edge in graph.edges),
                       color=(30, 80, 220, 255), width=2)
        _draw_mm_paths(skeleton_img, transform, ((p,) for p in graph.nodes_mm), color=(30, 80, 220, 255), width=2, points=True)
    skeleton_img.save(directory / "skeleton_graph.png", optimize=False)
    needle = original.copy(); direction = original.copy(); heat = original.copy(); spacing = original.copy()
    all_positions = []; all_segments = []; all_spacings = []
    for path in result.stitch_paths:
        pts = [p.as_tuple() for p in path.needle_positions]
        all_positions.extend((p,) for p in pts)
        all_segments.extend(tuple(pts[i:i + 2]) for i in range(len(pts) - 1))
        all_spacings.extend(tuple(pts[i:i + 3:2]) for i in range(max(0, len(pts) - 2)))
    _draw_mm_paths(needle, transform, all_positions, color=(255, 35, 35, 230), width=2, points=True)
    _draw_mm_paths(direction, transform, all_segments, color=(30, 130, 235, 230), width=1)
    for seg in all_segments:
        length = math.dist(*seg)
        color = (40, 180, 60, 230) if config.minimum_stitch_length_mm <= length <= config.maximum_stitch_length_mm else (235, 35, 35, 230)
        _draw_mm_paths(heat, transform, (seg,), color=color, width=2)
    spacing_limit = config.same_rail_spacing_mm + config.geometry_tolerance_mm
    for pair in all_spacings:
        if len(pair) == 2:
            value = math.dist(*pair); ratio = min(1.0, value / max(spacing_limit, 1e-9))
            color = (int(255 * ratio), int(220 * (1.0 - ratio)), 20, 230)
            _draw_mm_paths(spacing, transform, (pair,), color=color, width=1)
    needle.save(directory / "needle_points.png", optimize=False)
    direction.save(directory / "stitch_directions.png", optimize=False)
    heat.save(directory / "stitch_length_heatmap.png", optimize=False)
    spacing.save(directory / "rail_spacing_heatmap.png", optimize=False)


def _source_region(segmentation, region_id):
    if segmentation is None:
        return None
    return next((r for color in segmentation.color_masks for r in color.regions if r.region_id == region_id), None)


def _raster_skeleton(source_region, transform):
    if source_region is None:
        return None, None, None
    x, y, width, height = source_region.bbox_xywh
    mask = np.zeros((transform.canvas_height_px, transform.canvas_width_px), dtype=np.bool_)
    mask[y:y + height, x:x + width] = source_region.mask
    analysis = analyze_skeleton_widths(mask, transform)
    return build_skeleton_graph(analysis.skeleton, transform), analysis.widths_mm, analysis


def _region_polygon(region):
    components = region.geometry.components
    if len(components) != 1:
        return None
    part = components[0]
    return Polygon(part.exterior_mm, part.interior_rings_mm)


def _explicit_polygon(payload):
    if "polygon" not in payload:
        return None
    value = payload["polygon"]
    exterior = value.get("exterior_mm", value.get("exterior"))
    holes = value.get("holes_mm", value.get("holes", ()))
    if not exterior:
        raise ValueError("rails JSON polygon requires exterior_mm coordinates")
    return Polygon(exterior, holes)


def _config(args):
    return SatinStitchConfig(same_rail_spacing_mm=args.same_rail_spacing_mm,
        alternating_progression_mm=args.alternating_progression_mm, minimum_stitch_length_mm=args.min_stitch_mm,
        maximum_stitch_length_mm=args.max_stitch_mm, maximum_satin_width_mm=args.max_satin_width_mm,
        minimum_column_width_mm=args.min_column_width_mm, geometry_tolerance_mm=args.geometry_tolerance_mm,
        minimum_geometric_coverage_ratio=args.minimum_coverage, centerline_smoothing_mm=args.centerline_smoothing_mm, start_side=args.start_side,
        reverse_path=args.reverse_path, max_stitches=args.max_stitches,
        max_cross_sections=args.max_cross_sections, max_vertices=args.max_vertices)


def _segmentation_config(args, *, vector_input=False):
    profile = args.segmentation_profile or ("vectorization" if vector_input else "phase2")
    default_colors, default_delta = (16, 0.0) if profile == "vectorization" else (8, 10.0)
    return SegmentationConfig(max_colors=default_colors if args.max_colors is None else args.max_colors,
        color_merge_delta_e=default_delta if args.merge_delta_e is None else args.merge_delta_e,
        random_seed=args.seed, alpha_threshold=args.alpha_threshold, max_pixels=args.max_pixels)


def _run(args):
    directory = args.output.expanduser().resolve(); directory.mkdir(parents=True, exist_ok=True); _cleanup(directory)
    config = _config(args); preprocessed = load_image(args.input, PreprocessConfig(max_pixels=args.max_pixels))
    original = preprocessed.image.copy(); segmentation = vectors = region = None
    if args.vector_json:
        vectors = VectorizationResult.from_dict(json.loads(args.vector_json.read_text(encoding="utf-8")))
        if args.mode == "automatic":
            segmentation = segment_image(preprocessed, _segmentation_config(args, vector_input=True))
    elif args.mode == "automatic" or args.list_regions or args.region_id or args.mode == "explicit":
        segmentation = segment_image(preprocessed, _segmentation_config(args))
        vectors = vectorize_segmentation(segmentation, VectorizationConfig(target_width_mm=args.width_mm,
            target_height_mm=args.height_mm, bounds_mode=args.bounds_mode, max_pixels=args.max_pixels))
    if args.list_regions:
        for item in vectors.regions:
            print(f"{item.source_region_id}\t{item.color_id}\t{item.geometry.geometry_type}\t{item.metrics.hole_count} holes")
        return 0
    tracemalloc.start(); generation_started = time.perf_counter()
    stage_timings = {}
    if args.mode == "explicit":
        if not args.rails_json:
            raise ValueError("explicit mode requires --rails-json")
        payload = json.loads(args.rails_json.read_text(encoding="utf-8"))
        region = next((r for r in vectors.regions if r.source_region_id == args.region_id), None) if vectors and args.region_id else None
        polygon = _region_polygon(region) if region else _explicit_polygon(payload)
        if polygon is None:
            raise ValueError("explicit rails need a single selected vector region or polygon in rails JSON")
        result = generate_satin_from_explicit_rails(payload["rail_a_mm"], payload["rail_b_mm"], polygon=polygon,
            config=config, source_region_id=payload.get("source_region_id", args.region_id),
            color_id=payload.get("color_id", None if region is None else region.color_id),
            centerline=payload.get("centerline_mm", ()), timings=stage_timings)
    else:
        if vectors is None:
            raise ValueError("automatic mode requires raster processing or --vector-json")
        if not args.region_id:
            raise ValueError("automatic mode requires explicit --region-id; use --list-regions first")
        region = next((r for r in vectors.regions if r.source_region_id == args.region_id), None)
        if region is None:
            raise ValueError(f"unknown source region ID: {args.region_id}")
        if segmentation is None:
            raise ValueError("automatic mode requires source raster masks; omit --vector-json")
        source = _source_region(segmentation, region.source_region_id)
        graph, widths, analysis = _raster_skeleton(source, vectors.coordinate_transform)
        result = generate_satin_for_region(region, graph, observed_widths_mm=widths or (), config=config, timings=stage_timings)
    if vectors is None:
        raise ValueError("satin debug artifact generation requires a vector geometry context")
    runtime = time.perf_counter() - generation_started; _, peak = tracemalloc.get_traced_memory(); tracemalloc.stop()
    original.save(directory / "original.png", optimize=False)
    transform = vectors.coordinate_transform
    _render_diagnostics(directory, original, vectors, result, transform, config, graph if args.mode == "automatic" else None)
    render(directory,result,_region_polygon(region) if region else polygon if args.mode=="explicit" else None)
    _json(directory / "satin_columns.json", [asdict(x) for x in result.columns])
    _json(directory / "stitch_paths.json", {"paths": [asdict(x) for x in result.stitch_paths], "status": result.status,
        "config": asdict(config), "warnings": [asdict(x) for x in result.warnings]})
    statistics = asdict(result.statistics); statistics.update({"generation_runtime_seconds": runtime,
        "python_peak_bytes": peak, "process_peak_working_set_bytes": _process_peak_working_set(),
        "stage_timings_seconds": stage_timings,
        "path_length_is_thread_consumption": False, "configuration": asdict(config)})
    _json(directory / "stitch_statistics.json", statistics)
    _json(directory / "validation_report.json", {"status": result.status, "validation": asdict(result.validation),
        "assessments": [asdict(a) for a in result.assessments], "warnings": [asdict(w) for w in result.warnings]})
    _json(directory / _MANIFEST, {"artifacts": list(_ARTIFACTS)})
    print(f"{result.status.upper()}: {result.statistics.stitch_movement_count} satin movements; {directory}")
    return 0 if result.status == "supported" else 2


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        return _run(args)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"ERROR: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
