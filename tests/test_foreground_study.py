"""Areas that a model proposes for a person to check. All pictures are drawn here."""

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from stitchai_engine import picked_areas

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import foreground_study as study  # noqa: E402


def mask(folder, name, box, hole=None):
    seen = np.zeros((400, 500), dtype=np.uint8)
    x0, y0, x1, y1 = box
    seen[y0:y1, x0:x1] = 255
    if hole:
        x0, y0, x1, y1 = hole
        seen[y0:y1, x0:x1] = 0
    (folder / name).mkdir(parents=True, exist_ok=True)
    Image.fromarray(seen).save(folder / name / "one.png")
    return seen > 127


def test_the_areas_cover_exactly_what_the_model_sees_otherwise(tmp_path):
    Image.new("RGB", (1100, 900), "white").save(tmp_path / "one.png")
    case = dict(id="one", file=str(tmp_path / "one.png"), crop=[50, 60, 1050, 860])
    (tmp_path / "pictures.json").write_text(json.dumps(dict(cases=[case])))
    # The model leaves out a frame around a middle part, and sees one part more.
    seen = mask(tmp_path, "model", (150, 150, 300, 300))
    seen[320:380, 20:120] = True
    Image.fromarray(seen.astype(np.uint8) * 255).save(tmp_path / "model" / "one.png")
    ours = mask(tmp_path, "engine", (50, 40, 450, 310))
    study.main(
        ["areas", str(tmp_path / "pictures.json"), str(tmp_path), "model", "engine"]
        + [str(tmp_path / "areas")]
    )
    data = json.loads((tmp_path / "areas" / "one.json").read_text())
    assert data["size_px"] == [1100, 900]
    found = picked_areas.checked(data["areas"])
    art, cloth = picked_areas.masks(found, (500, 400), 0.5, (50, 60))
    assert (art != (seen & ~ours)).mean() < 0.005
    assert (cloth != (ours & ~seen)).mean() < 0.01
