"""Replay the disclosed seven, keeping digital experiments separate from strict files."""

import subprocess
import sys
from pathlib import Path
from time import monotonic

from dst1321 import read, write
from dst1321_metrics import evaluate, movement_plate
from qualify_controllers import (
    PROFILES,
    Profile,
    check,
    prepare,
    save,
    verification_scope,
    verify,
    compile_planned,
)
from release_challenge import DIGEST, MANIFEST, frozen


def inspect(case, folder, out):
    r = evaluate(folder)
    if any(case[key] != r[key] for key in ("id", "sha256", "config")):
        raise ValueError("case mismatch")
    row = {
        k: r.get(k)
        for k in (
            "id",
            "sha256",
            "quality",
            "native",
            "machine",
            "reason",
            "stitches",
            "min_iou",
            "holes_preserved",
            "boundary_px",
            "duration_s",
        )
    }
    row["profiles"] = {}
    if not r["technical"]:
        return row
    doc = verify(read(folder / "design.stai"))
    row["regions"] = len(doc["plans"])
    row["validation"] = doc["validation"].get("errors")
    row["pigment"] = read(folder / "preprocessing.json").get("pigment")
    if not r["native"] or doc["status"] != "supported":
        return row
    if not r["geometry_valid"] or not r["holes_preserved"]:
        raise ValueError("invalid reconstruction")
    row["cuts"] = doc["validation"]["command_counts"]["TRIM"]
    row["jump_mm"] = doc["validation"]["jump_mm"]
    cfg = r["config"]
    limits = Profile(width=cfg["hoop_width"], height=cfg["hoop_height"])
    if r["machine"] == "EXPORTED":
        data, _, steps, *_ = compile_planned(doc, limits)
        if data != (folder / "design.dst").read_bytes():
            raise ValueError("strict export mismatch")
        row["strict"] = check(data, doc, steps, folder, limits)[0]
    for key in PROFILES:
        try:
            candidate = prepare(doc, key, limits, allow_replan=True)
        except ValueError as exc:
            row["profiles"][key] = {"blocked": str(exc)}
            continue
        test, changes, (data, actual, steps, _, info) = candidate
        result, transfers = check(data, test, steps, folder, limits)
        result.update(
            cuts=len(info["cut_starts"]),
            coverage=info["coverage"],
            jump_mm=info["jump_mm"],
            changes=len(changes),
        )
        path = out / key / case["id"]
        save(path, doc, key, limits, candidate)
        write(path / "independent_check.json", result)
        write(path / "transfers.json", transfers)
        movement_plate(path, test, actual, steps, 0.4)
        (path / "source.png").write_bytes(Path(case["file"]).read_bytes())
        row["profiles"][key] = result
    return row


def run(out):
    out.mkdir(exist_ok=False, parents=True)
    cases = frozen()
    rows = []
    for case in cases:
        start = monotonic()
        subprocess.run(
            [
                sys.executable,
                "scripts/dst1321.py",
                str(MANIFEST),
                case["id"],
                str(out),
                "--recovery",
            ],
            check=True,
            timeout=180,
        )
        with verification_scope():
            row = inspect(case, out / case["id"], out)
        row["total_seconds"] = monotonic() - start
        rows.append(row)
        write(
            out / "adaptive.json",
            dict(
                manifest=DIGEST,
                development=True,
                complete=len(rows) == len(cases),
                cases=rows,
            ),
        )


if __name__ == "__main__":
    run(Path(sys.argv[1]))
