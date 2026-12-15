import json
import subprocess
import sys
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest
from shapely.geometry import box
from benchmark_phase9 import line
from services.local import standalone as local
from stitchai_api.config import Design, Settings
from stitchai_api.pipeline import process
from stitchai_engine import stai
from stitchai_engine.chain_search import relocate, reseed
from stitchai_engine.grid_planning import constrained, compile_planned
from stitchai_engine.machine_export import Profile
from stitchai_engine.palette_review import packed_preview
from stitchai_engine.dst_reader import decode
from stitchai_engine.row_planning import make_path, split_wide


@pytest.mark.parametrize("cause", ["cancel", "stop", "timeout", "normal"])
def test_spawn_cleanup(cause):
    cancel, stop = Event(), Event()
    if cause == "cancel":
        cancel.set()
    if cause == "stop":
        stop.set()
    child = Mock(exitcode=0)
    child.is_alive.side_effect = (
        [True, True, True, False, False] if cause == "normal" else [True, True]
    )
    local.finish_worker(
        child, True, cancel, stop, 0 if cause == "timeout" else float("inf")
    )
    child.close.assert_called_once()
    assert child.kill.called == (cause != "normal")
    assert child.join.call_count == (4 if cause == "normal" else 1)


def test_stale_stop_never_sends_token(tmp_path):
    state = tmp_path / "session.json"
    state.write_text(json.dumps([8123, "x" * 43]))
    proc = subprocess.run(
        [sys.executable, "scripts/local.py", "stop", "--root", str(tmp_path)],
        capture_output=True,
    )
    assert proc.returncode and b"Stale" in proc.stderr
    assert state.exists() and b"x" * 43 not in proc.stderr


@pytest.mark.parametrize("fault", ["tamper", "extra", "status"])
def test_publication_mismatch_fails_closed(tmp_path, fault):
    name = "design.stai"
    path = tmp_path / name
    path.write_bytes(b"data")
    record = dict(files={name: local.digest(b"data")}, machine="REJECTED")
    local.verify_stage(tmp_path, json.dumps(record))
    if fault == "extra":
        (tmp_path / "design.dst").write_bytes(b"stale")
    if fault == "tamper":
        path.write_bytes(b"changed")
    if fault == "status":
        record["machine"] = "EXPORTED"
    with pytest.raises(ValueError):
        local.verify_stage(tmp_path, json.dumps(record))


def test_route_neighborhood():
    cost = np.zeros((13, 13))
    cost[1, 2] = cost[2, 1] = 10001
    order = np.arange(0, 12, 2)
    assert relocate(order, cost)
    assert sorted(order) == list(range(0, 12, 2))
    assert not relocate(order, cost)
    seeds = list(reseed(cost, 6))
    assert 1 <= len(seeds) <= 8
    assert all(sorted(x // 2) == list(range(6)) for x in seeds)
    assert np.array_equal(seeds, list(reseed(cost, 6)))


def test_seam_preserves_every_edge():
    points = [(float(i), 1.0) for i in range(7)]
    path = make_path(points, [], 0, "region-test", "color-blue").path
    halves = split_wide([path], "region-test", "color-blue")
    assert len(halves) == 2
    assert [
        edge
        for p in halves
        for edge in zip(p.source_polyline_mm, p.source_polyline_mm[1:])
    ] == list(zip(points, points[1:]))


@pytest.mark.parametrize("name", ["glyph-X", "Flower"])
def test_replanned_documents(name):
    data = (Path("datasets/phase12_3") / (name + ".png")).read_bytes()

    def run():
        _, files = process(
            data, Design(width_mm=20 if name == "glyph-X" else 24, size=192), Settings()
        )
        d = stai.verify(stai.parse(files["design.stai"]))
        assert d["engine_version"] == "0.10.0"
        assert all(c["op"] != "TRIM" for c in d["commands"])
        blob, reader, *_ = compile_planned(d, Profile())
        assert blob == files["design.dst"] and reader == decode(blob)
        return blob

    assert run() == run()


def test_unrepresentable_grid_still_rejected():
    d = line(
        "gap",
        [(-1, 1.05), (1, 1.05)],
        box(-2, 1.04, 2, 1.06),
        search="contour-5",
        routed=True,
    )
    with pytest.raises(ValueError, match="no feasible"):
        constrained(d, Profile())
    with pytest.raises(ValueError):
        compile_planned(d, Profile())


def test_odd_packed_plane_and_alpha():
    a = np.array([[[1, 2, 3, 255], [3, 4, 5, 0], [6, 7, 8, 120]]], dtype=np.uint8)

    def plane(flags, rgb):
        return SimpleNamespace(
            mask=np.array([flags], bool), candidate=SimpleNamespace(rgb=rgb)
        )

    masks = [plane([1, 0, 0], (7, 8, 9)), plane([0, 0, 1], (1, 2, 3))]
    b, stats = packed_preview(a, masks)
    assert b.tolist() == [[[7, 8, 9, 255], [3, 4, 5, 0], [1, 2, 3, 120]]]
    assert stats["index_bytes"] == 2 and a[0, 0, 0] == 1
    for bad in [masks[:1], masks * 2, masks * 5]:
        with pytest.raises(ValueError):
            packed_preview(a, bad)


def test_redirected_launcher_handles_legacy_encoding(tmp_path):
    import os
    from shutil import copyfile

    launcher = tmp_path / "Studio પરીક્ષણ" / "scripts" / "local.py"
    launcher.parent.mkdir(parents=True)
    copyfile("scripts/local.py", launcher)
    result = subprocess.run(
        [sys.executable, str(launcher), "stop", "--root", str(tmp_path / "data")],
        env=dict(os.environ, PYTHONIOENCODING="ascii"),
        capture_output=True,
    )
    assert result.returncode and b"No active Studio session" in result.stderr
