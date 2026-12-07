from __future__ import annotations

import io
import json
import math
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image, ImageDraw
from shapely.geometry import Polygon

from stitchai_engine.coordinates import CoordinateTransform
from stitchai_engine.satin_centerline import (
    build_skeleton_graph, maximum_turn_degrees, smooth_centerline, tangents_and_normals,
)
from stitchai_engine.satin_generation import (
    generate_satin_for_region, generate_satin_from_centerline, generate_satin_from_explicit_rails,
)
from stitchai_engine.satin_geometry import UnsupportedSatinGeometry, automatic_rail_correspondence
from stitchai_engine.satin_models import SatinStitchConfig, SatinStitchResult
from stitchai_engine.satin_validation import validate_satin_paths
from stitchai_engine.stitch_models import StitchPoint
from stitchai_engine.segmentation import SegmentationConfig, segment_image
from stitchai_engine.vectorization import vectorize_segmentation
from stitchai_engine.vectorization_models import VectorizationConfig
from stitchai_engine.geometry_analysis import analyze_skeleton_widths
from stitchai_engine.image import load_image
from stitchai_engine.satin_cli import _ARTIFACTS, main as satin_cli

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "datasets" / "synthetic" / "phase5"


def _json_fixture(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def _polygon(payload):
    value = payload["polygon"]
    return Polygon(value["exterior_mm"], value["holes_mm"])


def _sine_column():
    centerline = tuple((float(x), float(4 * math.sin(2 * math.pi * x / 30))) for x in np.linspace(0, 30, 151))
    normals = []
    for i in range(len(centerline)):
        a, b = centerline[max(0, i - 1)], centerline[min(len(centerline) - 1, i + 1)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dy)
        normals.append((-dy / length, dx / length))
    rail_a = tuple((p[0] + 2 * n[0], p[1] + 2 * n[1]) for p, n in zip(centerline, normals))
    rail_b = tuple((p[0] - 2 * n[0], p[1] - 2 * n[1]) for p, n in zip(centerline, normals))
    return centerline, Polygon(rail_a + tuple(reversed(rail_b)))


def _rect_region(tmp_path, *, arc=False):
    image = Image.new("RGBA", (150, 150) if arc else (140, 40), (255, 255, 255, 0))
    draw = ImageDraw.Draw(image)
    if arc:
        draw.arc((18, 18, 132, 132), 200, 340, fill=(220, 20, 30, 255), width=8)
    else:
        draw.rectangle((10, 10, 129, 29), fill=(220, 20, 30, 255))
    data = io.BytesIO(); image.save(data, format="PNG")
    pre = load_image(data.getvalue())
    segmentation = segment_image(pre, SegmentationConfig(max_colors=4, color_merge_delta_e=0.0))
    vectors = vectorize_segmentation(segmentation, VectorizationConfig(target_width_mm=30.0))
    region = vectors.regions[0]
    source = next(r for color in segmentation.color_masks for r in color.regions if r.region_id == region.source_region_id)
    x, y, width, height = source.bbox_xywh
    mask = np.zeros((vectors.coordinate_transform.canvas_height_px, vectors.coordinate_transform.canvas_width_px), dtype=np.bool_)
    mask[y:y + height, x:x + width] = source.mask
    analysis = analyze_skeleton_widths(mask, vectors.coordinate_transform)
    graph = build_skeleton_graph(analysis.skeleton, vectors.coordinate_transform)
    return image, pre, segmentation, vectors, region, source, analysis, graph


def test_straight_reference_exact_counts_spacing_lengths_and_roundtrip():
    fixture = _json_fixture("straight_reference.json")
    result = generate_satin_from_explicit_rails(fixture["rail_a_mm"], fixture["rail_b_mm"],
        polygon=_polygon(fixture), config=SatinStitchConfig())
    path = result.stitch_paths[0]
    assert result.status == "supported" and result.validation.passed
    assert len(path.needle_positions) == fixture["expected_needle_positions"]
    assert len(path.commands) == fixture["expected_stitch_movements"]
    assert path.statistics.minimum_stitch_length_mm == pytest.approx(fixture["expected_diagonal_length_mm"], abs=1e-8)
    assert path.statistics.maximum_stitch_length_mm == pytest.approx(fixture["expected_diagonal_length_mm"], abs=1e-8)
    assert result.statistics.mean_same_rail_spacing_mm == pytest.approx(0.4, abs=1e-9)
    points = [p.as_tuple() for p in path.needle_positions]
    assert all(_polygon(fixture).covers(__import__("shapely.geometry", fromlist=["LineString"]).LineString((a, b))) for a, b in zip(points, points[1:]))
    restored = SatinStitchResult.from_dict(json.loads(result.to_json()))
    assert restored.to_json() == result.to_json()


def test_explicit_rails_reverse_orientation_and_different_vertex_counts_are_monotonic():
    fixture = _json_fixture("tapered_column.json")
    result = generate_satin_from_explicit_rails(fixture["rail_a_mm"], tuple(reversed(fixture["rail_b_mm"])),
        polygon=_polygon(fixture), config=SatinStitchConfig())
    assert result.status == "supported"
    correspondence = result.columns[0].correspondence
    assert correspondence.monotonic and correspondence.strategy == "normalized_arc_length"
    assert correspondence.rail_b.points_mm[0][0] < correspondence.rail_b.points_mm[-1][0]
    widths = [section.width_mm for section in correspondence.cross_sections]
    assert min(widths) == pytest.approx(1.0, abs=1e-8)
    assert max(widths) == pytest.approx(2.0, abs=0.01)
    assert result.validation.passed


def test_automatic_sinusoidal_curved_variable_width_column_is_segment_contained():
    centerline, polygon = _sine_column()
    result = generate_satin_from_centerline(centerline, polygon=polygon, source_region_id="region-sine",
                                            color_id="color-red")
    assert result.status == "supported"
    assert result.columns[0].correspondence.strategy == "centerline_normal"
    assert len(result.columns[0].correspondence.cross_sections) > 100
    assert result.validation.checked_segments == result.statistics.stitch_movement_count
    assert result.validation.out_of_region_stitch_count == 0
    assert result.validation.passed
    assert result.warnings  # endpoint adjustments are explicit and recorded


def test_automatic_rails_reject_holes_and_ambiguous_centerlines():
    fixture = _json_fixture("hole_crossing.json")
    result = generate_satin_from_centerline(((0, 2), (30, 2)), polygon=_polygon(fixture))
    assert result.status == "unsupported"
    assert result.validation.errors
    assert result.warnings[0].code == "automatic_rails_unsupported"
    # A single centerline through a concave U has two boundary intervals on part of its normal section.
    u = Polygon([(0, 0), (12, 0), (12, 12), (9, 12), (9, 3), (3, 3), (3, 12), (0, 12), (0, 0)])
    with pytest.raises(UnsupportedSatinGeometry):
        automatic_rail_correspondence(((1.5, 11), (1.5, 3), (6, 1.5), (10.5, 3), (10.5, 11)), u, SatinStitchConfig())


def test_explicit_satin_crossing_a_hole_is_invalid_and_hole_is_preserved():
    fixture = _json_fixture("hole_crossing.json")
    result = generate_satin_from_explicit_rails(fixture["rail_a_mm"], fixture["rail_b_mm"], polygon=_polygon(fixture))
    assert result.status == "review"
    assert not result.validation.passed
    assert result.validation.hole_crossing_count > 0
    assert "hole" in " ".join(result.validation.errors).lower()
    assert result.columns[0].polygon_holes_mm


def test_validation_detects_non_adjacent_stitch_segment_crossings():
    polygon = Polygon([(0, 0), (6, 0), (6, 6), (0, 6)])
    base = generate_satin_from_explicit_rails(((0, 1), (6, 1)), ((0, 5), (6, 5)), polygon=polygon)
    fake_path = SimpleNamespace(needle_positions=tuple(StitchPoint(*p) for p in ((1, 1), (5, 5), (1, 5), (5, 1))))
    report = validate_satin_paths(base.columns, (fake_path,), SatinStitchConfig())
    assert not report.passed
    assert report.stitch_crossing_count >= 1
    assert "crossing" in " ".join(report.errors).lower()


def test_crossing_degenerate_wide_and_narrow_rails_fail_without_clamping():
    polygon = Polygon([(0, -5), (30, -5), (30, 5), (0, 5)])
    crossed = generate_satin_from_explicit_rails(((0, -2), (30, 2)), ((0, 2), (30, -2)), polygon=polygon)
    assert crossed.status == "unsupported" and "cross" in crossed.validation.errors[0]
    degenerate = generate_satin_from_explicit_rails(((0, 0), (0, 0)), ((0, 2), (30, 2)), polygon=polygon)
    assert degenerate.status == "unsupported" and degenerate.warnings[0].code == "invalid_explicit_rails"
    too_wide = generate_satin_from_explicit_rails(((0, -4), (30, -4)), ((0, 4), (30, 4)), polygon=polygon)
    assert too_wide.status == "review"
    assert max(s.width_mm for s in too_wide.columns[0].correspondence.cross_sections) == pytest.approx(8.0)
    too_narrow = generate_satin_from_explicit_rails(((0, -0.2), (30, -0.2)), ((0, 0.2), (30, 0.2)),
        polygon=Polygon([(0, -1), (30, -1), (30, 1), (0, 1)]))
    assert too_narrow.status == "review"
    assert "width limits" in " ".join(too_narrow.validation.errors)


def test_skeleton_graph_finds_endpoints_branches_cycles_and_stable_order():
    transform = CoordinateTransform(13, 13, "canvas", (0.0, 0.0, 13.0, 13.0), 1.0)
    line = np.zeros((13, 13), dtype=np.bool_); line[6, 2:11] = True
    graph = build_skeleton_graph(line, transform)
    assert graph.endpoint_count == 2 and graph.branch_point_count == 0 and graph.cycle_count == 0
    assert graph.components[0].ordered and not graph.components[0].is_cycle
    assert graph == build_skeleton_graph(line.copy(), transform)
    branch = np.zeros((13, 13), dtype=np.bool_); branch[6, 2:11] = True; branch[2:7, 6] = True
    branched = build_skeleton_graph(branch, transform)
    assert branched.branch_point_count >= 1 and not branched.components[0].ordered
    ring = np.zeros((13, 13), dtype=np.bool_); ring[3, 3:10] = True; ring[9, 3:10] = True; ring[3:10, 3] = True; ring[3:10, 9] = True
    cycle = build_skeleton_graph(ring, transform)
    assert cycle.cycle_count == 1 and cycle.components[0].is_cycle


def test_tangent_normal_and_bounded_centerline_smoothing():
    points = ((0.0, 0.0), (1.0, 0.3), (2.0, 0.0), (3.0, 0.0))
    tangents, normals = tangents_and_normals(points)
    assert all(math.hypot(*t) == pytest.approx(1.0) for t in tangents)
    assert all(math.hypot(*n) == pytest.approx(1.0) for n in normals)
    polygon = Polygon([(-1, -1), (4, -1), (4, 1), (-1, 1)])
    smoothed, deviation, applied = smooth_centerline(points, radius_mm=0.4, tolerance_mm=0.5, polygon=polygon)
    assert applied and len(smoothed) == len(points) and deviation <= 0.5
    rejected, _, applied = smooth_centerline(points, radius_mm=0.4, tolerance_mm=0.0, polygon=polygon)
    assert rejected == points and not applied
    assert maximum_turn_degrees(((0, 0), (1, 0), (2, 0))) == pytest.approx(0.0)


def test_constraints_and_start_side_are_explicit_and_deterministic():
    polygon = Polygon([(0, -2), (30, -2), (30, 2), (0, 2)])
    a, b = ((0, -2), (30, -2)), ((0, 2), (30, 2))
    first = generate_satin_from_explicit_rails(a, b, polygon=polygon)
    repeated = generate_satin_from_explicit_rails(a, b, polygon=polygon)
    other_side = generate_satin_from_explicit_rails(a, b, polygon=polygon,
        config=SatinStitchConfig(start_side="rail_b"))
    reverse = generate_satin_from_explicit_rails(a, b, polygon=polygon,
        config=SatinStitchConfig(reverse_path=True))
    assert first.to_json() == repeated.to_json()
    assert first.stitch_paths[0].path_id != other_side.stitch_paths[0].path_id
    assert first.stitch_paths[0].needle_positions[0].as_tuple() == (0.0, -2.0)
    assert other_side.stitch_paths[0].needle_positions[0].as_tuple() == (0.0, 2.0)
    assert reverse.stitch_paths[0].needle_positions[0] == first.stitch_paths[0].needle_positions[-1]
    with pytest.raises(ValueError):
        SatinStitchConfig(same_rail_spacing_mm=float("nan"))
    with pytest.raises(ValueError):
        SatinStitchConfig(max_stitches=0)


def test_automatic_raster_column_extracts_two_real_rails_and_reports_skeleton():
    _, _, _, _, region, _, analysis, graph = _rect_region(Path("."))
    result = generate_satin_for_region(region, graph, observed_widths_mm=analysis.widths_mm)
    assert result.status == "supported"
    assert graph.endpoint_count == 2 and graph.branch_point_count == 0
    assert result.columns[0].correspondence.strategy == "centerline_normal"
    assert result.columns[0].correspondence.rail_a.source == "automatic"
    assert result.validation.passed
    assert result.statistics.stitch_movement_count > 100


def test_cli_generates_actual_json_svg_png_artifacts_and_scoped_repeat_cleanup(tmp_path):
    image = Image.new("RGBA", (40, 20), (255, 255, 255, 0)); ImageDraw.Draw(image).rectangle((5, 7, 34, 11), fill=(200, 20, 40, 255))
    image_path = tmp_path / "column.png"; image.save(image_path)
    pre = load_image(image_path); segmentation = segment_image(pre, SegmentationConfig(max_colors=4, color_merge_delta_e=0))
    vectors = vectorize_segmentation(segmentation, VectorizationConfig(target_width_mm=30.0))
    region = vectors.regions[0]; component = region.geometry.components[0]
    vector_path = tmp_path / "vectors.json"; vector_path.write_text(vectors.to_json(), encoding="utf-8")
    rails_path = tmp_path / "rails.json"
    rails_path.write_text(json.dumps({"rail_a_mm": [[-15, -2], [15, -2]], "rail_b_mm": [[-15, 2], [15, 2]]}), encoding="utf-8")
    out = tmp_path / "out"
    args = ["--input", str(image_path), "--vector-json", str(vector_path), "--rails-json", str(rails_path),
            "--mode", "explicit", "--region-id", region.source_region_id, "--output", str(out)]
    assert satin_cli(args) == 2  # 4 mm rails cover only 80% of the selected 5 mm artwork.
    assert json.loads((out / "coverage_statistics.json").read_text())["coverage"]["status"] == "incomplete"
    assert all((out / name).is_file() for name in _ARTIFACTS)
    assert "<polyline" in (out / "satin_stitches.svg").read_text(encoding="utf-8")
    assert json.loads((out / "validation_report.json").read_text(encoding="utf-8"))["validation"]["passed"]
    (out / "user_notes.txt").write_text("preserve me", encoding="utf-8")
    assert satin_cli(args) == 2  # 4 mm rails cover only 80% of the selected 5 mm artwork.
    assert json.loads((out / "coverage_statistics.json").read_text())["coverage"]["status"] == "incomplete"
    assert (out / "user_notes.txt").read_text(encoding="utf-8") == "preserve me"
    assert all((out / name).is_file() for name in _ARTIFACTS)
    automatic_out = tmp_path / "automatic"
    automatic_args = ["--input", str(image_path), "--vector-json", str(vector_path),
        "--segmentation-profile", "vectorization", "--mode", "automatic",
        "--region-id", region.source_region_id, "--output", str(automatic_out)]
    assert satin_cli(automatic_args) == 0
    assert json.loads((automatic_out / "validation_report.json").read_text(encoding="utf-8"))["validation"]["passed"]
    assert all((automatic_out / name).is_file() for name in _ARTIFACTS)


def test_automatic_arc_with_raster_centerline_reports_unsupported_jagged_cases():
    # A sharply curved raster arc is intentionally retained as review data if pixel stair-steps
    # produce discontinuous rails; it must never be promoted to valid silently.
    _, _, _, _, region, _, analysis, graph = _rect_region(Path("."), arc=True)
    result = generate_satin_for_region(region, graph, observed_widths_mm=analysis.widths_mm)
    assert result.status in ("review", "unsupported")
    if result.stitch_paths:
        assert not result.validation.passed or not any(w.severity == "error" for w in result.warnings)
    else:
        assert result.validation.errors and result.statistics.unsupported_region_count == 1


def test_phase5_raster_fixtures_cover_requested_artwork_classes():
    names = ("straight_column.png", "curved_border.png", "tapered_variable_column.png",
             "simple_letter_stroke_I.png", "branched_letter_A.png", "letter_O_hole.png",
             "wide_region.png", "fragmented_jpeg.jpg")
    for name in names:
        loaded = load_image(FIXTURES / name)
        assert loaded.image.mode == "RGBA"
        assert loaded.image.width > 1 and loaded.image.height > 1
    assert (FIXTURES / "hole_crossing.json").is_file()
