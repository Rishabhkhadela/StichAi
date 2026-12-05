from io import BytesIO
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw

from stitchai_engine import (
    ColorSegmenter,
    ConnectedRegion,
    SegmentationComplexityError,
    SegmentationConfig,
    SegmentationWarning,
    SegmentationStatistics,
    ThreadColorCandidate,
    load_image,
    rgb_to_lab,
    segment_image,
)


def transparent_canvas(size=(24, 20)):
    return Image.new("RGBA", size, (250, 20, 210, 0))


def test_cielab_d65_reference_values():
    lab = rgb_to_lab(np.array([[0, 0, 0], [255, 255, 255], [255, 0, 0]], dtype=np.uint8))
    assert np.allclose(lab[0], (0, 0, 0), atol=0.02)
    assert np.allclose(lab[1], (100, 0, 0), atol=0.02)
    assert np.allclose(lab[2], (53.24, 80.09, 67.20), atol=0.15)


def test_transparency_never_becomes_a_thread_color():
    image = transparent_canvas()
    image.putpixel((3, 4), (255, 0, 0, 255))
    result = segment_image(image)
    assert result.statistics.foreground_pixels == 1
    assert [c.candidate.rgb for c in result.color_masks] == [(255, 0, 0)]
    assert not result.color_masks[0].mask[0, 0]


def test_alpha_threshold_is_configurable():
    image = transparent_canvas()
    image.putpixel((2, 2), (0, 0, 255, 40))
    image.putpixel((3, 2), (255, 0, 0, 180))
    result = segment_image(image, SegmentationConfig(alpha_threshold=100))
    assert result.statistics.foreground_pixels == 1
    assert result.color_masks[0].candidate.rgb == (255, 0, 0)


def test_opaque_white_and_exact_palette_are_preserved():
    image = Image.new("RGBA", (12, 8), (255, 255, 255, 255))
    ImageDraw.Draw(image).rectangle((1, 1, 3, 3), fill=(0, 0, 0, 255))
    result = segment_image(image)
    assert result.statistics.algorithm == "exact"
    assert {c.candidate.rgb for c in result.color_masks} == {(0, 0, 0), (255, 255, 255)}
    assert result.statistics.foreground_pixels == 96


def test_segmenter_accepts_phase_one_preprocess_result():
    image = transparent_canvas((10, 10))
    ImageDraw.Draw(image).rectangle((2, 2, 7, 7), fill=(10, 140, 230, 255))
    encoded = BytesIO()
    image.save(encoded, format="PNG")
    preprocessed = load_image(encoded.getvalue())
    result = ColorSegmenter().segment(preprocessed)
    assert result.statistics.color_count == 1
    assert result.color_masks[0].candidate.rgb == (10, 140, 230)


def test_same_color_disconnected_objects_and_ids_are_stable():
    image = transparent_canvas((14, 8))
    draw = ImageDraw.Draw(image)
    draw.rectangle((1, 1, 2, 2), fill=(20, 60, 200, 255))
    draw.rectangle((9, 3, 11, 5), fill=(20, 60, 200, 255))
    first, second = segment_image(image), segment_image(image)
    assert len(first.color_masks) == 1
    assert len(first.color_masks[0].regions) == 2
    assert [r.region_id for r in first.color_masks[0].regions] == [
        r.region_id for r in second.color_masks[0].regions
    ]
    assert first.statistics.assigned_pixels == 13


def test_hole_inside_region_is_retained():
    image = transparent_canvas((16, 16))
    draw = ImageDraw.Draw(image)
    draw.ellipse((2, 2, 13, 13), fill=(0, 0, 0, 255))
    draw.ellipse((5, 5, 10, 10), fill=(0, 0, 0, 0))
    region = segment_image(image).color_masks[0].regions[0]
    assert region.hole_count == 1
    assert not region.mask[region.mask.shape[0] // 2, region.mask.shape[1] // 2]


def test_perceptual_merge_uses_delta_e_threshold():
    image = transparent_canvas((8, 4))
    image.paste((200, 20, 20, 255), (0, 0, 4, 4))
    image.paste((201, 20, 20, 255), (4, 0, 8, 4))
    separate = segment_image(image, SegmentationConfig(color_merge_delta_e=0))
    merged = segment_image(image, SegmentationConfig(color_merge_delta_e=1.0))
    assert separate.statistics.color_count == 2
    assert merged.statistics.color_count == 1
    assert any(w.code == "perceptually_merged_colors" for w in merged.warnings)


def test_kmeans_color_cap_and_repeatability_for_compression_noise():
    pixels = np.zeros((32, 96, 4), dtype=np.uint8)
    rng = np.random.default_rng(7)
    for x, base in ((0, (220, 30, 40)), (32, (20, 180, 60)), (64, (30, 70, 220))):
        noise = rng.integers(-8, 9, size=(32, 32, 3), dtype=np.int16)
        pixels[:, x:x+32, :3] = np.clip(np.array(base) + noise, 0, 255).astype(np.uint8)
        pixels[:, x:x+32, 3] = 255
    image = Image.fromarray(pixels, "RGBA")
    cfg = SegmentationConfig(max_colors=3, exact_color_limit=8, random_seed=19)
    first = segment_image(image, cfg)
    second = segment_image(image, cfg)
    assert first.statistics.algorithm == "kmeans"
    assert first.statistics.color_count <= 3
    assert [c.candidate.color_id for c in first.color_masks] == [
        c.candidate.color_id for c in second.color_masks
    ]
    assert all(np.array_equal(a.mask, b.mask) for a, b in zip(first.color_masks, second.color_masks))
    assert any(w.code == "colors_quantized" for w in first.warnings)


def test_minimum_color_coverage_exclusions_are_accounted():
    image = transparent_canvas((20, 10))
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 17, 9), fill=(0, 0, 0, 255))
    draw.point((19, 0), fill=(255, 0, 0, 255))
    result = segment_image(image, SegmentationConfig(minimum_color_coverage=0.02))
    assert result.statistics.filtered_color_count == 1
    assert result.statistics.excluded_pixels == 1
    assert result.statistics.assigned_pixels + result.statistics.excluded_pixels == result.statistics.foreground_pixels
    assert any(w.code == "color_below_minimum_coverage" for w in result.warnings)


def test_small_component_filter_is_opt_in_and_explicit():
    image = transparent_canvas((20, 20))
    draw = ImageDraw.Draw(image)
    draw.rectangle((1, 1, 5, 5), fill=(0, 0, 0, 255))
    draw.point((15, 15), fill=(0, 0, 0, 255))
    result = segment_image(image, SegmentationConfig(min_component_area=2))
    color = result.color_masks[0]
    assert color.mask[3, 3] and not color.mask[15, 15]
    assert result.statistics.filtered_component_count == 1
    assert result.statistics.excluded_pixels == 1
    assert any(w.code == "small_components_filtered" for w in result.warnings)


def test_complex_regions_raise_structured_warning():
    image = transparent_canvas((20, 20))
    draw = ImageDraw.Draw(image)
    for y in range(0, 20, 3):
        for x in range(0, 20, 3):
            draw.point((x, y), fill=(0, 0, 0, 255))
    with pytest.raises(SegmentationComplexityError) as err:
        segment_image(image, SegmentationConfig(max_regions=10))
    assert isinstance(err.value.warning, SegmentationWarning)
    assert err.value.warning.code == "region_complexity_exceeded"


def test_empty_foreground_and_pixel_limit():
    empty = segment_image(transparent_canvas())
    assert empty.statistics.foreground_pixels == 0
    assert empty.warnings[0].code == "empty_foreground"
    with pytest.raises(SegmentationComplexityError) as err:
        segment_image(transparent_canvas((10, 10)), SegmentationConfig(max_pixels=20))
    assert err.value.warning.code == "pixel_limit_exceeded"


def test_invalid_segmentation_configuration():
    with pytest.raises(ValueError):
        SegmentationConfig(alpha_threshold=256)
    with pytest.raises(ValueError):
        SegmentationConfig(minimum_color_coverage=1.2)

def test_jpeg_fixture_does_not_turn_every_artifact_into_a_thread():
    path = Path(__file__).resolve().parents[1] / "datasets" / "synthetic" / "synthetic_logo.jpg"
    result = segment_image(Image.open(path))
    assert result.statistics.color_count <= 8
    assert any(w.code == "colors_quantized" for w in result.warnings)


def test_scanline_and_mask_memory_limits_return_structured_errors():
    image = transparent_canvas((12, 12))
    draw = ImageDraw.Draw(image)
    for y in range(0, 12, 2):
        for x in range(0, 12, 2):
            draw.point((x, y), fill=(10, 20, 30, 255))
    with pytest.raises(SegmentationComplexityError) as run_err:
        segment_image(image, SegmentationConfig(max_scanline_runs=2))
    assert run_err.value.warning.code == "scanline_complexity_exceeded"

    with pytest.raises(SegmentationComplexityError) as memory_err:
        segment_image(image, SegmentationConfig(max_mask_bytes=1))
    assert memory_err.value.warning.code == "mask_memory_limit_exceeded"

def test_public_models_reject_invalid_values():
    with pytest.raises(ValueError):
        ThreadColorCandidate("color-bad", (256, 0, 0), (1.0, 2.0, 3.0), 1, 1.0, "exact")
    with pytest.raises(ValueError):
        SegmentationWarning("", "")
    with pytest.raises(ValueError):
        SegmentationStatistics(1, 1, 1, 1, 1, 1, 1, 1, 0, 0, 0, "exact")

FIXTURE_ROOT = Path(__file__).resolve().parents[1] / "datasets" / "synthetic" / "phase2"


def _load_fixture(name):
    return load_image(FIXTURE_ROOT / name)


def test_similar_intentional_colors_survive_default_and_lower_merge_thresholds():
    prepared = _load_fixture("similar_intentional_colors.png")
    assert SegmentationConfig().color_merge_delta_e == 10.0
    counts = {
        threshold: segment_image(prepared, SegmentationConfig(color_merge_delta_e=threshold)).statistics.color_count
        for threshold in (5.0, 10.0, 15.0)
    }
    assert counts == {5.0: 2, 10.0: 2, 15.0: 1}
    labs = rgb_to_lab(np.array([[150, 35, 40], [190, 45, 52]], dtype=np.uint8))
    assert 10.0 < np.linalg.norm(labs[0] - labs[1]) < 15.0
    assert segment_image(prepared).statistics.color_count == 2


def test_synthetic_letter_counters_and_disconnected_islands_are_preserved():
    letters = segment_image(_load_fixture("letters_with_holes.png"))
    assert letters.statistics.color_count == 1
    assert letters.statistics.region_count == 2
    assert sum(region.hole_count for color in letters.color_masks for region in color.regions) == 2

    islands = segment_image(_load_fixture("disconnected_same_color.png"))
    assert islands.statistics.color_count == 1
    assert islands.statistics.region_count == 3


def test_transparent_fixture_keeps_white_art_and_ignores_hidden_rgb():
    prepared = _load_fixture("transparent_artwork.png")
    result = segment_image(prepared)
    colors = {color.candidate.rgb for color in result.color_masks}
    assert colors == {(255, 255, 255), (28, 85, 205)}
    assert result.statistics.foreground_pixels < result.statistics.total_pixels
    assert result.statistics.assigned_pixels == result.statistics.foreground_pixels
    assert result.statistics.excluded_pixels == 0


def test_jpeg_artifact_fixture_is_quantized_and_bounded():
    prepared = _load_fixture("jpeg_compression_artifacts.jpg")
    result = segment_image(prepared)
    assert result.statistics.algorithm == "kmeans"
    assert result.statistics.color_count <= SegmentationConfig().max_colors
    assert result.statistics.region_count <= SegmentationConfig().max_regions
    assert result.statistics.assigned_pixels + result.statistics.excluded_pixels == result.statistics.foreground_pixels


def test_segmentation_cli_writes_all_review_artifacts(tmp_path):
    import json
    from stitchai_engine.segmentation_cli import main

    source = FIXTURE_ROOT / "similar_intentional_colors.png"
    output = tmp_path / "audit"
    assert main([
        "--input", str(source), "--output", str(output),
        "--compare-delta-e", "5", "10", "15",
    ]) == 0
    run_dir = output / source.stem
    assert (run_dir / f"original_artwork{source.suffix}").read_bytes() == source.read_bytes()
    assert (run_dir / "preprocessed.png").is_file()
    assert (run_dir / "quantized.png").is_file()
    assert (run_dir / "connected_regions.png").is_file()
    assert (run_dir / "palette_preview.png").is_file()
    mask_files = list((run_dir / "color_masks").glob("*.png"))
    assert len(mask_files) == 2
    stats = json.loads((run_dir / "statistics.json").read_text(encoding="utf-8"))
    assert stats["statistics"]["assigned_pixels"] == stats["statistics"]["foreground_pixels"]
    assert stats["segmentation_config"]["color_merge_delta_e"] == 10.0
    assert stats["segmentation_config"]["max_colors"] == 8
    assert [row["color_count"] for row in stats["threshold_comparison"]] == [2, 2, 1]
    (output / "errors.json").write_text("stale", encoding="utf-8")
    assert main(["--input", str(source), "--output", str(output), "--max-colors", "1"]) == 0
    assert not (output / "errors.json").exists()
    assert len(list((run_dir / "color_masks").glob("*.png"))) == 1

@pytest.mark.parametrize(
    "image_path",
    [path for path in (Path(__file__).resolve().parents[1] / "datasets" / "synthetic").rglob("*") if path.suffix.lower() in {".png", ".jpg", ".jpeg"}],
)
def test_synthetic_fixture_masks_are_deterministic_disjoint_and_complete(image_path):
    if image_path.suffix.lower() not in {".png", ".jpg", ".jpeg"}:
        pytest.skip("not a raster fixture")
    prepared = load_image(image_path)
    first = segment_image(prepared)
    second = segment_image(prepared)
    assigned = np.zeros(first.foreground_mask.shape, dtype=bool)
    assert [m.candidate.color_id for m in first.color_masks] == [
        m.candidate.color_id for m in second.color_masks
    ]
    for color_a, color_b in zip(first.color_masks, second.color_masks):
        assert not np.any(assigned & color_a.mask)
        assigned |= color_a.mask
        assert np.array_equal(color_a.mask, color_b.mask)
        assert [r.region_id for r in color_a.regions] == [r.region_id for r in color_b.regions]
    assert not np.any(assigned & first.excluded_mask)
    assert np.array_equal(assigned | first.excluded_mask, first.foreground_mask)
    assert first.statistics.assigned_pixels + first.statistics.excluded_pixels == first.statistics.foreground_pixels





def test_configuration_and_color_mask_models_reject_inconsistent_values():
    with pytest.raises(ValueError, match="max_colors must be an integer"):
        SegmentationConfig(max_colors=2.5)

    image = transparent_canvas((8, 8))
    ImageDraw.Draw(image).rectangle((1, 1, 2, 2), fill=(20, 60, 200, 255))
    valid = segment_image(image).color_masks[0]
    misplaced = ConnectedRegion(
        "region-misplaced", valid.candidate.color_id, valid.candidate.pixel_count,
        (4, 4, 2, 2), (4.5, 4.5), 0, np.ones((2, 2), dtype=bool),
    )
    with pytest.raises(ValueError, match="exactly cover"):
        type(valid)(valid.candidate, valid.mask.copy(), (misplaced,))
