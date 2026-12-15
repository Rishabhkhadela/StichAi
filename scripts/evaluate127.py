"""Run the held-out challenge once into a fresh destination after code freeze."""

import hashlib
import json
from pathlib import Path
import evaluate122 as runner
from evaluate121 import aggregate, save

ROOT = Path("outputs/phase12.7")
SOURCE = Path("datasets/phase12_7")
LOCK = "55b30dcb24df4897c4db15247d473575b649259d4e8dc8e3fcabbefd395e3731"


def cohort(source=SOURCE):
    data = (source / "manifest.json").read_bytes()
    if hashlib.sha256(data).hexdigest() != LOCK:
        raise ValueError("locked manifest changed")
    rows = json.loads(data)
    for r in rows:
        if hashlib.sha256((source / r["path"]).read_bytes()).hexdigest() != r["sha256"]:
            raise ValueError("artwork changed")
    return rows


if __name__ == "__main__":
    runner.out = ROOT
    rows = cohort()
    if (ROOT / "fresh").exists():
        raise FileExistsError("use a clean release directory")
    cases = [runner.assess(row, SOURCE, "fresh") for row in rows]
    save(
        ROOT / "fresh_locked.json",
        dict(manifest=LOCK, summary=aggregate(cases), cases=cases),
    )
