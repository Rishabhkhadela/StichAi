"""The artwork challenge: a locked set stays locked, and no failed design is hidden."""

import hashlib
import io
import json
from types import SimpleNamespace

import complex_challenge as challenge
import complex_report as report
import complex_summary as summary
import numpy as np
import pytest
from PIL import Image, ImageDraw
from stitchai_engine.grid_planning import compile_planned
from stitchai_engine.interpret import InterpretConfig, interpret
from stitchai_engine.machine_export import Profile
from stitchai_engine.object_digitizer import digitize, plan_object
from stitchai_engine.object_graph import apply_edits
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
    pale["pale_parts_share"] = 0.01
    pale["objects"] = dict(too_small=0)
    assert report.state(pale).endswith("without pale parts, needs approval")
    assert not summary.unchanged(pale)
    for mode in ("simplified", "optimized"):
        text = report.state(dict(pale, mode=mode, basis="proposed changes"))
        assert text.endswith("without pale parts, needs approval")
        assert "needs approval" in report.state(dict(row, mode=mode))
    assert report.state(dict(row, experimental=[])) == "no machine file"
    asks = dict(row, experimental=[], if_confirmed=dict(eligible=["melco-summit-j4"]))
    asks["semantic"] = dict(faint_mm2=9.5, missing_share=0.01)
    assert report.state(asks).endswith("before a person confirms the pale parts")
    assert report.waiting(row) == [] and "9.5 mm²" in report.waiting(asks)[1][1]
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


def test_the_cloth_color_is_named_and_drawn_under_the_decoded_file(tmp_path):
    """White thread on red cloth looked like a nearly empty design on cream cloth."""
    im = Image.new("RGB", (300, 300), (184, 67, 15))
    ImageDraw.Draw(im).rectangle([60, 60, 240, 240], fill="white")
    source = tmp_path / "source.png"
    im.save(source)
    plans = {}
    cfg = InterpretConfig(width_mm=30, crop=(0, 0, 300, 300), color_reading="colors")
    graph = interpret(source.read_bytes(), cfg, plans=plans)
    doc, _ = digitize(graph, known=plans)
    data, *_ = compile_planned(doc, Profile(width=100, height=100))
    folder = tmp_path / "run"
    (folder / "experimental").mkdir(parents=True)
    (folder / "object_graph.json").write_text(json.dumps(graph.to_dict()))
    (folder / "design.stai").write_text(json.dumps(doc))
    (folder / "experimental" / "design.dst").write_bytes(data)
    report.on_cloth(dict(file=str(source)), folder)
    assert json.loads((folder / "cloth.json").read_text())["color"] == "#b8430f"
    with Image.open(folder / "decoded_cloth.webp") as seen:
        w, h = seen.size
        edge, middle = (
            seen.getpixel((w // 20, h // 20)),
            seen.getpixel((w // 2, h // 2)),
        )
    assert np.abs(np.subtract(edge, (184, 67, 15))).max() < 12
    # An open background is not black.
    clear = Image.new("RGBA", (300, 300), (0, 0, 0, 0))
    ImageDraw.Draw(clear).rectangle([60, 60, 240, 240], fill=(20, 40, 90, 255))
    clear.save(source)
    assert report.cloth_color(dict(file=str(source)), graph) == "#ffffff"
    assert min(middle) > 150


def test_an_edited_object_never_gets_its_older_plan(monkeypatch):
    """The edit keeps the name. The older plan then sewed the older shape."""
    im = Image.new("RGB", (400, 400), "white")
    pen = ImageDraw.Draw(im)
    pen.rectangle([60, 60, 340, 200], fill=(20, 40, 90))
    pen.rectangle([200, 300, 202, 302], fill=(20, 40, 90))
    raw = io.BytesIO()
    im.save(raw, "PNG")
    graph = interpret(raw.getvalue(), InterpretConfig(width_mm=40))
    (plate,) = [o for o in graph.active if o.kind != "mark"]
    assert [o for o in graph.active if o.kind == "mark"]
    (x0, y0, x1, y1) = plate.polygon.bounds
    x, y = (x0 + x1) / 2, (y0 + y1) / 2
    ring = [[x - 2, y - 1], [x + 2, y - 1], [x + 2, y + 1], [x - 2, y + 1]]
    edit = dict(op="widen_opening", object=plate.id, outline=ring)
    opened = apply_edits(graph, [edit])
    monkeypatch.setattr(challenge, "PLANS", [(plate, plan_object(plate))])
    changed, doc = challenge.again_without_marks(opened, None)
    assert doc["commands"] == digitize(changed)[0]["commands"]
    # The plan of an unchanged object is still used again.
    sewn = [0]

    def count(*a, **k):
        sewn[0] += 1
        return plan_object(*a, **k)

    monkeypatch.setattr(challenge.object_digitizer, "plan_object", count)
    challenge.again_without_marks(graph, None)
    assert sewn == [0]


def test_a_machine_file_is_drawn_with_the_threads_of_its_own_design(tmp_path):
    import complex_report

    path = tmp_path / "marks_left_out" / "experimental" / "one" / "design.dst"
    path.parent.mkdir(parents=True)
    top = tmp_path / "design.stai"
    top.write_text("{}")
    assert complex_report.own_document(path, tmp_path) == top
    own = tmp_path / "marks_left_out" / "design.stai"
    own.write_text("{}")
    assert complex_report.own_document(path, tmp_path) == own
