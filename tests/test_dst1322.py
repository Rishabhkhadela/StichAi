import hashlib
import json
from pathlib import Path

import pytest
from shapely.geometry import box
from stitchai_api.config import Design
from stitchai_api.pipeline import process
from stitchai_engine.dst_reader import decode
from stitchai_engine.lanes import stations
from stitchai_engine.stai import parse, verify
from stitchai_engine.tatami import generate_tatami
from stitchai_engine.tatami_models import TatamiFillConfig
from stitchai_engine.tatami_validation import assess

from services.local.standalone import limits


def run(name, **extras):
    case = next(
        i
        for i in json.loads(Path("datasets/dst1321/development.json").read_bytes())
        if i["id"] == name
    )
    raw = Path(case["file"]).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == case["sha256"]
    return process(raw, Design(**case["config"], **extras), limits(), recovery=True)


@pytest.mark.parametrize("name", ["peak", "leaf"])
def test_recovered_single_ink_strict(name):
    report, files = run(name)
    assert report["machine"] == "EXPORTED"
    entry = report["regions"][0]["recovery"]["selected"]
    assert entry["decoded_coverage"] >= 0.9747
    doc = verify(parse(files["design.stai"]))
    assert doc["status"] == "supported" and not doc["excluded"]
    assert decode(files["design.dst"])["rows"][-1][0] == "END"


def test_no_retry_with_explicit_direction_or_required_trim():
    report, files = run("peak", strategy="tatami", tatami_angle=0)
    assert report["quality"] == "REVIEW" and "design.dst" not in files
    report, files = run("ribbon")
    assert "trim" in report["reason"] and "design.dst" not in files


def test_grid_checks_every_interval_including_hole():
    cfg = TatamiFillConfig()
    g = box(-6, -6, 6, 6).difference(box(-2, -2, 2, 2))
    t = generate_tatami(g, cfg, phase=2)
    assert t.status == "supported" and len(t.paths) == 40
    _, v, _ = assess(
        [g],
        t.paths[:-1],
        t.intervals[:-1],
        cfg,
        0,
        t.source_region_id,
        t.color_id,
        phase=2,
    )
    assert "incomplete lattice" in v["errors"]
    with pytest.raises(ValueError):
        stations(-1, 1, 4, cfg)
    with pytest.raises(ValueError):
        stations(-1, 1, 2, TatamiFillConfig(angle=35))


def test_cross_sections_branch_and_ownership_replay():
    from stitchai_engine.branches import sections
    from stitchai_engine.layered import plan
    from stitchai_engine.satin_models import SatinStitchConfig
    from stitchai_engine.sequencing import SequencingConfig, read_inputs
    from stitchai_engine.stai import make_document

    g = box(0, 0, 12, 4).union(box(0, 4, 2, 18)).union(box(10, 4, 12, 18))
    assert len(sections(g, 1)) == 3
    q = plan(
        g,
        "mixed",
        satin=SatinStitchConfig(),
        branch_axis=1,
        neighbors=[],
        underlays=["NONE"],
    )
    assert q["status"] == "supported", q["issues"]
    assert {o["strategy"] for o in q["coverage"]["top"]["ownership"]} == {
        "satin",
        "tatami",
    }
    d = make_document("junction", [q], settings=dict(search="contour-3", routed=True))
    assert d["status"] == "supported" and d["commands"]
    q["coverage"]["top"]["ownership"][0]["paths"] = []
    with pytest.raises(ValueError):
        read_inputs([q], SequencingConfig(search="contour-3"), {})


def test_sections_preserve_counter_and_asymmetric_rails():
    from shapely import union_all
    from stitchai_engine.branches import rails, sections
    from stitchai_engine.satin_models import SatinStitchConfig

    g = box(0, 0, 22, 18).difference(box(5, 5, 16, 14))
    cells = sections(g, 0)
    assert len(cells) == 4 and union_all([p for p, _ in cells]).equals(g)
    col = box(0, 0, 20, 3).union(box(4, 3, 16, 3.2))
    result = rails(
        col, sections(col, 0)[0][1], 0, SatinStitchConfig(), "region-test", "color-test"
    )
    assert result.status == "supported"
    assert result.coverage_assessments[0].geometric_area_coverage_ratio >= 0.95
    tiny = box(0, 0, 20, 0.5)
    assert (
        rails(
            tiny,
            sections(tiny, 0)[0][1],
            0,
            SatinStitchConfig(),
            "region-test",
            "color-test",
        )
        is None
    )


def test_offset_covers_spans_without_deleting_short_intervals():
    import math

    from stitchai_engine.offsets import Offset, offsets

    g = box(0, 0, 10, 10).union(box(3, 10, 3.2, 10.15))
    candidates = offsets(g, 0)
    assert candidates and all(not 0 < x.mm < 0.15 for x in candidates)
    cfg = TatamiFillConfig()
    assert generate_tatami(g, cfg, phase=Offset(0.05)).status == "unsupported"
    assert any(
        generate_tatami(g, cfg, phase=phase).status == "supported"
        for phase in candidates
    )
    assert not offsets(g.union(box(3, 10, 3.2, 10.5)), 0)
    with pytest.raises(ValueError):
        stations(0, 2, Offset(math.nan), cfg)


def test_simulation_same_verified_bytes(tmp_path):
    from stitchai_engine.simulation import load_scene

    _, files = run("rib")
    native = files["design.stai"]
    f = tmp_path / "design.stai"
    f.write_bytes(native)
    assert load_scene(stai=native) == load_scene(stai=f)
    with pytest.raises(ValueError):
        load_scene(stai=native[:-2])
