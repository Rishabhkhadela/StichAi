"""All observed splits are now regression. Preserve original IDs and frozen bytes."""

import sys
from pathlib import Path
import evaluate123 as frozen
import evaluate122 as runner
from evaluate121 import aggregate, save
import json

root = Path("outputs/phase12.4")


def splits():
    reg = Path("datasets/evaluation")
    dev = Path("datasets/phase12_2")
    extra = Path("datasets/phase12_3")
    prior = json.loads((dev / "dataset_manifest.json").read_bytes())
    rows = json.loads((extra / "dataset_manifest.json").read_bytes())
    return [
        ("regression", reg, json.loads((reg / "manifest.json").read_bytes())),
        ("development", dev, prior[:48]),
        ("former_locked", dev, prior[48:]),
        ("new_development", extra, rows[:36]),
        ("independent", extra, rows[36:]),
    ]


if __name__ == "__main__":
    root.mkdir(parents=True, exist_ok=True)
    runner.out = root
    frozen.out = root
    cases = frozen.frozen(
        "dataset_manifest",
        "128fea8c40a92406d7fe16b9d62085d02e9e2aae8298ff45d624585449af016d",
    )
    assert (
        frozen.frozen(
            "locked_evaluation_manifest",
            "ddbbd67f523a008c36fba6859e6f38db48db7506e8de2303d932ba41f531b15d",
        )
        == cases[36:]
    )
    for name, src, rows in splits():
        if sys.argv[1:] and name not in sys.argv[1:]:
            continue
        data = [runner.assess(row, src, name) for row in rows]
        save(
            root / (name + "_evaluation_results.json"),
            dict(summary=aggregate(data), cases=data),
        )
