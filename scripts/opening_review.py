"""Openings of the 30 complex artworks with what reviewers saw, beside the fixed count.

The fixed measure `decorative_openings` never changes. It asks two numbers of the picture:
does the spot show the color of the ground, and is there room for thread around it. Worn
print and pale paint can pass both. This second measure, `openings-reviewed-1`, leaves
out a spot only where that was looked at:

* a person said that it is no opening, or
* two readers who did not know each other's answer named the same other cause.

A spot that only one of them doubts stays a genuine opening, and so does every spot that
nobody looked at. Whether the thread keeps it open plays no part in the decision.
"""

import json
import math
from pathlib import Path

VERSION = "openings-reviewed-1"
FILE = (
    Path(__file__).resolve().parents[1] / "datasets/complex_artwork/opening_review.json"
)
# Largest distance in millimeters at which a spot counts as the reviewed one.
SAME = 0.6


def load(path=FILE):
    return json.loads(Path(path).read_text(encoding="utf8"))


def verdict(row):
    """'genuine' or the other cause, and who decided."""
    if row.get("person"):
        return row["person"], "person"
    if row["reader_a"] == row["reader_b"]:
        return row["reader_a"], "two readers"
    return "genuine", "disputed"


def reviewed(case, openings, width_mm=100.0, review=None):
    """Counts of one design. `openings` are rows with `at_mm`, `area_mm2` and `kept`."""
    review = review or load()
    f = width_mm / review["width_mm"]
    known = [r for r in review["openings"] if r["case"] == case]
    out = dict(version=VERSION, found=0, kept=0, left_out=[], disputed=0, looked_at=0)
    for o in openings:
        spot = next(
            (
                r
                for r in known
                if math.dist([q * f for q in r["at_mm"]], o["at_mm"]) <= SAME * f
                and 0.5 < o["area_mm2"] / (r["area_mm2"] * f * f) < 2
            ),
            None,
        )
        what, who = verdict(spot) if spot else ("genuine", None)
        out["looked_at"] += spot is not None
        out["disputed"] += who == "disputed"
        if what == "genuine":
            out["found"] += 1
            out["kept"] += bool(o["kept"])
        else:
            out["left_out"].append(dict(at_mm=o["at_mm"], cause=what, decided_by=who))
    out["seen_by_a_person"] = sum(bool(r.get("person")) for r in known)
    return out


def apart(case, openings, width_mm=100.0, review=None):
    """The answers of AI readers and of people as two results that never mix.

    `ai` is the measure as if no person had answered. `human` counts only the spots
    that a person judged, and says how many of the found ones nobody has judged yet.
    """
    review = review or load()
    rows = review["openings"]
    ai = {**review, "openings": [{**r, "person": None} for r in rows]}
    judged = {**review, "openings": [r for r in rows if r.get("person")]}
    human = dict(version="openings-human-1", judged=0, genuine=0, kept=0, causes={})
    for o in openings:
        one = reviewed(case, [o], width_mm, judged)
        if not one["looked_at"]:
            continue
        human["judged"] += 1
        human["genuine"] += one["found"]
        human["kept"] += one["kept"]
        for row in one["left_out"]:
            human["causes"][row["cause"]] = human["causes"].get(row["cause"], 0) + 1
    human["not_judged"] = len(openings) - human["judged"]
    return dict(ai=reviewed(case, openings, width_mm, ai), human=human)
