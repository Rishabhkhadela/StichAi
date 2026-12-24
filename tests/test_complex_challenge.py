"""The artwork challenge: a locked set stays locked, and no failed design is hidden."""

import hashlib
import json
from types import SimpleNamespace

import complex_challenge as challenge
import complex_report as report
import complex_summary as summary
import numpy as np
import pytest
from PIL import Image, ImageDraw
from stitchai_engine.source_audit import Scene


@pytest.fixture
def small_set(tmp_path):
    im = Image.new("RGB", (240, 120), "white")
    ImageDraw.Draw(im).rectangle([20, 20, 220, 80], fill=(30, 45, 105))
    rows = []
    for name in ("bar", "gone"):
        file = tmp_path / f"{name}.png"
        im.save(file)
        rows.append(
            dict(
                id=name,
                file=str(file),
                sha256=hashlib.sha256(file.read_bytes()).hexdigest(),
                crop=[0, 0, 240, 120],
            )
        )
    (tmp_path / "gone.png").write_bytes(b"other")
    manifest = tmp_path / "set.json"
    manifest.write_text(json.dumps(dict(cases=rows)))
    return manifest


def test_a_locked_set_does_not_open(small_set, tmp_path):
    with pytest.raises(SystemExit, match="locked"):
        challenge.one("bar", 40, tmp_path / "out" / "bar-40", manifest=small_set)
    # A record of another set opens nothing.
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "started.json").write_text('{"manifest_sha256": "0"}')
    with pytest.raises(SystemExit, match="locked"):
        challenge.one("bar", 40, tmp_path / "out" / "bar-40", manifest=small_set)
    assert challenge.opened(challenge.MANIFEST, tmp_path)


def test_a_permitted_run_keeps_every_design(small_set, tmp_path, monkeypatch, capsys):
    asked = []

    def permitted(*papers):
        asked.append(papers)
        return dict(record={}, permission=dict(owner="Owner"))

    monkeypatch.setattr(challenge.object_evaluate, "permitted", permitted)
    monkeypatch.setattr(challenge, "SIZES", (100,))
    out = tmp_path / "run"
    challenge.reserved("record", "permission", small_set, out)
    assert asked == [("record", "permission", small_set)]
    rows = {p.parent.name: json.loads(p.read_text()) for p in out.glob("*/row.json")}
    assert set(rows) == {"bar-100", "bar-100-optimized", "gone-100"}
    assert rows["bar-100"]["native"] == "complete"
    assert rows["bar-100"]["strict_dst"] == "exported"
    assert rows["gone-100"]["technical"] == "failed" and rows["gone-100"]["causes"]
    assert "gone-100 FAILED" in capsys.readouterr().out
    # The tables count the failed design too.
    plain = [r for r in summary.load(out) if r["mode"] == "fidelity"]
    assert summary.targets(plain)[0][1] == "1 of 2 (50 %)"
    # The same folder cannot be used twice.
    with pytest.raises(FileExistsError):
        challenge.reserved("record", "permission", small_set, out)


def test_every_open_problem_has_a_cause():
    row = dict(
        fidelity=dict(
            missing_share=0.0, extra_share=0.0, wrong_color_share=0.0, lost_marks=0
        ),
        open_issues=[],
        missing_mm2={},
        reasons=[],
        still_open=["thread ink-00 does not match its color in the picture"],
    )
    assert challenge.causes(row)[0][0] == "color separation"


def test_a_merged_color_shows_in_the_stricter_look():
    rgb = np.full((60, 90, 3), 230, dtype=np.float32)
    rgb[10:50, 10:40] = (176, 148, 114)
    rgb[10:50, 50:80] = (150, 160, 70)
    ink = np.kron(rgb.max(axis=2) < 200, np.ones((2, 2), dtype=bool))
    seen = Scene(
        rgb=rgb,
        ink=ink,
        outside=np.zeros_like(ink),
        owner=ink.astype(np.uint8),
        names=["gold"],
        k=2,
        mm=0.2,
    )
    graph = SimpleNamespace(colors=dict(gold=[176, 148, 114]))
    shift = challenge.color_shift(seen, graph)
    assert shift["share"] == pytest.approx(0.5, abs=0.02)
    seen.owner[:, 100:] *= 2
    seen.names, graph.colors["olive"] = ["gold", "olive"], [150, 160, 70]
    assert challenge.color_shift(seen, graph)["share"] == 0


def test_a_file_without_tiny_marks_never_reads_like_a_complete_one():
    row = dict(
        technical="complete",
        strict_dst="blocked",
        experimental=["brother-pr1050x-j8"],
        mode="fidelity",
        basis="as drawn",
        objects=dict(too_small=12),
    )
    assert report.state(row).endswith(report.COMPLETE) and summary.unchanged(row)
    less = dict(row, basis="small marks left out, needs approval")
    assert "without 12 tiny marks, needs approval" in report.state(less)
    assert not summary.unchanged(less)
    pale = dict(row, basis="pale parts left as cloth, needs approval")
    pale["objects"] = dict(too_small=0)
    assert report.state(pale).endswith("without pale parts, needs approval")
    assert not summary.unchanged(pale)
    for mode in ("simplified", "optimized"):
        assert "needs approval" in report.state(dict(row, mode=mode))
    assert report.state(dict(row, experimental=[])) == "no machine file"
    assert report.state(dict(row, technical="failed")) == "not converted"


def test_a_time_measured_alone_counts_only_for_the_same_stitches(tmp_path):
    for name, stitches in (("bar", "aa"), ("dot", "bb")):
        (tmp_path / f"{name}-100").mkdir()
        row = dict(id=name, width_mm=100, seconds=200.0, native_sha256=stitches)
        row["technical"] = "over the time limit"
        (tmp_path / f"{name}-100" / "row.json").write_text(json.dumps(row))
    (tmp_path / "started.json").write_text('{"inputs": {"bar": "", "dot": ""}}')
    alone = {f"{n}-100": dict(seconds=90.0, native_sha256="aa") for n in ("bar", "dot")}
    (tmp_path / "timing.json").write_text(json.dumps(alone))
    bar, dot = summary.load(tmp_path)
    assert (bar["seconds"], bar["technical"]) == (90.0, "complete")
    assert (dot["seconds"], dot["technical"]) == (200.0, "over the time limit")
