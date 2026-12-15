"""Build physically unapproved operator packets from strict designs."""

import hashlib
import json
import shutil
from pathlib import Path

from samples122 import build
from stitchai_engine.dst_reader import decode
from stitchai_engine.grid_planning import compile_planned
from stitchai_engine.machine_export import Profile
from stitchai_engine.stai import parse, verify

root = Path("outputs/phase12.7")
packs = root / "sewout"
if packs.exists():
    raise FileExistsError("Choose a clean sewout folder")
build(root, strict_only=True)
(packs / "README.md").write_text(
    "# Strict operator trials\n\nNo machine approval. Use each folder's instructions, verify checksums, check hoop clearance for jumps, set thread order and record all outcomes. The protected-hole analytical control has source.svg. Other trials use raster artwork. This pack contains no trim experiments.\n"
)
manifest = root / "physical_validation_manifest.json"
items = json.loads(manifest.read_bytes())
for split, name in [
    ("independent", "BookOpen"),
    ("independent", "Flower"),
    ("new_development", "glyph-X"),
    ("pictographs", "rook"),
    ("locked", "lower-a"),
    ("pictographs", "pawn"),
    ("regression", "hole"),
    ("regression", "lettering"),
    ("new_development", "circular-seal"),
    ("independent", "Diamond"),
    ("independent", "Cloud"),
    ("new_development", "glyph-O"),
    ("new_development", "glyph-eight"),
]:
    d = root / split / name
    out = packs / name
    out.mkdir()
    for file in [
        "design.dst",
        "source.png",
        "design.stai",
        "thread_chart.json",
        "thread_chart.csv",
        "technical.png",
        "realistic.png",
        "quantization.json",
        "quantization_overlay.svg",
        "validation.json",
        "machine_profile.json",
        "export_validation.json",
        "route_comparison.svg",
    ]:
        shutil.copyfile(d / file, out / file)
    doc = verify(parse((out / "design.stai").read_bytes()))
    blob, decoded, _, _, stats = compile_planned(doc, Profile())
    assert blob == (out / "design.dst").read_bytes() and decode(blob) == decoded
    (out / "independent_decode.json").write_text(json.dumps(decoded))
    x, y, r, t = doc["source_bounds_mm"]
    items.append(
        dict(
            items[0],
            example=name,
            source_dimensions_mm=[r - x, t - y],
            statistics=stats,
            dst_sha256=hashlib.sha256(blob).hexdigest(),
        )
    )
    shutil.copy("docs/PHYSICAL_SEWOUT_TEST_PLAN.md", out / "instructions.md")
for item in items:
    d = packs / item["example"]
    item.update(
        actual_dimensions_mm=None,
        hoop_clearance_confirmed=False,
        trim_behavior_observed=None,
        backing=None,
        firmware_version=None,
        fabric=None,
        needle=None,
        thread=None,
        stabilizer=None,
        gaps=None,
        distortion=None,
        legibility=None,
        photos=[],
        registration_error_mm=None,
        thread_breaks=None,
        operator_comments=None,
        photo_consent=None,
    )
    (d / "operator_record.json").write_text(json.dumps(item, indent=2))
    assert not item["experimental"]
shutil.copy("datasets/phase12_3/LUCIDE-LICENSE.txt", packs / "Diamond")
shutil.copy("datasets/phase12_3/LUCIDE-LICENSE.txt", packs / "Cloud")
shutil.copy("datasets/phase12_3/LUCIDE-LICENSE.txt", packs / "BookOpen")
shutil.copy("datasets/phase12_4/LICENSE.txt", packs / "pawn")
shutil.copy("datasets/phase12_4/LICENSE.txt", packs / "rook")
shutil.copy("datasets/phase12_3/LUCIDE-LICENSE.txt", packs / "Flower")
shutil.copy("datasets/phase12_5/LICENSE.txt", packs / "lower-a")
for f in packs.rglob("design.dst"):
    save_hashes = {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in f.parent.iterdir()
        if p.is_file()
    }
    (f.parent / "checksums.json").write_text(json.dumps(save_hashes, indent=2))
manifest.write_text(json.dumps(items, indent=2))
