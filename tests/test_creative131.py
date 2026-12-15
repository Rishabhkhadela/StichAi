"""All image-producing doubles here are transport fixtures, never quality evidence."""

import base64
import json
import secrets
from io import BytesIO
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from test_creative129 import BASE, approval, artwork, new, session, upload, wait

from services.generation import server
from services.local import sketch
from services.local.creative import Brief
from services.local.standalone import receive_worker


def config(**kwargs):
    return (
        dict(
            endpoint="http://127.0.0.1:8879",
            token=secrets.token_hex(24),
            model=server.MODEL,
            revision=server.REVISION,
        )
        | kwargs
    )


@pytest.mark.parametrize(
    "url",
    [
        "file:///model",
        "http://127.0.0.1:8879/path",
        "https://169.254.169.254:443",
        "http://example.com:8080",
        "https://user@1.1.1.1:443",
        "https://10.0.0.1:8443",
        "http://127.0.0.1:0",
    ],
)
def test_origin(url):
    with pytest.raises(ValueError):
        sketch.Endpoint(**config(endpoint=url))


def test_close_pipe():
    pipe = Mock()
    e = BrokenPipeError()
    e.winerror = 109
    pipe.poll.side_effect = e
    assert receive_worker(pipe) == ("closed", None)
    e.winerror = 232
    with pytest.raises(BrokenPipeError):
        receive_worker(pipe)
    pipe.poll.side_effect = None
    pipe.recv.side_effect = EOFError
    assert receive_worker(pipe) == ("closed", None)


@pytest.mark.parametrize("preset", list(sketch.PRESETS))
def test_prompt(preset):
    b = Brief(
        name="test",
        description="a lotus",
        preset=preset,
        colors="gold",
        symmetry="radial",
        composition="centered",
    ).model_dump()
    prompt = sketch.expand(b, "preserve petal count")
    assert prompt.startswith("preserve petal count")
    assert "gold" in prompt and "radial" in prompt and sketch.PRESETS[preset] in prompt
    assert (
        prompt == sketch.expand(b, "preserve petal count")
        and b["description"] == "a lotus"
    )


class Fixture:
    resource = "test double"

    def __call__(self, q, image, stop):
        return Image.open(BytesIO(artwork("single"))), {"fixture": True}, {}


def test_service(monkeypatch, tmp_path):
    cfg = config()
    with TestClient(server.create_service(Fixture(), cfg["token"])) as provider:
        assert provider.get("/health").status_code == 401

        def transport(config, method, path, body=None, **kwargs):
            res = provider.request(
                method,
                path,
                json=body,
                headers={"Authorization": "Bearer " + cfg["token"]},
            )
            assert res.status_code == 200
            return res.json()

        monkeypatch.setattr(sketch, "call", transport)
        monkeypatch.setenv("STITCHAI_SKETCH_PROVIDER", json.dumps(cfg))
        with session(tmp_path) as c:
            r = c.get(BASE)
            assert r.json()["provider"]["reference"] and cfg["token"] not in r.text
            p = new(c)
            other = new(c)
            path, h = upload(c, p, "multi")
            approval(c, path, h)
            ref = path.split("/")[-1]
            body = dict(prompt="test fixture", reference=ref, count=4, seed=8)
            assert c.post(other + "/generate", json=body).status_code == 404
            for invalid in [
                dict(count=5),
                dict(prompt="x" * 2001),
                dict(endpoint="http://invalid"),
                dict(strength=1),
            ]:
                assert c.post(p + "/generate", json=body | invalid).status_code == 422
            key = c.post(p + "/generate", json=body).json()["id"]
            assert c.get(other + "/generation/" + key).status_code == 404
            wait(
                lambda: (
                    c.get(p + "/generation/" + key).json()["state"]
                    not in ["queued", "running"]
                )
            )
            project = c.get(p).json()
            assert project["generation"][0]["state"] == "completed"
            rows = project["concepts"]
            assert len(rows) == 5 and len({r["id"] for r in rows}) == 5
            for i, row in enumerate(rows[:4]):
                m = json.loads(row["provenance"])
                assert (
                    m["job"] == key and m["reference_hash"] == h and m["seed"] == 11 - i
                )
                assert (
                    row["parent"] == ref
                    and m["pixels"] == [120, 60]
                    and m["settings"]["fixture"]
                )
            assert c.post(path + "/digitize").status_code == 409
            chosen = p + "/art/" + rows[0]["id"]
            assert c.post(chosen + "/digitize").status_code == 409
            assert not c.get("/api/jobs").json()
        with session(tmp_path) as c:
            assert c.get(chosen).content == artwork("single")
            approval(c, chosen, rows[0]["hash"])
            assert c.post(chosen + "/digitize").json()["hash"] == rows[0]["hash"]


@pytest.mark.parametrize(
    "mode",
    ["cancel", "timeout", "invalid_output", "offline", "model_mismatch", "consent"],
)
def test_lifecycle(tmp_path, monkeypatch, mode):
    cfg = config(
        timeout=1,
        endpoint="https://1.1.1.1:443"
        if mode == "consent"
        else "http://127.0.0.1:8879",
    )
    monkeypatch.setenv("STITCHAI_SKETCH_PROVIDER", json.dumps(cfg))

    def call(cfg, method, path, *args, **kwargs):
        if mode == "offline":
            raise OSError
        if path == "/health":
            return dict(
                status="ready",
                model=server.MODEL,
                revision="bad" if mode == "model_mismatch" else server.REVISION,
                reference=False,
                resource="fixture",
            )
        if mode == "invalid_output":
            return {"state": "completed"}
        return {"state": "running"}

    monkeypatch.setattr(sketch, "call", call)
    with session(tmp_path) as c:
        p = new(c)
        resp = c.post(p + "/generate", json=dict(prompt="test"))
        if mode in ["offline", "model_mismatch", "consent"]:
            assert resp.status_code == (409 if mode == "consent" else 503)
            return
        key = resp.json()["id"]
        if mode == "cancel":
            assert c.post(p + "/generate", json=dict(prompt="x")).status_code == 429
            assert c.post(p + "/cancel/" + key).is_success

        def result():
            return c.get(p + "/generation/" + key).json()

        wait(lambda: result()["state"] in ("failed", "cancelled"))
        assert result()["error"] == ("cancelled" if mode == "cancel" else mode)
        assert not c.get(p).json()["concepts"]


def test_reference_validation():
    with pytest.raises(Exception) as e:
        server.reference_image(base64.b64encode(b"bad").decode())
    assert e.value.status_code == 422


@pytest.mark.parametrize("op", ["outline", "threshold"])
def test_cleanup(tmp_path, op):
    with session(tmp_path) as c:
        p = new(c)
        a, h = upload(c, p, "hole")
        d = c.get(a + "/assessment").json()
        assert (
            d["holes"] == 1
            and d["min_component_mm"] == 15
            and d["transparent"]
            and d["palette"] == ["#ff0000"]
        )
        row = c.post(a + "/revise", json=dict(operation=op, value=45)).json()
        assert row["hash"] != h and c.get(a).content == artwork("hole")
        assert c.post(p + "/art/" + row["id"] + "/digitize").status_code == 409


def test_frozen_prompts():
    import hashlib
    from pathlib import Path

    data = Path("datasets/creative131")
    independent = (data / "independent.json").read_bytes().replace(b"\r\n", b"\n")
    assert (
        hashlib.sha256(independent).hexdigest()
        == "73e096c3c78c995abd27e8566f64159859a13d53069ae202fc7db3b92c990b3c"
    )
    development = json.loads((data / "development.json").read_bytes())
    assert len(json.loads(independent)) == 12 and len(development) == 28
    rows = [Brief.model_validate(b) for b in development + json.loads(independent)]
    assert len({b.description for b in rows}) == 40


def test_authorized_conversion_evaluator(tmp_path):
    import hashlib

    from evaluate131 import evaluate

    # A local fixture exercises file integrity and the authorization gate only.
    data = artwork("single")
    row = dict(
        model=server.MODEL,
        revision=server.REVISION,
        sha256=hashlib.sha256(data).hexdigest(),
        state="completed",
        brief=Brief(name="fixture", description="test", width_mm=30).model_dump(),
    )
    for name in ("request", "result"):
        (tmp_path / (name + ".json")).write_text(json.dumps(row))
    file = tmp_path / "original.png"
    file.write_bytes(data)
    assert evaluate(tmp_path, False)["conversion"] == "not attempted"
    assert evaluate(tmp_path, True)["independent_rows"] > 0
    file.write_bytes(b"changed")
    assert evaluate(tmp_path, True)["evaluation_error"] == "ValueError"


def test_detail_scan(tmp_path):
    with session(tmp_path) as c:
        p = new(c)
        buf = BytesIO()
        Image.linear_gradient("L").resize((1024, 1024)).save(buf, "PNG")
        row = c.post(p + "/art", content=buf.getvalue()).json()
        report = c.get(p + "/art/" + row["id"] + "/assessment").json()
        assert report["scan_pixels"] == [512, 512] and report["gradient_fraction"] > 0.2
        assert report["notes"]
