"""Command-line segmentation and debug-artifact generator."""
from __future__ import annotations
import argparse
import json
from dataclasses import replace
from pathlib import Path
from .debug import write_debug_artifacts
from .image import ImageValidationError, load_image
from .segmentation import SegmentationComplexityError, SegmentationConfig, segment_image

_SUPPORTED = {".png", ".jpg", ".jpeg"}

def _comparison(preprocessed, config: SegmentationConfig, thresholds: list[float]):
    rows = []
    for threshold in thresholds:
        result = segment_image(preprocessed, replace(config, color_merge_delta_e=threshold))
        rows.append({
            "cie76_delta_e_threshold": threshold, "color_count": result.statistics.color_count,
            "region_count": result.statistics.region_count,
            "colors": [{"color_id": item.candidate.color_id, "rgb": list(item.candidate.rgb),
                        "pixel_count": item.candidate.pixel_count} for item in result.color_masks],
            "warnings": [warning.code for warning in result.warnings],
        })
    return rows

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Segment PNG/JPEG artwork and write review artifacts.")
    parser.add_argument("--input", required=True, type=Path, help="Image file or directory")
    parser.add_argument("--output", type=Path, default=Path("outputs/phase2"))
    parser.add_argument("--recursive", action="store_true", help="Search nested input directories")
    parser.add_argument("--alpha-threshold", type=int, default=0)
    parser.add_argument("--max-colors", type=int, default=8)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--merge-delta-e", type=float, default=10.0)
    parser.add_argument("--minimum-color-coverage", type=float, default=0.0)
    parser.add_argument("--min-component-area", type=int, default=0)
    parser.add_argument("--compare-delta-e", type=float, nargs="+", default=[5.0, 10.0, 15.0])
    return parser

def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    source, output_root = args.input.resolve(), args.output.resolve()
    if not source.exists():
        raise SystemExit(f"input does not exist: {source}")
    if source.is_file():
        paths = [source] if source.suffix.lower() in _SUPPORTED else []
        base = source.parent
    else:
        iterator = source.rglob("*") if args.recursive else source.iterdir()
        paths = sorted(p for p in iterator if p.is_file() and p.suffix.lower() in _SUPPORTED)
        base = source
    if not paths:
        raise SystemExit("input contains no PNG or JPEG images")
    config = SegmentationConfig(
        alpha_threshold=args.alpha_threshold, max_colors=args.max_colors,
        random_seed=args.seed, color_merge_delta_e=args.merge_delta_e,
        minimum_color_coverage=args.minimum_color_coverage,
        min_component_area=args.min_component_area,
    )
    failures = []
    for path in paths:
        artifact_dir = output_root / path.relative_to(base).parent / path.stem
        try:
            preprocessed = load_image(path)
            result = segment_image(preprocessed, config)
            comparison = _comparison(preprocessed, config, args.compare_delta_e)
            write_debug_artifacts(path, preprocessed, result, artifact_dir,
                                  config=config, threshold_comparison=comparison)
            print(f"{path}: {result.statistics.color_count} colors, "
                  f"{result.statistics.region_count} regions -> {artifact_dir}")
        except (ImageValidationError, SegmentationComplexityError, OSError, ValueError) as exc:
            failures.append({"source": str(path), "error": str(exc)})
            print(f"ERROR {path}: {exc}")
    error_file = output_root / "errors.json"
    if failures:
        output_root.mkdir(parents=True, exist_ok=True)
        error_file.write_text(json.dumps(failures, indent=2) + "\n", encoding="utf-8")
        return 1
    if error_file.exists():
        error_file.unlink()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
