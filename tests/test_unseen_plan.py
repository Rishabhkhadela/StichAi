"""A set of about thirty pictures, balanced before anybody opens it. All are drawn here."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import unseen_set  # noqa: E402

LEVELS = unseen_set.LEVELS


@pytest.fixture
def pictures(tmp_path):
    """Thirty flat color fields, four or five of each kind."""
    rights, kinds = {}, list(unseen_set.KINDS)
    for n in range(30):
        kind = kinds[n % len(kinds)]
        at = tmp_path / "set" / kind / f"{n}.png"
        at.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (40, 30), (n * 8, 40, 90)).save(at)
        rights[f"{kind}/{n}.png"] = dict(
            confirmed_by="Test person",
            date="2026-01-15",
            level=LEVELS[n % 3],
            wanted_mm=(60, 95, 180)[n % 3],
        )
    write(tmp_path, rights)
    return tmp_path


def write(at, rights):
    (at / "rights.json").write_text(json.dumps(rights), "utf-8")


def read(at):
    return json.loads((at / "rights.json").read_text("utf-8"))


def missing(at, known=frozenset()):
    return unseen_set.missing(at / "set", at / "rights.json", known)


def tool(*args):
    call = [sys.executable, str(ROOT / "scripts/unseen_set.py"), *map(str, args)]
    return subprocess.run(call, capture_output=True, text=True, timeout=60)


def test_a_balanced_set_is_ready_and_keeps_what_was_judged(pictures):
    assert missing(pictures) == []
    files = pictures / "set", pictures / "rights.json"
    assert tool("ready", *files).returncode == 0
    done = tool("seal", *files, pictures / "manifest.json")
    assert done.returncode == 0 and "30 pictures sealed" in done.stdout
    cases = json.loads((pictures / "manifest.json").read_text("utf-8"))["cases"]
    given = read(pictures)
    assert len(cases) == 30
    for c in cases:
        key = Path(c["file"]).relative_to((pictures / "set").resolve()).as_posix()
        assert c["class"] == given[key]["level"]
        assert c["main_mm"] == {60: 50, 95: 100, 180: 200}[c["wanted_mm"]]
        # Every picture still runs at all four sizes.
        assert c["sizes_mm"] == [50, 100, 150, 200]


def test_the_command_does_not_seal_an_unfinished_set(pictures):
    rights = read(pictures)
    next(iter(rights.values())).pop("level")
    write(pictures, rights)
    files = pictures / "set", pictures / "rights.json"
    asked = tool("ready", *files)
    assert asked.returncode == 1 and "level must be" in asked.stdout
    done = tool("seal", *files, pictures / "manifest.json")
    assert done.returncode != 0 and "not ready" in done.stderr
    # What stands in the way is for the collector, not for a log that travels.
    assert ".png" not in done.stderr
    assert not (pictures / "manifest.json").exists()


@pytest.mark.parametrize(
    "change, says",
    [
        (dict(level="hard"), "level must be"),
        (dict(wanted_mm=None), "wanted_mm must be"),
        (dict(wanted_mm=5), "wanted_mm must be"),
        (dict(wanted_mm=True), "wanted_mm must be"),
        (dict(confirmed_by="..."), "nobody confirmed"),
        (dict(confirmed_by=""), "nobody confirmed"),
        (dict(date="2999-01-01"), "in the future"),
        (dict(date=None), "no date"),
        (dict(date="soon"), "no date"),
    ],
)
def test_every_picture_needs_its_facts(pictures, change, says):
    rights = read(pictures)
    first = next(iter(rights))
    rights[first] |= change
    write(pictures, rights)
    found = [v for v in missing(pictures) if v.startswith(first)]
    assert len(found) == 1 and says in found[0]


def test_the_balance_is_checked(pictures):
    rights = read(pictures)
    write(pictures, {k: {**v, "level": "simple"} for k, v in rights.items()})
    assert "fewer than 8 complex" in missing(pictures)
    write(pictures, {k: {**v, "wanted_mm": 100} for k, v in rights.items()})
    assert "fewer than 5 wanted at most 75 mm wide" in missing(pictures)
    assert "fewer than 5 wanted more than 125 mm wide" in missing(pictures)
    write(pictures, rights)
    for p in sorted((pictures / "set/low").iterdir())[:2]:
        p.unlink()
    gone = missing(pictures)
    assert "fewer than 3 of low" in gone
    assert sum("which is not there" in v for v in gone) == 2
    (pictures / "set/vector/0.png").unlink()
    assert "27 pictures, wanted 28 to 32" in missing(pictures)


def test_known_and_misplaced_pictures_are_refused(pictures):
    one = pictures / "set/vector/0.png"
    known = {unseen_set.digest(one)}
    assert missing(pictures, known) == ["vector/0.png was used in development"]
    (pictures / "set/notes.txt").write_text("x")
    (pictures / "set/vector/old").mkdir()
    one.rename(pictures / "set/vector/old/0.png")
    found = missing(pictures)
    assert "notes.txt is no PNG or JPEG" in found
    assert "vector/old/0.png lies in no folder of a kind" in found


def test_the_disclosed_pictures_are_known():
    listed = json.loads(
        (ROOT / "datasets/complex_artwork/development.json").read_text("utf-8")
    )
    assert {c["sha256"] for c in listed["cases"]} <= unseen_set.used_before()


def test_results_stand_by_kind_level_and_size(tmp_path):
    cases = [
        dict(id="u01", category="a", main_mm=50, **{"class": "simple"}),
        dict(id="u02", category="a", main_mm=200, **{"class": "complex"}),
        dict(id="u03", category="b", main_mm=200, **{"class": "complex"}),
    ]
    (tmp_path / "manifest.json").write_text(json.dumps(dict(cases=cases)))
    run = tmp_path / "run"
    begun = dict(inputs={c["id"]: "" for c in cases})
    good = dict(technical="complete", native="complete", seconds=20)
    file = {"melco-summit-j4": {}}
    for key, width, row in (
        ("u01", 50, dict(good, files=file)),
        # A good result at another size does not repair the main one.
        ("u02", 200, dict(good, native="draft", seconds=200, files={})),
        ("u02", 100, dict(good, files=file)),
    ):
        (run / f"{key}-{width}").mkdir(parents=True)
        text = json.dumps(dict(id=key, width_mm=width, **row))
        (run / f"{key}-{width}/row.json").write_text(text)
    (run / "started.json").write_text(json.dumps(begun))
    text = unseen_set.groups(tmp_path / "manifest.json", run)
    assert "| a | 2 | 1 | 1 | 1 |" in text
    # The picture without any result counts as failed.
    assert "| b | 1 | 0 | 0 | 0 |" in text
    assert "| complex | 2 | 0 | 0 | 0 |" in text
    assert "| 50 mm | 1 | 1 | 1 | 1 |" in text
