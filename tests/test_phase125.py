import json
import subprocess
import sys
from pathlib import Path

import pytest
from benchmark_phase8 import path, references, region
from benchmark_phase9 import line
from shapely.geometry import LineString, box, shape
from stitchai_api.config import Design, Settings
from stitchai_api.pipeline import process
from stitchai_engine.bridges import routes
from stitchai_engine.dst_reader import decode
from stitchai_engine.grid_planning import compile_planned, constrained, permissible
from stitchai_engine.layered import plan
from stitchai_engine.machine_export import Profile, compile_export
from stitchai_engine.satin_models import SatinStitchConfig
from stitchai_engine.sequencing import SequencingConfig, read_inputs
from stitchai_engine.stai import make_document, parse, verify

CFG = dict(search="contour-3", routed=True)


@pytest.mark.parametrize("off", [-2.05, -1.05, 1.05, 2.05])
def test_global_shared_turns(off):
    d = line(
        "repeat",
        [(off, 1.05), (off + 1, 1.05), (off, 1.05), (off, 2.05), (off, 1.05)],
        **CFG,
    )
    q = constrained(d, Profile())
    group = [
        q[c["id"]]
        for c in d["commands"]
        if c["point"] and tuple(c["point"]) == (off, 1.05)
    ]
    assert len(group) >= 2 and len(set(group)) == 1
    assert q[0] == q[max(q)]
    assert q == constrained(d, Profile())
    data, actual, *_ = compile_export(d, Profile(), positions=q)
    assert decode(data) == actual


def test_hole_on_interior_and_joint_repair():
    g = (
        box(-5, -2, 5, 4)
        .difference(box(-2, 0, -1, 1.02))
        .difference(box(1, 0, 2, 1.02))
    )
    d = line("counter", [(-3, 1.05), (0, 1.05), (3, 1.05)], g, optimized=False, **CFG)
    q = constrained(d, Profile())
    assert any(y == 11 for _, y in q.values())
    _, decoded, *_ = compile_export(d, Profile(), positions=q)
    assert all(
        g.covers(LineString([(x / 10, y / 10) for x, y in pair]))
        for pair in zip(decoded["points"][1:], decoded["points"][2:])
        if pair[0] != pair[1]
    )


@pytest.mark.parametrize("width", [0.01, 0.02, 0.03])
def test_impossible_corridor(width):
    d = line(
        "corridor",
        [(-1, 1.05), (1, 1.05)],
        box(-2, 1.05 - width, 2, 1.05 + width),
        **CFG,
    )
    with pytest.raises(ValueError, match="quantized"):
        compile_planned(d, Profile())
    with pytest.raises(ValueError, match="no feasible"):
        constrained(d, Profile())


def test_budget_and_stop():
    d = line("stop", [(0, 0), (3, 0)], stop=True, **CFG)
    with pytest.raises(ValueError, match="budget"):
        constrained(d, Profile(records=1))
    with pytest.raises(ValueError, match="transition"):
        constrained(d, Profile())
    assert not list(routes((0, 0), (19, 0)))
    assert len(list(routes((0, 0), (1, 1)))) <= 57


def test_no_attached_jump_over_void():
    g = box(-5, -2, 5, 4).difference(box(-1, -1, 1, 1))
    d = line("test", [(-4, 0), (-2, 0)], g, **CFG)
    n = next(iter(read_inputs(d["plans"], SequencingConfig(**CFG), {})[0].values()))
    for held in [True, False]:
        assert permissible(n, n, held, dict(op="JUMP"), (-2, 0), (2, 0), Profile()) is (
            not held
        )


def test_explicit_cut_and_thread_order():
    _, colors = references()
    d = make_document(
        "changes",
        colors[:3],
        settings=CFG,
        constraints={"region_order": ["0", "1", "2"]},
    )
    assert (
        d["validation"]["command_counts"]["TRIM"]
        == d["validation"]["command_counts"]["COLOR_CHANGE"]
        == 2
    )
    assert constrained(d, Profile(), diagnostic=True)["edges"] > 0
    with pytest.raises(ValueError, match="trim"):
        compile_planned(d, Profile())
    a = region(
        [path("a", [(0, 0), (1, 0)]), path("b", [(1, 1), (0, 1)])], strategy="tatami"
    )
    q = make_document(
        "cut",
        [a],
        settings=dict(CFG, trim_before=["b"]),
        constraints={"paths": [["a", "b"]]},
    )
    assert q["validation"]["command_counts"]["TRIM"] == 1


@pytest.mark.parametrize("name", ["glyph-O", "glyph-eight", "Cloud"])
def test_closed_banks(name):
    raw = Path("datasets/phase12_3", name + ".png").read_bytes()
    r, f = process(
        raw, Design(width_mm=24 if name == "Cloud" else 20, size=192), Settings()
    )
    d = verify(parse(f["design.stai"]))
    assert r["machine"] == "EXPORTED" and d["validation"]["travel_stitches"] > 0
    assert not d["validation"]["exposed_spans"]
    g = shape(d["plans"][0]["original"])
    from stitchai_engine.feasibility import counters

    holes = counters(g)
    assert len(holes) == (2 if name == "glyph-eight" else 1)
    if name == "glyph-eight":
        assert sorted(p.area for p in holes) == pytest.approx([96.0, 96.0])
    decoded = decode(f["design.dst"])
    for c, s in zip(d["commands"], json.loads(f["quantization.json"]), strict=True):
        if c["op"] == "STITCH":
            i = s["first_record"]
            assert g.buffer(1e-8).covers(
                LineString([(x / 10, y / 10) for x, y in decoded["points"][i : i + 2]])
            )


def test_mixed_owner_guards():
    g = box(0, 0, 18, 4).union(box(6.01, 4, 9.99, 18))
    p = plan(g, "mixed", satin=SatinStitchConfig(), underlays=["NONE"], neighbors=[])
    d = make_document("mixed", [p], settings=CFG)
    assert verify(d)["status"] == "supported"
    nodes = read_inputs([p], SequencingConfig(**CFG), {})[0]
    for cell in p["coverage"]["top"]["ownership"]:
        assert cell["coverage"] >= 0.95
        for k in cell["paths"]:
            assert box(*cell["bounds"]).buffer(1e-7).covers(nodes[k].guard)
    if d["validation"]["command_counts"]["TRIM"]:
        with pytest.raises(ValueError):
            compile_planned(d, Profile())


@pytest.mark.parametrize(
    "args", [["--port", "99999"], ["--host", "0.0.0.0"], ["--root", str(Path.cwd())]]
)
def test_local_diagnostics_refuse_unsafe(args):
    assert (
        subprocess.run(
            [sys.executable, "scripts/local.py", "doctor", *args], capture_output=True
        ).returncode
        != 0
    )


def test_certify_thread_barriers():
    from stitchai_engine.feasibility import inspect_plan

    _, colors = references()
    doc = make_document("two", colors[:2], settings=CFG)
    matrix, proof = inspect_plan(doc, Profile())
    assert matrix["cuts"] == matrix["color_changes"] == len(proof) == 1
    assert "thread change" in proof[0]["reasons"]
    assert verify(doc) == doc
    assert not inspect_plan(doc, Profile(width=1))[0]["hoop"]


def test_narrow_arc_and_old_version():
    from benchmark_phase11 import artwork

    _, files = process(artwork("arc"), Design(strategy="satin"), Settings())
    doc = parse(files["design.stai"])
    assert doc["plans"][0]["strategy"] == "satin"
    old = make_document("old", doc["plans"], settings=dict(CFG, search="contour-2"))
    assert verify(old)["engine_version"] == "0.7.0"
    assert decode(files["design.dst"])["rows"][-1][0] == "END"


def test_jpeg_proposal_has_no_alpha_or_isolated_detail_loss():
    from PIL import Image
    from stitchai_engine.palette_review import edge_proposal

    a = Image.new("RGBA", (16, 16), (210, 212, 213, 255))
    a.putpixel((5, 5), (208, 212, 213, 255))
    a.putpixel((8, 8), (0, 0, 0, 255))
    a.putpixel((1, 1), (210, 210, 214, 100))
    saved = a.tobytes()
    b = edge_proposal(a)
    assert a.tobytes() == saved and b.getpixel((5, 5)) != a.getpixel((5, 5))
    assert all(a.getpixel(p) == b.getpixel(p) for p in [(8, 8), (1, 1)])
    assert a.getchannel("A").tobytes() == b.getchannel("A").tobytes()
    with pytest.raises(ValueError):
        edge_proposal(Image.new("RGB", (257, 257)))
