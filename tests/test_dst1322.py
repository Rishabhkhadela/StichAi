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
