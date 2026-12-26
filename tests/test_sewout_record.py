"""The record of the first sew-outs. Everything here is invented and marked as such.

Nothing was sewn for these tests. All files lie in a temporary folder.
"""

import hashlib
import json
import sys
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import sewout_record as sew  # noqa: E402

FAKE = "TEST DATA, NOT SEWN"


@pytest.fixture
def at(tmp_path):
    """Packets that only look like packets. The machine files hold no stitches."""
    rows = []
    for name in sew.ORDER:
        folder = tmp_path / "packets/strict" / name
        folder.mkdir(parents=True)
        (folder / "design.dst").write_bytes(f"{FAKE} {name}".encode())
        (folder / "decoded_preview.svg").write_text("<svg></svg>")
        Image.new("RGB", (900, 700), "white").save(folder / "sewn.png")
        sums = {p.name: sew.digest(p) for p in sorted(folder.iterdir())}
        (folder / "checksums.json").write_text(json.dumps(sums))
        rows.append(
            dict(
                group="test",
                sample=name,
                target="strict",
                folder=f"strict/{name}",
                question="Is this a test?",
                size="20.0 × 10.0 mm",
                sha256=sums["design.dst"],
            )
        )
    (tmp_path / "packets/index.json").write_text(json.dumps(rows), "utf-8")
    return tmp_path


def content(folder):
    return {
        p.relative_to(folder).as_posix(): p.read_bytes()
        for p in folder.rglob("*")
        if p.is_file()
    }


def photo(folder, name, tone):
    Image.new("RGB", (800, 600), tone).save(folder / name)
    return dict(file=name, sha256=sew.digest(folder / name))


def invent(at, sample, number=1, /, **changes):
    """A filled-in record that says on every line that it is invented."""
    folder = at / "records" / f"{sample}-{number}"
    folder.mkdir(parents=True, exist_ok=True)
    seed = hashlib.sha256(f"{sample}{number}".encode()).digest()
    record = {n: FAKE for n, kind, _ in sew.FIELDS if kind == "text"}
    record |= dict(
        schema=sew.SCHEMA,
        test_data=FAKE,
        sample=sample,
        attempt=number,
        sewn_on="2026-01-01",
        speed_per_minute=600,
        sewn_file_sha256=sew.packet(at / "packets", sample)["sha256"],
        limit_thread_breaks=0,
        limit_gap_mm=0.3,
        limit_pull_mm=0.5,
        limit_registration_mm=0.3,
        thread_breaks=0,
        widest_gap_mm=0,
        pull_distortion_mm=0.4,
        registration_mm=0.1,
        finished_width_mm=19.6,
        finished_height_mm=9.8,
        other_faults=[],
        result="clean",
        photo_front=photo(folder, "front.png", tuple(seed[:3])),
        photo_back=photo(folder, "back.png", tuple(seed[3:6])),
    )
    if number > 1:
        record["changed_since_last"] = FAKE
    record |= changes
    (folder / "record.json").write_text(json.dumps(record), "utf-8")
    return folder


def look(at, test=True):
    return sew.state(at / "packets", at / "records", test)


def states(at):
    return [r["state"] for r in look(at)["samples"]]


def why(at, sample="counter"):
    row = look(at)["samples"][sew.ORDER.index(sample)]
    return " | ".join(row["sewings"][-1]["why"])


def test_nothing_sewn_means_blocked(at):
    now = look(at, test=False)
    assert now["physical"] == "BLOCKED, no real record exists"
    assert now["next"] == "counter" and now["later_packets"] == "locked"
    assert states(at) == ["open"] + ["locked"] * 4
    assert [r["sample"] for r in now["samples"]] == [
        "counter",
        "leaf",
        "capital",
        "disc",
        "panel",
    ]


def test_an_invented_record_opens_nothing(at, capsys):
    invent(at, "counter")
    now = look(at, test=False)
    assert now["physical"].startswith("BLOCKED")
    assert now["samples"][0]["state"] == "incomplete"
    assert now["samples"][1]["state"] == "locked"
    assert sew.main(["state", str(at / "packets"), str(at / "records")]) == 1
    assert "this record is invented" in capsys.readouterr().out


def test_samples_open_one_after_another(at):
    for n, sample in enumerate(sew.ORDER):
        assert states(at) == ["clean"] * n + ["open"] + ["locked"] * (4 - n)
        assert look(at)["later_packets"] == "locked"
        invent(at, sample)
    now = look(at)
    assert states(at) == ["clean"] * 5 and now["next"] is None
    # Not even five clean records of a test read like a result.
    assert now["physical"] == "TEST DATA, says nothing"
    shift = now["samples"][0]["sewings"][0]["size_against_plan_mm"]
    assert shift == [-0.4, -0.2]


@pytest.mark.parametrize(
    "fault",
    [
        dict(result="fault"),
        dict(other_faults=["puckering"]),
        dict(thread_breaks=1),
        dict(widest_gap_mm=0.4),
        dict(pull_distortion_mm=0.6),
        dict(registration_mm=0.31),
    ],
)
def test_a_fault_locks_everything_after_it(at, fault):
    invent(at, "counter")
    invent(at, "leaf", **fault)
    assert states(at) == ["clean", "fault", "locked", "locked", "locked"]
    assert why(at, "leaf")
    # A record for the next one does not help. It came too early.
    invent(at, "capital")
    assert states(at)[2] == "locked"
    assert "before the samples ahead of it" in why(at, "capital")
    # The next sewing of the same sample decides, and the failed one stays.
    invent(at, "leaf", 2, changed_since_last=None)
    assert states(at)[1] == "incomplete"
    invent(at, "leaf", 2)
    assert states(at)[:3] == ["clean", "clean", "clean"]
    assert [s["state"] for s in look(at)["samples"][1]["sewings"]] == ["fault", "clean"]


@pytest.mark.parametrize("name", [f[0] for f in sew.FIELDS])
def test_every_field_is_needed(at, name):
    invent(at, "counter", **{name: None})
    assert states(at)[:2] == ["incomplete", "locked"]
    assert f"{name} is empty" in why(at)


@pytest.mark.parametrize(
    "change, says",
    [
        (dict(operator_qualification="n/a"), "operator_qualification says nothing"),
        (dict(stabilizer="none"), "stabilizer says nothing"),
        (dict(sewn_on="2999-01-01"), "sewn_on lies in the future"),
        (dict(sewn_on="yesterday"), "sewn_on is no date"),
        (dict(speed_per_minute=0), "no speed of an embroidery machine"),
        (dict(thread_breaks=0.5), "thread_breaks is no whole number"),
        (dict(thread_breaks=True), "thread_breaks is no whole number"),
        (dict(widest_gap_mm=-1), "widest_gap_mm is no measure"),
        (dict(widest_gap_mm="0"), "widest_gap_mm is no measure"),
        (dict(registration_mm=float("nan")), "registration_mm is no measure"),
        (dict(finished_width_mm=1.96), "Is it in mm?"),
        (dict(other_faults="no"), "other_faults is no list"),
        (dict(result="good"), "result must be"),
        (dict(sewn_file_sha256="0" * 64), "names another file"),
        (dict(sewn_file_sha256="abc"), "is no SHA-256"),
        (dict(sample="leaf"), "sample must be"),
        (dict(attempt=2), "attempt must be"),
        (dict(speed=5), "speed is no field"),
        (dict(photo_front=None), "photo_front is missing"),
        (dict(photo_back=dict(file="back.png")), "photo_back is missing"),
        (dict(photo_back=dict(file="no.png", sha256="0" * 64)), "has no file no.png"),
        (dict(photo_back=dict(file="../x.png", sha256="0" * 64)), "lie beside"),
        (dict(photo_back=dict(file="back.png", sha256="0" * 64)), "another file"),
    ],
)
def test_doubtful_values_do_not_count(at, change, says):
    invent(at, "counter", **change)
    assert states(at)[:2] == ["incomplete", "locked"]
    assert says in why(at)


def test_photographs_must_be_new_and_readable(at):
    folder = invent(at, "counter")
    front = json.loads((folder / "record.json").read_text("utf-8"))["photo_front"]
    invent(at, "counter", photo_back=front)
    assert "used before" in why(at)
    # The drawing of the packet is no photograph of cloth.
    drawn = at / "packets/strict/counter/sewn.png"
    (folder / "drawn.png").write_bytes(drawn.read_bytes())
    given = dict(file="drawn.png", sha256=sew.digest(drawn))
    invent(at, "counter", photo_front=given)
    assert "a file of the packet" in why(at)
    (folder / "text.png").write_text(FAKE)
    given = dict(file="text.png", sha256=sew.digest(folder / "text.png"))
    invent(at, "counter", photo_front=given)
    assert "no readable picture" in why(at)
    Image.new("RGB", (400, 300), "red").save(folder / "small.png")
    given = dict(file="small.png", sha256=sew.digest(folder / "small.png"))
    invent(at, "counter", photo_front=given)
    assert "smaller than 800" in why(at)
    # The photograph of one sample is no evidence for the next one.
    folder = invent(at, "counter")
    kept = (folder / "front.png").read_bytes()
    leaf = invent(at, "leaf")
    (leaf / "front.png").write_bytes(kept)
    given = dict(file="front.png", sha256=sew.digest(leaf / "front.png"))
    invent_again = json.loads((leaf / "record.json").read_text("utf-8"))
    invent_again["photo_front"] = given
    (leaf / "record.json").write_text(json.dumps(invent_again), "utf-8")
    assert states(at)[:2] == ["clean", "incomplete"] and "used before" in why(
        at, "leaf"
    )


def test_order_in_time_and_number(at):
    invent(at, "counter", sewn_on="2026-02-02")
    invent(at, "leaf", sewn_on="2026-02-01")
    assert states(at)[1] == "incomplete" and "earlier day" in why(at, "leaf")
    invent(at, "leaf", sewn_on="2026-02-02")
    assert states(at)[1] == "clean"
    invent(at, "capital", 2)
    assert "number 1 is missing" in why(at, "capital")


def test_a_changed_packet_is_refused(at):
    (at / "packets/strict/disc/design.dst").write_bytes(b"other")
    with pytest.raises(SystemExit, match="disc was changed"):
        look(at)


def test_a_blank_form_holds_no_value_and_leaves_the_packets_alone(at):
    before = content(at / "packets")
    folder = sew.blank(at / "packets", at / "records", "counter")
    record = json.loads((folder / "record.json").read_text("utf-8"))
    assert all(record[name] is None for name, *_ in sew.FIELDS)
    assert record["photo_front"] == dict(file=None, sha256=None)
    assert states(at)[0] == "incomplete"
    page = (folder / "sheet.html").read_text("utf-8")
    assert (
        "NOT SEWN YET" in page
        and sew.packet(at / "packets", "counter")["sha256"] in page
    )
    assert all(f"<td>{name}</td>" in page for name, *_ in sew.FIELDS)
    assert "changed_since_last" not in page
    for sample, says in (("leaf", "leaf is locked"), ("counter", "finish the record")):
        with pytest.raises(SystemExit, match=says):
            sew.blank(at / "packets", at / "records", sample)
    with pytest.raises(SystemExit, match="outside the packets"):
        sew.blank(at / "packets", at / "packets/records", "counter")
    with pytest.raises(SystemExit, match="first samples"):
        sew.blank(at / "packets", at / "records", "celtic")
    assert content(at / "packets") == before


def test_the_second_form_asks_what_was_changed(at, monkeypatch):
    invent(at, "counter", result="fault")
    real = sew.state
    monkeypatch.setattr(sew, "state", lambda p, r: real(p, r, test=True))
    folder = sew.blank(at / "packets", at / "records", "counter")
    assert folder.name == "counter-2"
    assert "changed_since_last" in (folder / "sheet.html").read_text("utf-8")
    assert "changed_since_last" in json.loads(
        (folder / "record.json").read_text("utf-8")
    )
