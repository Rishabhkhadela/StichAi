"""Studio jobs, saved object edits and gates for object interpretation."""

import csv
import io
import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw
from shapely.geometry import shape
from stitchai_api.config import Design
from stitchai_api.pipeline import png, process
from stitchai_engine.object_conversion import convert, replay
from stitchai_engine.object_graph import GraphError, ObjectGraph
from stitchai_engine.interpret import InterpretConfig, interpret
from stitchai_engine.source_audit import audit
from stitchai_engine.stai import canonical

from services.local.standalone import LocalDesign, Store, limits, settings_model
from test_local123 import client, finish


def drawing(specks=False):
    """A dark frame with a colored vine in front, drawn at four times the size."""
    k = 4
    im = Image.new("RGB", (240 * k, 140 * k), "white")
    d = ImageDraw.Draw(im)
    d.rectangle([20 * k, 56 * k, 220 * k, 82 * k], fill=(30, 45, 105))
    d.line([60 * k, 14 * k, 70 * k, 126 * k], fill=(200, 150, 60), width=11 * k)
    d.ellipse([150 * k, 92 * k, 190 * k, 132 * k], fill=(190, 25, 49))
    if specks:
        d.rectangle([228 * k, 20 * k, 230 * k, 22 * k], fill=(190, 25, 49))
    out = io.BytesIO()
    im.resize((240, 140), Image.Resampling.LANCZOS).save(out, "PNG")
    return out.getvalue()


def submit(c, data, project=None, **config):
    head = dict(name="Test", project=project, config=dict(size=256, **config))
    return c.post(
        "/api/jobs", headers={"x-design": json.dumps(head)}, content=data
    ).json()


def test_unused_object_settings_leave_no_trace():
    old = Design(width_mm=42)
    new = LocalDesign(width_mm=42)
    assert canonical(new.model_dump()) == canonical(old.model_dump())
    assert new.model_dump_json() == old.model_dump_json()
    assert settings_model(old.model_dump_json()).interpretation == "regions"
    kept = LocalDesign(interpretation="objects", artwork=1)
    assert settings_model(kept.model_dump_json()) == kept


def test_automatic_reading_keeps_a_complete_region_result():
    data = Path("datasets/dst1321/development.json")
    case = next(c for c in json.loads(data.read_text()) if c["id"] == "leaf")
    raw = Path(case["file"]).read_bytes()
    plain, before = process(raw, Design(**case["config"]), limits(), recovery=True)
    auto, after = process(
        raw,
        LocalDesign(**case["config"], interpretation="auto"),
        limits(),
        recovery=True,
    )
    assert plain["machine"] == auto["machine"] == "EXPORTED"
    assert before["design.stai"] == after["design.stai"]
    assert before["design.dst"] == after["design.dst"]


def test_object_job_edit_and_undo(tmp_path):
    store = Store(tmp_path)
    with client(store) as c:
        raw = drawing(specks=True)
        job = submit(c, raw, width_mm=60, interpretation="objects")
        assert finish(store, job["id"])["status"] == "done"
        base = f"/api/jobs/{job['id']}/"
        record = c.get(base + "editing.json").json()
        report = c.get(base + "validation.json").json()
        # A mark below one stitch is listed and keeps the design in review.
        assert report["quality"] == "REVIEW" and report["machine"] == "REJECTED"
        assert record["decisions"][0]["edit"] == {"op": "accept_omissions"}
        assert "design.dst" not in json.loads(store.get(job["id"])["result"])["files"]
        body = dict(edits=[record["decisions"][0]["edit"]], expected=record["native"])
        stale = c.post(base + "objects", json=dict(body, expected="0" * 64))
        assert stale.status_code == 409
        wrong = c.post(base + "objects", json=dict(body, edits=[dict(op="explode")]))
        assert wrong.status_code == 422
        assert c.post(base + "edit", json={}).status_code == 422
        second = c.post(base + "objects", json=body).json()
        assert finish(store, second["id"])["status"] == "done"
        report = c.get(f"/api/jobs/{second['id']}/validation.json").json()
        changed = c.get(f"/api/jobs/{second['id']}/editing.json").json()
        assert report["quality"] == "SUPPORTED"
        assert report["interpretation"]["revision"] == 2
        assert changed["parent"] == job["id"] and changed["decisions"] == []
        graph = ObjectGraph.from_dict(
            c.get(f"/api/jobs/{second['id']}/object_graph.json").json()
        )
        assert graph.parent_sha256 == record["graph"]
        # The page draws each outline over the picture. A point inside an outline
        # must show that object's own color, never the mirrored place.
        picture = np.asarray(Image.open(io.BytesIO(raw)).convert("RGB")).astype(int)
        t = record["transform"]
        for row in record["regions"]:
            if not row["geometry"]["coordinates"]:
                continue
            spot = shape(row["geometry"]).representative_point()
            px = spot.x / t["mm_per_pixel"] + t["source_bounds_px"][2] / 2
            py = spot.y / t["mm_per_pixel"] + t["source_bounds_px"][3] / 2
            seen = picture[int(py), int(px)]
            assert np.abs(seen - row["source_rgb"]).max() < 40, row["object"]
        # The parent version is still there, unchanged.
        assert c.get(base + "editing.json").json() == record


def test_fabric_preparation_is_a_saved_version_of_its_own(tmp_path):
    store = Store(tmp_path)
    with client(store) as c:
        job = submit(c, drawing(), width_mm=60, interpretation="objects")
        assert finish(store, job["id"])["status"] == "done"
        base = f"/api/jobs/{job['id']}/"
        record = c.get(base + "editing.json").json()
        assert record["fabric"] is None
        cloth = dict(op="fabric", name="denim")
        mixed = [cloth, dict(op="accept_omissions")]
        for bad in (mixed, [dict(cloth, name="silk")], [dict(cloth, extra=1)]):
            got = c.post(
                base + "objects", json=dict(edits=bad, expected=record["native"])
            )
            assert got.status_code == 422
        body = dict(edits=[cloth], expected=record["native"])
        second = c.post(base + "objects", json=body).json()
        assert finish(store, second["id"])["status"] == "done"
        got = c.get(f"/api/jobs/{second['id']}/editing.json").json()
        assert got["fabric"] == "denim" and got["quality"] == "SUPPORTED"


def test_saved_edit_never_applies_to_another_reading():
    graph = interpret(drawing(specks=True), InterpretConfig(width_mm=60))
    edits = [dict(op="accept_omissions")]
    good = dict(parent_sha256=graph.sha256, edits=edits)
    assert replay(graph, [good]).revision == 2
    with pytest.raises(GraphError, match="another interpretation"):
        replay(graph, [dict(good, parent_sha256="0" * 64)])


def test_the_thread_chart_writes_colors_in_round_brackets():
    # The published document is read back from JSON, which knows lists only.
    # One shape needs no cut, so that the plain file and its chart exist.
    im = Image.new("RGB", (240, 140), "white")
    ImageDraw.Draw(im).rectangle([40, 50, 200, 90], fill=(30, 45, 105))
    config = LocalDesign(width_mm=60, interpretation="objects")
    _, files = process(png(im), config, limits(), recovery=True)
    rows = list(csv.DictReader(io.StringIO(files["thread_chart.csv"].decode())))
    assert rows and all(row["rgb"].startswith("(") for row in rows)


def test_audit_finds_a_lost_object_and_a_wrong_thread():
    raw = drawing()
    done = convert(raw, InterpretConfig(width_mm=60))
    assert done.quality == "SUPPORTED" and done.reasons == []
    assert done.audit["missing_share"] < 0.005
    red = min(done.graph.colors, key=lambda k: done.graph.colors[k][1])
    region = next(o for o in done.graph.objects if o.color == red)
    less = dict(
        done.document,
        commands=[
            c for c in done.document["commands"] if c["region"] != "region-" + region.id
        ],
    )
    lost = audit(raw, done.graph, less)
    assert lost["missing_share"] > 0.1
    x, y = lost["missing"][0]["at_mm"]
    assert x > 5 and y < -5, "the report points at the missing disc"
    swapped = dict(
        done.document,
        commands=[
            dict(c, color="color-" + red) if c["op"] == "STITCH" else c
            for c in done.document["commands"]
        ],
    )
    assert audit(raw, done.graph, swapped)["wrong_color_share"] > 0.5


def test_a_failed_comparison_blocks_the_native_file(monkeypatch):
    from stitchai_engine import object_conversion
    from stitchai_engine.controller import compile_controller

    real = object_conversion.audit
    monkeypatch.setattr(
        object_conversion,
        "audit",
        lambda *a: dict(real(*a), missing_share=0.2),
    )
    done = convert(drawing(), InterpretConfig(width_mm=60))
    assert done.quality == "REVIEW" and done.document["status"] == "review"
    with pytest.raises(ValueError):
        compile_controller(done.document, "brother-pr1050x-j5")


def test_object_edits_from_the_form():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node is not installed")
    source = Path("apps/local/editor.js").read_text(encoding="utf8")
    script = (
        source
        + """
const row = { source_color: "color-ink-01", source_rgb: [16, 32, 48], pitch: 0.4 };
const item = { object: "fill-001", technique: "directional_fill", angle_deg: 30,
  review: "automatic" };
const same = { technique: "directional_fill", angle: 30, front: "",
  rgb: "#102030", keep: true, spacing: 0.4 };
console.log(JSON.stringify([
  objectEdits(row, item, same),
  objectEdits(row, item, { ...same, technique: "satin", angle: 5 }),
  objectEdits(row, item, { ...same, angle: 45, front: "ring-001",
    rgb: "#ff0000", keep: false }),
  objectEdits(row, item, { ...same, spacing: 0.5 }),
]));
"""
    )
    run = subprocess.run(
        [node, "--input-type=module", "-"],
        input=script,
        capture_output=True,
        text=True,
        encoding="utf8",
        check=True,
    )
    none, technique, several, spacing = json.loads(run.stdout)
    assert spacing == [dict(op="set_spacing", object="fill-001", spacing_mm=0.5)]
    assert none == []
    assert technique == [dict(op="set_technique", object="fill-001", technique="satin")]
    assert [e["op"] for e in several] == [
        "set_angle",
        "set_above",
        "set_thread",
        "exclude",
    ]
    assert several[2] == dict(op="set_thread", color="ink-01", rgb=[255, 0, 0])
