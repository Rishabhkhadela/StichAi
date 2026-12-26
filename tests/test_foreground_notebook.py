"""The study for one T4: exact versions, measurements and an archive that can be checked.

The notebook itself was never run on a T4. These tests need no card and no model.
"""

import json
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import foreground_study as study  # noqa: E402

NOTEBOOK = json.loads(
    (ROOT / "notebooks/FOREGROUND_T4.ipynb").read_text(encoding="utf-8")
)


def test_the_notebook_is_whole_and_was_not_run():
    assert NOTEBOOK["nbformat"] == 4
    cells = NOTEBOOK["cells"]
    assert len({c["id"] for c in cells}) == len(cells)
    for n, c in enumerate(cells):
        source = "".join(c["source"])
        if c["cell_type"] == "code":
            compile(source, f"cell {n}", "exec")
            assert c["outputs"] == [] and c["execution_count"] is None
    assert "not been run on a T4" in "".join(cells[0]["source"])
    text = (ROOT / "docs/FOREGROUND_T4_KAGGLE.md").read_text(encoding="utf-8")
    assert "not been run on a T4" in text


def test_every_version_is_exact():
    text = "".join(line for c in NOTEBOOK["cells"] for line in c["source"])
    licences = (ROOT / "docs/MODEL_LICENSES.md").read_text(encoding="utf-8")
    assert "de15b22ba131738a16dff04aab8bdf8dc32e3ac1" in text
    assert "de15b22ba131738a16dff04aab8bdf8dc32e3ac1" in licences
    assert "sam2" not in text.lower()
    wanted = text.split("wanted = [")[1].split("]")[0]
    assert all("==" in part or part.strip() == "kind" for part in wanted.split(","))
    lock = (ROOT / "services/api/runtime.lock").read_text(encoding="utf-8")
    for name in ("numpy", "pillow", "shapely"):
        pinned = next(v for v in lock.splitlines() if v.startswith(name + "=="))
        assert pinned.split()[0] in wanted


@pytest.fixture
def runtime(monkeypatch, tmp_path):
    """A stand-in for the model: bright parts of the picture are artwork."""

    class Session:
        def __init__(self, path, options, providers):
            assert providers == ["CUDAExecutionProvider", "CPUExecutionProvider"]

        def get_providers(self):
            return ["CPUExecutionProvider"]

        def run(self, names, feed):
            return [feed["input_image"].mean(axis=1, keepdims=True)]

    fake = SimpleNamespace(
        InferenceSession=Session,
        SessionOptions=SimpleNamespace,
        get_available_providers=lambda: [
            "CUDAExecutionProvider",
            "CPUExecutionProvider",
        ],
    )
    monkeypatch.setitem(sys.modules, "onnxruntime", fake)
    picture = np.zeros((90, 120, 3), dtype=np.uint8)
    picture[20:60, 30:80] = 255
    cases = []
    for name in ("one", "two"):
        Image.fromarray(picture).save(tmp_path / f"{name}.png")
        file = str(tmp_path / f"{name}.png")
        cases.append(dict(id=name, file=file, crop=[0, 0, 120, 90]))
    (tmp_path / "pictures.json").write_text(json.dumps(dict(cases=cases)))
    (tmp_path / "models/birefnet").mkdir(parents=True)
    (tmp_path / "models/birefnet/model.onnx").write_bytes(b"stand-in")
    return tmp_path


def propose(at, out):
    pictures, models = str(at / "pictures.json"), str(at / "models")
    study.main(["propose", pictures, models, str(at / out), "birefnet"])
    return json.loads((at / out / "ai_runtime.json").read_text())


def test_a_run_records_what_it_measured(runtime):
    if sys.platform == "win32":
        pytest.importorskip("psutil")
    facts = propose(runtime, "out")
    assert "sam2" not in facts
    mine = facts["birefnet"]
    # The card was offered, but the processor did the work. That must be visible.
    assert mine["providers"] == ["CPUExecutionProvider"]
    assert mine["peak_memory_mb"] > 0
    assert set(mine["card_memory_mb"]) == {"before", "peak"}
    assert mine["first_model_seconds"] >= 0 and mine["later_model_seconds"] >= 0
    here = facts["runs"][0]
    assert here["models"] == {
        "birefnet/model.onnx": study.digest(runtime / "models/birefnet/model.onnx")
    }
    assert here["python"] and here["versions"]["numpy"] == np.__version__
    row = mine["pictures"]["one"]
    mask, original = (
        runtime / "out/birefnet" / p for p in ("one.png", "original/one.png")
    )
    assert row["mask_sha256"] == study.digest(mask)
    assert row["original_sha256"] == study.digest(original)
    with Image.open(original) as im:
        assert im.size == (1024, 1024) and im.mode == "L"
    seen = np.asarray(Image.open(mask)) > 127
    assert seen[25:55, 35:75].all() and not seen[:15].any()


def test_two_runs_are_compared(runtime):
    propose(runtime, "out")
    propose(runtime, "again")
    study.main(["same", str(runtime / "out"), str(runtime / "again"), "birefnet"])
    rows = json.loads((runtime / "out/repeat_birefnet.json").read_text())
    assert rows["two"] == dict(equal_files=True, different_share=0.0)
    with pytest.raises(SystemExit):
        study.main(["same", str(runtime / "out"), str(runtime / "none"), "birefnet"])


def test_the_archive_can_be_checked(tmp_path):
    (tmp_path / "study/areas").mkdir(parents=True)
    (tmp_path / "study/areas/one.json").write_text("{}")
    (tmp_path / "study/commit.txt").write_text("abc")
    made = []
    for name in ("a.zip", "b.zip"):
        study.main(["pack", str(tmp_path / "study"), str(tmp_path / name)])
        made.append((tmp_path / name).read_bytes())
    assert made[0] == made[1]
    with zipfile.ZipFile(tmp_path / "a.zip") as z:
        rows = z.read("SHA256SUMS.txt").decode().splitlines()
        assert len(rows) == 2 == len(z.namelist()) - 1
        for row in rows:
            sha, name = row.split("  ")
            assert study.hashlib.sha256(z.read(name)).hexdigest() == sha
    (tmp_path / "empty").mkdir()
    with pytest.raises(SystemExit):
        study.main(["pack", str(tmp_path / "empty"), str(tmp_path / "c.zip")])


def test_unknown_models_are_refused(runtime):
    with pytest.raises(SystemExit):
        study.main(["propose", str(runtime / "pictures.json"), "m", "o", "other"])
