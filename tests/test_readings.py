"""Kept readings: the same result, only for their owner, and never a wrong one."""

import io
import json
import os
import time
from dataclasses import replace

import pytest
from PIL import Image, ImageDraw
from stitchai_engine import readings
from stitchai_engine.interpret import InterpretConfig
from stitchai_engine.object_conversion import convert
from stitchai_engine.readings import Shelf
from stitchai_engine.stai import canonical

CFG = InterpretConfig(width_mm=40.0)


def picture(color=(200, 30, 40)):
    im = Image.new("RGB", (400, 400), "white")
    d = ImageDraw.Draw(im)
    d.rectangle((40, 40, 199, 199), fill=color)
    d.line((60, 300, 340, 300), fill=(20, 20, 20), width=8)
    out = io.BytesIO()
    im.save(out, "PNG")
    return out.getvalue()


RAW = picture()


def files(folder):
    return sorted(folder.glob("*/*"))


@pytest.fixture(scope="module")
def plain():
    return convert(RAW, CFG)


@pytest.fixture(scope="module")
def kept(tmp_path_factory):
    root = tmp_path_factory.mktemp("readings")
    convert(RAW, CFG, shelf=Shelf(root, "one"))
    (entry,) = files(root)
    return entry.name, entry.read_bytes()


def put(root, owner, kept):
    shelf = Shelf(root, owner)
    shelf.folder.mkdir(parents=True)
    (shelf.folder / kept[0]).write_bytes(kept[1])
    return shelf


def test_a_kept_reading_gives_the_same_stitches(plain, kept, tmp_path):
    shelf = put(tmp_path, "one", kept)
    again = convert(RAW, CFG, shelf=shelf)
    assert shelf.report["result"] == "hit"
    assert again.graph.sha256 == plain.graph.sha256
    assert canonical(again.document) == canonical(plain.document)
    assert json.dumps(again.audit, sort_keys=True) == json.dumps(
        plain.audit, sort_keys=True
    )


def test_an_edited_version_uses_the_reading_and_equals_a_new_one(kept, tmp_path):
    shelf = put(tmp_path, "one", kept)
    graph, _ = shelf.load(RAW, CFG, "Artwork")
    key = next(o.id for o in graph.active if o.kind != "line_drawing")
    edits = [dict(op="set_angle", object=key, angle_deg=30.0)]
    revisions = [dict(parent_sha256=graph.sha256, edits=edits)]
    warm = convert(RAW, CFG, revisions=revisions, shelf=shelf)
    fresh = convert(RAW, CFG, revisions=revisions)
    assert shelf.report["result"] == "hit"
    assert canonical(warm.document) == canonical(fresh.document)
    # The kept reading itself did not change.
    assert shelf.load(RAW, CFG, "Artwork")[0].sha256 == graph.sha256


def test_only_the_same_owner_picture_settings_and_engine_find_it(
    kept, tmp_path, monkeypatch
):
    shelf = put(tmp_path, "one", kept)
    assert shelf.load(RAW, CFG, "Artwork")
    for raw, cfg, name in (
        (picture((30, 60, 170)), CFG, "Artwork"),
        (RAW + b"\0", CFG, "Artwork"),
        (RAW, replace(CFG, width_mm=41.0), "Artwork"),
        (RAW, replace(CFG, shades="close"), "Artwork"),
        (RAW, replace(CFG, ground=(255, 255, 255)), "Artwork"),
        (
            RAW,
            replace(
                CFG,
                areas=(dict(kind="cloth", points=[(0, 0), (9, 0), (9, 9)]),),
            ),
            "Artwork",
        ),
        (RAW, CFG, "Other"),
    ):
        assert shelf.load(raw, cfg, name) is None
        assert shelf.report["result"] == "miss"
    other = Shelf(tmp_path, "two")
    assert other.load(RAW, CFG, "Artwork") is None and other.folder != shelf.folder
    # Even a copied file of another owner is refused, and removed.
    copied = put(tmp_path, "three", kept)
    assert copied.load(RAW, CFG, "Artwork") is None
    monkeypatch.setattr(readings, "engine_print", lambda: "another engine")
    assert shelf.load(RAW, CFG, "Artwork") is None


def test_a_foreign_entry_under_the_right_name_is_refused(kept, tmp_path):
    two = Shelf(tmp_path, "two")
    path = two._path(readings.record("two", RAW, CFG, "Artwork"))
    path.parent.mkdir(parents=True)
    path.write_bytes(kept[1])
    assert two.load(RAW, CFG, "Artwork") is None
    assert two.report["result"] == "refused" and not path.exists()


@pytest.mark.parametrize("damage", ["flip", "short", "empty", "text"])
def test_a_damaged_entry_is_read_again(kept, tmp_path, damage):
    name, data = kept
    middle = len(data) // 2
    wrong = dict(
        flip=data[:middle] + bytes([data[middle] ^ 1]) + data[middle + 1 :],
        short=data[:-7],
        empty=b"",
        text=b"{}",
    )[damage]
    shelf = put(tmp_path, "one", (name, wrong))
    assert shelf.load(RAW, CFG, "Artwork") is None
    assert shelf.report["result"] == "refused"
    assert not files(tmp_path)


def test_a_reading_that_was_changed_inside_is_refused(kept):
    facts = readings.record("one", RAW, CFG, "Artwork")
    graph, plans = readings.unpack(kept[1], facts)
    changed = replace(graph, notes=(*graph.notes, "changed"))
    body = readings.pack(facts, changed, plans)
    assert readings.unpack(body, facts)[0].sha256 == changed.sha256
    with pytest.raises(ValueError):
        readings.unpack(kept[1], dict(facts, name="Other"))


def test_a_stopped_or_failed_save_leaves_nothing_behind(plain, tmp_path, monkeypatch):
    shelf = Shelf(tmp_path, "one")

    def broken(*_):
        raise OSError("disk is full")

    monkeypatch.setattr(readings.os, "replace", broken)
    assert shelf.save(RAW, CFG, "Artwork", plain.graph, {}) is False
    assert not files(tmp_path)

    def stopped(*_):
        raise KeyboardInterrupt

    monkeypatch.setattr(readings.os, "replace", stopped)
    with pytest.raises(KeyboardInterrupt):
        shelf.save(RAW, CFG, "Artwork", plain.graph, {})
    assert not files(tmp_path)


def test_a_cancelled_conversion_keeps_no_reading(tmp_path):
    class Stop(Exception):
        pass

    def cancel(message):
        raise Stop

    with pytest.raises(Stop):
        convert(RAW, CFG, shelf=Shelf(tmp_path, "one"), progress=cancel)
    assert not files(tmp_path)


def test_the_folder_stays_small_and_forgets(kept, tmp_path):
    shelf = put(tmp_path, "one", kept)
    (entry,) = files(tmp_path)
    now = time.time()
    for k in range(4):
        copy = entry.with_name(f"{k}" * 64 + ".reading")
        copy.write_bytes(kept[1])
        os.utime(copy, (now - 100 * (k + 1),) * 2)
    note = shelf.folder / "note.txt"
    note.write_text("not mine")
    Shelf(tmp_path, "one", most=2 * len(kept[1]) + 10).tidy(entry)
    left = {p.name[:2] for p in files(tmp_path)}
    assert left == {entry.name[:2], "00", "no"}
    part = shelf.folder / "new-abc.part"
    part.write_bytes(b"half")
    os.utime(part, (now - 7200,) * 2)
    os.utime(entry, (now - 9 * 86400,) * 2)
    shelf.tidy()
    assert not part.exists() and not entry.exists() and note.exists()
    shelf.forget()
    assert not files(tmp_path)


def test_a_too_large_reading_is_not_kept(plain, tmp_path):
    small = Shelf(tmp_path, "one", most=100)
    assert small.save(RAW, CFG, "Artwork", plain.graph, {}) is False
    assert not files(tmp_path)
