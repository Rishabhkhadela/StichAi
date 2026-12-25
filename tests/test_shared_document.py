"""A native document that is too large in plain form is stored without repetition."""

import json

import pytest
from benchmark_phase11 import artwork
from stitchai_api.config import Design, Settings
from stitchai_api.pipeline import process
from stitchai_engine import stai, stai_shared


@pytest.fixture(scope="module")
def plain():
    return process(artwork("straight"), Design(), Settings())[1]["design.stai"]


def through(value):
    text = stai_shared.pack(value)
    return stai_shared.unpack(json.loads(text), stai.WHOLE)


HARD = [
    {},
    {"a": []},
    {"a": [{}, {}, {}, {}, {}]},
    # Equal for Python, but not equal in a file.
    {"a": [dict(v=v) for v in (1, 1.0, True, 1, 1.0, True)]},
    {"a": [dict(v=0.0, w=-0.0)] * 9, "b": [dict(v=0, w=False)] * 9},
    {"a": [dict(v=None, w=[1.5, 2], x='é"\\#')] * 5 + [dict(v=0, w=[], x="")] * 5},
    {"a": [dict(v=1)] * 3 + [dict(w=1)] * 3, "b": [[dict(v=1)] * 5] * 5},
    {"a": [[0.1 + 0.2, 1e-17], [1e300, -5]] * 9, "b": [[0.1 + 0.2, 1e-17]] * 40},
    {"a": {"deep": {"deep": [{"x": list(range(60))}] * 7}}, "b": list(range(60))},
]


@pytest.mark.parametrize("value", HARD)
def test_every_value_comes_back_unchanged(value):
    assert stai.canonical(through(value)) == stai.canonical(value)


def test_no_two_places_share_a_list():
    again = through({"a": [[1.5] * 40] * 3, "b": [dict(p=[2.5] * 30)] * 6})
    again["a"][0].append(7)
    again["b"][0]["p"].append(7)
    assert len(again["a"][1]) == 40 and len(again["b"][5]["p"]) == 30


def test_large_documents_are_stored_shared_and_verified_in_full(plain, monkeypatch):
    doc = stai.parse(plain)
    assert stai.stored(doc) == plain
    monkeypatch.setattr(stai, "LIMIT", len(plain) - 1)
    small = stai.stored(doc)
    assert len(small) < 0.6 * len(plain) and small == stai.stored(stai.parse(small))
    again = stai.verify(stai.parse(small))
    assert stai.canonical(again) == plain
    # One changed digit anywhere is still found.
    other = json.loads(small)
    text = json.dumps(other).replace('"STITCH"', '"JUMP"', 1)
    assert text != json.dumps(other)
    with pytest.raises(ValueError):
        stai.verify(stai.parse(text.encode()))
    monkeypatch.setattr(stai, "WHOLE", len(plain) - 1)
    for refused in (stai.stored, stai.verify):
        with pytest.raises(ValueError, match="size limit"):
            refused(doc)
    # While reading, the size is only known from below.
    monkeypatch.setattr(stai, "WHOLE", len(plain) // 2)
    with pytest.raises(ValueError, match="size limit"):
        stai.parse(small)


def shared(document, *parts, **changes):
    head = dict(format="STAI-SHARED", version="1.0.0")
    return json.dumps(head | dict(document=document, shared=parts) | changes).encode()


ref = "#"
DOUBLED = [[{ref: n - 1}, {ref: n - 1}] if n else [1.5] * 9 for n in range(60)]
BAD = [
    # Growing without end, by reference, by count and by both.
    shared({"a": {ref: 59}}, *DOUBLED),
    shared({"a": {"#runs": [[10**9, "x"]]}}),
    shared({"a": {"#runs": [[9**6, {"#runs": [[9**6, 1]]}]]}}),
    shared({"a": {"#table": {"k": {"#runs": [[10**9, 1]]}}}}),
    # References to nothing, to itself and to a later part.
    shared({"a": {ref: 0}}),
    shared({"a": {ref: 0}}, {"b": {ref: 0}}),
    shared({"a": {ref: 0}}, {"b": {ref: 1}}, [1]),
    *(shared({"a": {ref: n}}, [1]) for n in (-1, 1, 0.0, True, "0", None, [0])),
    # Tables that do not fit together.
    shared({"a": {"#table": {"k": [1, 2], "m": [1]}}}),
    shared({"a": {"#table": {"k": 5}}}),
    shared({"a": {"#table": {"k": {"n": 1}}}}),
    shared({"a": {"#table": {}}}),
    shared({"a": {"#table": {"#": [1]}}}),
    shared({"a": {"#runs": [[0, 1]]}}),
    shared({"a": {"#runs": [[1, 1, 1]]}}),
    shared({"a": {"#runs": 3}}),
    # Unknown marks and other versions.
    shared({"a": {"#other": 1}}),
    shared({"a": {ref: 0, "b": 1}}, [1]),
    shared({"a": 1}, version="1.1.0"),
    shared({"a": 1}, shared={}),
    shared({"a": 1}, more=1),
]


@pytest.mark.parametrize("data", BAD)
def test_damaged_or_growing_documents_are_refused(data):
    with pytest.raises(ValueError):
        stai.parse(data)


@pytest.mark.parametrize("value", [{"#": 1}, {"a": [{"#table": 1}] * 5}, {"#a": [2]}])
def test_reserved_names_are_not_written(value):
    with pytest.raises(ValueError, match="shared form"):
        stai_shared.pack(value)
