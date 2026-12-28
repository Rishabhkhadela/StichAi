"""The second count of openings never hides a real loss."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import opening_review  # noqa: E402
import opening_review_package as package  # noqa: E402
import pytest  # noqa: E402


def spot(x, a, b, person=None):
    return dict(
        case="a", at_mm=[x, 0], area_mm2=2.0, reader_a=a, reader_b=b, person=person
    )


REVIEW = dict(
    width_mm=100.0,
    openings=[
        spot(0, "worn", "worn"),
        spot(10, "worn", "genuine"),
        spot(20, "genuine", "genuine", person="pale"),
        spot(30, "worn", "worn", person="genuine"),
        spot(40, "worn", "pale"),
    ],
)


def test_only_an_agreed_or_human_answer_leaves_a_spot_out():
    seen = [dict(at_mm=[10 * n, 0], area_mm2=2.0, kept=False) for n in range(6)]
    out = opening_review.reviewed("a", seen, 100.0, REVIEW)
    # Left out: both readers named one cause, or a person decided.
    assert [o["at_mm"][0] for o in out["left_out"]] == [0, 20]
    assert [o["decided_by"] for o in out["left_out"]] == ["two readers", "person"]
    # Doubted by one reader, or never looked at: it stays a loss.
    assert (out["found"], out["kept"]) == (4, 0)
    assert (
        out["disputed"] == 2 and out["looked_at"] == 5 and out["seen_by_a_person"] == 2
    )


def test_the_place_and_size_must_match_at_every_design_size():
    twice = [dict(at_mm=[0.5, 0], area_mm2=8.0, kept=True)]
    assert opening_review.reviewed("a", twice, 200.0, REVIEW)["found"] == 0
    other_size = [dict(at_mm=[0.5, 0], area_mm2=2.0, kept=True)]
    assert opening_review.reviewed("a", other_size, 200.0, REVIEW)["found"] == 1
    assert opening_review.reviewed("b", twice, 200.0, REVIEW)["found"] == 1


def test_answers_of_people_and_of_ai_readers_stay_apart():
    seen = [dict(at_mm=[10 * n, 0], area_mm2=2.0, kept=n == 3) for n in range(6)]
    out = opening_review.apart("a", seen, 100.0, REVIEW)
    # Without people: only the spot at 0 and the one at 30 have two equal answers.
    assert [o["at_mm"][0] for o in out["ai"]["left_out"]] == [0, 30]
    human = out["human"]
    assert (human["judged"], human["not_judged"]) == (2, 4)
    assert (human["genuine"], human["kept"]) == (1, 1) and human["causes"] == {
        "pale": 1
    }


def test_a_person_decides_before_seeing_the_ai_readers(tmp_path):
    data = opening_review.load()
    rows = package.order(data["openings"])
    assert sorted(r["number"] for r in rows) == list(range(1, 113))
    text = package.page(data, rows)
    # The answers of the readers and the stitches belong to the part that is hidden.
    before, after = text.split('<div id="after" hidden>')
    assert 'id="ai"' in after and 'id="stitches"' in after
    assert 'id="ai"' not in before and "if(a){$(" in after
    file = tmp_path / "review.json"
    file.write_text(json.dumps(data), encoding="utf8")
    one, two, three = (r["number"] for r in rows[:3])
    given = dict(
        fingerprint=package.fingerprint(data["openings"]),
        reviewer="Test person",
        answers=[
            dict(number=one, answer="pale", first_answer="genuine", reason="petal"),
            dict(number=two, answer="unsure", first_answer="unsure", reason=""),
        ],
    )
    assert package.apply(given, file, "2026-12-28") == 1
    now = {r["number"]: r for r in opening_review.load(file)["openings"]}
    assert now[one]["person"] == "pale" and now[two]["person"] is None
    assert now[one]["person_note"]["first_answer"] == "genuine"
    assert "person_note" not in now[three]
    old = {r["number"]: r for r in data["openings"]}
    for n in (one, two, three):
        assert now[n]["reader_a"] == old[n]["reader_a"]
    for bad in (dict(given, fingerprint="0"), dict(given, reviewer=" ")):
        with pytest.raises(ValueError):
            package.apply(bad, file)


def test_the_recorded_answers_use_known_words():
    data = opening_review.load()
    words = {w for r in data["openings"] for w in (r["reader_a"], r["reader_b"])}
    assert "genuine" in words and len(words) <= 6
    assert len(data["openings"]) == 112
    assert all(r["person"] is None or r["person"] in words for r in data["openings"])
