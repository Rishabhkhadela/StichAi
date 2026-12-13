"""A single unseen pictograph pass plus separate multi-size lettering sensitivity."""

from evaluate124 import splits, runner, root
from evaluate121 import save, aggregate
from pathlib import Path
import json, hashlib

runner.out = root
src = Path("datasets/phase12_4")
f = src / "manifest.json"
assert (
    hashlib.sha256(f.read_bytes()).hexdigest()
    == "cdd1fbd7e6fcac7416778a4eeaecd7d084794ce043a8d62a10a35a79a2dee025"
)
data = [runner.assess(row, src, "pictographs") for row in json.loads(f.read_bytes())]
save(root / "independent_evaluation.json", dict(summary=aggregate(data), cases=data))
_, src, rows = splits()[3]
for width in (12, 28):
    for r in rows:
        if r["id"].startswith("glyph-"):
            runner.assess(
                dict(r, config=dict(r["config"], width_mm=width)),
                src,
                "letters-" + str(width),
            )
