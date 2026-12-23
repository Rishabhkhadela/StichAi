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
    d = make_document("junction", [q], settings={"search": "contour-3", "routed": True})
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


def test_neck_recovery_preserves_counter_and_owns_every_path():
    from shapely import union_all
    from shapely.geometry import LineString, shape

    report, files = run("fish")
    doc = verify(parse(files["design.stai"]))
    assert report["quality"] == "SUPPORTED" and "design.dst" not in files
    assert len(doc["plans"]) == 4 and not doc["excluded"]
    p = next(p for p in doc["plans"] if p["strategy"] == "mixed")
    top = p["coverage"]["top"]
    g = shape(p["original"])
    assert len(g.interiors) == 1 and top["tip_covered"]
    assert top["area_ratio"] > 0.99 and 0.36 <= top["seam_spacing_mm"] <= 0.4000001
    assert 0 <= top["seam_overlap_mm2"] <= 0.005 * g.area
    cells = [shape(o["polygon"]) for o in top["ownership"]]
    assert len(cells) == 2 and union_all(cells).equals(g)
    assert cells[0].intersection(cells[1]).area == 0
    for path in p["layers"][-1]["paths"]:
        line = LineString([(v["x_mm"], v["y_mm"]) for v in path["needle_positions"]])
        assert g.covers(line)
        assert sum(c.covers(line) for c in cells) == 1


def test_neck_split_declines_two_large_lobes_and_other_pitches():
    from stitchai_engine.section_fill import partitions, section_paths

    g = box(0, 0, 5, 5).union(box(6, 0, 11, 5)).union(box(5, 2, 6, 2.15))
    assert not list(partitions(g, 0.4)) and not list(partitions(g, 0.3))
    with pytest.raises(ValueError, match="no complete"):
        section_paths(g, "region-test", "color-test", TatamiFillConfig())


@pytest.mark.parametrize(
    "name,max_trims", [("monogram", 1), ("blossom", 5), ("toran", 6), ("ribbon", 2)]
)
def test_regional_search_keeps_mandatory_trims(name, max_trims):
    from stitchai_engine.grid_planning import constrained
    from stitchai_engine.machine_export import Profile

    report, files = run(name)
    d = verify(parse(files["design.stai"]))
    assert d["status"] == "supported" and d["settings"]["search"] == (
        "contour-3" if name == "ribbon" else "contour-6"
    )
    assert "design.dst" not in files and report["machine"] == "REJECTED"
    v = d["validation"]
    assert not v["errors"] and not d["excluded"]
    counts = v["command_counts"]
    assert 0 < counts["COLOR_CHANGE"] <= counts["TRIM"] <= max_trims
    for i, c in enumerate(d["commands"]):
        if c["op"] == "COLOR_CHANGE":
            assert i and d["commands"][i - 1]["op"] == "TRIM"
    if name != "toran":
        assert "trim" in report["reason"]
        assert "edges" in constrained(d, Profile(), diagnostic=True)
    if name == "monogram":
        assert run(name)[1]["design.stai"] == files["design.stai"]


def test_private_input_collector_requires_both_exact_files(tmp_path, monkeypatch):
    from zipfile import ZipFile

    from scripts import collect_botanicals as collector

    images = {"a.png": b"first", "b.png": b"second"}
    monkeypatch.setattr(
        collector,
        "APPROVED",
        {hashlib.sha256(data).hexdigest(): name for name, data in images.items()},
    )
    output = tmp_path / "bundle.zip"
    (tmp_path / "b.png").write_bytes(b"wrong")
    (tmp_path / "a.src").write_bytes(images["a.png"])
    with pytest.raises(FileNotFoundError):
        collector.collect(tmp_path, output)
    assert not output.exists()
    (tmp_path / "other.PNG").write_bytes(images["b.png"])
    collector.collect(tmp_path, output)
    with ZipFile(output) as archive:
        assert {key: archive.read(key) for key in archive.namelist()} == images
    with pytest.raises(FileExistsError):
        collector.collect(tmp_path, output)
