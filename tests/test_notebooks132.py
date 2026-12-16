"""Transport fixtures only. Nothing in this suite is model evidence."""

import ast
import io
import json
import zipfile
from pathlib import Path

import pytest
from notebooks132 import FILES, WEIGHTS, notebook
from PIL import Image
from test_creative129 import approval, new, session, upload

from services.local.notebook_import import digest, validate_package
from services.local.sketch import expand


def code(platform):
    path = Path(f"notebooks/stitchai_phase13_2_{platform}.ipynb")
    doc = json.loads(path.read_bytes())
    assert doc == notebook(platform)
    return ["".join(c["source"]) for c in doc["cells"] if c["cell_type"] == "code"]


@pytest.mark.parametrize("platform", ["colab", "kaggle"])
def test_notebook(platform):
    cells = code(platform)
    assert len(cells) == 9
    for cell in cells:
        compile(cell, "cell", "exec")
        assert "independent" not in cell and "trust_remote_code" not in cell
    assert "manual_seed(seed)" in cells[4] and 'generate(SMOKE,42,"smoke")' in cells[5]
    assert sum(FILES.values()) == 6941187536
    assert set(WEIGHTS) == {x for x in FILES if x.endswith(".safetensors")}
    assert "if missing:" in cells[1] and "use_safetensors=True" in cells[3]
    ns = {}
    for o in ast.parse(cells[0]).body:
        if isinstance(o, ast.FunctionDef) and o.name == "check_gpu":
            exec(ast.unparse(o), ns)

    class GPU:
        def is_available(self):
            return False

    with pytest.raises(RuntimeError, match="GPU accelerator"):
        ns["check_gpu"](type("Torch", (), dict(cuda=GPU())))


def test_art_direction():
    b = dict(preset="Pencil sketch", direction="artistic", outline="thin", width_mm=20)
    prompt = expand(b, "A bird")
    assert prompt.startswith("A bird") and "thin" in prompt and "20" in prompt
    assert "flat colors" not in prompt
    assert "flat colors" in expand(b | dict(direction="embroidery"), "A bird")


def fixture(tmp_path):
    """Run the exact notebook ZIP writer on two clearly marked test images."""
    import hashlib
    import os
    import time

    ns = dict(
        json=json,
        os=os,
        zipfile=zipfile,
        hashlib=hashlib,
        time=time,
        sha=digest,
        RUN="f" * 32,
        MODE="SMOKE",
        restored=None,
        BASE=tmp_path / "test",
        MODEL="stabilityai/stable-diffusion-xl-base-1.0",
        REVISION="462165984030d82259a11f4367a4eed129e94a7b",
    )
    exec(code("kaggle")[4], ns)
    ns["environment"] = dict(
        gpu="TEST FIXTURE",
        devices=1,
        cuda="fixture",
        free_bytes=1,
        total_bytes=2,
        python="fixture",
        platform="kaggle",
        load_peak_bytes=0,
        load_s=1,
        download_s=1,
        snapshot_bytes=6941187536,
        versions={
            k: "test"
            for k in (
                "torch",
                "diffusers",
                "transformers",
                "accelerate",
                "safetensors",
                "huggingface-hub",
                "Pillow",
                "psutil",
                "numpy",
            )
        },
    )
    ref = None
    for index, color in enumerate(["red", "blue"]):
        name = f"image-{index:02d}.png"
        buf = io.BytesIO()
        image = Image.new("RGB", (768, 768), color)
        image.paste("white", (100, 100, 300, 300))
        image.save(buf, format="PNG")
        data = buf.getvalue()
        ns["images"][name] = data
        ns["items"].append(
            dict(
                session=ns["RUN"],
                runtime=ns["environment"],
                reserved_bytes=2,
                file=name,
                sha256=digest(data),
                seed=42 + index,
                original="Fixture",
                expanded="Transport fixture only",
                negative="test",
                operation="refinement" if ref else "smoke",
                reference_hash=ref,
                settings=dict(
                    model_cpu_offload=True,
                    scheduler_config={
                        "solver_order": 2,
                        "algorithm_type": "dpmsolver++",
                    },
                    width=768,
                    height=768,
                    steps=25,
                    guidance=7.0,
                    scheduler="DPMSolverMultistepScheduler",
                    device="cuda:0",
                    dtype="float16",
                    strength=0.5 if ref else None,
                    vae_slicing=True,
                    vae_tiling=True,
                    truncated=False,
                ),
                duration_s=1,
                peak_bytes=1,
                rss_bytes=1,
            )
        )
        ref = digest(data)
    ns["package"]()
    return (tmp_path / "test.zip").read_bytes()


def corrupt(raw, mode):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        contents = {k: z.read(k) for k in z.namelist()}
    manifest = json.loads(contents["manifest.json"])
    first, second = manifest["items"]
    if mode == "traversal":
        contents["../escape.png"] = b"x"
    elif mode == "extra":
        contents["run.exe"] = b"x"
    elif mode == "count":
        contents.update({f"more{i}": b"x" for i in range(9)})
    elif mode == "revision":
        manifest["revision"] = "main"
    elif mode == "hash":
        second["sha256"] = "0" * 64
    elif mode == "missing":
        del first["original"]
    elif mode == "ref":
        second["reference_hash"] = "f" * 64
    elif mode == "oversize":
        contents[second["file"]] = bytes(2097153)
        second["sha256"] = digest(contents[second["file"]])
    elif mode == "image":
        contents[second["file"]] = b"fake"
        second["sha256"] = digest(b"fake")
    elif mode == "duplicate":
        second.update(sha256=first["sha256"])
    elif mode == "metrics":
        first["duration_s"] = float("nan")
    elif mode == "seed":
        second["seed"] = 42
    elif mode == "header":
        return b"arbitrary" + raw
    contents["manifest.json"] = json.dumps(manifest).encode()
    contents["manifest.sha256"] = (
        digest(contents["manifest.json"]).encode() if mode != "checksum" else b"x"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=8 if mode == "compressed" else 0) as z:
        for k, v in contents.items():
            z.writestr(k, v)
    return buf.getvalue()


@pytest.mark.parametrize(
    "mode",
    "traversal extra count revision hash missing ref oversize image duplicate metrics seed header checksum compressed".split(),
)
def test_invalid(tmp_path, mode):
    with pytest.raises(ValueError):
        validate_package(corrupt(fixture(tmp_path), mode))


def test_review_and_restore(tmp_path):
    raw = fixture(tmp_path)
    with session(tmp_path) as c:
        p = new(c)
        old, h = upload(c, p)
        approval(c, old, h)
        url = p + "/notebook"
        assert (
            c.post(url, content=raw, headers={"authorization": "x"}).status_code == 401
        )
        assert c.post(url, content=corrupt(raw, "ref")).status_code == 422
        assert len(c.get(p).json()["concepts"]) == 1
        res = c.post(url, content=raw)
        assert res.status_code == 200, res.text
        a, b = res.json()["ids"]
        assert res.json()["sha256"] == digest(raw)
        assert c.post(old + "/digitize").status_code == 409
        assert not c.get("/api/jobs").json()
        child, parent, _ = c.get(p).json()["concepts"]
        assert child["parent"] == parent["id"] == a
        assert json.loads(child["provenance"])["kind"] == "Notebook import"
        assert c.get(new(c) + "/art/" + a).status_code == 404
        path = p + "/art/" + b
        assert c.post(path + "/digitize").status_code == 409
        approval(c, path, child["hash"])
        restored = c.post(path + "/restore").json()
        assert restored["id"] != b and restored["hash"] == child["hash"]
        assert c.post(path + "/digitize").status_code == 409
    with session(tmp_path) as c:
        assert c.get(p).json()["decisions"][0]["action"] == "review"
        assert c.get(path).content == c.get(p + "/art/" + restored["id"]).content


def test_docker_inputs():
    docker = Path("apps/web/Dockerfile").read_text()
    allow = Path("apps/web/Dockerfile.dockerignore").read_text()
    for name in ("editor", "workflow"):
        path = f"apps/local/{name}.js"
        assert path in docker and "!" + path in allow and Path(path).is_file()
