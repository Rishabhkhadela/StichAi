"""Compare immutable development runs and prepare separate digital sample and diagnostic directories."""

import argparse
import shutil
from pathlib import Path

from dst1321 import limits, pl, read, sha, write
from dst1321_metrics import evaluate, summary
from stitchai_engine.grid_planning import constrained
from stitchai_engine.machine_export import Profile


def measure(source, dest, case):
    shutil.copytree(source, dest)
    r = evaluate(dest)
    raw = Path(case["file"]).read_bytes()
    if sha(raw) != case["sha256"] or any(
        r[k] != case[k] for k in ("sha256", "config", "id")
    ):
        raise ValueError("input mismatch")
    (dest / "source.png").write_bytes(raw)
    prepared, _ = pl.preprocess(pl.validate(raw, limits()))
    (dest / "prepared.png").write_bytes(pl.png(prepared.image))
    doc = read(dest / "design.stai")
    x, y, u, v = doc["source_bounds_mm"]
    r.update(
        width_mm=u - x,
        height_mm=v - y,
        colors=len(doc["threads"]),
        search=doc["settings"]["search"],
    )
    if r["native"]:
        r["trims"] = doc["validation"]["command_counts"]["TRIM"]
        r["jump_mm"] = doc["validation"]["jump_mm"]
        if not r["decode"]:
            try:
                constrained(doc, Profile(), diagnostic=True)
                r["diagnostic_grid"] = "feasible, thread controls excluded"
            except ValueError as e:
                r["diagnostic_grid"] = str(e)
    if r["decode"]:
        m = r["decoded"]
        # The integer raw-pixel frame is authoritative for this fixed cohort.
        # Retain floating predicate discrepancies in decoded.json for review.
        if (
            not r["native"]
            or not r["geometry_valid"]
            or not r["holes_preserved"]
            or r["min_iou"] < 0.98
            or any(
                m[k]
                for k in (
                    "hoop",
                    "holes",
                    "invalid",
                    "raw_pixel_outside",
                )
            )
            or any(row["ratio"] < 0.95 for row in m["coverage"])
        ):
            raise ValueError(f"not eligible for samples: {case['id']}")
    write(dest / "measurements.json", r)
    return r


def compare(baseline, final, out):
    manifest = Path("datasets/dst1321/development.json")
    if (
        sha(manifest.read_bytes().replace(b"\r\n", b"\n"))
        != "59cdcd1109c2038724c0418cc45423599ec166c4534711581c4bf076b304edfd"
    ):
        raise ValueError("unexpected development manifest")
    out.mkdir(parents=True, exist_ok=False)
    before, after = [], []
    for case in read(manifest):
        key = case["id"]
        prev = measure(baseline / key, out / "baseline" / key, case)
        group = (
            "samples"
            if read(final / key / "result.json")["machine"] == "EXPORTED"
            else "rejected"
        )
        row = measure(final / key, out / group / key, case)
        if prev.get("decode") and row.get("dst_sha256") != prev["dst_sha256"]:
            raise ValueError(f"legacy DST changed: {key}")
        before.append(prev)
        after.append(row)
        print(
            key,
            row["quality"],
            row["machine"],
            row.get("trims"),
            row.get("diagnostic_grid"),
            [round(c["ratio"], 6) for c in row.get("decoded", {}).get("coverage", [])],
            flush=True,
        )
    write(
        out / "comparison.json",
        {
            "fixed_denominator": 18,
            "unavailable": ["four-color", "version6"],
            "baseline": summary(before),
            "current": summary(after),
            "before": before,
            "after": after,
        },
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "final", "out"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    compare(args.baseline, args.final, args.out)
