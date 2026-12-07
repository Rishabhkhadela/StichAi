from dataclasses import replace
import json
import math
from pathlib import Path
import sys

from PIL import Image
import pytest
from shapely.geometry import LineString, Polygon, box
from stitchai_engine.satin_generation import (
    generate_satin_from_centerline,
    generate_satin_from_explicit_rails,
)
from stitchai_engine.satin_geometry import extend_endpoints, UnsupportedSatinGeometry
from stitchai_engine.satin_models import SatinStitchConfig, SatinStitchResult
from stitchai_engine.satin_coverage import measure_coverage, rail_profile
from stitchai_engine.satin_diagnostics import render

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from benchmark_phase5_1 import run_case


def test_original_rounded_artwork_regression():
    r, _ = run_case("straight-30mm", "automatic-raster")
    c = r.columns[0]
    assert LineString(c.original_centerline_mm).length == pytest.approx(24.238410596)
    assert LineString(c.extended_centerline_mm).length == pytest.approx(30)
    assert all(e.applied for e in c.endpoint_extensions)
    a, (_, env, missing, overflow) = measure_coverage(c, r.config)
    assert 0.95 < a.geometric_area_coverage_ratio < 1
    assert a.longitudinal_coverage_ratio > 0.95
    assert a.start_uncovered_distance_mm + a.end_uncovered_distance_mm == pytest.approx(
        30 - a.generated_longitudinal_span_mm
    )
    assert env.area + missing.area == pytest.approx(a.source_polygon_area_mm2)
    assert overflow.area == 0 and missing.area > 0 and r.validation.stitch_path_valid
    assert SatinStitchResult.from_dict(json.loads(r.to_json())).to_json() == r.to_json()


def test_exact_rectangle_extension_and_progression():
    r = generate_satin_from_centerline(((3, 0), (28, 0)), polygon=box(0, -2, 30, 2))
    assert [e.distance_mm for e in r.columns[0].endpoint_extensions] == pytest.approx(
        [3, 2]
    )
    assert r.coverage_assessments[0].valid_satin_envelope_area_mm2 == pytest.approx(120)
    points = r.stitch_paths[0].needle_positions
    assert len(points) == 151 and r.statistics.stitch_movement_count == 150
    assert all(
        abs(b.x_mm - a.x_mm) == pytest.approx(0.2) for a, b in zip(points, points[1:])
    )
    assert all(
        p["spacing_mm"] == pytest.approx(0.4)
        for p in rail_profile(r.columns[0], r.stitch_paths[0], r.config)
    )


@pytest.mark.parametrize(
    "name,expected",
    [
        ("circular-arc", "supported"),
        ("rounded-caps", "supported"),
        ("pointed-cap", "review"),
        ("sinusoidal-variable-column", "supported"),
        ("tapered_variable_column.png", "supported"),
    ],
)
def test_terminals_and_sampling(name, expected):
    mode = "automatic-raster" if name.endswith(".png") else "automatic-centerline"
    r, _ = run_case(name, mode)
    repeat, _ = run_case(name, mode)
    assert r.to_json() == repeat.to_json()
    assert r.status == expected and r.validation.stitch_path_valid
    assert (
        r.validation.zero_length_movement_count == r.validation.hole_crossing_count == 0
    )
    if name == "circular-arc":
        rows = rail_profile(r.columns[0], r.stitch_paths[0], r.config)
        means = {
            side: sum(v) / len(v)
            for side in ("inner", "outer")
            if (v := [a["spacing_mm"] for a in rows if a["curve_side"] == side])
        }
        assert means["outer"] > means["inner"] > 0
    if name == "pointed-cap":
        a = r.coverage_assessments[0]
        assert a.end_uncovered_distance_mm >= 0.75 and a.status == "incomplete"
        assert all(s.width_mm >= 1 for s in r.columns[0].correspondence.cross_sections)


@pytest.mark.parametrize(
    "polygon,line",
    [
        (box(0, 0, 10, 4), ((-1, 2), (5, 2))),
        (
            Polygon(box(0, 0, 10, 4).exterior, [box(6, 1, 7, 3).exterior]),
            ((2, 2), (5, 2)),
        ),
    ],
)
def test_no_extension_outside_or_across_holes(polygon, line):
    with pytest.raises(UnsupportedSatinGeometry):
        extend_endpoints(line, polygon, SatinStitchConfig())


def test_bounded_extension_and_uncovered_ends():
    r = generate_satin_from_centerline(
        ((4, 2), (7, 2)),
        polygon=box(0, 0, 12, 4),
        config=SatinStitchConfig(maximum_endpoint_extension_mm=1),
    )
    assert r.status == "review" and r.validation.stitch_path_valid
    a = r.coverage_assessments[0]
    assert (
        a.uncovered_region_count,
        a.maximum_uncovered_component_area_mm2,
    ) == pytest.approx((2, 20))
    assert a.geometric_area_coverage_ratio == pytest.approx(0.25)
    assert not any(e.applied for e in r.columns[0].endpoint_extensions)


@pytest.mark.parametrize("cut", [box(3, 1, 4, 3), box(3, 2, 4, 5)])
def test_envelope_hole_or_concavity(cut):
    poly = box(0, 0, 8, 4).difference(cut)
    r = generate_satin_from_explicit_rails(
        ((0, 0), (8, 0)), ((0, 4), (8, 4)), polygon=poly
    )
    a = r.coverage_assessments[0]
    assert r.status == "review" and a.status == "invalid"
    assert a.envelope_overflow_area_mm2 == pytest.approx(32 - poly.area)
    assert a.envelope_intersection_area_mm2 == pytest.approx(poly.area)


def test_report_overlapping_cells():
    r = generate_satin_from_centerline(((0, 0), (10, 0)), polygon=box(0, -2, 10, 2))
    c = r.columns[0]
    s = list(c.correspondence.cross_sections)
    s[3] = replace(s[1], index=3, station_mm=s[3].station_mm)
    changed = replace(
        c, correspondence=replace(c.correspondence, cross_sections=tuple(s))
    )
    assert measure_coverage(changed, r.config)[0].overlapping_cell_count > 0


@pytest.mark.parametrize(
    "key,value",
    [
        ("maximum_endpoint_extension_mm", float("nan")),
        ("minimum_geometric_coverage_ratio", 1.01),
        ("normal_estimation_window_mm", False),
    ],
)
def test_invalid_configuration(key, value):
    with pytest.raises(ValueError):
        SatinStitchConfig(**{key: value})


def test_vector_and_raster_diagnostics(tmp_path):
    r, _ = run_case("straight-30mm", "automatic-raster")
    render(tmp_path, r)
    assert 1200 <= max(Image.open(tmp_path / "coverage_overlay.png").size) <= 1600
    svg = (tmp_path / "coverage_overlay.svg").read_text()
    assert "<path" in svg and "mm" in svg and "<image" not in svg
    data = json.loads((tmp_path / "coverage_statistics.json").read_text())
    assert (
        data["coverage"]["uncovered_polygon_area_mm2"] > 0
        and data["extensions"][0]["applied"]
    )


def test_branched_artwork_stays_unsupported():
    r, _ = run_case("branched_letter_A.png", "automatic-raster")
    assert (
        r.status == "unsupported" and not r.stitch_paths and not r.coverage_assessments
    )


def test_disconnected_source_and_closed_centerline_rejected():
    poly = box(0, 0, 3, 2).union(box(5, 0, 9, 2))
    r = generate_satin_from_explicit_rails(
        ((0, 0), (9, 0)), ((0, 2), (9, 2)), polygon=poly
    )
    assert r.status == "unsupported" and not r.columns
    r = generate_satin_from_centerline(
        ((1, 1), (2, 2), (2, 1), (1, 1)), polygon=box(0, 0, 3, 3)
    )
    assert r.status == "unsupported"


def test_small_residual_reported_even_when_target_met():
    r, _ = run_case("straight-30mm", "automatic-raster")
    assert r.coverage_assessments[0].status == "meets_target"
    assert any("outside the envelope" in msg for msg in r.validation.warnings)


def test_cap_limited_by_minimum_width_and_invalid_interior_width():
    r, _ = run_case("pointed-cap", "automatic-centerline")
    assert r.columns[0].correspondence.cross_sections[-1].width_mm >= 1
    assert any("minimum width" in w.message for w in r.warnings)
    r = generate_satin_from_centerline(((0, 0), (10, 0)), polygon=box(0, -0.1, 10, 0.1))
    assert r.status == "unsupported" and not r.stitch_paths
