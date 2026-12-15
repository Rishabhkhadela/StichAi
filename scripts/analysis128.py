"""Attach the evidence for each decision. Read existing cases, never regenerate a locked case."""

import json
import hashlib
from collections import Counter
from PIL import Image
from evaluate121 import save
from evaluate128 import ROOT as after

root = after.parent


def load(path):
    return json.loads(path.read_bytes())


def analyze():
    pairs = load(root / "rejection_matrix_144.json")
    palettes = {
        r["case"]: r["alternatives"][0] for r in load(root / "segmentation_report.json")
    }
    source_count = Counter()
    for pair in pairs:
        case = pair["case"]
        path = next((after / case).glob("source.*"))
        with Image.open(path) as im:
            pixels = im.convert("RGBA")
            visible = {rgb[:3] for rgb in pixels.get_flattened_data() if rgb[3]}
            pair["source"] = dict(
                sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                size_px=im.size,
                visible_source_colors=len(visible),
            )
        for side, folder in (
            ("before", root / "before" / case),
            ("after", after / case),
        ):
            info = pair[side]
            r = load(folder / "case.json")
            doc = load(folder / "design.stai") if r["native"] else None
            info.update(
                settings=r["config"],
                hidden=r.get("hidden"),
                detail=r.get("detail"),
                native_engine=doc and doc["engine_version"],
                native_hash=doc and doc["sha256"],
                threads=len(doc["threads"]) if doc else None,
                region_count=len(r["regions"]) if doc else None,
                regions_in_review_study=palettes[case]["regions"]
                if case in palettes
                else None,
            )
            if doc:
                info["decisions"] = [
                    dict(
                        reason=f["reason"],
                        status=f.get("status"),
                        features=f["features"],
                        search=f.get("fill_search"),
                        warnings=f.get("issues"),
                    )
                    for f in r["regions"]
                ]
            primary = info["first"]
            fixes = []
            if info["resource"]:
                fixes.append(
                    "Exceeds the 64-region cap. Obtain a cleaner source or review a separately authorized palette. Geometry and hoop remain unknown."
                )
            if info["quality"] in ("REVIEW", "UNSUPPORTED"):
                fixes.append(
                    "Resolve the region issues and validate every source component. Recheck coverage and topology before any export."
                )
            if info["hoop"] is False or primary == "usable hoop exceeded":
                fixes.append(
                    "Current placement cannot fit. Request another hoop or dimensions and revalidate."
                )
            if info["grid"] is False or str(primary).startswith("quantized"):
                fixes.append(
                    "Replan terminal or row positions within source guards. No exemption for near-hole points. Check all transfers again."
                )
            if info["cuts"]:
                fixes.append(
                    "This stream needs thread detachment. Seek a different fully validated order. A jump cannot certify a cut."
                )
            info["remedies"] = fixes
            info["scope"] = (
                "Eligibility refers to the chosen route and fixed settings. Null values are unmeasured. No proof against all possible routes."
            )
            assert info["eligible"] or fixes
        if not pair["before"]["eligible"]:
            source_count["initial"] += 1
            source_count["resolved" if pair["after"]["eligible"] else "remaining"] += 1
    assert source_count["initial"] == 67
    save(root / "rejection_matrix_144.json", pairs)
    trim = load(root / "trim_feasibility_certificates.json")
    for side in ["before", "after"]:
        transfers = [x for row in trim[side] for x in row["transfers"]]
        trim[side + "_statistics"] = dict(
            total=len(transfers),
            cross_color=sum(x["thread"][0] != x["thread"][1] for x in transfers),
            same_color=sum(x["thread"][0] == x["thread"][1] for x in transfers),
            exposed=sum(x["exposed"] for x in transfers),
            overlapping_reasons=Counter(
                reason for x in transfers for reason in x["reasons"]
            ),
        )
    save(root / "trim_feasibility_certificates.json", trim)
    print(source_count, trim["before_statistics"], trim["after_statistics"])


O = root


def combine():
    read = lambda f: json.loads((O / f).read_bytes())
    old = read("before/matrix.json")
    new = read("after/matrix.json")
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
            before=read("before/cuts.json"),
            after=read("after/cuts.json"),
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
        dict(observed=letters, locked=read("after/new_locked_evaluation.json")),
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
            k: read("after/" + k + ".json")["summary"]["counts"]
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
    combine()
    analyze()
