from copy import deepcopy
from dataclasses import replace
from pathlib import Path

import pytest
from benchmark_phase8 import path, region
from benchmark_phase9 import line
from benchmark_phase11 import artwork
from PIL import Image
from shapely.geometry import LineString, Polygon, box
from stitchai_api.config import Design, Problem, Settings
from stitchai_api.pipeline import png, process, validate
from stitchai_engine.dst_reader import decode
from stitchai_engine.grid_planning import capability, compile_planned, neighbors
from stitchai_engine.machine_export import Profile, compile_export
from stitchai_engine.reliability import features, preprocess, simplify
from stitchai_engine.sequencing import SequencingConfig, read_inputs, sequence
from stitchai_engine.sequencing_validation import replay
from stitchai_engine.stai import canonical, parse, verify


def test_alpha_quantum_preserves_solid_detail_and_original():
    im = Image.new("RGBA", (8, 8), (90, 50, 20, 255))
    im.putpixel((0, 0), (91, 50, 20, 127))
    im.putpixel((4, 4), (0, 0, 0, 0))
    pre = validate(png(im), Settings())
    after, meta = preprocess(pre)
    assert meta["changed_pixels"] == 1 and after.image.getpixel((0, 0)) == (
        90,
        50,
        20,
        127,
    )
    assert pre.image.tobytes() == im.tobytes()
    assert after.image.getchannel("A").tobytes() == im.getchannel("A").tobytes()
    im.putpixel((1, 1), (91, 50, 20, 255))
    assert preprocess(validate(png(im), Settings()))[1]["changed_pixels"] == 0


def test_shape_identity():
    g = box(0, 0, 10, 6).difference(box(4, 2, 4.02, 3))
    simplified, m = simplify(g)
    assert simplified.equals(g) and m["holes"] == 1
    assert features(g)["area_mm2"] == pytest.approx(59.98)
    assert features(g)["endpoints"] is None
    with pytest.raises(ValueError):
        simplify(g, float("nan"))
    p = Polygon([(0, 0), (1, 0), (2, 0), (2, 1), (0, 1)])
    assert simplify(p)[1]["vertices"] < 6


@pytest.mark.parametrize("name", ["Mountain", "Camera", "Bike"])
def test_single_pigment_does_not_erase_topology(name):
    r, f = process(
        Path("datasets/evaluation/locked", name + ".png").read_bytes(),
        Design(),
        Settings(),
    )
    assert r["diagnostics"]["preprocessing"].startswith("Single")
    assert all(x["simplification"]["raster_iou"] == 1 for x in r["regions"])
    if name == "Mountain":
        rebuilt = verify(parse(f["design.stai"]))
        assert (
            r["machine"] == "EXPORTED" and rebuilt["settings"]["search"] == "contour-4"
        )
        assert compile_planned(rebuilt, Profile())[0] == f["design.dst"]
    else:
        assert "design.dst" not in f and r["machine"] == "REJECTED"
    if name == "Bike":
        assert r["quality"] == "UNSUPPORTED"
    else:
        assert r["quality"] == "SUPPORTED"
        assert bool(r["diagnostics"]["trims"]) == (name != "Mountain")
        assert any(q["features"]["holes"] for q in r["regions"])
        assert all(q["coverage"] >= 0.95 for q in r["regions"])
        assert verify(parse(f["design.stai"]))["status"] == "supported"


def test_excessive_fragmentation():
    with pytest.raises(Problem, match="RESOURCE_LIMIT"):
        process(artwork("fragmented"), Design(), Settings(regions=3))


@pytest.mark.parametrize("name", ["arc", "rounded", "running", "straight"])
def test_new_plan_and_decoded_overlay(name):
    cfg = Design(strategy="satin" if name == "arc" else "auto")
    r, f = process(artwork(name), cfg, Settings())
    assert r["machine"] == "EXPORTED"
    doc = verify(parse(f["design.stai"]))
    assert doc["engine_version"] == "0.8.0"
    assert compile_planned(doc, Profile())[0] == f["design.dst"]
    if name == "arc":
        assert any(
            x["eligible"] and x["coverage"] >= 0.95
            for x in r["regions"][0]["candidates"]
        )
    if name == "rounded":
        assert r["diagnostics"]["adjustments"] > 0
        with pytest.raises(ValueError, match="quantized"):
            compile_export(doc, Profile())
    scene = parse(f["simulation_scene.json"])
    assert all(
        e["quantized"][1] == [x / 10 for x in step["position_units"]]
        for e, step in zip(scene["events"], parse(f["quantization.json"]), strict=True)
        if e["op"] == "STITCH"
    )


@pytest.mark.parametrize("name", ["pointed", "lettering", "multi", "islands", "hole"])
def test_no_forced_exports(name):
    r, f = process(artwork(name), Design(), Settings())
    if name in ("lettering", "hole"):
        assert decode(f["design.dst"])["rows"][-1][0] == "END"
        assert not r["diagnostics"]["trims"]
    else:
        assert "design.dst" not in f
    if name in ("multi", "islands"):
        assert "trim" in r["reason"]
    if name == "lettering":
        assert r["regions"][0]["features"]["branches"] > 0


def test_near_hole_repair_requires_new_plan():
    doc = line(
        "near", [(1, 1.04), (4, 1.04)], box(0, 0, 5, 3).difference(box(2, 0.5, 3, 1.02))
    )
    before = canonical(doc)
    with pytest.raises(ValueError, match="hole"):
        compile_export(doc, Profile())
    binary, decoded, steps, *_ = compile_planned(doc, Profile())
    assert decode(binary) == decoded and decoded["points"][1:3] == [(10, 11), (40, 10)]

    assert LineString([(1, 1.1), (4, 1)]).disjoint(box(2, 0.5, 3, 1.02))
    assert steps[0]["adjusted"] and all(
        s["error_mm"] <= Profile().tolerance for s in steps[:2]
    )
    assert canonical(doc) == before
    with pytest.raises(ValueError):
        compile_planned(doc, replace(Profile(), tolerance=0.05))


def test_no_grid_position():
    doc = line("thin", [(1, 1.04), (4, 1.04)], box(0, 1.02, 5, 1.06))
    with pytest.raises(ValueError):
        compile_planned(doc, Profile())


@pytest.mark.parametrize("point", [(0.05, -0.05), (-0.05, 0.05), (1.04, -0.04)])
def test_neighbors_bounded(point):
    import math

    candidates = list(neighbors(point, Profile()))
    assert len(candidates) == (1 if point == (1.04, -0.04) else 4)
    assert all(math.dist(point, [x / 10 for x in q]) <= 0.070711 for q, _ in candidates)


def test_grid_hoop_and_profile():
    assert not list(neighbors((1.1, 0), Profile(width=2)))
    assert capability(Profile())["physical"] == "unverified"
    assert not capability(Profile())["experimental"]
    with pytest.raises(ValueError):
        Profile(trim="silent")
    with pytest.raises(ValueError, match="hoop"):
        compile_planned(line("edge", [(0, 0), (1.01, 0)]), Profile(width=2))


@pytest.mark.parametrize("length", [0.5, 10.0])
def test_length_boundary(length):
    assert compile_planned(line("edge", [(0, 0), (length, 0)]), Profile())[1]["rows"][
        0
    ][1] == round(length * 10)


def test_hidden_route_and_replay():
    shape = box(0, -3, 6, 3).difference(box(2, -0.2, 4, 0.2))
    p = region([path("top", [(0, 2), (5, 2)])], shape)
    under = deepcopy(p["layers"][0])
    under.update(
        role="UNDERLAY",
        strategy="EDGE_WALK",
        paths=[path("u", [(0, 0), (1, 0)]), path("v", [(5, 0), (6, 0)])],
    )
    p["layers"][0]["order"] = 1
    p["layers"].insert(0, under)
    cfg = SequencingConfig(hidden=True, routed=True, optimized=False)
    result = sequence([p], cfg)
    hidden = [c for c in result["commands"] if c["tag"] == "hidden"]
    assert len(hidden) == 2 and not result["validation"]["errors"]
    hidden[0]["point"] = (3, 0)
    nodes, edges, *_ = read_inputs([p], cfg, {})
    assert replay(nodes, edges, result["commands"], result["order"], cfg)["errors"]
    explicit = sequence([p], replace(cfg, trim_before=("v",)))
    assert any(c["op"] == "TRIM" for c in explicit["commands"])
    assert not any(c["tag"] == "hidden" for c in explicit["commands"])


def test_legacy_native_round_trip():
    doc = line("old", [(0, 0), (2, 0)])
    assert doc["engine_version"] == "0.4.0" and "routed" not in doc["settings"]
    assert verify(parse(canonical(doc)))["sha256"] == doc["sha256"]


def test_public_export_and_simulation_agree_with_backend(tmp_path):
    from stitchai_engine.machine_export import export
    from stitchai_engine.simulation import load_scene

    _, files = process(artwork("rounded"), Design(size=128), Settings())
    native = verify(parse(files["design.stai"]))
    assert export(native, tmp_path)["status"] == "exported"
    assert (tmp_path / "design.dst").read_bytes() == files["design.dst"]
    scene = load_scene(
        stai=tmp_path / "design.stai",
        dst=tmp_path / "design.dst",
        manifest=tmp_path / "export_manifest.json",
    )
    assert scene["export_status"] == "matched binary"


def test_diagonal_grid_and_adjacent_region():
    from types import SimpleNamespace

    from stitchai_engine.grid_planning import safe_edge

    triangle = Polygon([(0, 0), (4, 0), (0, 4)])
    n = SimpleNamespace(guard=triangle, minimum=0.5, maximum=4, holes=Polygon())
    assert safe_edge((1, 3), (3, 1), n, Profile())
    assert not safe_edge((1, 3), (3, 1.1), n, Profile())
    n.guard = box(0, 0, 2, 4)
    assert not safe_edge((1, 2), (2.1, 2), n, Profile())


def test_grid_curve_and_small_hole():
    from types import SimpleNamespace

    from shapely.geometry import Point
    from stitchai_engine.grid_planning import safe_edge

    hole = Point(0, 0).buffer(0.015)
    n = SimpleNamespace(
        guard=Point(0, 0).buffer(1.5), minimum=0.5, maximum=4, holes=hole
    )
    assert not safe_edge((-1, 0), (1, 0), n, Profile())
    assert safe_edge((-1, 0.1), (1, 0.1), n, Profile())
    assert not safe_edge((-1, 0.1), (1.5, 0.1), n, Profile())
