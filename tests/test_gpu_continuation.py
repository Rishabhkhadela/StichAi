"""Offline compatibility checks only. No GPU evidence is produced here."""

import ast
import io
import json
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_notebooks132 import code, fixture

from services.generation.compat import OffloadedSDXL, configure_vae, precision_kwargs
from services.local.notebook_import import digest, validate_package


def test_precision():
    def legacy(torch_dtype):
        pass

    def modern(dtype):
        pass

    def dynamic(**kwargs):
        pass

    for loader, ver, key in [
        (legacy, "0.42.0", "torch_dtype"),
        (modern, "0.35.2", "dtype"),
        (dynamic, "0.42.0", "dtype"),
        (dynamic, "0.35.2", "torch_dtype"),
    ]:
        assert precision_kwargs(loader, ver, 1) == {key: 1}


def test_vae_options():
    assert not any(configure_vae(object()).values())
    seen = []
    pipe = SimpleNamespace(
        vae=SimpleNamespace(enable_tiling=lambda: seen.append("component")),
        enable_vae_slicing=lambda: seen.append("old"),
        enable_vae_tiling=lambda: seen.append("wrong"),
    )
    assert all(configure_vae(pipe).values())
    assert seen == ["old", "component"]


def test_shared_offload():
    events = []

    class Pipe:
        components = {}

        def __init__(self, add_watermarker=True):
            self.text = add_watermarker

        def enable_model_cpu_offload(self, gpu_id):
            events.append((self.text, gpu_id))

        def remove_all_hooks(self):
            events.append("removed")

    pipes = OffloadedSDXL(Pipe(), Pipe)
    assert pipes.select(False) is pipes.text
    assert pipes.select(True) is pipes.image
    assert pipes.select(False) is pipes.text
    assert events == [(True, 0), "removed", (False, 0), "removed", (True, 0)]
    with pytest.raises(RuntimeError):
        OffloadedSDXL(object(), Pipe)


def runtime():
    ns = dict(Path=Path, io=io, json=json, zipfile=zipfile, sha=digest)
    for node in ast.parse(code("kaggle")[0]).body:
        if (
            isinstance(node, ast.FunctionDef)
            and node.name in ("checkpoint", "select_batch")
            or isinstance(node, ast.Assign)
            and getattr(node.targets[0], "id", None) in ("MODEL", "REVISION", "MODE")
        ):
            exec(ast.unparse(node), ns)
    return ns


def test_locked():
    ns = runtime()
    assert ns["MODE"] == "SMOKE" and ns["select_batch"]("SMOKE", None, 0, None) == []
    with pytest.raises(ValueError, match="locked"):
        ns["select_batch"]("INDEPENDENT", None, 0, None)


def test_resume(tmp_path):
    blob = fixture(tmp_path)
    report, images = validate_package(blob)
    p = tmp_path / ("stitchai-" + report.run + ".zip")
    p.write_bytes(blob)
    p.with_suffix(".sha256").write_text(digest(blob) + "  " + p.name + "\n")
    p.with_suffix(".jsonl").write_text(
        "".join(
            json.dumps(dict(stage="completed", **i.model_dump())) + "\n"
            for i in report.items
        )
    )
    ns = runtime()
    rows, originals, _ = ns["checkpoint"](p, "SMOKE")
    assert list(originals.values()) == images and len(rows) == 2
    assert (
        len(
            ns["select_batch"](
                "DEVELOPMENT", "datasets/creative131/development.json", 0, p
            )
        )
        == 4
    )
    with pytest.raises(ValueError):
        ns["checkpoint"](p, "DEVELOPMENT")
    p.write_bytes(blob[:-1] + b"x")
    with pytest.raises(ValueError, match="SHA-256"):
        ns["checkpoint"](p, "SMOKE")


@pytest.mark.parametrize(
    "change", ["legacy", "config", "offload", "peak", "mode", "development"]
)
def test_measured(tmp_path, change):
    with zipfile.ZipFile(io.BytesIO(fixture(tmp_path))) as z:
        entries = {k: z.read(k) for k in z.namelist()}
    meta = json.loads(entries["manifest.json"])
    first = meta["items"][0]
    if change == "legacy":
        meta.pop("mode")
        meta["schema_version"] = "stitchai.gpu.1"
        for r in meta["items"]:
            for field in ("reserved_bytes", "session", "runtime"):
                r.pop(field)
            for field in ("model_cpu_offload", "scheduler_config"):
                r["settings"].pop(field)
    if change == "config":
        first["settings"]["scheduler_config"]["solver_order"] = 1
    if change == "offload":
        first["settings"]["model_cpu_offload"] = False
    if change == "peak":
        first["reserved_bytes"] = 3
    if change == "mode":
        meta["mode"] = "INDEPENDENT"
    if change == "development":
        meta["mode"] = "DEVELOPMENT"
        for i, r in enumerate(meta["items"]):
            r.update(operation="development", seed=1000 + i, reference_hash=None)
            r["settings"]["strength"] = None
    entries["manifest.json"] = json.dumps(meta).encode()
    entries["manifest.sha256"] = digest(entries["manifest.json"]).encode()
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for key, val in entries.items():
            z.writestr(key, val)
    if change in ("legacy", "development"):
        assert len(validate_package(out.getvalue())[1]) == 2
    else:
        with pytest.raises(ValueError):
            validate_package(out.getvalue())
