"""Run identical fixtures in baseline and improved engine subprocesses."""

import argparse
import json
import math
import os
import subprocess
import sys
import time
import tracemalloc
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/phase5_1"
CASES = (
    ("straight-reference", "explicit", "30 × 4 mm rectangle", True),
    ("tapered-variable-width", "explicit", "asymmetric variable width", True),
    ("hole-crossing-rejection", "explicit", "rails spanning a hole", False),
    ("sinusoidal-variable-column", "automatic-centerline", "smooth S", True),
    ("straight_column.png", "automatic-raster", "40 mm rounded rectangle", True),
    ("curved_border.png", "automatic-raster", "open raster arc", True),
    (
        "tapered_variable_column.png",
        "automatic-raster",
        "unbranched raster taper",
        True,
    ),
    (
        "simple_letter_stroke_I.png",
        "automatic-raster",
        "over-width rectangle at 40 mm scale",
        False,
    ),
    ("branched_letter_A.png", "automatic-raster", "branched letter", False),
    ("letter_O_hole.png", "automatic-raster", "closed loop with hole", False),
    ("wide_region.png", "automatic-raster", "over-width rectangle", False),
    (
        "fragmented_jpeg.jpg",
        "automatic-raster",
        "fragmented JPEG selected region",
        False,
    ),
    ("straight-30mm", "automatic-raster", "original 30 mm regression", True),
    ("circular-arc", "automatic-centerline", "analytic annular segment", True),
    ("pointed-cap", "automatic-centerline", "flat start and triangular tip", True),
    ("rounded-caps", "automatic-centerline", "capsule", True),
)


def run_case(name, mode):
    import benchmark_phase5 as b
    from shapely.geometry import LineString, Polygon

    if mode == "explicit":
        file = {
            "straight-reference": "straight_reference",
            "tapered-variable-width": "tapered_column",
            "hole-crossing-rejection": "hole_crossing",
        }[name]
        return b._explicit_case(b._json_fixture(file + ".json"))
    if mode == "automatic-raster":
        if name == "straight-30mm":
            return b._raster_case(b.FIXTURES / "straight_column.png", width_mm=30)
        return b._raster_case(b.FIXTURES / name)
    if name == "sinusoidal-variable-column":
        line = b._sine_centerline()
        polygon = b._parallel_polygon(line)
    elif name == "circular-arc":
        line = [(20 * math.cos(i / 100), 20 * math.sin(i / 100)) for i in range(101)]
        polygon = b._parallel_polygon(line, 1.5)
    elif name == "pointed-cap":
        line = ((2, 0), (26, 0))
        polygon = Polygon(((0, -2), (27, -2), (30, 0), (27, 2), (0, 2)))
    else:
        line = ((3, 0), (27, 0))
        polygon = LineString(((2, 0), (28, 0))).buffer(2, quad_segs=24)
    return b._sine_case(line, polygon)


def worker(dest):
    import benchmark_phase5  # Exclude module loading from case timings.

    dest.mkdir(parents=True, exist_ok=True)
    rows = []
    for name, mode, geometry, expected in CASES:
        row = dict(case=name, mode=mode, geometry=geometry, expected_supported=expected)
        tracemalloc.start()
        started = time.perf_counter()
        try:
            result, metadata = run_case(name, mode)
            row["runtime_seconds"] = time.perf_counter() - started
            row["python_peak_bytes"] = tracemalloc.get_traced_memory()[1]
            row["metadata"] = metadata
            (dest / (name + ".json")).write_text(result.to_json(), encoding="utf-8")
        except Exception as error:
            row["exception"] = repr(error)
        finally:
            tracemalloc.stop()
        rows.append(row)
    (dest / "measurements.json").write_text(
        json.dumps(rows, indent=2), encoding="utf-8"
    )


def evaluate(dest):
    from stitchai_engine.satin_models import SatinStitchResult
    from stitchai_engine.satin_coverage import (
        measure_coverage,
        rail_profile,
        section_angles,
    )

    rows = json.loads((dest / "measurements.json").read_text())
    for row in rows:
        if "exception" in row:
            row.update(classification="unexpected execution error", correct=False)
            continue
        raw = json.loads((dest / (row["case"] + ".json")).read_text(encoding="utf-8"))
        result = SatinStitchResult.from_dict(raw)
        c = result.columns[0] if result.columns else None
        a = measure_coverage(c, result.config)[0] if c else None
        accepted = result.status == "supported"
        valid = result.validation.passed
        expected = row["expected_supported"]
        if not expected and not accepted:
            label = "correctly rejected unsupported geometry"
        elif not c:
            label = "incorrectly rejected supported geometry"
        elif not valid:
            label = "supported but invalid stitches or envelope"
        elif a.status not in ("complete", "meets_target"):
            label = (
                "supported but incomplete coverage"
                if a.status == "incomplete"
                else "supported but invalid envelope"
            )
        else:
            label = "supported and valid"
        profile = rail_profile(c, result.stitch_paths[0], result.config) if c else []
        curves = {}
        for side in ("inner", "outer"):
            values = [p["spacing_mm"] for p in profile if p["curve_side"] == side]
            if values:
                curves[side] = dict(
                    count=len(values),
                    minimum_mm=min(values),
                    maximum_mm=max(values),
                    mean_mm=sum(values) / len(values),
                )
        represented = bool(c and valid)
        row.update(
            curve_spacing=curves,
            classification=label,
            correct=(represented == expected),
            ready_classification_correct=(accepted == expected),
            status=result.status,
            validation=raw["validation"],
            coverage=asdict(a) if a else None,
            statistics=raw["statistics"],
            spacing_deviation_range_mm=[
                min((p["deviation_mm"] for p in profile), default=None),
                max((p["deviation_mm"] for p in profile), default=None),
            ],
            max_section_angle_deg=max(section_angles(c), default=0) if c else None,
            warnings=[asdict(w) for w in result.warnings],
        )
    return rows


def summary(rows):
    accepted = [r for r in rows if r.get("status") == "supported"]
    ratios = [r["coverage"]["geometric_area_coverage_ratio"] for r in accepted]
    return dict(
        total=len(rows),
        expected_supported=sum(r["expected_supported"] for r in rows),
        expected_unsupported=sum(not r["expected_supported"] for r in rows),
        correctly_supported=sum(r["expected_supported"] and r["correct"] for r in rows),
        correctly_ready=sum(r["expected_supported"] for r in accepted),
        support_accuracy=sum(r["correct"] for r in rows) / len(rows),
        ready_accuracy=sum(r.get("ready_classification_correct", False) for r in rows)
        / len(rows),
        correctly_rejected=sum(
            not r["expected_supported"] and r["correct"] for r in rows
        ),
        incorrect_rejections=sum(
            r["expected_supported"] and not r["correct"] and "exception" not in r
            for r in rows
        ),
        incomplete=sum(
            bool(r.get("coverage") and r["coverage"]["status"] == "incomplete")
            for r in rows
        ),
        invalid_paths=sum(
            bool(
                r.get("statistics", {}).get("stitch_path_count")
                and not r["validation"]["passed"]
            )
            for r in rows
        ),
        errors=sum("exception" in r for r in rows),
        mean_accepted_area_ratio=sum(ratios) / len(ratios) if ratios else None,
        minimum_accepted_area_ratio=min(ratios, default=None),
        runtime_seconds=sum(r.get("runtime_seconds", 0) for r in rows),
        peak_traced_python_bytes=max(
            (r.get("python_peak_bytes", 0) for r in rows), default=0
        ),
    )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--baseline-root", type=Path)
    p.add_argument("--worker", type=Path)
    args = p.parse_args()
    if args.worker:
        worker(args.worker)
        return
    runs = {}
    for key, repo in [("baseline", args.baseline_root), ("improved", ROOT)]:
        if repo is None:
            continue
        dest = OUT / key
        paths = [
            str(repo.resolve() / p)
            for p in ("packages/embroidery-engine/src", "packages/shared-schemas/src")
        ]
        env = {
            **os.environ,
            "PYTHONPATH": os.pathsep.join(paths + [os.environ.get("PYTHONPATH", "")]),
        }
        subprocess.run(
            [sys.executable, __file__, "--worker", str(dest)], env=env, check=True
        )
        rows = evaluate(dest)
        runs[key] = dict(
            cases=rows,
            summary={
                mode: summary(
                    [r for r in rows if mode == "all" or r["mode"].startswith(mode)]
                )
                for mode in ("all", "automatic", "explicit")
            },
        )
    (OUT / "benchmark_summary.json").write_text(
        json.dumps(runs, indent=2, allow_nan=False), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
