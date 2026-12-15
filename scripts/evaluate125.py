"""Run each immutable split in a fresh directory. One locked evaluation after freeze."""

import argparse
import hashlib
import json
from pathlib import Path

import evaluate122 as runner
from evaluate121 import aggregate, save
from evaluate124 import splits

ROOT = Path("outputs/phase12.5")
LOCK = "a8421c84f8e08a9136f5e07b8856c45b0ea913183118d54257c05aa67add8709"


def run(out, group):
    runner.out = out
    source = Path("datasets/phase12_4")
    f = source / "manifest.json"
    assert (
        hashlib.sha256(f.read_bytes()).hexdigest()
        == "cdd1fbd7e6fcac7416778a4eeaecd7d084794ce043a8d62a10a35a79a2dee025"
    )
    cohorts = splits() + [("pictographs", source, json.loads(f.read_bytes()))]
    if group == "locked":
        source = Path("datasets/phase12_5")
        f = source / "manifest.json"
        assert hashlib.sha256(f.read_bytes()).hexdigest() == LOCK
        cohorts = [("locked", source, json.loads(f.read_bytes()))]
    if group and group not in {c[0] for c in cohorts}:
        raise ValueError("Unknown split")
    for name, src, rows in cohorts:
        if group and group != name:
            continue
        cases = [runner.assess(r, src, name) for r in rows]
        result = dict(summary=aggregate(cases), cases=cases)
        dest = {
            "locked": "new_locked_evaluation",
            "pictographs": "independent_evaluation",
        }.get(name, name + "_evaluation_results")
        save(out / (dest + ".json"), result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT)
    parser.add_argument("--split")
    a = parser.parse_args()
    run(a.out, a.split)
