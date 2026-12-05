from __future__ import annotations

import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np
import pytest
from PIL import Image
from shapely.geometry import Polygon

from stitchai_engine.coordinates import CoordinateTransform
from stitchai_engine.geometry_analysis import (
    analyze_skeleton_widths, distance_to_pixel_boundary, zhang_suen_skeletonize,
)
from stitchai_engine.image import load_image
from stitchai_engine.segmentation import SegmentationConfig, segment_image
from stitchai_engine.vector_geometry import (
    build_pixel_geometry, rasterize_pixel_geometry, validate_or_repair_geometry,
)
from stitchai_engine.vectorization import vectorize_segmentation
from stitchai_engine.vectorization_cli import main as vectorize_cli
from stitchai_engine.vectorization_models import (
    VectorizationComplexityError, VectorizationConfig, VectorizationResult,
)

ROOT = Path(__file__).resolve().parents[1]
PHASE3 = ROOT / "datasets" / "synthetic" / "phase3"


def segment_fixture(name: str, config: SegmentationConfig | None = None):
    return segment_image(load_image(PHASE3 / name), config or SegmentationConfig(
        color_merge_delta_e=0.0, max_colors=16,
    ))


def vector_fixture(name: str, config: VectorizationConfig | None = None):
    return vectorize_segmentation(segment_fixture(name), config)


def test_coordinate_transform_centers_artwork_flips_y_and_roundtrips():
    mask = np.zeros((8, 12), dtype=np.bool_)
    mask[2:6, 3:9] = True
    transform = CoordinateTransform.from_mask(mask, target_width_mm=30.0)
    assert transform.source_bounds_px == (3.0, 2.0, 6.0, 4.0)
    assert transform.source_bounds_mm == (-15.0, -10.0, 30.0, 20.0)
    assert transform.image_to_mm((6.0, 4.0)) == (0.0, 0.0)
    assert transform.image_to_mm((3.0, 2.0)) == (-15.0, 10.0)
    point = (5.25, 3.75)
    assert transform.mm_to_image(transform.image_to_mm(point)) == pytest.approx(point, abs=1e-12)
    assert transform.bbox_to_mm((3.0, 2.0, 6.0, 4.0)) == (-15.0, -10.0, 30.0, 20.0)
    payload = transform.to_dict()
    assert CoordinateTransform.from_dict(payload) == transform


def test_canvas_bounds_and_aspect_ratio_validation():
    mask = np.zeros((6, 10), dtype=np.bool_)
    mask[1:3, 2:5] = True
    transform = CoordinateTransform.from_mask(mask, target_height_mm=30, bounds_mode="canvas")
    assert transform.source_bounds_px == (0.0, 0.0, 10.0, 6.0)
    assert transform.mm_per_pixel == 5.0
    with pytest.raises(ValueError, match="aspect-ratio"):
        CoordinateTransform.from_mask(mask, target_width_mm=20, target_height_mm=30)
    with pytest.raises(ValueError):
        CoordinateTransform.from_mask(mask, target_width_mm=True)
    with pytest.raises(ValueError, match="mm_per_pixel"):
        CoordinateTransform(10, 6, "canvas", (0.0, 0.0, 10.0, 6.0), True, scale_source="unit_scale_1mm_per_px")
    with pytest.raises(ValueError, match="coordinates"):
        transform.image_to_mm((float("nan"), 0.0))


def test_pixel_boundary_geometry_preserves_area_holes_and_disconnected_components():
    mask = np.zeros((13, 15), dtype=np.bool_)
    mask[1:12, 1:7] = True
    mask[4:9, 3:5] = False
    mask[2:4, 11:13] = True
    geometry, components = build_pixel_geometry(mask)
    assert geometry.is_valid
    assert geometry.geom_type == "MultiPolygon"
    assert geometry.area == int(mask.sum())
    assert sum(len(part.holes) for part in components) == 1
    assert np.array_equal(rasterize_pixel_geometry(geometry, mask.shape), mask)


def test_diagonal_pixel_contact_becomes_valid_multipolygon_and_single_pixel_is_exact():
    diagonal = np.zeros((4, 4), dtype=np.bool_)
    diagonal[1, 1] = diagonal[2, 2] = True
    geometry, _ = build_pixel_geometry(diagonal)
    assert geometry.is_valid
    assert geometry.geom_type == "MultiPolygon"
    assert len(geometry.geoms) == 2
    assert geometry.area == 2
    assert np.array_equal(rasterize_pixel_geometry(geometry, diagonal.shape), diagonal)
    pixel = np.zeros((1, 1), dtype=np.bool_)
    pixel[0, 0] = True
    one, _ = build_pixel_geometry(pixel)
    assert one.area == 1
    assert np.array_equal(rasterize_pixel_geometry(one, pixel.shape), pixel)


def test_random_binary_boundaries_repair_to_exact_rasters():
    random = np.random.default_rng(5103)
    for _ in range(8):
        mask = random.random((12, 15)) < 0.42
        if not mask.any():
            mask[5, 5] = True
        geometry, _ = build_pixel_geometry(mask)
        repaired, did_repair, area_delta, _ = validate_or_repair_geometry(
            geometry, repair_invalid=True
        )
        assert repaired.is_valid
        assert repaired.area == int(mask.sum())
        assert rasterize_pixel_geometry(repaired, mask.shape).tolist() == mask.tolist()
        assert area_delta == 0
        assert did_repair is (not geometry.is_valid)


def test_explicit_invalid_polygon_repair_reports_area_change():
    bowtie = Polygon(((0, 0), (4, 4), (0, 4), (4, 0), (0, 0)))
    unrepaired, did_repair, delta, _ = validate_or_repair_geometry(bowtie)
    assert not unrepaired.is_valid and not did_repair
    repaired, did_repair, delta, discarded = validate_or_repair_geometry(bowtie, repair_invalid=True)
    assert did_repair and repaired.is_valid
    assert delta == pytest.approx(8.0)
    assert discarded == 0


def test_skeleton_widths_and_thinning_are_deterministic():
    mask = np.zeros((9, 13), dtype=np.bool_)
    mask[1:8, 3:10] = True
    transform = CoordinateTransform.from_mask(mask)
    first, iterations, converged = zhang_suen_skeletonize(mask)
    second, iterations2, converged2 = zhang_suen_skeletonize(mask)
    assert converged and converged2 and iterations == iterations2
    assert np.array_equal(first, second)
    assert np.count_nonzero(first) <= np.count_nonzero(mask)
    analysis = analyze_skeleton_widths(mask, transform)
    assert analysis.converged
    assert analysis.widths_mm
    assert min(analysis.widths_mm) > 0
    single = np.ones((1, 1), dtype=np.bool_)
    radius = distance_to_pixel_boundary(single)
    assert radius[0, 0] == pytest.approx(0.5)


def test_letter_holes_and_disconnected_same_color_regions_are_preserved():
    letters_seg = segment_fixture("letters_A_B_O_P_R_holes.png")
    letters = vectorize_segmentation(letters_seg)
    assert letters.validation_report.passed
    assert letters.statistics.vector_region_count == 5
    assert letters.statistics.hole_count >= 6
    assert all(item.geometry.valid for item in letters.regions)
    assert all(item.holes_preserved for item in letters.validation_report.regions)
    disconnected_seg = segment_fixture("disconnected_same_color.png")
    disconnected = vectorize_segmentation(disconnected_seg)
    assert disconnected.statistics.source_region_count == 3
    assert disconnected.statistics.polygon_component_count == 3
    assert len({item.color_id for item in disconnected.regions}) == 1
    assert disconnected.validation_report.passed


def test_nested_hole_and_island_have_hierarchy_and_valid_geometry():
    result = vector_fixture("nested_ring_hole_and_island.png")
    assert result.validation_report.passed
    assert result.statistics.hole_count == 1
    assert any(region.nesting_depth == 1 and region.nesting_parent_region_id for region in result.regions)
    assert all(region.geometry.valid for region in result.regions)


def test_transparency_and_white_foreground_are_not_dropped():
    transparent = segment_fixture("transparent_artwork.png")
    assert transparent.statistics.foreground_pixels < transparent.statistics.total_pixels
    assert all(tuple(candidate.rgb) != (0, 0, 0) for item in transparent.color_masks for candidate in (item.candidate,))
    white = segment_fixture("single_pixel_white_detail.png")
    assert len(white.color_masks) == 1
    assert white.color_masks[0].candidate.rgb == (255, 255, 255)
    result = vectorize_segmentation(white)
    assert result.validation_report.passed
    assert result.statistics.source_foreground_pixels == 1


def test_intentional_nearby_colors_are_preserved_at_threshold_zero():
    source = load_image(PHASE3 / "similar_intentional_colors.png")
    results = {}
    for threshold in (0.0, 5.0, 10.0, 15.0):
        result = segment_image(source, SegmentationConfig(max_colors=16, color_merge_delta_e=threshold))
        results[threshold] = result.statistics.color_count
    assert results == {0.0: 2, 5.0: 2, 10.0: 1, 15.0: 1}
    assert segment_fixture("similar_intentional_colors.png").statistics.color_count == 2
    vector = vector_fixture("similar_intentional_colors.png")
    assert vector.validation_report.passed and vector.validation_report.cross_color_overlap_count == 0


def test_81_region_jpeg_quality_diagnostics_preserve_all_regions():
    source = load_image(ROOT / "datasets" / "synthetic" / "synthetic_logo.jpg")
    segmentation = segment_image(source, SegmentationConfig())
    assert segmentation.statistics.region_count == 81
    result = vectorize_segmentation(segmentation)
    assert result.statistics.vector_region_count == 81
    assert result.validation_report.passed
    assert result.statistics.source_foreground_pixels == segmentation.statistics.foreground_pixels
    assert all(not region.quality_assessment.cleanup_applied for region in result.regions)
    assert all(item.holes_preserved for item in result.validation_report.regions)
    assert any(warning.code in {"possible_compression_artifact", "region_quality_review", "minimum_width_review"}
               for warning in result.warnings)


def test_simplification_is_measured_and_reverted_when_tolerances_fail():
    result = vector_fixture("concave_multi-turn.png", VectorizationConfig(
        simplify_tolerance_px=6.0,
        max_area_deviation_ratio=0.0,
        minimum_reconstruction_iou=1.0,
        maximum_boundary_deviation_px=0.0,
    ))
    assert result.validation_report.passed
    assert all(region.geometry.simplification_reverted_reason for region in result.regions)
    assert all(region.geometry.raster_reconstruction_iou == 1.0 for region in result.regions)
    assert any(warning.code == "simplification_reverted" for warning in result.warnings)


def test_excluded_foreground_is_accounted_and_cannot_pass_vector_validation():
    image = Image.new("RGBA", (10, 10), (0, 0, 0, 0))
    pixels = image.load()
    for y in range(1, 9):
        for x in range(1, 9):
            pixels[x, y] = (10, 20, 30, 255)
    pixels[4, 4] = (255, 255, 255, 255)
    segmented = segment_image(image, SegmentationConfig(max_colors=8, color_merge_delta_e=0, minimum_color_coverage=0.1))
    result = vectorize_segmentation(segmented)
    assert segmented.statistics.excluded_pixels == 1
    assert not result.validation_report.passed
    assert not result.supported
    assert any(warning.code == "unassigned_foreground_pixels" for warning in result.warnings)


def test_vectorization_complexity_limits_raise_structured_errors():
    segmentation = segment_fixture("disconnected_same_color.png")
    with pytest.raises(VectorizationComplexityError) as error:
        vectorize_segmentation(segmentation, VectorizationConfig(max_regions=2))
    assert error.value.warning.code == "region_limit_exceeded"
    with pytest.raises(VectorizationComplexityError) as error:
        vectorize_segmentation(segmentation, VectorizationConfig(max_vertices=2))
    assert error.value.warning.code == "vertex_limit_exceeded"
    with pytest.raises(VectorizationComplexityError) as error:
        vectorize_segmentation(segmentation, VectorizationConfig(max_boundary_edges=1))
    assert error.value.warning.code == "boundary_edge_limit_exceeded"
    with pytest.raises(VectorizationComplexityError) as error:
        vectorize_segmentation(segmentation, VectorizationConfig(max_pixels=1))
    assert error.value.warning.code == "pixel_limit_exceeded"
    with pytest.raises(ValueError, match="uint16"):
        VectorizationConfig(max_regions=65_535)


def test_vectorization_json_is_stable_and_roundtrips():
    result = vector_fixture("letters_A_B_O_P_R_holes.png")
    payload = result.to_json()
    restored = VectorizationResult.from_dict(json.loads(payload))
    assert restored.to_json() == payload
    assert vector_fixture("letters_A_B_O_P_R_holes.png").to_json() == payload
    assert math.isfinite(restored.validation_report.mean_raster_reconstruction_iou)


def test_vectorization_cli_writes_actual_geometry_and_debug_artifacts(tmp_path):
    output = tmp_path / "phase3"
    exit_code = vectorize_cli([
        "--input", str(PHASE3 / "similar_intentional_colors.png"),
        "--output", str(output), "--width-mm", "60",
    ])
    design = output / "similar_intentional_colors"
    assert exit_code == 0
    required = {
        "original_artwork.png", "preprocessed_artwork.png", "segmentation_visualization.png",
        "raw_contours.png", "simplified_contours.png", "polygon_and_holes_visualization.png",
        "vector_preview.svg", "skeleton_visualization.png", "width_estimation.png",
        "region_quality_visualization.png", "geometry_metrics.json", "vector_regions.json",
        "validation_report.json", "segmentation_statistics.json", "performance.json",
        "color_merge_threshold_comparison.json",
    }
    assert required <= {item.name for item in design.iterdir()}
    svg = ET.parse(design / "vector_preview.svg").getroot()
    assert len(svg.findall("{http://www.w3.org/2000/svg}path")) == 2
    assert not svg.findall(".//{http://www.w3.org/2000/svg}image")
    validation = json.loads((design / "validation_report.json").read_text(encoding="utf-8"))
    assert validation["passed"] and validation["minimum_raster_reconstruction_iou"] == 1.0
    assert (output / "phase3_run_summary.json").is_file()
    # Re-running replaces tool-owned artifacts deterministically and passes again.
    assert vectorize_cli([
        "--input", str(PHASE3 / "similar_intentional_colors.png"),
        "--output", str(output), "--width-mm", "60",
    ]) == 0
    manifest = json.loads((design / ".stitchai_phase3_manifest.json").read_text(encoding="utf-8"))
    assert "vector_preview.svg" in manifest["artifacts"]
