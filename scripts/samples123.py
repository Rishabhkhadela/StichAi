"""Add two validated, source-derived trials to the seven historical controls."""

import hashlib
import json
import shutil
from pathlib import Path

from samples122 import build
from stitchai_engine.dst_reader import decode
from stitchai_engine.grid_planning import compile_planned
from stitchai_engine.machine_export import Profile
from stitchai_engine.stai import parse, verify

out = Path("outputs/phase12.3")
build(out)
manifest = out / "physical_validation_manifest.json"
rows = json.loads(manifest.read_text())
packs = out / "sewout"
for name in ("lettering", "hole"):
    src = out / "regression" / name
    target = packs / name
    target.mkdir()
    for file in (
        "source.png",
        "design.stai",
        "design.dst",
        "technical.png",
        "realistic.png",
        "machine_profile.json",
        "thread_chart.csv",
        "thread_chart.json",
        "validation.json",
        "quantization.json",
        "export_validation.json",
        "quantization_overlay.svg",
    ):
        shutil.copy(src / file, target)
    doc = verify(parse((target / "design.stai").read_bytes()))
    blob = (target / "design.dst").read_bytes()
    data, decoded, _, _, stats = compile_planned(doc, Profile())
    assert data == blob and decode(blob) == decoded
    (target / "independent_decode.json").write_text(json.dumps(decoded))
    min_x, b, r, t = doc["source_bounds_mm"]
    record = dict(
        rows[0],
        example=name,
        source_dimensions_mm=[r - min_x, t - b],
        dst_sha256=hashlib.sha256(blob).hexdigest(),
        statistics=stats,
    )
    rows.append(record)
    (target / "operator_record.json").write_text(json.dumps(record, indent=2))
    shutil.copy("docs/PHYSICAL_SEWOUT_TEST_PLAN.md", target / "instructions.md")
manifest.write_text(json.dumps(rows, indent=2))
(packs / "experimental").mkdir()
shutil.move(
    packs / "experimental-multicolor",
    packs / "experimental" / "experimental-multicolor",
)
(packs / "experimental" / "README.md").write_text(
    "# Experimental control only\n\nKeep separate from strict exports. Three jumps do not guarantee a cut. Verify controller support on the actual machine with an operator before testing.\n"
)
for row in rows:
    print(row["example"], row["digital"], row["physical"])
