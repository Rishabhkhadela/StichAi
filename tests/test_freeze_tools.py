"""The tools of the freeze: cut report, owner's page and operator package."""

import copy
import importlib.util
import json
import sys
import zipfile
from io import BytesIO
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / f"scripts/{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def rows(color, region, x, y, width, height):
    """A plain fill with a cut after it."""
    out = [dict(op="JUMP", color=color, region=region, point=[x, y])]
    for n in range(round(height / 0.4) + 1):
        ends = (x, x + width) if n % 2 == 0 else (x + width, x)
        for end in ends:
            point = [end, y + 0.4 * n]
            out.append(dict(op="STITCH", color=color, region=region, point=point))
    return [*out, dict(op="TRIM", color=color, region=region, point=None)]


def test_the_cut_report_tells_needed_cuts_from_the_rest():
    report = load("cut_report").report
    left, right = rows("red", "a", 0, 0, 4, 4), rows("red", "b", 8, 0, 4, 4)
    # Apart on bare cloth: the cut between the two is needed. The last one is not.
    alone = report(dict(commands=[*left, *right]))
    assert alone == dict(cuts=2, unavoidable=1, colors=0, apart=1, avoidable=1)
    # Later thread over both hides a way between them. The other color still needs one.
    over = rows("blue", "c", -1, 1, 14, 2)
    covered = report(dict(commands=[*left, *right, *over]))
    assert covered == dict(cuts=3, unavoidable=1, colors=1, apart=0, avoidable=2)
    # Earlier thread hides nothing.
    under = report(dict(commands=[*over, *left, *right]))
    assert (under["unavoidable"], under["apart"]) == (2, 1)


@pytest.fixture
def page():
    review = load("owner_review")
    asked = [
        dict(id="reference-b", kind="reference", designs=["a", "b", "c"]),
        dict(id="shades-x", kind="shades", designs=["d", "e"]),
        dict(id="pale-y-1", kind="pale", designs=["f"]),
    ]
    return review, dict(questions=asked, key=review.fingerprint(asked))


def given(review, page, **answers):
    return dict(
        version=review.VERSION,
        fingerprint=page["key"],
        reviewer="Owner",
        answers={k.replace("_", "-"): dict(answer=v) for k, v in answers.items()},
    )


def test_open_questions_never_become_decisions(page):
    review, page = page
    saved = given(review, page, reference_b="undecided", shades_x="reject")
    assert review.check(page, saved) == {"shades-x": dict(answer="reject", note="")}
    assert review.check(page, given(review, page)) == {}


def test_answers_count_only_for_the_designs_that_were_shown(page):
    review, page = page
    saved = given(review, page, shades_x="accept")
    changed = copy.deepcopy(page["questions"])
    changed[1]["designs"][1] = "another"
    other = dict(questions=changed, key=review.fingerprint(changed))
    with pytest.raises(ValueError, match="other designs"):
        review.check(other, saved)
    for wrong in (
        dict(saved, reviewer=" "),
        given(review, page, shades_x="candidate-1"),
        given(review, page, unknown="accept"),
    ):
        with pytest.raises(ValueError):
            review.check(page, wrong)


def test_the_owner_page_chooses_nothing_and_loads_nothing_from_outside():
    text = load("owner_review").PAGE
    assert '"undecided","Not decided"' in text
    assert "http://" not in text and "https://" not in text
    assert "reader_a" not in text and "reader_b" not in text


@pytest.fixture
def packets(tmp_path):
    from PIL import Image

    tool, listed = load("operator_package"), []
    for sample in tool.records.ORDER:
        folder = tmp_path / "strict" / sample
        folder.mkdir(parents=True)
        (folder / "design.dst").write_bytes(b"dst " + sample.encode())
        (folder / "decoded_preview.svg").write_text("<svg></svg>")
        for name in ("sewn.png", "source.png", "direction_map.png"):
            Image.new("RGB", (20, 20), "white").save(folder / name)
        sums = {p.name: tool.records.digest(p) for p in folder.iterdir()}
        (folder / "checksums.json").write_text(json.dumps(sums))
        row = dict.fromkeys(tool.FIELDS, "as told")
        row |= dict(size="20.0 × 10.0 mm", threads=1, expected_cuts=0, blocked={})
        row |= dict(sample=sample, target="strict", folder=f"strict/{sample}")
        listed.append(dict(row, question="Flat?", sha256=sums["design.dst"]))
    listed.append(dict(listed[0], target="experimental", sha256="x"))
    (tmp_path / "index.json").write_text(json.dumps(listed), "utf-8")
    return tool, tmp_path


def test_the_operator_package_holds_five_plain_files_and_no_result(packets):
    tool, folder = packets
    made = tool.pack(tool.files(folder))
    assert made == tool.pack(tool.files(folder))
    with zipfile.ZipFile(BytesIO(made)) as z:
        names = z.namelist()
        assert [n for n in names if n.endswith(".dst")] == [
            f"{n}-{s}.dst" for n, s in enumerate(tool.records.ORDER, 1)
        ]
        assert not any("experimental" in n or n.endswith(".stai") for n in names)
        for line in z.read("SHA256SUMS.txt").decode().splitlines():
            digest, name = line.split("  ")
            assert tool.hashlib.sha256(z.read(name)).hexdigest() == digest
        for name in (n for n in names if n.endswith("record.json")):
            record = json.loads(z.read(name))
            assert all(record[f] is None for f, *_ in tool.records.FIELDS)
        assert b"Nobody has sewn them yet" in z.read("START_HERE.html")


def test_a_changed_packet_never_reaches_the_operator(packets):
    tool, folder = packets
    (folder / "strict/disc/design.dst").write_bytes(b"something else")
    with pytest.raises(SystemExit, match="was changed"):
        tool.files(folder)
