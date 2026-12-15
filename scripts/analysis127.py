"""Attach the evidence for each decision. Read existing cases, never regenerate a locked case."""

import json
import hashlib
from collections import Counter
from PIL import Image
from evaluate121 import save
from evaluate127 import ROOT as root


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
        path = next((root / case).glob("source.*"))
        with Image.open(path) as im:
            pixels = im.convert("RGBA")
            visible = {rgb[:3] for rgb in pixels.get_flattened_data() if rgb[3]}
            pair["source"] = dict(
                sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                size_px=im.size,
                visible_source_colors=len(visible),
            )
        for side, folder in (
            ("before", root / "baseline" / case),
            ("after", root / case),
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
    assert source_count["initial"] == 77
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
    for phase in ("before", "after"):
        p = load(root / (phase + "-profile.json"))
        print(
            phase,
            {
                k: round(sum(v["stages"].get(k, 0) for v in p.values()))
                for k in p["single"]["stages"]
            },
        )
    for split in ("baseline", ""):
        rr = [
            load(f)
            for f in (root / split / "new_development").glob("glyph-*/case.json")
        ]
        print("glyphs", split, len(rr), sum(x["dst"] for x in rr))


if __name__ == "__main__":
    analyze()
