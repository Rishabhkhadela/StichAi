"""The evaluation runner: permission first, every case counted, nothing hidden."""

import hashlib
import json

import object_evaluate as runner
import pytest
from PIL import Image, ImageDraw


def made_up_set(folder):
    """Four cases: fine, held for review, changed after freezing, and missing."""
    rows = []
    for name in ("fine", "speck", "changed", "missing"):
        im = Image.new("RGB", (240, 120), "white")
        pen = ImageDraw.Draw(im)
        pen.rectangle([20, 20, 220, 80], fill=(30, 45, 105))
        if name == "speck":
            pen.rectangle([118, 104, 119, 105], fill=(30, 45, 105))
        file = folder / (name + ".png")
        im.save(file)
        rows.append(
            dict(
                id=name,
                file=str(file),
                sha256=hashlib.sha256(file.read_bytes()).hexdigest(),
                width_mm=40,
            )
        )
    (folder / "changed.png").write_bytes(b"other")
    (folder / "missing.png").unlink()
    manifest = folder / "manifest.json"
    manifest.write_text(json.dumps(rows))
    return manifest


def test_every_case_stays_in_the_total(tmp_path):
    manifest = made_up_set(tmp_path)
    out = tmp_path / "out"
    runner.evaluate(manifest, out, dict(set="test"), at_once=4)
    rows = json.loads((out / "cases.json").read_text())
    assert [r["id"] for r in rows] == ["fine", "speck", "changed", "missing"]
    assert [r["outcome"] for r in rows] == ["supported", "review", "refused", "crash"]
    assert "artwork file has changed" in rows[2]["reason"]
    total = json.loads((out / "summary.json").read_text())
    assert total["cases"] == 4 and total["native_supported"] == 1
    assert total["strict_files"] == 1 and total["decoded_stitches_outside"] == 0
    # The held design has no machine file, and its trial without the speck is no result.
    assert set(rows[1]["files"].values()) == {"not tried"}
    fine = rows[0]
    assert fine["missing_share"] < 0.02 and fine["openings"] is not None
    for key in ("wrong_color_share", "wrong_color_share_with_edges"):
        assert key in fine
    begun = json.loads((out / "started.json").read_text())
    assert set(begun["inputs"]) == {"fine", "speck", "changed", "missing"}
    # A second run into the same place is impossible.
    with pytest.raises(FileExistsError):
        runner.evaluate(manifest, out, dict(set="test"))


def test_a_locked_set_needs_the_owner(tmp_path, monkeypatch):
    now = dict(commit="c" * 40, code_sha256="1")
    monkeypatch.setattr(runner.protocol, "state", lambda: dict(now))
    monkeypatch.setattr(runner.protocol, "git", lambda *a: "")
    record, paper = tmp_path / "record.json", tmp_path / "permission.json"
    manifest = tmp_path / "set.json"
    record.write_text(json.dumps(now))
    manifest.write_text("[]")
    good = dict(
        owner="Owner",
        date="2026-12-24",
        commit=now["commit"],
        manifest_sha256=runner.protocol.digest(b"[]"),
        allow="one run",
    )
    paper.write_text(json.dumps(good))
    assert runner.permitted(record, paper, manifest)["permission"] == good
    for key, value in (
        ("commit", "d" * 40),
        ("manifest_sha256", "0" * 64),
        ("allow", "tuning"),
        ("owner", ""),
    ):
        paper.write_text(json.dumps(dict(good, **{key: value})))
        with pytest.raises(SystemExit, match="permission does not cover"):
            runner.permitted(record, paper, manifest)
    # Without a permission file nothing starts either.
    with pytest.raises(FileNotFoundError):
        runner.main(
            "run", str(record), str(tmp_path / "none"), str(manifest), str(tmp_path)
        )
    paper.write_text(json.dumps(good))
    now["code_sha256"] = "2"
    with pytest.raises(SystemExit, match="code_sha256"):
        runner.permitted(record, paper, manifest)


def test_a_case_cannot_be_run_alone(tmp_path):
    with pytest.raises(SystemExit, match="started only by an evaluation"):
        runner.one("any.json", "case", tmp_path / "case")


def test_only_disclosed_sets_can_be_rehearsed():
    assert not [m for m in runner.DISCLOSED if "independent" in m or "locked" in m]
