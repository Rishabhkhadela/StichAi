from dataclasses import replace
import json
import math
from pathlib import Path
import sys
from PIL import Image
import pytest
from shapely import affinity
from shapely.geometry import (
    box,
    Polygon,
    MultiPolygon,
    GeometryCollection,
    LineString,
    Point,
)
from stitchai_engine.tatami import generate_tatami, components, scan
from stitchai_engine.tatami_models import TatamiFillConfig
from stitchai_engine.tatami_validation import assess, coverage_shapes
from stitchai_engine.tatami_cli import main
from stitchai_engine.tatami_debug import OWNED
from stitchai_engine.image import load_image
from stitchai_engine.segmentation import segment_image, SegmentationConfig
from stitchai_engine.vectorization import vectorize_segmentation
from stitchai_engine.vectorization_models import VectorizationConfig
from stitchai_engine.stitch_models import StitchPoint

RECT = box(-15, -10, 15, 10)
FIX = Path(__file__).resolve().parents[1] / "datasets/synthetic/phase6"
sys.path.insert(0, str(FIX.parents[2] / "scripts"))
from benchmark_phase6 import fixtures


def test_analytical_reference_and_stagger():
    for cycle, count in ((1, 500), (4, 537)):
        r = generate_tatami(RECT, TatamiFillConfig(stagger_cycle=cycle))
        assert r.status == "supported" and r.statistics["rows"] == 50
        assert (
            r.statistics["row_movements"] == count and r.statistics["connectors"] == 0
        )
        assert [s.y for s in r.intervals] == pytest.approx(
            [-0.0 - 9.8 + 0.4 * k for k in range(50)]
        )
        assert r.statistics["row_length_mm"] == pytest.approx(1500)
        assert r.coverage["covered_area_mm2"] == pytest.approx(600)
        assert r.coverage["overflow_area_mm2"] < 1e-8
        assert (
            r.statistics["minimum_length_mm"] >= 0.5 - 1e-8
            and r.statistics["maximum_length_mm"] <= 4 + 1e-8
        )
        assert (
            r.paths[0].path.needle_positions[0].x_mm
            < r.paths[1].path.needle_positions[0].x_mm
        )
    assert json.loads(r.to_json())["paths"][0]["path"]["stitch_type"] == "tatami"


@pytest.mark.parametrize(
    "name,g,config,status", fixtures()[2:], ids=[x[0] for x in fixtures()[2:]]
)
def test_labeled_geometry(name, g, config, status):
    r = generate_tatami(g, TatamiFillConfig(**config))
    assert r.status == status
    if status == "unsupported":
        assert not r.paths and r.validation["errors"]
        return
    assert (
        r.validation["passed"]
        and r.statistics["zero"]
        == r.statistics["outside_segments"]
        == r.statistics["hole_crossings"]
        == 0
    )
    if status == "supported":
        assert min(r.coverage["component_ratios"]) >= 0.95
    if name == "rectangular-hole":
        assert r.coverage["covered_area_mm2"] == pytest.approx(576)
        assert r.coverage["raw_band_hole_overlap_mm2"] < 1e-7
        assert r.statistics["interval_count"] == 60


@pytest.mark.parametrize(
    "key,value",
    [
        ("angle", float("nan")),
        ("row_spacing", 0),
        ("max_rows", False),
        ("maximum_length", 2),
        ("stagger_cycle", 0),
        ("minimum_coverage", 1.1),
    ],
)
def test_config(key, value):
    with pytest.raises(ValueError):
        TatamiFillConfig(**{key: value})


def test_auto_angle_order_and_id():
    g = affinity.rotate(box(-8, -2, 8, 2), 30)
    cfg = TatamiFillConfig(angle=None)
    r = generate_tatami(g, cfg)
    assert (
        len(r.candidates) == 12
        and r.angle == min(r.candidates, key=lambda a: a["score"])["angle"]
    )
    assert r.to_json() == generate_tatami(g, cfg).to_json()
    assert (
        r.paths[0].path.path_id
        != generate_tatami(g, cfg, color_id="color-other").paths[0].path.path_id
    )


def test_full_hole_crossing_and_connector_validation():
    g = box(0, 0, 10, 4).difference(box(4, 1, 6, 3))
    r = generate_tatami(g, TatamiFillConfig(row_spacing=0.8))
    assert r.statistics["connectors"] > 0
    fill = r.paths[0]
    points = list(fill.path.needle_positions)
    points[0], points[1] = StitchPoint(1, 2), StitchPoint(9, 2)
    bad = replace(
        fill,
        path=replace(fill.path, needle_positions=tuple(points)),
        intervals=(-1,) + fill.intervals[1:],
    )
    _, report, stats = assess(
        [g], (bad,), r.intervals, r.config, r.angle, r.source_region_id, r.color_id
    )
    assert (
        not report["passed"]
        and stats["hole_crossings"] > 0
        and stats["invalid_connectors"] > 0
    )


def test_missing_row_gap_and_raw_overflow():
    g = box(0, 0, 9, 2)
    r = generate_tatami(g)
    cov, validation, _ = assess(
        [g],
        r.paths[:1] + r.paths[2:],
        r.intervals,
        r.config,
        0,
        r.source_region_id,
        r.color_id,
    )
    assert not validation["passed"] and cov["status"] == "incomplete"
    assert cov["uncovered_area_mm2"] == pytest.approx(3.6)
    _, _, _, missing, overflow = coverage_shapes([g], r.paths, 1)
    assert overflow.area > 0 and missing.area < 1e-8


def test_component_routing_reverse_and_collection():
    p = [box(0, 0, 6, 4), box(7, 0, 12, 4)]
    r = generate_tatami(
        GeometryCollection(p), TatamiFillConfig(row_spacing=0.8, reverse=True)
    )
    assert r.validation["passed"] and r.paths[0].component == 1
    assert r.statistics["connectors"] > 0 and len(r.paths) == 2
    assert (
        generate_tatami(
            GeometryCollection([p[0], LineString([(10, 0), (11, 1)])])
        ).status
        == "unsupported"
    )


def test_infeasible_interior_interval_retained():
    g = Polygon([(0, 0), (8, 0), (8, 4), (0.2, 4), (0.2, 8), (0, 8)])
    r = generate_tatami(g)
    assert r.status == "review" and any(s.reason and not s.filled for s in r.intervals)


def test_touching_vertex_keeps_real_intervals():
    # Scan at the reflex vertex. A point contact cannot bridge an open gap.
    g = Polygon([(0, 0), (6, 0), (6, 4), (4, 4), (3, 2), (2, 4), (0, 4)])
    spans, _ = scan([g], 0, TatamiFillConfig(row_spacing=0.8))
    assert all(
        s.hi > s.lo and g.buffer(1e-9).covers(LineString(((s.lo, s.y), (s.hi, s.y))))
        for s in spans
    )
    assert len([s for s in spans if s.y > 3]) == 2


def test_limits_before_generation():
    for cfg in (
        TatamiFillConfig(max_rows=2),
        TatamiFillConfig(max_intervals=2),
        TatamiFillConfig(max_vertices=3),
    ):
        r = generate_tatami(RECT, cfg)
        assert r.status == "unsupported" and not r.paths


def test_cli_vector_raster_cleanup_and_scale(tmp_path):
    image = Image.new("RGBA", (60, 20), (0, 0, 0, 0))
    image.paste((128, 12, 16, 255), (0, 0, 30, 20))
    image.paste((15, 35, 145, 255), (35, 2, 60, 18))
    src = tmp_path / "two.png"
    image.save(src)
    seg = segment_image(
        load_image(src), SegmentationConfig(max_colors=16, color_merge_delta_e=0)
    )
    v = vectorize_segmentation(seg, VectorizationConfig(target_width_mm=60))
    vec = tmp_path / "regions.json"
    vec.write_text(v.to_json())
    ids = [r.source_region_id for r in v.regions]
    out = tmp_path / "out"
    assert main(["--input", str(src), "--width-mm", "60", "--list-regions"]) == 0
    assert (
        main(
            [
                "--input",
                str(src),
                "--width-mm",
                "60",
                "--region-id",
                ids[0],
                "--output",
                str(out),
            ]
        )
        == 0
    )
    assert all((out / n).is_file() for n in OWNED)
    assert max(Image.open(out / "stitch_detail.png").size) >= 1200
    assert "<line" in (out / "local_connectors.svg").read_text()
    notes = out / "notes.txt"
    notes.write_text("keep")
    assert (
        main(
            [
                "--vector-json",
                str(vec),
                "--region-id",
                ids[0],
                "--region-id",
                ids[1],
                "--output",
                str(out),
            ]
        )
        == 0
    )
    assert not (out / "tatami_regions.json").exists() and notes.read_text() == "keep"
    assert (
        json.loads((out / "stitch_statistics.json").read_text())["source_region_count"]
        == 2
    )
