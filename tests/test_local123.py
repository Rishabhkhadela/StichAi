import json
import secrets
import subprocess
import sys
import time
from pathlib import Path

import pytest
from benchmark_phase11 import artwork
from fastapi import HTTPException
from fastapi.testclient import TestClient
from shapely.geometry import Polygon, box
from shapely.ops import unary_union
from stitchai_api.config import Design, Settings
from stitchai_api.pipeline import process
from stitchai_engine.decomposition import column, partition, taper, verify_partition
from stitchai_engine.dst_reader import decode
from stitchai_engine.satin_models import SatinStitchConfig
from stitchai_engine.stai import parse, verify

from services.local.standalone import Store, create_local, limits, protect


@pytest.mark.parametrize("kind", ["T", "Y", "cross", "two", "counter", "double"])
def test_exact_partition(kind):
    p = box(3, 0, 5, 8)
    if kind == "T":
        g = p.union(box(0, 6, 8, 8))
    if kind == "Y":
        g = Polygon(
            [(3, 0), (5, 0), (5, 3), (8, 8), (6, 8), (4, 5), (2, 8), (0, 8), (3, 3)]
        )
    if kind == "cross":
        g = p.union(box(0, 3, 8, 5))
    if kind == "two":
        g = unary_union([p, box(0, 2, 8, 3), box(0, 5, 8, 6)])
    if kind in ("counter", "double"):
        g = box(0, 0, 9, 10).difference(box(2, 2, 7, 4))
        if kind == "double":
            g = g.difference(box(2, 6, 7, 8))
    record = partition(g, "region-test", "color-test")
    assert record["verified"] and len(record["cells"]) > 1
    assert verify_partition(g, [Polygon(c["exterior"]) for c in record["cells"]])
    assert not verify_partition(g, [p, p])
    assert not partition(g, "region-test", "color-test", 1)["verified"]


def test_tip_and_counters():
    g = box(0, 0, 20, 4).union(box(20, 1, 21, 1.25))
    assert taper(g)["below_minimum_mm2"] == 0.25
    assert column(g, "region-test", "color-test", SatinStitchConfig()) is None
    assert (
        column(
            box(0, 0, 20, 4).difference(box(5, 1, 7, 2)),
            "region-test",
            "color-test",
            SatinStitchConfig(),
        )
        is None
    )


@pytest.mark.parametrize(
    "name", ["rounded-1", "straight-3", "variable-2", "asymmetric-2"]
)
def test_grid_station_candidate(name):
    rows = json.loads(Path("datasets/phase12_2/dataset_manifest.json").read_bytes())
    row = next(r for r in rows if r["id"] == name)
    data = (Path("datasets/phase12_2") / row["path"]).read_bytes()

    def run():
        return process(data, Design(**row["config"]), Settings())

    r, f = run()
    assert r["regions"][0]["coverage"] >= 0.95
    assert f["design.dst"] == run()[1]["design.dst"]
    assert decode(f["design.dst"])["rows"][-1][0] == "END"
    assert all(
        (q["error_mm"] or 0) <= 0.070711001 for q in parse(f["quantization.json"])
    )


def test_hold_trim_and_hole():
    for key in ["hole", "lettering", "multi", "islands"]:
        a, b = [
            process(artwork(key), Design(optimized=x), Settings())
            for x in (False, True)
        ]
        assert len(b[0]["diagnostics"]["trims"]) <= len(a[0]["diagnostics"]["trims"])
        if key in ("hole", "lettering"):
            assert (
                "design.dst" in b[1]
                and verify(parse(b[1]["design.stai"]))["status"] == "supported"
            )
        else:
            assert "design.dst" not in b[1] and b[0]["diagnostics"]["trims"]


def client(store):
    token = secrets.token_urlsafe()
    return TestClient(
        create_local(store, token, 8765),
        base_url="http://127.0.0.1:8765",
        client=("127.0.0.1", 4321),
        headers={"Authorization": "Bearer " + token},
    )


@pytest.mark.parametrize("h", ["host", "origin", "authorization", "sec-fetch-site"])
def test_boundary(tmp_path, h):
    with client(Store(tmp_path)) as c:
        assert c.get("/api/jobs", headers={h: "invalid"}).status_code in [401, 403]
        assert c.get("/api/jobs").json() == []


def test_hosted_separation(monkeypatch, tmp_path):
    from stitchai_api.main import create_app

    assert not any(
        getattr(r, "path", None) == "/api/jobs"
        for r in create_app(Settings(env="test", root=tmp_path)).routes
    )
    with pytest.raises(ValueError):
        Settings(env="production", issuer="")
    with pytest.raises(ValueError):
        Settings(env="standalone")
    monkeypatch.setenv("STITCHAI_SERVICE_KEY", "unexpected")
    assert not limits().service_key.get_secret_value()
    assert (
        subprocess.run(
            [sys.executable, "scripts/local.py", "start", "--host", "0.0.0.0"]
        ).returncode
        != 0
    )


def test_file_guard(tmp_path):
    with pytest.raises(ValueError):
        protect(tmp_path, "../outside")
    (tmp_path / "nested").mkdir()
    (tmp_path / "link").symlink_to(tmp_path / "nested", target_is_directory=True)
    with pytest.raises(ValueError):
        protect(tmp_path, "link")


def submit(c, data, project=None):
    return c.post(
        "/api/jobs",
        headers={
            "x-design": json.dumps(
                dict(name="Test", project=project, config=dict(size=256))
            )
        },
        content=data,
    )


def finish(store, key):
    for _ in range(300):
        row = store.get(key)
        if row["status"] in ["done", "failed", "cancelled"]:
            return row
        time.sleep(0.08)
    pytest.fail("Job stalled")


@pytest.mark.parametrize("name", ["lettering", "jpeg", "multi"])
def test_parity(tmp_path, name):
    data = artwork(name)
    store = Store(tmp_path)
    with client(store) as c:
        row = submit(c, data).json()
        key = row["id"]
        assert finish(store, key)["status"] == "done"
        # Identical serialized version input, as in stitchai_api.jobs.run.
        direct = process(data, Design(**json.loads(row["config"])), Settings())[1]
        for file in [
            "design.stai",
            "design.dst",
            "technical.png",
            "realistic.png",
            "processed.png",
            "simulation_scene.json",
        ]:
            r = c.get(f"/api/jobs/{key}/{file}")
            if file in direct:
                assert r.content == direct[file]
            else:
                assert r.status_code == 404
        assert c.get(f"/api/jobs/{key}/studio.sqlite3").status_code == 404
        with (tmp_path / (key + ".out") / "design.stai").open("ab") as stream:
            stream.write(b"x")
        assert c.get(f"/api/jobs/{key}/design.stai").status_code == 409
        new = submit(c, data, row["project"]).json()
        assert new["id"] != key and new["project"] == row["project"]
        c.post("/api/jobs/" + new["id"] + "/cancel")
    assert Store(tmp_path).read(key, "source") == data


def test_interrupt(tmp_path):
    s = Store(tmp_path, pending=1)
    row = s.enqueue("test", artwork("single"), Design())
    with pytest.raises(HTTPException) as e:
        s.enqueue("again", artwork("single"), Design())
    assert e.value.status_code == 429
    k = row["id"]
    s.sql("UPDATE jobs SET status='running'")
    (tmp_path / (k + ".part")).mkdir()
    with client(s) as c:
        assert s.get(k)["stage"] == "INTERRUPTED"
        assert not (tmp_path / (k + ".part")).exists()
        assert submit(c, b"bad").status_code == 422
        row = c.post("/api/jobs/" + k + "/retry").json()
        assert row["retry_of"] == k
        assert c.post("/api/jobs/" + row["id"] + "/cancel").status_code == 200
        assert finish(s, row["id"])["status"] == "cancelled"


@pytest.mark.parametrize("mode", ["timeout", "cancel"])
def test_worker_stop(tmp_path, mode):
    s = Store(tmp_path, timeout=0.01 if mode == "timeout" else 60)
    with client(s) as c:
        k = submit(c, artwork("multi")).json()["id"]
        if mode == "cancel":
            for _ in range(200):
                if s.get(k)["stage"] != "waiting":
                    break
                time.sleep(0.02)
            assert s.get(k)["status"] == "running"
            s.cancel(k)
        assert finish(s, k)["stage"] == (
            "TIMEOUT" if mode == "timeout" else "cancelled"
        )
        assert not (tmp_path / (k + ".out")).exists()


def test_local_rejects_preexisting_bad_token(tmp_path):
    with client(Store(tmp_path)) as c:
        c.headers.pop("authorization")
        assert c.get("/api/jobs").status_code == 401
        assert c.post("/api/stop").status_code == 401


@pytest.mark.parametrize("name", ["lettering", "jpeg", "multi"])
def test_saas_job_parity(tmp_path, name):
    import os

    from workflow11 import Workflow

    if os.environ.get("STITCHAI_ENV") != "test":
        pytest.skip("Disposable PostgreSQL and Redis required")
    w = Workflow(tmp_path / "private")
    raw = artwork(name)
    w.version(raw, size=256)
    job = w.execute(w.job())
    assert job["state"] == "SUCCEEDED"
    arts = w.get("/jobs/" + job["id"] + "/artifacts")
    names = {x["name"]: x["id"] for x in arts}
    store = Store(tmp_path / "offline")
    with client(store) as c:
        key = submit(c, raw).json()["id"]
        row = finish(store, key)
        assert row["status"] == "done"
        info = json.loads(row["result"])
        assert info["machine"] == job["machine"]
        for filename in [
            "design.stai",
            "design.dst",
            "simulation_scene.json",
            "technical.png",
            "realistic.png",
            "processed.png",
        ]:
            if filename == "design.dst" and name == "multi":
                assert filename not in names and filename not in info["files"]
                continue
            assert (
                store.read(key, filename)
                == w.call("/artifacts/" + names[filename] + "/download").content
            )


def test_native_config_serialization_across_persistence():
    # Persisted Design objects are rehydrated before conversion by both workers.
    from services.local.standalone import ENGINE

    config = Design(size=256)
    raw = artwork("lettering")
    local = Design.model_validate_json(config.model_dump_json())
    hosted = Design(**config.model_dump())
    assert local.model_dump_json() == hosted.model_dump_json()

    def make(c):
        return process(raw, c, Settings())[1]

    a, b = make(config), make(local)
    assert a["design.dst"] == b["design.dst"]
    left, right = [verify(parse(f["design.stai"])) for f in (a, b)]
    # Legacy winners keep their exact regeneration algorithm. The runtime
    # advertises the latest engine independently of the winning planner.
    assert left["settings"]["search"] == right["settings"]["search"] == "contour-3"
    assert left["engine_version"] == right["engine_version"] == "0.8.0"
    for files in (a, b):
        assert parse(files["simulation_scene.json"])["engine_version"] == ENGINE
        assert parse(files["validation.json"])["engine"] == ENGINE
    assert left["commands"] == right["commands"] and left["plans"] == right["plans"]


def test_historical_planner_compatible():
    from stitchai_engine.stai import canonical, make_document

    v = verify(
        parse(process(artwork("straight"), Design(), Settings())[1]["design.stai"])
    )
    old = make_document(
        "old", v["plans"], settings=dict(routed=True), threads=v["threads"]
    )
    encoded = canonical(old)
    assert old["engine_version"] == "0.5.0"
    assert canonical(verify(parse(encoded))) == encoded


def test_palette_tradeoff_keeps_every_pixel():
    from io import BytesIO

    from PIL import Image
    from stitchai_engine.palette_review import analyze

    im = Image.open(BytesIO(artwork("fragmented"))).convert("RGBA")
    before = im.tobytes()
    rows = analyze(im, 8)
    assert im.tobytes() == before and rows[0]["components"][0] == 105
    assert rows[0]["regions"] > 64 >= rows[-1]["regions"]
    assert all(x["alpha_iou"] == 1 and x["review"] for x in rows)
    assert rows[-1]["mean_delta_e"] > rows[0]["mean_delta_e"]
    with pytest.raises(ValueError):
        analyze(Image.new("RGB", (600, 600)), 4)


def test_failed_job_palette_preview_does_not_replace_version(tmp_path):
    store = Store(tmp_path)
    with client(store) as c:
        row = submit(c, artwork("fragmented")).json()
        k = row["id"]
        job = finish(store, k)
        assert job["stage"] == "RESOURCE_LIMIT_EXCEEDED"
        before = store.read(k, "source")
        result = c.get(f"/api/jobs/{k}/palettes").json()
        assert result[-1]["max_colors"] == 2 and result[-1]["preview"]
        assert store.get(k) == job and before == store.read(k, "source")
        assert c.get(f"/api/jobs/{k}/design.dst").status_code == 404


@pytest.mark.parametrize("offset", [0.04, -0.04, 0.05])
def test_closed_grid_anchor_and_adjacent_voids(offset):
    from benchmark_phase9 import line
    from stitchai_engine.grid_planning import search
    from stitchai_engine.machine_export import Profile, compile_export

    y = 1 + offset
    g = (
        box(-5, -1, 5, 4)
        .difference(box(-2, 0, -1, 0.92))
        .difference(box(1, 0, 2, 0.92))
    )
    pts = [(-3.05, y), (-0.05, y), (3.05, y), (3.05, 3), (-3.05, 3), (-3.05, y)]
    doc = line("cycle", pts, g, routed=True, search="orientation-1")
    picked = search(doc, Profile())
    assert picked[0] == picked[max(picked)]
    assert (
        decode(compile_export(doc, Profile(), positions=picked)[0])["rows"][-1][0]
        == "END"
    )
    assert picked == search(doc, Profile())
