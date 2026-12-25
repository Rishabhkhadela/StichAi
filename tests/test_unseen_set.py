"""Sealing a set of pictures that the developers have not seen."""

import json
import sys
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import unseen_set  # noqa: E402


@pytest.fixture
def pictures(tmp_path):
    rights = {}
    for n, kind in enumerate(unseen_set.KINDS):
        (tmp_path / "set" / kind).mkdir(parents=True)
        for k in range(3):
            tone = (n * 30, k * 60, 90)
            Image.new("RGB", (40, 30), tone).save(tmp_path / f"set/{kind}/{k}.png")
            rights[f"{kind}/{k}.png"] = dict(confirmed_by="A", date="2027-01-15")
    (tmp_path / "rights.json").write_text(json.dumps(rights))
    return tmp_path


def seal(at):
    unseen_set.seal(at / "set", at / "rights.json", at / "manifest.json")


def test_a_sealed_set_names_no_file_and_notices_a_change(pictures, capsys):
    seal(pictures)
    said = capsys.readouterr().out
    assert "21 pictures sealed" in said and ".png" not in said
    data = json.loads((pictures / "manifest.json").read_text())
    assert [c["id"] for c in data["cases"]][:2] == ["u01", "u02"]
    assert {c["category"] for c in data["cases"]} == set(unseen_set.KINDS.values())
    assert data["cases"][0]["crop"] == [0, 0, 40, 30]
    unseen_set.check(pictures / "manifest.json")
    with pytest.raises(SystemExit, match="sealed already"):
        seal(pictures)
    Image.new("RGB", (40, 30), "red").save(data["cases"][3]["file"])
    with pytest.raises(SystemExit, match="changed since .*u04"):
        unseen_set.check(pictures / "manifest.json")


def test_missing_rights_copies_and_small_groups_are_refused(pictures):
    file = pictures / "rights.json"
    rights = json.loads(file.read_text())
    file.write_text(json.dumps({**rights, "flat/1.png": {}}))
    with pytest.raises(SystemExit, match="no confirmed rights for flat/1.png"):
        seal(pictures)
    file.write_text(json.dumps(rights))
    one = pictures / "set/vector/0.png"
    kept = one.read_bytes()
    one.write_bytes((pictures / "set/low/2.png").read_bytes())
    with pytest.raises(SystemExit, match="the same picture"):
        seal(pictures)
    one.write_bytes(kept)
    (pictures / "set/sketch/0.png").unlink()
    with pytest.raises(SystemExit, match="fewer than 3 pictures"):
        seal(pictures)
    assert not (pictures / "manifest.json").exists()
