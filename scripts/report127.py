"""Evaluate independent blockers without authorizing experimental outputs."""

import json
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path

from evaluate121 import save
from stitchai_engine.dst_reader import decode
from stitchai_engine.feasibility import inspect_plan
from stitchai_engine.machine_export import Profile
from stitchai_engine.stai import parse, verify

O = Path("outputs/phase12.7")


def analyze(root, dest):
    rows = []
    proofs = []
    for f in sorted(root.glob("*_evaluation_results.json")):
        for r in json.loads(f.read_bytes())["cases"]:
            key = r["split"] + "/" + r["id"]
            folder = root / key
            assert (folder / "design.dst").exists() == r["dst"]
            cfg = (
                json.loads((folder / "machine_profile.json").read_bytes())["limits"]
                if r["native"]
                else None
            )
            proof = []
            extra = dict(
                blockers=[r["reason"]],
                cuts=None,
                color_changes=None,
                grid=None,
                hoop=None,
            )
            if r["native"]:
                doc = verify(parse((folder / "design.stai").read_bytes()))
                extra, proof = inspect_plan(doc, Profile(**cfg))
                assert len(proof) == len(r["trim_commands"])
                if r["dst"]:
                    binary = (folder / "design.dst").read_bytes()
                    assert decode(binary)["rows"][-1][0] == "END"
                    # A decoded ordinary grid is a constructive witness even
                    # when exhaustive exploration reached a state limit.
                    extra.update(
                        grid=True, blockers=[], grid_witness="decoded strict file"
                    )
                    extra.update(
                        dst_sha256=sha256(binary).hexdigest(),
                        hole_hits=r["decoded_hole_hits"],
                        outside_mm=r["decoded_outside_mm"],
                        max_error_mm=r["max_grid_error_mm"],
                    )
                if r["reason"] and r["reason"] not in extra["blockers"]:
                    extra["blockers"].append(r["reason"])
            proofs.append(dict(case=key, transfers=proof))
            metrics = [
                dict(
                    region=a["region"],
                    strategy=a["strategy"],
                    modeled_ratio=a.get("coverage"),
                    residual_mm2=a.get("residual"),
                    source_error=a.get("simplification"),
                    holes=a["features"]["holes"],
                    branches=a["features"]["branches"],
                    selection=a.get("row_trial"),
                    mixed=a.get("mixed_trial"),
                )
                for a in r.get("regions", [])
            ]
            rows.append(
                dict(
                    case=key,
                    first=r["reason"],
                    eligible=r["dst"],
                    ingested=r["ingested"],
                    quality=r["quality"],
                    verified_native=r["native"],
                    resource=r["reason"] == "RESOURCE_LIMIT_EXCEEDED",
                    profile=cfg,
                    requested_profile="generic strict DST",
                    region_limit=64,
                    analysis_stage=r.get("stage", "completed"),
                    regions=metrics,
                    stitches=r.get("stitches"),
                    ms=r["elapsed_ms"],
                    rss_bytes=r["sampled_process_peak_bytes"],
                    **extra,
                )
            )
    assert len(rows) == 144
    save(dest / "matrix.json", rows)
    save(dest / "cuts.json", proofs)


def combine():
    read = lambda f: json.loads((O / f).read_bytes())
    old = read("baseline/matrix.json")
    new = read("matrix.json")
    pairs = []
    for a, b in zip(old, new, strict=True):
        assert a["case"] == b["case"]
        if a["eligible"]:
            assert a["dst_sha256"] == b["dst_sha256"]
        assert not b["eligible"] or not (
            b["hole_hits"] or b["outside_mm"] > 1e-8 or b["cuts"]
        )
        pairs.append(dict(case=b["case"], before=a, after=b))
    save(O / "rejection_matrix_144.json", pairs)
    save(
        O / "trim_feasibility_certificates.json",
        dict(
            before=read("baseline/cuts.json"),
            after=read("cuts.json"),
            scope="Explicit stream transfers. Remaining cuts are necessary on the recorded route. No assertion of global impossibility.",
        ),
    )
    keys = [
        "case",
        "cuts",
        "color_changes",
        "connectors",
        "travel_mm",
        "first",
        "eligible",
        "grid",
        "hoop",
        "grid_detail",
        "stitches",
    ]
    simple = [
        {k: {x: p[k].get(x) for x in keys} for k in ("before", "after")} for p in pairs
    ]
    save(O / "sequencing_benchmark.json", simple)
    save(
        O / "machine_grid_feasibility.json",
        dict(
            method="Constrained lattice graph with all thread control boundaries retained for analysis. Grid-only reachability does not certify machine export. Null when no plan, outside hoop or over budget.",
            rows=simple,
        ),
    )
    save(
        O / "contour_traversal_report.json",
        [
            p
            for p in pairs
            if any(m["holes"] or m["branches"] for m in p["after"]["regions"])
        ],
    )
    save(
        O / "mixed_strategy_report.json",
        [
            p
            for p in pairs
            if any(m["mixed"] for a in ("before", "after") for m in p[a]["regions"])
        ],
    )
    letters = [p for p in pairs if "/glyph-" in p["case"]]
    save(
        O / "curved_lettering_report.json",
        dict(observed=letters, locked=read("new_locked_evaluation.json")),
    )

    def stats(rows):
        return dict(
            total=len(rows),
            ingested=sum(x["ingested"] for x in rows),
            native=sum(x["verified_native"] for x in rows),
            quality=dict(Counter(str(x["quality"]) for x in rows)),
            strict=sum(x["eligible"] for x in rows),
            first=dict(Counter(str(x["first"]) for x in rows)),
            cuts=sum(x["cuts"] or 0 for x in rows),
            grid_infeasible=sum(x["grid"] == False for x in rows),
            grid_and_cut=sum(bool(x["cuts"]) and x["grid"] == False for x in rows),
            duration_s=round(sum(x["ms"] for x in rows) / 1000, 2),
            peak_process_mb=max(x["rss_bytes"] for x in rows) / 1e6,
            decoded_hole_hits=sum(x.get("hole_hits", 0) for x in rows),
            overflow_mm=sum(x.get("outside_mm", 0) for x in rows),
            max_error_mm=max(x.get("max_error_mm", 0) for x in rows),
        )

    summary = dict(
        before=stats(old),
        after=stats(new),
        preserved_bytes=sum(x["eligible"] for x in old),
        gains=[
            p["case"]
            for p in pairs
            if p["after"]["eligible"] and not p["before"]["eligible"]
        ],
        cohorts={
            k: read(k + ".json")["summary"]["counts"]
            for k in [
                "regression_evaluation_results",
                "development_evaluation_results",
                "former_locked_evaluation_results",
                "new_development_evaluation_results",
                "independent_evaluation_results",
                "independent_evaluation",
                "new_locked_evaluation",
            ]
        },
    )
    save(O / "benchmark_summary.json", summary)
    save(O / "conversion_before_after.json", dict(summary=summary, comparison=simple))
    print(summary)


if __name__ == "__main__":
    if sys.argv[1:] == ["combine"]:
        combine()
    else:
        folder = O / sys.argv[1] if sys.argv[1:] else O
        analyze(folder, folder)
