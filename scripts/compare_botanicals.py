"""Private, local-only diagnostic of two fixed image hashes. No approvals or exports written."""

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


def measure(data, recovery, dest):
    from standalone import Design, limits, process
    from stitchai_engine.stai import parse, verify

    report, files = process(data, Design(width_mm=90), limits(), recovery=recovery)
    doc = verify(parse(files["design.stai"]))
    dest.mkdir()
    for key in ("design.stai", "validation.json", "technical.png", "vectors.json"):
        (dest / key).write_bytes(files[key])
    regions = {
        p["region"]: {k: p[k] for k in ("strategy", "status", "issues", "coverage")}
        for p in doc["plans"]
    }
    return dict(
        quality=report["quality"],
        machine=report["machine"],
        reason=report["reason"],
        counts=Counter(p["status"] for p in regions.values()),
        regions=regions,
    )


def compare(bundle, output):
    sys.path.insert(0, str(ROOT / "scripts"))
    import local  # noqa: F401  # Set up the same isolated engine paths as Studio.
    from collect_botanicals import APPROVED

    images = {}
    with ZipFile(bundle) as source:
        for digest, key in APPROVED.items():
            if source.getinfo(key).file_size > 8 * 1024 * 1024:
                raise ValueError("oversize image")
            data = source.read(key)
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError("wrong image bytes")
            images[key] = data
    output.mkdir(parents=True, exist_ok=False)
    for key, data in images.items():
        folder = output / Path(key).stem
        folder.mkdir()
        print("Checking", key, flush=True)
        a = measure(data, False, folder / "legacy")
        b = measure(data, True, folder / "recovery")
        if a["regions"].keys() != b["regions"].keys():
            raise ValueError("region identity mismatch")
        before = a.pop("regions")
        after = b.pop("regions")
        rows = [dict(id=k, before=before[k], after=after[k]) for k in before]
        report = dict(
            source_sha256=hashlib.sha256(data).hexdigest(),
            width_mm=90,
            legacy=a,
            recovery=b,
            regions=rows,
        )
        (folder / "comparison.json").write_text(
            json.dumps(report, indent=2, allow_nan=False), encoding="utf-8"
        )
        print(key, a["counts"], b["counts"], b["machine"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    compare(args.bundle, args.output)
