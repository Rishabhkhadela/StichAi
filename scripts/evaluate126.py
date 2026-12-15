"""Run the held-out challenge once into a fresh destination after code freeze."""

import hashlib
import json
from pathlib import Path
import evaluate122 as runner
from evaluate121 import aggregate, save

ROOT = Path("outputs/phase12.6")
SOURCE = Path("datasets/phase12_6")
LOCK = "c5b6d6c999733b7ce81ef060a35891d97bd6185740a75114119be70cc094570b"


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
    if (ROOT / "unseen").exists():
        raise FileExistsError("use a clean release directory")
    cases = [runner.assess(row, SOURCE, "unseen") for row in rows]
    save(
        ROOT / "held_out.json",
        dict(manifest=LOCK, summary=aggregate(cases), cases=cases),
    )
