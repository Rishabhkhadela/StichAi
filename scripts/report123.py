"""Audit existing results. Never rerun or rewrite locked artwork in this report."""

import hashlib
import json
import math
from pathlib import Path

from shapely.geometry import LineString, Polygon, shape
from stitchai_engine.decomposition import cuts
from stitchai_engine.dst_reader import decode
from stitchai_engine.grid_planning import compile_planned, search
from stitchai_engine.machine_export import Profile, compile_export, grid
from stitchai_engine.stai import parse, verify

out = Path("outputs/phase12.3")
old = out / "baseline" / "eval"


def save(name, records):
    (out / (name + ".json")).write_text(
        json.dumps(records, indent=2, allow_nan=False) + "\n"
    )


def summary(root, split):
    d = json.loads((root / (split + "_evaluation_results.json")).read_bytes())
    rows = d["cases"]
    return dict(
        d["summary"],
        elapsed_s=sum(x["elapsed_ms"] for x in rows) / 1000,
        peak_process_bytes=max(x["sampled_process_peak_bytes"] for x in rows),
        decoded_outside_mm=sum(
            x.get("decoded_outside_mm", 0) for x in rows if x["dst"]
        ),
        decoded_hole_hits=sum(x.get("decoded_hole_hits", 0) for x in rows if x["dst"]),
    ), rows


def conventional(doc, cfg):
    try:
        compile_export(doc, cfg)
    except ValueError as exc:
        result = dict(reason=str(exc), segment_mm=getattr(exc, "points", None))
        if result["segment_mm"]:
            last = (0, 0)
            for c in doc["commands"]:
                if c["point"] is None:
                    continue
                q = tuple(grid(v) / 10 for v in c["point"])
                if [last, q] == list(map(tuple, result["segment_mm"])):
                    result.update(
                        command=c["id"],
                        region=c["region"],
                        path=c["path"],
                        source_end=c["point"],
                    )
                    break
                last = q
        if "quantized" in str(exc):
            try:
                result["search_length"] = len(search(doc, cfg))
            except ValueError as why:
                result["search_failure"] = str(why)
        return result
    return None


def routing(doc):
    stream = doc["commands"]
    records = cuts(doc)
    guards = {p["region"]: shape(p["original"]) for p in doc["plans"]}
    for item in records:
        i = item["index"]
        before = stream[i]
        following = next((cmd for cmd in stream[i + 1 :] if cmd["point"]), None)
        if following is None:
            continue
        a, b = item["at"], following["point"]
        g = guards[before["region"]]
        segment = LineString([a, b])
        holes = [
            Polygon(hole)
            for part in getattr(g, "geoms", [g])
            for hole in part.interiors
        ]
        item.update(
            target=b,
            distance_mm=math.dist(a, b),
            source_region=before["region"],
            to_region=following["region"],
            crosses_hole=any(segment.relate_pattern(h, "T********") for h in holes),
            same_region=before["region"] == following["region"],
            inside=g.buffer(1e-8).covers(segment),
            hidden_allowed=doc["settings"].get("hidden", False),
            source_path=before["path"],
        )
    validation = doc["validation"]
    return dict(
        trims=len(records),
        decisions=records,
        colors=validation.get("command_counts", {}).get("COLOR_CHANGE"),
        jump_mm=validation.get("jump_mm"),
        score=validation.get("objective"),
        hidden_mm=sum(
            math.dist(stream[i - 1]["point"], cmd["point"])
            for i, cmd in enumerate(stream)
            if cmd["tag"] == "hidden"
        ),
        stitches=validation.get("command_counts", {}).get("STITCH"),
    )


def evidence(folder, r):
    src = next(folder.glob("source.*"))
    row = dict(
        sha256=hashlib.sha256(src.read_bytes()).hexdigest(),
        config=r["config"],
        native=r["native"],
        status=r["quality"],
        strict=r["dst"],
        error=r["reason"],
        resource=r.get("detail"),
        stage=r.get("stage"),
        regions=r.get("regions", []),
        modeled_holes=r.get("modeled_holes"),
        coverage=r.get("coverage"),
        processing_ms=r["elapsed_ms"],
        peak_bytes=r["sampled_process_peak_bytes"],
        preprocessing=r.get("preprocessing"),
    )
    if not r["dst"]:
        assert not (folder / "design.dst").exists()
    if not r["native"]:
        return row
    doc = verify(parse((folder / "design.stai").read_bytes()))
    cfg = Profile(
        width=r["config"].get("hoop_width", 100),
        height=r["config"].get("hoop_height", 100),
    )
    row.update(
        native_hash=doc["sha256"],
        route=routing(doc),
        palette=doc["threads"],
        grid=conventional(doc, cfg) if r["quality"] == "SUPPORTED" else None,
    )
    if r["dst"]:
        blob = (folder / "design.dst").read_bytes()
        data, decoded, steps, *_ = compile_planned(doc, cfg)
        assert (
            blob == data
            and decode(blob) == decoded
            and r["quality"] == "SUPPORTED"
            and not r["decoded_hole_hits"]
            and r["decoded_outside_mm"] <= 1e-8
        )
        row.update(
            dst_hash=hashlib.sha256(blob).hexdigest(),
            decoded_outside_mm=r["decoded_outside_mm"],
            decoded_hole_hits=r["decoded_hole_hits"],
            max_error=r["max_grid_error_mm"],
            adjusted=sum(bool(q.get("adjusted")) for q in steps),
        )
    return row


def reason(r):
    if r["strict"]:
        return "strict", "Eligible, preserve independent replay."
    why = r["error"] or ""
    if "RESOURCE" in why:
        return (
            "region limit",
            "Review a user-selected palette. Retain small details and the original limit.",
        )
    if "hoop" in why:
        return (
            "machine travel",
            "Use a verified larger hoop or create a resized version.",
        )
    if "trim" in why:
        return (
            "required cut",
            "Check alternative legal path entries. No generic DST trim convention.",
        )
    if "quant" in why:
        if r["route"]["trims"]:
            return (
                "grid and cuts",
                "Regenerate boundary stations. Necessary trims still block generic DST.",
            )
        return (
            "grid",
            "Check neighboring guard-contained stations and complete movement lengths.",
        )
    if any((q.get("tip") or {}).get("below_minimum_mm2") for q in r["regions"]):
        return "subminimum terminal", "Preserve tip and require digitizer review."
    if r["status"] == "REVIEW":
        return "review", "Inspect per-region coverage, corridors and validation issues."
    if any(q["features"].get("holes") for q in r["regions"]):
        return (
            "counter or compound",
            "Preserve counters. Check width and partition eligibility.",
        )
    return (
        "unsupported geometry",
        "Inspect skeleton degree, cap continuity and component widths before alternative fill.",
    )


def overlay(dest, row):
    if not row["native"]:
        return
    d = parse((dest / "design.stai").read_bytes())
    xmin, ymin, xmax, ymax = d["source_bounds_mm"]
    graph = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{xmin - 1} {-ymax - 1} {xmax - xmin + 2} {ymax - ymin + 2}" width="1280"><title>Source, numbered regions, partitions, protected holes, skeleton and cuts in mm</title><g transform="scale(1,-1)">'
    ]

    def points(pts):
        return " ".join(f"{a:.5f},{b:.5f}" for a, b in pts)

    for i, (p, f) in enumerate(zip(d["plans"], row["regions"], strict=True)):
        g = shape(p["original"])
        for geom in getattr(g, "geoms", [g]):
            graph.append(
                f'<polygon points="{points(geom.exterior.coords)}" fill="#dce5ea" stroke="#27404f" stroke-width=".045"/>'
            )
            for h in geom.interiors:
                graph.append(
                    f'<polygon points="{points(h.coords)}" fill="white" stroke="#ae116c" stroke-width=".055"/>'
                )
        for j, cell in enumerate((f.get("partition") or {}).get("cells", [])):
            color = ["#028b78", "#cf7b20", "#4569bd"][j % 3]
            graph.append(
                f'<polygon points="{points(cell["exterior"])}" fill="{color}" fill-opacity=".23" stroke="{color}" stroke-width=".027"/>'
            )
        if f.get("skeleton"):
            s = f["skeleton"]
            for a, b in s["edges"]:
                graph.append(
                    f'<polyline points="{points([s["nodes"][a], s["nodes"][b]])}" stroke="#612bba" stroke-width=".064"/>'
                )
        pt = g.representative_point()
        graph.append(
            f'<text transform="scale(1,-1)" x="{pt.x}" y="{-pt.y}" font-size=".7" fill="#112948">R{i + 1}</text>'
        )
    for trim in row["route"]["decisions"]:
        x, y = trim["at"]
        graph.append(f'<circle cx="{x}" cy="{y}" r=".16" fill="#d71937"/>')
    graph.append("</g></svg>")
    (dest / "decomposition.svg").write_text("".join(graph))


splits = ["regression", "development", "former_locked", "new_development", "locked"]
stats = {}
before_stats = {}
rootcause = {}
all_rows = {}
compare = {}
grid_cases = {}
cuts_cases = {}
seq = {}
for i, split in enumerate(splits):
    stats[split], cases = summary(out, split)
    if i < 3:
        prior = "locked" if i == 2 else split
        before_stats[split], previous = summary(old, prior)
        assert [x["id"] for x in previous] == [x["id"] for x in cases]
    for index, r in enumerate(cases):
        key = r["id"]
        dest = out / r["split"] / key
        new = evidence(dest, r)
        overlay(dest, new)
        new["category"], new["next_step"] = reason(new)
        all_rows[key] = new
        if i >= 3:
            continue
        oldrow = evidence(old / prior / key, previous[index])
        assert (
            oldrow["sha256"] == new["sha256"]
            and oldrow["config"] == new["config"]
            and (not oldrow["strict"] or new["strict"])
        )
        oldrow["category"], oldrow["next_step"] = reason(oldrow)
        rootcause[key] = dict(
            split=split,
            baseline=oldrow,
            current=new,
            remediated=not oldrow["strict"] and new["strict"],
        )
        compare[key] = dict(
            split=split,
            before=oldrow["category"],
            after=new["category"],
            strict_before=oldrow["strict"],
            strict_after=new["strict"],
            candidate=new["error"],
        )
        seq[key] = dict(before=oldrow.get("route"), after=new.get("route"))
        if "trim" in str(oldrow["error"]):
            cuts_cases[key] = seq[key]
        if "quant" in str(oldrow["error"]):
            grid_cases[key] = dict(
                before=oldrow.get("grid"),
                after=new.get("grid"),
                adjusted=new.get("adjusted"),
                remaining_trims=new.get("route", {}).get("trims"),
                strict=new["strict"],
            )
assert (
    len(cuts_cases) == 15
    and len(grid_cases) == 16
    and len(rootcause) == 84
    and len(all_rows) == 144
)
save(
    "benchmark_summary",
    dict(
        baseline=before_stats,
        current=stats,
        retained=sum(r["strict_before"] for r in compare.values()),
        all84=sum(r["strict_after"] for r in compare.values()),
        gains=[k for k, v in rootcause.items() if v["remediated"]],
        experimental_included=False,
    ),
)
save("root_cause_analysis_84", rootcause)
save("conversion_before_after", compare)
save("required_trim_report", cuts_cases)
save("multicolor_sequencing_report", seq)
save("protected_hole_routing_report", {k: v for k, v in seq.items() if "hole" in k})
save("machine_grid_optimization", grid_cases)
for key, name in [
    ("partition", "geometry_decomposition_report"),
    ("skeleton", "skeleton_graph_report"),
    ("tip", "pointed_cap_report"),
    ("candidates", "candidate_search_report"),
]:
    save(
        name,
        {
            n: [
                dict(region=q["region"], record=q[key])
                for q in v["regions"]
                if q.get(key)
            ]
            for n, v in all_rows.items()
            if any(q.get(key) for q in v["regions"])
        },
    )
save(
    "lettering_benchmark",
    {k: v for k, v in all_rows.items() if k.startswith("glyph") or "lettering" in k},
)
save(
    "closed_outline_report",
    {
        k: v
        for k, v in all_rows.items()
        if v["modeled_holes"] or k in ("Bike", "Camera", "Mountain")
    },
)
print("Verified all 144, baseline 84, trim", len(cuts_cases), "grid", len(grid_cases))
