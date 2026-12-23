import hashlib
import json
from pathlib import Path

import pytest
from shapely.geometry import box
from stitchai_api.config import Design
from stitchai_api.pipeline import process
from stitchai_engine.controller import (
    PROFILES,
    audit,
    compile_controller,
    interpret,
    pattern,
    prepare,
)
from stitchai_engine.controller_cli import save
from stitchai_engine.dst_reader import decode
from stitchai_engine.grid_planning import compile_planned, constrained
from stitchai_engine.machine_export import Profile
from stitchai_engine.stai import canonical, parse, verification_scope, verify
from stitchai_engine.tatami_models import TatamiFillConfig
from stitchai_engine.variable_rows import grid_fill

from services.local.standalone import limits


def example(name):
    case = next(
        r
        for r in json.loads(Path("datasets/dst1321/development.json").read_bytes())
        if r["id"] == name
    )
    raw = Path(case["file"]).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == case["sha256"]
    report, files = process(raw, Design(**case["config"]), limits(), recovery=True)
    assert report["machine"] == "REJECTED" and "design.dst" not in files
    return verify(parse(files["design.stai"]))


@pytest.mark.parametrize(
    "name,cuts,colors,changed",
    [
        ("monogram", 1, 1, 1),
        ("ribbon", 2, 2, 0),
        ("blossom", 5, 1, 0),
        ("fish", 13, 3, 3),
        ("toran", 6, 2, 3),
    ],
)
def test_controller_records_are_separate_and_exact(
    name, cuts, colors, changed, tmp_path
):
    with verification_scope():
        d = example(name)
        original = canonical(d)
        if changed:
            with pytest.raises(
                ValueError, match="no feasible grid path|decoded coverage below target"
            ):
                compile_controller(d, "brother-pr1050x-j5")
        candidate = prepare(d, "brother-pr1050x-j5", allow_replan=True)
        doc, edits, first = candidate
        assert canonical(d) == original and len(edits) == changed
        assert doc["threads"] == d["threads"]
        assert [canonical(p["original"]) for p in doc["plans"]] == [
            canonical(p["original"]) for p in d["plans"]
        ]
        assert not doc["excluded"] and not doc["validation"]["errors"]
        assert constrained(doc, Profile(), diagnostic=True)["edges"] > 0
        with pytest.raises(ValueError, match="trim|quantized"):
            compile_planned(doc, Profile())
        for key, (n, _) in PROFILES.items():
            data, decoded, steps, chart, report = compile_controller(doc, key)
            assert decode(data) == decoded and len(chart) == colors + 1
            assert (
                len(report["cut_starts"]) == cuts
                and len(report["color_records"]) == colors
            )
            assert min(report["coverage"].values()) >= 0.95
            assert not report["production_eligible"]
            assert all(j <= n for _, j in report["jump_runs"])
            assert [
                s["first_record"]
                for c, s in zip(doc["commands"], steps, strict=True)
                if c["op"] == "TRIM"
            ] == report["cut_starts"]
            if n == 5:
                assert data == first[0]
                with pytest.raises(ValueError, match="ambiguous"):
                    audit(data, doc, steps, "melco-summit-j4", Profile())
            else:
                with pytest.raises(ValueError, match="missing"):
                    audit(data, doc, steps, "brother-pr1050x-j5", Profile())
        if name == "fish":
            assert any(e["replacement"].get("tip_covered") for e in edits)
            assert (
                compile_controller(verify(parse(canonical(doc))), "brother-pr1050x-j5")[
                    0
                ]
                == first[0]
            )
        if name == "ribbon":
            out = tmp_path / "new"
            save(out, d, "brother-pr1050x-j5", Profile(), candidate)
            assert not (out / "design.dst").exists()
            with pytest.raises(FileExistsError):
                save(out, d, "brother-pr1050x-j5", Profile(), candidate)
            with pytest.raises(ValueError):
                compile_controller(d, "generic")
            with pytest.raises(ValueError):
                compile_controller(d, "brother-pr1050x-j5", Profile(width=1))
            with pytest.raises(ValueError):
                compile_controller(d, "melco-summit-j4", Profile(records=12))
            with pytest.raises(ValueError):
                compile_controller(
                    d, "melco-summit-j4", Profile(trim="diagnostic-omit")
                )


@pytest.mark.parametrize("n", [2, 3, 4, 5])
def test_marker_returns_to_origin_and_does_not_stitch(n):
    rows = pattern(n)
    assert len(rows) == n and all(x or y for x, y in rows)
    assert sum(x for x, y in rows) == sum(y for x, y in rows) == 0


def test_unintended_jump_runs_detected():
    jump = ("JUMP", 1, 0)
    change = ("COLOR_CHANGE", 0, 0)
    assert interpret([jump] * 3 + [change] + [jump] * 4, 4) == (
        [4],
        [3],
        [(0, 3), (4, 4)],
    )
    with pytest.raises(ValueError, match="ambiguous"):
        interpret([jump] * 5, 4)
    with pytest.raises(ValueError):
        pattern(1)


@pytest.mark.parametrize("name", ["buta", "vine"])
def test_no_partial_machine_files(name):
    with verification_scope():
        d = example(name)
        for key in PROFILES:
            with pytest.raises(ValueError, match="complete"):
                prepare(d, key, allow_replan=True)


def test_variable_rows_do_not_bridge_holes_or_narrow_corridors():
    ring = box(0, 0, 5, 5).difference(box(1, 1, 4, 4))
    narrow = box(0, 0, 3, 3).union(box(3, 1, 5, 1.12)).union(box(5, 0, 8, 3))
    for method in ("neck", "variable"):
        for g in (ring, narrow):
            with pytest.raises(ValueError):
                grid_fill(g, TatamiFillConfig(), "r", "c", method)


def test_unsplit_default_counter_keeps_bytes_and_avoids_grid_exhaustion():
    with verification_scope():
        case = next(
            r
            for r in json.loads(Path("datasets/dst1321/development.json").read_bytes())
            if r["id"] == "counter"
        )
        report, files = process(
            Path(case["file"]).read_bytes(),
            Design(**case["config"]),
            limits(),
            recovery=True,
        )
        assert report["machine"] == "EXPORTED"
        doc = verify(parse(files["design.stai"]))
        for profile in PROFILES:
            assert compile_controller(doc, profile)[0] == files["design.dst"]
