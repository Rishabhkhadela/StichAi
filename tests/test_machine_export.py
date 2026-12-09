from dataclasses import replace
from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from benchmark_phase9 import line
from stitchai_engine.stai import canonical, parse, verify
from stitchai_engine.dst import record, encode
from stitchai_engine.dst_reader import decode
from stitchai_engine.machine_export import Profile, compile_export, export, grid, split
from stitchai_engine.export_cli import main, inspect


def basic():
    return line("3 mm 横", [(0, 0), (3, 0)])


def test_reference_bytes_and_size():
    data, detail, *_ = compile_export(basic(), Profile())
    assert data[512:] == bytes.fromhex("00 05 03 00 00 f3")
    assert len(data) == 518 and detail["points"] == [(0, 0), (30, 0), (30, 0)]
    assert detail["header"]["+X"] == "30" and detail["header"]["ST"] == "2"


def test_all_axis_values_and_corners():
    rows = [("JUMP", x, y) for x in range(-121, 122) for y in range(-121, 122)]
    # Return to the origin after each record so header extents fit the field.
    balanced = [item for op, x, y in rows for item in [(op, x, y), (op, -x, -y)]] + [
        ("END", 0, 0)
    ]
    assert decode(encode("all", balanced))["rows"] == balanced
    for args in [("JUMP", 122, 0), ("STITCH", 0, 0), ("STOP", 0, 0), ("END", 1, 0)]:
        with pytest.raises(ValueError):
            record(*args)


@pytest.mark.parametrize("dx,dy", [(300, 0), (-302, 301), (0, -122), (121, 121)])
def test_splitting(dx, dy):
    steps = list(split(dx, dy, 121))
    assert tuple(map(sum, zip(*steps))) == (dx, dy)
    assert len(steps) == (max(abs(dx), abs(dy)) + 120) // 121
    assert all(max(abs(x), abs(y)) <= 121 and (x or y) for x, y in steps)


def test_rounding_and_axes():
    assert [grid(v) for v in [0.05, -0.05, 1.04, 2.06, 0.26]] == [1, -1, 10, 21, 3]
    d = line("q", [(0, 0), (1.04, 0.06), (2.06, 0.14), (3.04, 0.26)], optimized=False)
    data, decoded, *_ = compile_export(d, Profile())
    assert decoded["rows"][:-1] == [
        ("STITCH", 10, 1),
        ("STITCH", 11, 0),
        ("STITCH", 9, 2),
    ]
    assert record("JUMP", -1, 1) == bytes.fromhex("82 00 83")


@pytest.mark.parametrize(
    "mutation",
    [
        "truncate",
        "flag",
        "padding",
        "header",
        "trailing",
        "missing",
        "duplicate",
        "contradiction",
        "MX",
    ],
)
def test_bad_binary(mutation):
    data = encode("ref", [("STITCH", 1, 0), ("END", 0, 0)])
    bad = {
        "truncate": data[:511],
        "flag": data[:512] + bytes([1, 0, 67]) + data[515:],
        "padding": data[:511] + b"x" + data[512:],
        "header": data.replace(b"ST:      2", b"ST:      3"),
        "trailing": data + b"x",
        "missing": data[:-3],
        "duplicate": data + data[-3:],
        "contradiction": data[:512] + bytes([3, 0, 3]) + data[515:],
        "MX": data.replace(b"MX:+    0", b"MX:broken"),
    }[mutation]
    with pytest.raises(ValueError):
        decode(bad)


def test_document_integrity():
    d = basic()
    assert canonical(verify(parse(canonical(d)))) == canonical(d)
    for k, v in [
        ("version", "2.0"),
        ("sha256", "bad"),
        ("commands", []),
        ("threads", {}),
    ]:
        with pytest.raises(ValueError):
            verify({**d, k: v})
    for raw in [b'{"x":1,"x":2}', b"[NaN]", b"[1e999]", b"[" * 66 + b"]" * 66]:
        with pytest.raises(ValueError):
            parse(raw)


def test_cli_and_stale_cleanup(tmp_path):
    d = basic()
    native = tmp_path / "input.stai"
    native.write_bytes(canonical(d))
    out = tmp_path / "out"
    args = ["--stai", str(native), "--output", str(out)]
    assert main(args) == 0 and inspect([str(out / "design.dst")]) == 0
    saved = (out / "design.dst").read_bytes()
    assert main(args) == 0 and (out / "design.dst").read_bytes() == saved
    assert main(args + ["--width", "4"]) == 2 and not (out / "design.dst").exists()
    assert main(args + ["--validate-only"]) == 0 and not (out / "design.dst").exists()
    assert main(args) == 0
    native.write_text("{}")
    assert main(args) == 2 and not (out / "design.dst").exists()


def test_rounded_segment_rejection(tmp_path):
    from shapely.geometry import box

    geom = box(0, 0, 5, 3).difference(box(2, 0.5, 3, 1.02))
    d = line("hole", [(1, 1.04), (4, 1.04)], geom)
    assert d["status"] == "supported"
    r = export(d, tmp_path)
    assert r["status"] == "rejected" and "hole" in r["reason"]
    assert (tmp_path / "design.stai").exists() and not (
        tmp_path / "design.dst"
    ).exists()


def test_trim_revisit_and_stop(tmp_path):
    from benchmark_phase8 import references
    from stitchai_engine.stai import make_document

    _, colors = references()
    d = make_document(
        "colors",
        colors[:3],
        constraints={"region_order": ["0", "1", "2"]},
        threads={"red": [255, 0, 0], "blue": [0, 0, 255]},
    )
    with pytest.raises(ValueError, match="trim"):
        compile_export(d, Profile())
    data, decoded, steps, chart, stats = compile_export(d, Profile(trim="three-jump"))
    assert [b["hex"] for b in chart] == ["#ff0000", "#0000ff", "#ff0000"]
    assert decoded["header"]["CO"] == "2"
    for i in stats["trim_record_starts"]:
        assert decoded["points"][i] == decoded["points"][i + 3]
    export(d, tmp_path, Profile(trim="diagnostic-omit"))
    assert not parse((tmp_path / "diagnostic_commands.json").read_bytes())["faithful"]
    with pytest.raises(ValueError, match="STOP"):
        compile_export(line("stop", [(0, 0), (1, 0)], stop=True), Profile())


def test_portable_artwork():
    from stitchai_engine.stai import make_document

    ref = {"reference": "art/logo.png", "sha256": "0" * 64}
    assert verify(make_document("art", basic()["plans"], artwork=ref))["artwork"] == ref
    with pytest.raises(ValueError):
        make_document(
            "x", basic()["plans"], artwork={**ref, "reference": "../logo.png"}
        )


def test_concurrent_directory(tmp_path):
    from stitchai_engine.machine_export import output_directory

    with output_directory(tmp_path):
        with pytest.raises(ValueError, match="already in use"):
            export(basic(), tmp_path)
    assert export(basic(), tmp_path)["status"] == "exported"


def test_supplied_stream_disagreement(tmp_path):
    d = basic()
    p = tmp_path / "source.json"
    p.write_bytes(canonical(d["plans"][0]))
    s = tmp_path / "stream.json"
    s.write_bytes(canonical(dict(status="supported", commands=[], origin_mm=[0, 0])))
    out = tmp_path / "out"
    assert main(["--layer", str(p), "--output", str(out)]) == 0
    assert main(["--layer", str(p), "--commands", str(s), "--output", str(out)]) == 2
    assert not (out / "design.dst").exists()


def test_record_budget_and_hoop_travel():
    with pytest.raises(ValueError, match="record limit"):
        compile_export(basic(), Profile(records=1))
    with pytest.raises(ValueError, match="hoop"):
        compile_export(line("offset", [(30, 0), (31, 0)]), Profile(width=50))
    data, decoded, *_ = compile_export(
        line("jump", [(30, 0), (31, 0)], optimized=False), Profile()
    )
    assert decoded["rows"][:3] == [("JUMP", 100, 0)] * 3
