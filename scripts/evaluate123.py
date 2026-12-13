"""Run once in a clean output directory. Do not tune against independent cases."""

import hashlib
import json
import shutil
import sys
from pathlib import Path

import evaluate122 as bench
from evaluate121 import aggregate, save

out = Path("outputs/phase12.3")
root = Path("datasets/phase12_3")


def frozen(name, digest):
    p = root / (name + ".json")
    assert hashlib.sha256(p.read_bytes()).hexdigest() == digest
    shutil.copy(p, out / p.name)
    return json.loads(p.read_bytes())


if __name__ == "__main__":
    out.mkdir(exist_ok=True, parents=True)
    bench.out = out
    rows = frozen(
        "dataset_manifest",
        "128fea8c40a92406d7fe16b9d62085d02e9e2aae8298ff45d624585449af016d",
    )
    hold = frozen(
        "locked_evaluation_manifest",
        "ddbbd67f523a008c36fba6859e6f38db48db7506e8de2303d932ba41f531b15d",
    )
    assert rows[36:] == hold
    dev = Path("datasets/phase12_2")
    reg = Path("datasets/evaluation")
    old = json.loads((dev / "dataset_manifest.json").read_bytes())
    for split, src, cases in [
        ("regression", reg, json.loads((reg / "manifest.json").read_bytes())),
        ("development", dev, old[:48]),
        ("former_locked", dev, old[48:]),
        ("new_development", root, rows[:36]),
        ("independent", root, hold),
    ]:
        if sys.argv[1:] and split not in sys.argv[1:]:
            continue
        data = [bench.assess(r, src, split) for r in cases]
        save(
            out
            / (
                (split if split != "independent" else "locked")
                + "_evaluation_results.json"
            ),
            dict(summary=aggregate(data), cases=data),
        )
