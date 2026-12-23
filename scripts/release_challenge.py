"""Supplementary field-style drawings only. No held-out manifest argument."""

import subprocess
import sys
from pathlib import Path
from time import monotonic

from dst1321 import read, sha, write
from dst1321_metrics import evaluate
from qualify_controllers import PROFILES, Profile, check, compile_planned, prepare
from stitchai_engine.stai import verify

MANIFEST = Path("datasets/release_candidates/challenge.json")
DIGEST = "5ae8d9e2c861539f3c2cc3292e4b5944bad72e1d5e9be056d8aca46e9e05bd2a"


def frozen():
    if sha(MANIFEST.read_bytes().replace(b"\r\n", b"\n")) != DIGEST:
        raise ValueError("challenge has changed")
    cases = read(MANIFEST)
    for r in cases:
        if sha(Path(r["file"]).read_bytes()) != r["sha256"]:
            raise ValueError("challenge artwork has changed")
    return cases


def score(folder):
    r = evaluate(folder)
    row = {
        k: r.get(k)
        for k in (
            "id",
            "category",
            "sha256",
            "quality",
            "machine",
            "native",
            "reason",
            "min_iou",
            "holes_preserved",
            "stitches",
            "duration_s",
        )
    }
    row["profiles"] = {}
    if not r["native"]:
        return row
    d = verify(read(folder / "design.stai"))
    if r["machine"] == "EXPORTED":
        data, _, steps, *_ = compile_planned(d, Profile())
        if data != (folder / "design.dst").read_bytes():
            raise ValueError("changed export")
        row["strict"] = check(data, d, steps, folder, Profile())[0]
        row["strict"]["coverage"] = r["decoded"]["coverage"]
    for key in PROFILES:
        try:
            doc, _, (data, _, steps, _, info) = prepare(
                d, key, Profile(), allow_replan=True
            )
        except ValueError as ex:
            row["profiles"][key] = {"blocked": str(ex)}
        else:
            checked = check(data, doc, steps, folder, Profile())[0]
            row["profiles"][key] = dict(
                checked, coverage=info["coverage"], cuts=info["cut_starts"]
            )
    return row


def run(out):
    cases = frozen()
    out.mkdir(parents=True, exist_ok=False)
    rows = []
    for case in cases:
        key = case["id"]
        start = monotonic()
        try:
            subprocess.run(
                [
                    sys.executable,
                    "scripts/dst1321.py",
                    str(MANIFEST),
                    key,
                    str(out),
                    "--recovery",
                ],
                timeout=180,
                check=True,
            )
            row = score(out / key)
        except (subprocess.SubprocessError, ValueError, AssertionError, OSError) as exc:
            row = {
                "id": key,
                "category": case["category"],
                "failure": type(exc).__name__,
                "reason": str(exc)[:240],
            }
        row["wall_s"] = monotonic() - start
        rows.append(row)
        write(
            out / "challenge-results.json",
            {
                "manifest": DIGEST,
                "planned": len(cases),
                "complete": len(rows) == len(cases),
                "cases": rows,
            },
        )


if __name__ == "__main__":
    run(Path(sys.argv[1]))
