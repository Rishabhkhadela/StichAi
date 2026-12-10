from hashlib import sha256
import math
from pathlib import Path
import sys

import pytest
from shapely.geometry import box, LineString
from stitchai_engine.dst import encode
from stitchai_engine.machine_export import compile_export, Profile
from stitchai_engine.simulation import build, load_scene, playback, retime
from stitchai_engine.simulation_cli import main, generate, viewer
from stitchai_engine.simulation_render import render, viewport
from stitchai_engine.stai import make_document, canonical

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from benchmark_phase8 import path, region, references


def native(tmp, coords=((0, 0), (3, 0)), geometry=None):
    d = make_document(
        "reference",
        [region([path("p", coords)], geometry)],
        settings={"optimized": False},
        threads={"red": [200, 20, 10]},
    )
    p = tmp / "design.stai"
    p.write_bytes(canonical(d))
    return p, d


def test_single_and_width(tmp_path):
    p, _ = native(tmp_path)
    scene = load_scene(stai=p)
    e = scene["events"][0]
    assert e["start"] == (0, 0) and e["end"] == (3, 0) and e["length"] == 3
    assert scene["stats"]["penetrations"] == 1 and scene["stats"]["top"] == 1
    im = render(scene, "realistic", 256, width=0.4, fabric="transparent")
    scale, xy = viewport(scene, 256)
    x, y = map(round, xy((1.5, 0)))
    # The wide source guard sets the viewport, so measure a magnified version.
    scene["regions"] = []
    scale, xy = viewport(scene, 256)
    x, y = map(round, xy((1.5, 0)))
    im = render(scene, "realistic", 256, width=0.4, fabric="transparent")
    width = sum(im.getpixel((x, j))[3] > 128 for j in range(im.height))
    assert width == pytest.approx(0.4 * scale, abs=2)
    assert (
        im.tobytes()
        == render(scene, "realistic", 256, width=0.4, fabric="transparent").tobytes()
    )
    assert (
        render(scene, "realistic", 256, count=0, fabric="transparent").getbbox() is None
    )


def test_jump_is_not_thread(tmp_path):
    p = tmp_path / "sample.dst"
    p.write_bytes(
        encode("jump", [("JUMP", 100, 0)] * 3 + [("STITCH", 10, 0), ("END", 0, 0)])
    )
    s = load_scene(dst=p)
    assert s["stats"]["counts"] == {"JUMP": 3, "STITCH": 1, "END": 1}
    assert s["events"][-1]["end"] == (31, 0)
    assert not render(s, "realistic", 256, count=3, fabric="transparent").getbbox()
    assert b"stroke-dasharray" in render(s, "jumps", 256, svg=True)
    assert (
        s["regions"] == []
        and s["blocks"][0]["rgb"] is None
        and s["stats"]["underlay"] is None
    )
    assert all(e["strategy"] is None for e in s["events"])


def test_red_revisit_and_time(tmp_path):
    _, colors = references()
    d = make_document(
        "revisit", colors[:3], constraints={"region_order": ["0", "1", "2"]}
    )
    p = tmp_path / "r.stai"
    p.write_bytes(canonical(d))
    s = load_scene(stai=p)
    assert [b["color"] for b in s["blocks"]] == ["red", "blue", "red"]
    for i in [0, 1, len(s["events"]) // 2, s["blocks"][2]["start"], len(s["events"])]:
        assert len(playback(s, i)) == i
        assert all(e["index"] < i for e in playback(s, i))
    retime(s, spm=120)
    assert s["events"][0]["time"] == 0.5
    assert s["events"][-1]["time"] == s["events"][-2]["time"]
    with pytest.raises(ValueError):
        playback(s, -1)


def test_asymmetry_and_companion(tmp_path):
    p, d = native(tmp_path, ((-2, 1), (-2, 4), (1, 4)), box(-3, 0, 2, 5))
    data, *_ = compile_export(d, Profile())
    f = tmp_path / "r.dst"
    f.write_bytes(data)
    s = load_scene(stai=p, dst=f)
    scale, xy = viewport(s, 256)
    assert xy((-2, 4))[1] < xy((-2, 1))[1] and xy((1, 4))[0] > xy((-2, 4))[0]
    assert all(e.get("error") == 0 for e in s["events"] if e["op"] == "STITCH")
    f.write_bytes(encode("other", [("STITCH", 30, 0), ("END", 0, 0)]))
    with pytest.raises(ValueError, match="companion mismatch"):
        load_scene(stai=p, dst=f)


def test_source_hole_and_rejected_rounding(tmp_path):
    hole = box(2, 0.5, 3, 1.02)
    p, _ = native(tmp_path, ((1, 1.04), (4, 1.04)), box(0, 0, 5, 3).difference(hole))
    (tmp_path / "export_validation.json").write_bytes(
        canonical(dict(status="rejected", reason="quantized intrusion"))
    )
    s = load_scene(stai=p)
    e = next(e for e in s["events"] if e["op"] == "STITCH")
    assert not LineString((e["start"], e["end"])).intersects(hole)
    assert LineString(e["quantized"]).intersects(hole) and e["invalid"]
    assert s["export_status"] == "rejected" and b"rgb(224, 30, 33)" in render(
        s, "invalid", 256, svg=True
    )


def test_incremental_layer_deposition():
    cmds = [
        dict(op="STITCH", point=p, color="a", role=r)
        for p, r in [((4, 0), "UNDERLAY"), ((0, 0), "TOP_STITCH")]
    ]
    s = build("layers", "synthetic", cmds, {"a": [255, 0, 0]})
    assert [e["role"] for e in playback(s, 1)] == ["UNDERLAY"]
    assert (
        render(
            s, "technical", 256, role="TOP_STITCH", count=1, fabric="transparent"
        ).getbbox()
        is None
    )
    assert render(
        s, "technical", 256, role="TOP_STITCH", count=2, fabric="transparent"
    ).getbbox()


def test_scene_cli_and_owned_cleanup(tmp_path):
    p, _ = native(tmp_path)
    out = tmp_path / "out"
    args = ["--stai", str(p), "--output", str(out), "--size", "160"]
    assert main(args) == 0
    digest = sha256((out / "technical_preview.png").read_bytes()).hexdigest()
    assert (
        main(args) == 0
        and sha256((out / "technical_preview.png").read_bytes()).hexdigest() == digest
    )
    (out / "notes.txt").write_text("keep")
    assert (
        main(args + ["--scene-only"]) == 0
        and not (out / "technical_preview.png").exists()
    )
    assert (out / "notes.txt").read_text() == "keep"
    assert main(args + ["--size", "4096"]) == 2 and main(args + ["--count", "-1"]) == 2


def test_bad_input_and_safe_html(tmp_path):
    p = tmp_path / "bad.dst"
    p.write_bytes(b"bad")
    with pytest.raises(ValueError):
        load_scene(dst=p)
    s = build("</script><script>alert(1)</script>", "synthetic", [], {})
    assert "</script><script>alert" not in viewer(s)
    with pytest.raises(ValueError):
        build("x", "x", [dict(op="STOP", point=(1, 0), color="x")], {"x": None})
    with pytest.raises(ValueError):
        build("x", "x", [], {}, 0)


def test_phase8_input_requires_matching_stream(tmp_path):
    p, d = native(tmp_path)
    layer = tmp_path / "layer.json"
    layer.write_bytes(canonical(d["plans"][0]))
    settings = tmp_path / "settings.json"
    settings.write_bytes(canonical(d["settings"]))
    stream = tmp_path / "stream.json"
    src = dict(
        status=d["status"],
        commands=d["commands"],
        initial_thread="red",
        origin_mm=[0, 0],
    )
    stream.write_bytes(canonical(src))
    args = [
        "--layer",
        str(layer),
        "--commands",
        str(stream),
        "--settings",
        str(settings),
        "--scene-only",
        "--output",
        str(tmp_path / "scene"),
    ]
    assert main(args) == 0
    src["commands"] = []
    stream.write_bytes(canonical(src))
    assert main(args) == 2


def test_overlapping_colors(tmp_path):
    s = build(
        "overlap",
        "synthetic",
        [
            dict(op="STITCH", point=(4, 0), color="red"),
            dict(op="COLOR_CHANGE", point=None, color="blue"),
            dict(op="STITCH", point=(0, 0), color="blue"),
        ],
        {"red": [220, 20, 20], "blue": [20, 20, 220]},
    )
    for count, red in [(1, True), (2, True), (3, False)]:
        im = render(s, "realistic", 256, count=count, fabric="transparent")
        pixel = im.getpixel((128, 128))
        assert (pixel[0] > pixel[2]) == red


def test_chart_mismatch_and_unavailable_metadata(tmp_path):
    p, d = native(tmp_path)
    data, _, _, chart, _ = compile_export(d, Profile())
    dst = tmp_path / "x.dst"
    dst.write_bytes(data)
    f = tmp_path / "chart.json"
    chart[0]["rgb"] = [0, 255, 0]
    f.write_bytes(canonical(chart))
    with pytest.raises(ValueError, match="chart mismatch"):
        load_scene(stai=p, dst=dst, chart=f)
