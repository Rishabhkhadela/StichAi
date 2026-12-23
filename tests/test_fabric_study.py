import json
from copy import deepcopy
from dataclasses import replace
from pathlib import Path

import pytest
from shapely.geometry import box
from stitchai_api.config import Design
from stitchai_api.pipeline import process
from stitchai_engine.layered import Settings, inset_walk, plan
from stitchai_engine.stai import canonical, parse

from scripts.fabric_study import TRIALS, points, study
from services.local.standalone import limits


@pytest.fixture(scope="module")
def development():
    cases = json.loads(Path("datasets/dst1321/development.json").read_bytes())
    result = {}
    for case in cases:
        if case["id"] in ("panel", "ribbon", "bracket"):
            report, files = process(
                Path(case["file"]).read_bytes(),
                Design(**case["config"]),
                limits(),
                recovery=True,
            )
            assert report["quality"] == "SUPPORTED"
            result[case["id"]] = parse(files["design.stai"])
    return result


@pytest.mark.parametrize("material", TRIALS)
def test_whole_panel(development, material):
    d = development["panel"]
    before = canonical(d)
    r = study(d, TRIALS[material], True)
    assert r["status"] == "native-study"
    m = r["selected"]
    assert m["underlay_movements"] and m["minimum_mm"] >= 0.5 - 1e-8
    assert m["tie_in_stitches"] == m["tie_off_stitches"] == 2 * (m["trims"] + 1)
    assert r["regions"][0]["area_difference"] == pytest.approx(
        24 * TRIALS[material][-1]
    )
    assert m["min_region_coverage"] >= 0.95 and canonical(d) == before


def test_recovered_layers_never_approve_collision(development):
    d = development["ribbon"]
    assert study(d, TRIALS["cotton"], False)["status"] == "native-study"
    r = study(d, TRIALS["cotton"], True)
    assert r["status"] == "blocked" and r["pair_overlap_mm2"] > 0
    assert "selected" not in r


def test_directional_transfer_preserves_cuts(development):
    r = study(development["bracket"], TRIALS["denim"], False)
    a, b = r["reference"], r["selected"]
    assert b["trims"] == a["trims"]
    assert b["needle_up_mm"] < a["needle_up_mm"]
    assert b["same_color_jumps"] < a["same_color_jumps"]
    assert r["regions"][0]["retained_top"]


def test_wrong_station_and_unverified_context_fail():
    g = box(-5, -3, 5, 3)
    cfg = Settings(profile="woven")
    args = {"neighbors": [], "station_phase": 1, "cfg": cfg}
    p = plan(g, "tatami", underlays=["NONE"], **args)
    pts = points(p)
    assert plan(g, "tatami", underlays=["EDGE_WALK"], **args)["status"] == "unsupported"

    def check(**overrides):
        kw = dict(args, underlays=["EDGE_WALK"], retained_grid_paths=pts)
        return plan(g, "tatami", **(kw | overrides))["status"]

    assert check() == "supported"
    changed = deepcopy(pts)
    changed[0][0] = (0, 0)
    assert check(retained_grid_paths=changed) == "unsupported"
    assert check(neighbors=None) == "unsupported"
    assert check(cfg=replace(cfg, left=0.1)) == "unsupported"


def test_inset_guide_has_no_silent_component_loss():
    cfg = Settings()
    assert inset_walk(box(0, 0, 10, 10), cfg, "region-test", "color-blue")
    with pytest.raises(ValueError):
        inset_walk(
            box(0, 0, 10, 10).union(box(12, 12, 12.2, 12.2)),
            cfg,
            "region-test",
            "color-blue",
        )
