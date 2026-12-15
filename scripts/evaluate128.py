"""Run the held-out challenge once into a fresh destination after code freeze."""

import hashlib
import json
from pathlib import Path
import evaluate122 as runner
from evaluate121 import aggregate, save

ROOT = Path("outputs/phase12.8/after")
SOURCE = Path("datasets/phase12_8")
LOCK = "aa635ae00227dda3afd4ffff2b6cdfc1182a7ea79c245d2c51b5394f7777c13d"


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
