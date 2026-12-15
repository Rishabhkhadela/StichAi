import json
import socket
import sys
import subprocess
from unittest.mock import Mock

import pytest
from PIL import Image
from shapely.geometry import box
from benchmark_phase9 import line
from benchmark_phase11 import artwork
from evaluate126 import cohort, SOURCE
from services.local import standalone as local
from stitchai_api.config import Design, Settings
from stitchai_api.pipeline import process
from stitchai_engine import stai
from stitchai_engine.grid_planning import constrained, compile_planned
from stitchai_engine.machine_export import Profile
from stitchai_engine.palette_review import consensus_proposal
from stitchai_engine.dst_reader import decode


@pytest.mark.parametrize(
    "name",
    [
        "con.dat",
        "COM1.txt",
        "lpt²",
        "NUL .abc",
        "..\\escape",
        "a:b",
        "log.",
        "path?",
        "CONOUT$",
    ],
)
def test_portable_device_guards(tmp_path, name):
    with pytest.raises(ValueError):
        local.protect(tmp_path, name)
    assert local.protect(tmp_path, "નમૂનો ૧.png").parent == tmp_path


def test_transient_sharing(monkeypatch):
    monkeypatch.setattr(local.time, "sleep", lambda _: None)
    lock = PermissionError()
    lock.winerror = 32
    operation = Mock(side_effect=[lock, lock, True])
    assert local.sharing_retry(operation) and operation.call_count == 3
    for err, tries in [(lock, 5), (PermissionError(), 1)]:
        operation = Mock(side_effect=err)
        with pytest.raises(PermissionError):
            local.sharing_retry(operation)
        assert operation.call_count == tries


def test_recover_pending_files(tmp_path):
    store = local.Store(tmp_path)
    assert store.pending == 1
    key = store.enqueue("પરીક્ષણ", artwork("single"), Design())["id"]
    store.sql("UPDATE jobs SET status='failed'")
    part = tmp_path / (key + ".part")
    part.mkdir()
    (part / "design.dst").write_bytes(b"partial")
    store.recover()
    assert not part.exists() and store.read(key, "source") == artwork("single")


def test_worker_changed_bytes(tmp_path):
    # Exercise child code in isolation, including its resource limits.
    store = local.Store(tmp_path, timeout=30)
    row = store.enqueue("job", artwork("single"), Design())
    store.sql("UPDATE jobs SET status='running'")
    ctx = local.mp.get_context("spawn")
    rx, tx = ctx.Pipe(False)
    event = ctx.Event()
    child = ctx.Process(
        target=local.convert,
        args=(tmp_path, row["id"], row["config"], tx, event, "changed"),
    )
    # Keep a live parent handle until the child has acquired the event.
    child.start()
    tx.close()
    try:
        assert rx.poll(30) and rx.recv() == ("error", "CONVERSION_ERROR")
        assert not event.is_set()
    finally:
        child.join(10)
        if child.is_alive():
            child.kill()
            child.join()
        child.close()
        rx.close()
    assert not list(tmp_path.glob("*.part"))


def test_collision(tmp_path):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen()
        out = subprocess.run(
            [
                sys.executable,
                "scripts/local.py",
                "doctor",
                "--root",
                str(tmp_path / "Studio દાખલો"),
                "--port",
                str(s.getsockname()[1]),
            ],
            capture_output=True,
            text=True,
        )
        assert out.returncode and "unavailable" in out.stderr


def test_manifest_pins_all_inputs(tmp_path):
    rows = cohort()
    assert len(set(i["sha256"] for i in rows)) == 24
    (tmp_path / "manifest.json").write_bytes(
        (SOURCE / "manifest.json").read_bytes() + b" "
    )
    with pytest.raises(ValueError, match="changed"):
        cohort(tmp_path)


def test_canonical_reuse_requires_equal_bytes(monkeypatch):
    doc = line("row", [(0, 1), (1, 1)], search="contour-4", routed=True)
    original = stai.make_document
    calls = Mock(wraps=original)
    monkeypatch.setattr(stai, "make_document", calls)
    with stai.verification_scope():
        stai.verify(doc)
        stai.verify(json.loads(stai.canonical(doc)))
        assert calls.call_count == 1
        with pytest.raises(ValueError):
            stai.verify(dict(doc, name="changed"))
        assert calls.call_count == 2
    stai.verify(doc)
    assert calls.call_count == 3


def test_grid_and_trim_safety():
    cfg = dict(search="contour-4", routed=True)
    doc = line("narrow", [(-1, 1.05), (1, 1.05)], box(-2, 1.04, 2, 1.06), **cfg)
    with pytest.raises(ValueError, match="no feasible"):
        constrained(doc, Profile())
    with pytest.raises(ValueError):
        compile_planned(doc, Profile())
    report, files = process(artwork("islands"), Design(), Settings())
    assert report["diagnostics"]["trims"] and "design.dst" not in files


def test_chain_is_deterministic():
    from pathlib import Path

    data = Path("datasets/evaluation/locked/Mountain.png").read_bytes()

    def build():
        r, f = process(data, Design(), Settings())
        doc = stai.verify(stai.parse(f["design.stai"]))
        assert (
            doc["engine_version"] == "0.9.0"
            and r["regions"][0]["route_trial"]["chosen"]
        )
        assert not any(c["op"] == "TRIM" for c in doc["commands"])
        blob, reader, *_ = compile_planned(doc, Profile())
        assert decode(f["design.dst"]) == reader and f["design.dst"] == blob
        return blob

    assert build() == build()


def test_proposal_preserves_edges_and_bounds():
    a = Image.new("RGBA", (16, 16), "gray")
    a.putpixel((4, 4), (0, 0, 0, 0))
    a.putpixel((9, 9), (255, 0, 0, 255))
    assert consensus_proposal(a).tobytes() == a.tobytes()
    with pytest.raises(ValueError):
        consensus_proposal(Image.new("RGB", (513, 2)))
