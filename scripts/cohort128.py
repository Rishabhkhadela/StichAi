"""Attach all independently measurable blockers to every held-out result."""

from collections import Counter
import json, hashlib
from pathlib import Path
from evaluate128 import ROOT, LOCK, cohort
from stitchai_engine.feasibility import inspect_plan
from stitchai_engine.machine_export import Profile
from stitchai_engine.stai import parse, verify
from evaluate121 import save


def read(p):
    return json.loads(p.read_bytes())


def report():
    rows = cohort()
    previous = {
        hashlib.sha256(p.read_bytes()).hexdigest()
        for p in (ROOT.parent / "before").glob("*/*/source.*")
    }
    assert not previous.intersection(r["sha256"] for r in rows)
    assert len({r["sha256"] for r in rows}) == len(rows)
    summary = read(ROOT / "fresh_locked.json")
    outcomes = []
    for r in rows:
        d = ROOT / "fresh" / r["id"]
        row = read(d / "case.json")
        extra = dict(blockers=[row["reason"]], grid=None, cuts=None)
        if row["native"]:
            doc = verify(parse((d / "design.stai").read_bytes()))
            extra, _ = inspect_plan(
                doc, Profile(**read(d / "machine_profile.json")["limits"])
            )
        reason = row["reason"]
        blockers = [k for k in extra["blockers"] if k and k != reason]
        outcomes.append(
            dict(
                id=row["id"],
                source=r["sha256"],
                quality=row["quality"],
                native=row["native"],
                strict=row["dst"],
                first=reason,
                secondary=blockers,
                feasibility=extra,
                elapsed_ms=row["elapsed_ms"],
                rss_bytes=row["sampled_process_peak_bytes"],
                source_fidelity=[
                    dict(
                        geometry=q["simplification"],
                        issues=q["issues"],
                        modeled_area=q.get("coverage"),
                    )
                    for q in row.get("regions", [])
                ],
                physical="PENDING",
                expert_reference=None,
            )
        )
    observed = {}
    for folder in [ROOT.parent / "before", ROOT]:
        result = {}
        for path in folder.glob("*/*/case.json"):
            x = read(path)
            if x["split"] == "fresh":
                continue
            k = x["split"]
            v = result.setdefault(k, Counter())
            v.update(
                total=1,
                native=int(x["native"]),
                strict=int(x["dst"]),
                supported=int(x["quality"] == "SUPPORTED"),
            )
        assert sum(x["total"] for x in result.values()) == 216
        observed[folder.name] = result
    save(
        ROOT.parent / "independent_evaluation.json",
        dict(
            lock=LOCK,
            scope="Original synthetic polygon marks. No prior source reused. Related emblem motifs can still occur. No customer accuracy estimate.",
            observed=observed,
            summary=summary["summary"],
            rows=outcomes,
        ),
    )
    save(
        ROOT.parent / "real_artwork_dataset_manifest.json",
        dict(
            authorized_customer_records=[],
            expert_references=[],
            physical_records=[],
            training_enabled=False,
            protocol="docs/REAL_ARTWORK_DATASET.md",
            synthetic_controls=rows,
        ),
    )


if __name__ == "__main__":
    report()
