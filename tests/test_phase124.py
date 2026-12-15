import json
import sqlite3
import subprocess
import sys
import socket
from pathlib import Path

import numpy as np
import pytest
from PIL import Image
from shapely.geometry import box
from stitchai_api.config import Settings, Design, Problem
from stitchai_api.pipeline import process, png
from stitchai_engine.segmentation import SegmentationConfig, segment_image
from stitchai_engine.topology import adjacency, restore_ink
from stitchai_engine.image import load_image
from stitchai_engine.stai import verify, parse, make_document
from stitchai_engine.layered import plan
from stitchai_engine.satin_models import SatinStitchConfig
from stitchai_engine.dst_reader import decode
from stitchai_engine.palette_review import analyze
from stitchai_engine.grid_planning import compile_planned
from stitchai_engine.machine_export import Profile
from services.local.standalone import Store, protect
from benchmark_phase11 import artwork


def test_adjacency_shared_ownership():
    im = Image.new("RGBA", (12, 9), "red")
    im.paste((0, 0, 255, 255), (4, 2, 7, 5))
    graph = adjacency(segment_image(im))
    assert sorted(r["holes"] for r in graph["nodes"]) == [0, 1]
    assert len(graph["shared_edges"]) == 1 and graph["shared_edges"][0][-1] == 12
    assert graph == adjacency(segment_image(im))


@pytest.mark.parametrize("name", ["Anchor", "Snowflake", "Rocket", "Fish"])
def test_ink_reconstruction_is_bounded(name):
    pre = load_image(Path("datasets/phase12_3", name + ".png").read_bytes())
    other, m = restore_ink(pre, {})
    assert m["changed_pixels"] > 0 and m["max_premultiplied_delta"] <= 2.1
    assert other.image.getchannel("A").tobytes() == pre.image.getchannel("A").tobytes()
    assert (
        segment_image(other, SegmentationConfig(max_regions=64)).statistics.region_count
        == m["alpha_components"]
    )


def test_reject_extra_color_and_islands():
    raw = Image.open("datasets/phase12_3/Anchor.png").convert("RGBA")
    raw.putpixel((0, 0), (0, 84, 106, 255))
    assert restore_ink(load_image(png(raw)), {}) is None
    raw.putpixel((0, 0), (230, 84, 106, 255))
    assert restore_ink(load_image(png(raw)), {}) is None
    rgba = np.zeros((224, 224, 4), dtype=np.uint8)
    rgba[::2, ::2, :] = 255
    with pytest.raises(Problem, match="RESOURCE_LIMIT"):
        process(png(Image.fromarray(rgba)), Design(), Settings())


@pytest.mark.parametrize("length", [18, 20, 25])
def test_mixed_slab_ownership_and_replay(length):
    g = box(0, 0, length, 4).union(box(6, 4, 10, 19))
    p = plan(g, "mixed", satin=SatinStitchConfig(), underlays=["NONE"], neighbors=[])
    assert p["status"] == "supported"
    cov = p["coverage"]["top"]
    assert 0.95 <= cov["area_ratio"] <= 1
    assert {x["strategy"] for x in cov["ownership"]} == {"satin", "tatami"}
    d = make_document("junction", [p], settings={"search": "contour-2", "routed": True})
    assert verify(d)["status"] == "supported"


def test_mixed_rejects_missing_and_narrow_parts():
    g = box(0, 0, 20, 4).union(box(7, 4, 7.25, 19))
    q = plan(g, "mixed", satin=SatinStitchConfig(), underlays=["NONE"], neighbors=[])
    assert q["status"] == "unsupported" and not q["layers"]


def test_counter_export_grid_and_order():
    blob = Path("datasets/phase12_3/Diamond.png").read_bytes()
    r, f = process(blob, Design(width_mm=24, size=192), Settings())
    assert r["regions"][0]["row_trial"]["chosen"]
    doc = verify(parse(f["design.stai"]))
    assert not any(c["op"] == "TRIM" for c in doc["commands"])
    assert len(doc["plans"][0]["original"]["coordinates"]) > 1
    binary, decoded, steps, _, _ = compile_planned(doc, Profile())
    assert binary == f["design.dst"] and decode(binary) == decoded
    assert max(step["error_mm"] or 0 for step in steps) <= 0.070711001
    assert r["regions"][0]["coverage"] >= 0.95


@pytest.mark.parametrize("name", ["glyph-I", "plus"])
def test_native_mixed_is_not_export_permission(name):
    raw = Path("datasets/phase12_3", name + ".png").read_bytes()
    r, f = process(raw, Design(width_mm=20, size=192), Settings())
    assert r["regions"][0]["strategy"] == "tatami"
    doc = verify(parse(f["design.stai"]))
    assert doc["validation"]["travel_stitches"] > 0
    assert not r["diagnostics"]["trims"]
    assert compile_planned(doc, Profile())[0] == f["design.dst"]
    assert decode(f["design.dst"])["rows"][-1][0] == "END"


def test_fragmented_palette_fidelity():
    p = load_image(artwork("fragmented"))
    rows = analyze(p.image, 8)
    assert not any(r["fidelity_gate"] for r in rows)
    assert rows[-1]["mean_delta_e"] > rows[0]["mean_delta_e"]
    assert all(r["p95_delta_e"] <= r["max_delta_e"] for r in rows)


@pytest.mark.parametrize("name", ["..", "bad:stream", "bad.", "a\\b", "a/b", "abc "])
def test_nonportable_path(tmp_path, name):
    with pytest.raises(ValueError):
        protect(tmp_path, name)


def test_unicode_storage_and_corrupt_db(tmp_path):
    folder = tmp_path / "Studio ખાનગી"
    store = Store(folder)
    assert Store(folder).db == store.db
    store.db.write_bytes(b"invalid sqlite file" * 8)
    with pytest.raises(sqlite3.DatabaseError):
        Store(folder)


def test_port_collision_and_invalid_session(tmp_path):
    root = tmp_path / "private studio ચિત્ર"
    root.mkdir()

    def run(cmd, *args):
        return subprocess.run(
            [sys.executable, "scripts/local.py", cmd, "--root", str(root), *args],
            capture_output=True,
            text=True,
        )

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen()
        r = run("doctor", "--port", str(sock.getsockname()[1]))
        assert r.returncode and "unavailable" in r.stderr
    (root / "session.json").write_text(json.dumps([8765, "bad"]))
    r = run("stop")
    assert r.returncode and "Invalid or missing" in r.stderr
