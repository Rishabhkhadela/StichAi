"""Disposable project and spawn tests. Provider doubles never run in Studio releases."""

import json
import os
import secrets
import time

import pytest
from benchmark_phase11 import artwork
from fastapi.testclient import TestClient
from stitchai_engine.dst_reader import decode

from services.local.standalone import Store, create_local, runtime

BASE = "/api/creative"


def session(path):
    token = secrets.token_urlsafe()
    return TestClient(
        create_local(Store(path), token, 8765),
        base_url="http://127.0.0.1:8765",
        client=("127.0.0.1", 5000),
        headers={"authorization": "Bearer " + token},
    )


def new(c):
    r = c.post(BASE, json={"name": "Leaves", "description": "Twin leaves"})
    return BASE + "/" + r.json()["id"]


def upload(c, p, name="single"):
    art = c.post(p + "/art", content=artwork(name)).json()
    return p + "/art/" + art["id"], art["hash"]


def approval(c, a, h):
    r = c.post(a + "/decide", json=dict(action="approve", hash=h))
    assert r.status_code == 200, r.text
    return r.json()


def wait(f):
    for _ in range(400):
        v = f()
        if v:
            return v
        time.sleep(0.05)
    raise TimeoutError


def test_brief(tmp_path):
    with session(tmp_path) as c:
        assert c.get(BASE, headers={"authorization": "x"}).status_code == 401
        assert c.get(BASE, headers={"origin": "https://example.com"}).status_code == 403
        for b in [
            dict(name="test"),
            dict(name=" ", mode="direct"),
            dict(name="X", width_mm=-1, mode="direct"),
        ]:
            assert c.post(BASE, json=b).status_code == 422
        p = new(c)
        assert c.post(p + "/art", content=b"bad").status_code == 422
        assert c.post(p + "/manage/rename?name=Fern").is_success
        a, h = upload(c, p, "hole")
        assert approval(c, a, h)["holes"] == 1
        cp = BASE + "/" + c.post(p + "/manage/duplicate?name=Copy").json()["id"]
        assert c.get(cp).json()["decisions"][0]["action"] == "review"
        assert c.post(p + "/manage/archive").is_success and c.get(p).status_code == 404
        assert c.post(p + "/manage/restore").is_success
    with session(tmp_path) as c:
        assert c.get(p).json()["brief"]["name"] == "Fern"
        assert c.get(a).content == artwork("hole")
        assert c.get(cp + "/art/" + a.split("/")[-1]).status_code == 404


@pytest.mark.parametrize(
    "op,v", [("rotate", 0), ("crop", 10), ("scale", 75), ("palette", 2), ("clean", 0)]
)
def test_gate(tmp_path, op, v):
    with session(tmp_path) as c:
        p = new(c)
        a, h = upload(c, p, "multi")
        assert c.post(a + "/digitize").status_code == 409
        assert (
            c.post(
                a + "/decide", json=dict(action="approve", hash="0" * 64)
            ).status_code
            == 409
        )
        approval(c, a, h)
        row = c.post(a + "/revise", json=dict(operation=op, value=v)).json()
        b = p + "/art/" + row["id"]
        assert c.get(a).content == artwork("multi")
        assert (
            c.post(b + "/digitize").status_code == 409
            and c.post(a + "/digitize").status_code == 409
        )
        assert c.get("/api/jobs").json() == []
        assert c.get(p).json()["concepts"][0]["parent"] == a.split("/")[-1]


def crash(*args):
    os._exit(7)


@pytest.mark.parametrize("mode", ["single", "islands", "crash"])
def test_worker(tmp_path, mode, monkeypatch):
    if mode == "crash":
        monkeypatch.setattr(runtime, "launch", crash)
    with session(tmp_path) as c:
        a, h = upload(c, new(c), mode)
        approval(c, a, h)
        j = c.post(a + "/digitize").json()
        assert j["hash"] == h
        api = "/api/jobs/" + j["id"]
        wait(lambda: c.get("/api/jobs").json()[0]["status"] in ("done", "failed"))
        d = c.get(api + "/diagnostics").json()
        assert "Leaves" not in json.dumps(d) and str(tmp_path) not in json.dumps(d)
        assert (
            c.post(
                "/api/jobs",
                headers={
                    "x-design": json.dumps(
                        dict(name="abc", project=j["project"], config={})
                    )
                },
                content=artwork("hole"),
            ).status_code
            == 409
        )
        dst = c.get(api + "/design.dst")
        if mode == "crash":
            assert d["stage"] == "WORKER_INTERRUPTED" and not d["published"]
            assert any(e.get("code") == 7 for e in d["events"])
            assert dst.status_code == 404
        else:
            assert d["published"] and any(e["kind"] == "heartbeat" for e in d["events"])
            if mode == "single":
                assert decode(dst.content)
                (tmp_path / (j["id"] + ".out") / "design.dst").write_bytes(b"changed")
                assert c.get(api + "/design.dst").status_code == 409
            else:
                assert dst.status_code == 404


def test_no_provider(tmp_path, monkeypatch):
    monkeypatch.delenv("STITCHAI_SKETCH_PROVIDER", raising=False)
    with session(tmp_path) as c:
        assert c.get(BASE).json()["provider"] is None
        assert (
            c.post(new(c) + "/generate", json={"prompt": "leaves"}).status_code == 503
        )


@pytest.mark.skipif(os.name == "nt", reason="POSIX fixture executable")
@pytest.mark.parametrize("mode", ["success", "timeout", "cancel", "invalid"])
def test_provider_double(tmp_path, mode, monkeypatch):
    fixture = tmp_path / "sample.png"
    fixture.write_bytes(artwork("single"))
    adapter = tmp_path / "fixture"
    cmd = {"success": f'cp "{fixture}" "$2"', "invalid": 'echo invalid > "$2"'}.get(
        mode, "exec sleep 10"
    )
    adapter.write_text("#!/bin/sh\n" + cmd + "\n")
    adapter.chmod(0o700)
    monkeypatch.setenv(
        "STITCHAI_SKETCH_PROVIDER",
        json.dumps(
            dict(
                executable=str(adapter),
                model="test-double",
                revision="fixture",
                timeout=1,
            )
        ),
    )
    with session(tmp_path) as c:
        p = new(c)
        k = c.post(p + "/generate", json=dict(prompt="leaf", seed=7)).json()["id"]
        if mode == "cancel":
            assert c.post(p + "/generate", json=dict(prompt="busy")).status_code == 429
            assert c.post(p + "/cancel/" + k).is_success

        def get():
            return c.get(p).json()["generation"][0]

        wait(lambda: get()["state"] in ("completed", "cancelled", "failed"))
        assert get()["state"] == dict(success="completed", cancel="cancelled").get(
            mode, "failed"
        )
        if mode == "success":
            assert c.get(p + "/art/" + get()["concept"]).content == fixture.read_bytes()
            assert (
                c.post(p + "/art/" + get()["concept"] + "/digitize").status_code == 409
            )
        elif mode != "cancel":
            assert get()["error"]
