from dataclasses import replace
import json
from pathlib import Path
import sys
import pytest
from shapely.geometry import box, Polygon, shape
from stitchai_engine.layered import profile, plan, StitchLayer, walk
from stitchai_engine.layered_validation import validate
from stitchai_engine.satin_generation import generate_satin_from_explicit_rails
from stitchai_engine.underlay_cli import main

RECT = box(0, 0, 30, 20)
COL = box(0, -2, 30, 2)


def satin():
    return generate_satin_from_explicit_rails(
        ((0, -2), (30, -2)),
        ((0, 2), (30, 2)),
        polygon=COL,
        source_region_id="region-layer",
        color_id="color-fill",
    )


def test_satin_reference():
    s = satin()
    snapshot = s.to_json()
    cfg = profile(left=0.2, right=0.2)
    r = plan(COL, "satin", cfg=cfg, satin=s, underlays=["CENTER_WALK"], neighbors=[])
    assert r["status"] == "supported" and shape(
        r["compensated"]
    ).bounds == pytest.approx((0, -2.2, 30, 2.2))
    st = r["statistics"]
    assert st["compensated_area"] == pytest.approx(132) and st[
        "area_difference"
    ] == pytest.approx(12)
    assert st["underlay_movements"] == 12 and st["underlay_length_mm"] == pytest.approx(
        30
    )
    assert len(r["layers"][0]["paths"][0]["needle_positions"]) == 13
    assert s.to_json() == snapshot and r["original_paths"] != r["layers"][-1]["paths"]
    assert json.dumps(r, sort_keys=True) == json.dumps(
        plan(COL, "satin", cfg=cfg, satin=s, underlays=["CENTER_WALK"], neighbors=[]),
        sort_keys=True,
    )


def test_edge_and_sparse_references():
    e = plan(RECT, "tatami", underlays=["EDGE_WALK"])
    inset = shape(e["insets"][0])
    assert (inset.area, inset.length) == pytest.approx((551, 96))
    assert e["statistics"]["underlay_length_mm"] == pytest.approx(96)
    assert (
        e["neighbor_check"] == "unchecked" and e["statistics"]["collision_area"] is None
    )
    r = plan(
        RECT,
        "tatami",
        cfg=profile(inset=0, relative_angle=0, length=3),
        underlays=["TATAMI"],
    )
    assert r["statistics"]["underlay_length_mm"] >= 300
    paths = r["layers"][0]["paths"]
    rows = [
        (a, b)
        for p in paths
        for a, b in zip(p["needle_positions"], p["needle_positions"][1:])
        if a["y_mm"] == b["y_mm"]
    ]
    assert len(rows) == 100 and len({a["y_mm"] for a, b in rows}) == 10
    assert sum(abs(a["x_mm"] - b["x_mm"]) for a, b in rows) == pytest.approx(300)


def test_safety_and_asymmetry():
    g = RECT.difference(box(8, 4, 12, 12))
    wkb = g.wkb
    r = plan(
        g,
        "tatami",
        cfg=profile(left=0.1, right=0.3),
        underlays=["EDGE_WALK"],
        neighbors=[box(30.2, 0, 32, 20)],
    )
    assert r["status"] == "review" and r["statistics"][
        "collision_area"
    ] == pytest.approx(2)
    assert r["statistics"]["hole_intrusion"] == 0 and r["statistics"]["outside"] == 0
    assert (
        shape(r["compensated"]).bounds == pytest.approx((-0.1, 0, 30.3, 20))
        and g.wkb == wkb
    )
    assert plan(RECT, "tatami", cfg=profile(right=5))["status"] == "unsupported"
    assert (
        plan(RECT, "tatami", underlays=["EDGE_WALK"], cfg=profile(inset=15))["status"]
        == "unsupported"
    )
    assert plan(RECT, "satin")["status"] == "unsupported"
    assert (
        plan(RECT, "tatami", underlays=["NONE"], cfg=profile(density_limit=1))["status"]
        == "review"
    )


@pytest.mark.parametrize(
    "kw",
    [
        {"length": float("nan")},
        {"spacing": 0},
        {"profile": "unknown"},
        {"version": 2},
        {"max_stitches": False},
    ],
)
def test_settings_validation(kw):
    from stitchai_engine.layered import Settings

    with pytest.raises(ValueError):
        Settings(**kw)


def test_order_profiles_and_zero():
    assert profile("knit", spacing=1.8).spacing == 1.8
    r = plan(RECT, "tatami", cfg=profile("denim"), underlays=["EDGE_WALK", "TATAMI"])
    assert r["experimental"] and shape(r["original"]).equals(shape(r["compensated"]))
    assert [(l["order"], l["role"]) for l in r["layers"]] == [
        (0, "UNDERLAY"),
        (1, "UNDERLAY"),
        (2, "TOP_STITCH"),
    ]
    assert plan(COL, "satin", satin=satin())["strategies"] == ["CENTER_WALK"]
    assert plan(RECT, "running")["strategies"] == []


def test_validator_detects_duplicate_and_bounds():
    from shapely.geometry import mapping

    cfg = profile()
    p = walk([RECT.exterior], cfg, "region-layer", "color-fill", "edge")
    layer = StitchLayer("TOP_STITCH", "running", 0, p + p, mapping(RECT))
    st, errors = validate(
        RECT, RECT, [layer], cfg, "region-layer", "color-fill", [], box(0, 0, 20, 20)
    )
    assert st["duplicate_segments"] and "design bounds exceeded" in errors


def test_cli_and_cleanup(tmp_path):
    image = (
        Path(__file__).resolve().parents[1]
        / "datasets/synthetic/phase6/rectangle_with_hole.png"
    )
    args = [
        "--input",
        str(image),
        "--width-mm",
        "30",
        "--region-id",
        "region-9735c3afaacc-000000-000000-00003840",
        "--output",
        str(tmp_path),
    ]
    assert main(args + ["--underlay", "EDGE_WALK"]) == 0
    assert (tmp_path / "edge_walk.svg").is_file()
    (tmp_path / "keep").write_text("user")
    assert main(args + ["--underlay", "NONE"]) == 0
    assert not (tmp_path / "edge_walk.svg").exists() and (tmp_path / "keep").is_file()
    assert (
        json.loads((tmp_path / "validation_report.json").read_text())["status"]
        == "supported"
    )


def test_merged_islands_and_protected_hole_detection():
    from shapely.geometry import MultiPolygon

    g = MultiPolygon((box(0, 0, 4, 4), box(4.25, 0, 8, 4)))
    r = plan(g, "tatami", underlays=["NONE"], cfg=profile(left=0.2, right=0.2))
    assert r["status"] == "review" and any(
        "topology" in i["message"] for i in r["issues"]
    )
    g = RECT.difference(box(10, 5, 12, 8))
    st, errors = validate(
        g, RECT, [], profile(), "region-layer", "color-fill", [], None
    )
    assert (
        st["hole_intrusion"] == pytest.approx(6)
        and st["unauthorized_overflow"] > 0
        and errors
    )


def test_direction_and_sparse_zigzag_constraints():
    r = plan(
        RECT,
        "tatami",
        cfg=profile(direction=90, left=0.2, right=0.4),
        underlays=["NONE"],
    )
    assert shape(r["compensated"]).bounds == pytest.approx((0, -0.2, 30, 20.4))
    r = plan(COL, "satin", satin=satin(), underlays=["ZIGZAG"])
    assert (
        r["status"] == "supported"
        and 0
        < r["statistics"]["underlay_movements"]
        < r["statistics"]["top_movements"] / 2
    )
    assert all(r["statistics"][k] == 0 for k in ("short", "long", "zero", "outside"))
