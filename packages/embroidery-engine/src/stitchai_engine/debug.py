"""Write reviewable PNG and JSON diagnostics for segmentation results."""
from __future__ import annotations
import json
import shutil
from dataclasses import asdict
from pathlib import Path
from typing import Any
import numpy as np
from PIL import Image, ImageDraw
from .models import PreprocessResult
from .segmentation import SegmentationConfig, SegmentationResult

def _region_color(region_id: str) -> tuple[int, int, int]:
    import hashlib
    digest = hashlib.sha256(region_id.encode("ascii")).digest()
    return tuple(64 + (value % 192) for value in digest[:3])

def write_debug_artifacts(source_path: str | Path, preprocessed: PreprocessResult,
                          result: SegmentationResult, output_dir: str | Path, *,
                          config: SegmentationConfig | None = None,
                          threshold_comparison: list[dict[str, Any]] | None = None) -> Path:
    """Save input, normalized, quantized, masks, regions, palette and stats."""
    source_path, output_dir = Path(source_path), Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    for old_original in output_dir.glob("original_artwork.*"):
        if old_original.is_file():
            old_original.unlink()
    shutil.copyfile(source_path, output_dir / f"original_artwork{source_path.suffix.lower()}")
    rgba = np.asarray(preprocessed.image.convert("RGBA"), dtype=np.uint8)
    Image.fromarray(rgba, "RGBA").save(output_dir / "preprocessed.png")
    quantized = rgba.copy()
    quantized[..., :3][result.excluded_mask] = (255, 0, 255)
    regions = np.zeros((*result.foreground_mask.shape, 4), dtype=np.uint8)
    mask_dir = output_dir / "color_masks"
    mask_dir.mkdir(exist_ok=True)
    for old_mask in mask_dir.glob("color-*.png"):
        if old_mask.is_file():
            old_mask.unlink()
    palette_data, region_data = [], []
    for color_mask in result.color_masks:
        color = color_mask.candidate
        quantized[..., :3][color_mask.mask] = color.rgb
        Image.fromarray(color_mask.mask.astype(np.uint8) * 255, "L").save(mask_dir / f"{color.color_id}.png")
        palette_data.append({
            "color_id": color.color_id, "rgb": list(color.rgb), "lab_d65": list(color.lab),
            "pixel_count": color.pixel_count, "coverage": color.coverage, "source": color.source,
        })
        for region in color_mask.regions:
            x, y, width, height = region.bbox_xywh
            rgb = _region_color(region.region_id)
            regions[y:y + height, x:x + width][region.mask] = (*rgb, 255)
            region_data.append({
                "region_id": region.region_id, "color_id": region.color_id,
                "pixel_count": region.pixel_count, "bbox_xywh": list(region.bbox_xywh),
                "centroid_xy": list(region.centroid_xy), "hole_count": region.hole_count,
                "visualization_rgb": list(rgb),
            })
    Image.fromarray(quantized, "RGBA").save(output_dir / "quantized.png")
    Image.fromarray(regions, "RGBA").save(output_dir / "connected_regions.png")
    preview = Image.new("RGB", (520, max(60, 20 + len(palette_data) * 52)), "white")
    draw = ImageDraw.Draw(preview)
    for index, color in enumerate(palette_data):
        y = 12 + index * 52
        draw.rectangle((12, y, 62, y + 36), fill=tuple(color["rgb"]))
        draw.text((76, y + 2), f'{color["color_id"]}  RGB {tuple(color["rgb"])}', fill="black")
        draw.text((76, y + 19), f'{color["pixel_count"]} px  |  {color["coverage"]:.3%}', fill="black")
    preview.save(output_dir / "palette_preview.png")
    stats = {
        "source": str(source_path),
        "preprocessing": {
            "format": preprocessed.format.value, "original_size": list(preprocessed.original_size),
            "normalized_size": list(preprocessed.normalized_size),
            "had_transparency": preprocessed.had_transparency,
            "exif_orientation_applied": preprocessed.exif_orientation_applied,
            "background_mode": preprocessed.background_mode.value,
            "denoise_radius": preprocessed.denoise_radius,
        },
        "statistics": {key: getattr(result.statistics, key)
                       for key in result.statistics.__dataclass_fields__},
        "supported": result.supported,
        "segmentation_config": asdict(config) if config is not None else None,
        "colors": palette_data, "regions": region_data,
        "warnings": [{
            "code": warning.code, "message": warning.message, "severity": warning.severity,
            "affected_ids": list(warning.affected_ids), "pixel_count": warning.pixel_count,
        } for warning in result.warnings],
        "excluded_foreground_pixels": int(np.count_nonzero(result.excluded_mask)),
        "threshold_comparison": threshold_comparison or [],
    }
    (output_dir / "statistics.json").write_text(
        json.dumps(stats, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return output_dir
