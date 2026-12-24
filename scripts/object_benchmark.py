"""Run object interpretation on one named case and save everything needed to judge it.

python scripts/object_benchmark.py MANIFEST CASE OUTPUT

Only disclosed development, challenge and reference manifests are accepted. A design
with open decisions is saved exactly as the user would see it. A second revision then
accepts the listed omissions, only to measure what would follow. It is named
`evaluation` and is not an approval by the owner.
"""

import json
import math
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np
import psutil
from benchmark_phase9 import external
from PIL import Image, ImageDraw
from shapely.geometry import shape
from stitchai_engine import column_satin, fidelity, linework
from stitchai_engine.controller import compile_controller
from stitchai_engine.dst_reader import decode
from stitchai_engine.grid_planning import compile_planned
from stitchai_engine.interpret import InterpretConfig
from stitchai_engine.machine_export import Profile
from stitchai_engine.object_conversion import convert, decisions
from stitchai_engine.stai import canonical, parse, verify

ALLOWED = {
    "datasets/object_references/manifest.json",
    "datasets/release_candidates/challenge.json",
    "datasets/dst1321/development.json",
    "datasets/ornaments/manifest.json",
}
PROFILES = ("brother-pr1050x-j5", "melco-summit-j4", "brother-pr1050x-j8")
SCALE = 12


def sha(data):
    from hashlib import sha256

    return sha256(data).hexdigest()


def write(path, value):
    path.write_text(
        json.dumps(value, indent=1, allow_nan=False, default=float) + "\n",
        encoding="utf-8",
        newline="\n",
    )


class Sheet:
    """A drawing surface in millimeters."""

    def __init__(self, graph, scale=SCALE, ground="#f6f3ec"):
        self.s = scale
        self.w = math.ceil((graph.width_mm + 4) * scale)
        self.h = math.ceil((graph.height_mm + 4) * scale)
        self.im = Image.new("RGB", (self.w, self.h), ground)
        self.pen = ImageDraw.Draw(self.im)

    def at(self, p):
        return self.w / 2 + p[0] * self.s, self.h / 2 - p[1] * self.s

    def line(self, points, color, width=1):
        self.pen.line([self.at(p) for p in points], fill=color, width=width)


def moves(doc):
    here = None
    for c in doc["commands"]:
        if c["point"]:
            yield c, here
            here = c["point"]
        else:
            yield c, here


def maps(graph, doc, out):
    """Sewn view, stitch direction, needle density, travel and layer order."""
    sewn, turn, jumps = Sheet(graph), Sheet(graph), Sheet(graph)
    counts = Counter()
    for c, here in moves(doc):
        if c["op"] == "STITCH" and here:
            rgb = tuple(doc["threads"][c["color"]])
            sewn.line([here, c["point"]], tuple(int(0.8 * v) for v in rgb), 5)
            sewn.line([here, c["point"]], rgb, 4)
            dx, dy = c["point"][0] - here[0], c["point"][1] - here[1]
            hue = int((math.degrees(math.atan2(dy, dx)) % 180) / 180 * 255)
            tone = Image.new("HSV", (1, 1), (hue, 190, 200)).convert("RGB")
            turn.line([here, c["point"]], tone.getpixel((0, 0)), 3)
            jumps.line([here, c["point"]], "#c9c4ba", 2)
        elif c["op"] == "JUMP" and here:
            jumps.line([here, c["point"]], "#d1263c", 2)
        elif c["op"] == "TRIM" and here:
            x, y = jumps.at(here)
            jumps.pen.ellipse([x - 5, y - 5, x + 5, y + 5], outline="#1c5fd1", width=2)
        if c["op"] == "STITCH":
            counts[tuple(math.floor(v / 0.5) for v in c["point"])] += 1
    dense = Sheet(graph)
    peak = max(counts.values(), default=1)
    for (x, y), n in counts.items():
        f = min(1, n / 12)
        tone = (int(255 - 40 * f), int(235 * (1 - f)), int(190 * (1 - f)))
        a, b = dense.at((x * 0.5, y * 0.5 + 0.5)), dense.at((x * 0.5 + 0.5, y * 0.5))
        dense.pen.rectangle([*a, *b], fill=tone)
    layers = Sheet(graph)
    depth = graph.depths()
    top = max(depth.values(), default=0) or 1
    byid = {o.id: o for o in graph.objects}
    for key in graph.order():
        o = byid[key]
        if o.review == "excluded":
            continue
        f = depth[key] / top
        tone = (int(60 + 180 * f), int(90 + 60 * f), int(170 - 130 * f))
        if o.polygon is not None:
            layers.pen.polygon(
                [layers.at(p) for p in o.polygon.exterior.coords], fill=tone
            )
            for ring in o.polygon.interiors:
                layers.pen.polygon([layers.at(p) for p in ring.coords], fill="#f6f3ec")
        for s in o.strokes if o.polygon is None else ():
            layers.line(s.points, tone, 4)
    for name, sheet in (
        ("sewn", sewn),
        ("direction_map", turn),
        ("penetration_map", dense),
        ("jump_and_cut_map", jumps),
        ("layer_order", layers),
    ):
        sheet.im.save(out / f"{name}.png")
    return sewn.im, dict(cell_mm=0.5, peak_landings=peak, cells=len(counts))


def rail_sheet(graph, out):
    sheet = Sheet(graph)
    rows = []
    for o in graph.active:
        if o.intent.technique != "satin" or not o.strokes or o.polygon is None:
            continue
        ribbons = [
            column_satin.Ribbon(s.a, s.b, np.array(s.points), np.array(s.widths) / 2)
            for s in o.strokes
        ]
        crossed = 0
        for r in column_satin.rails(ribbons, o.polygon):
            for side, tone in (("left", "#1c5fd1"), ("right", "#d1263c")):
                sheet.line(r[side].tolist(), tone, 2)
            sheet.line(r["center"].tolist(), "#8d8779", 1)
            for a, b in zip(
                r["left"][::6].tolist(), r["right"][::6].tolist(), strict=True
            ):
                sheet.line([a, b], "#cfcabd", 1)
            for side in ("left", "right"):
                step = np.diff(r[side], axis=0)
                along = np.diff(r["center"], axis=0)
                crossed += int(((step * along).sum(axis=1) < -1e-4).sum())
        rows.append(dict(object=o.id, reversed_rail_steps=crossed))
    sheet.im.save(out / "rails.png")
    return rows


def comparison(graph, raw, sewn, audit, out):
    x0, y0, x1, y1 = graph.source["crop_px"]
    with Image.open(raw) as im:
        rgba = im.convert("RGBA")
    base = Image.new("RGBA", rgba.size, "white")
    base.alpha_composite(rgba)
    mm = graph.metrics["mm_per_source_pixel"]
    cx, cy = graph.metrics["center_source_px"]
    # Cut the same field of view that the sewn sheet shows.
    half_w, half_h = sewn.width / 2 / SCALE / mm, sewn.height / 2 / SCALE / mm
    box = tuple(round(v) for v in (cx - half_w, cy - half_h, cx + half_w, cy + half_h))
    view = base.convert("RGB").crop(box).resize(sewn.size, Image.Resampling.LANCZOS)
    marked = sewn.copy()
    pen = ImageDraw.Draw(marked)
    for name, tone in (
        ("missing", "#e0218a"),
        ("wrong_color", "#ff7a00"),
        ("extra", "#1c5fd1"),
        ("lost_marks", "#e00000"),
    ):
        for spot in audit[name]:
            x = sewn.width / 2 + spot["at_mm"][0] * SCALE
            y = sewn.height / 2 - spot["at_mm"][1] * SCALE
            r = 6 + 8 * math.sqrt(spot["area_mm2"])
            pen.ellipse([x - r, y - r, x + r, y + r], outline=tone, width=4)
    sheet = Image.new("RGB", (3 * sewn.width + 40, sewn.height), "#8d8779")
    for i, im in enumerate((view, sewn, marked)):
        sheet.paste(im, (i * (sewn.width + 20), 0))
    sheet.thumbnail((2700, 1400), Image.Resampling.LANCZOS)
    sheet.save(out / "comparison.png")


def travel(doc):
    hops = []
    for c, here in moves(doc):
        if c["op"] == "JUMP" and here:
            hops.append(max(abs(a - b) for a, b in zip(c["point"], here, strict=True)))
    n = Counter(c["op"] for c in doc["commands"])
    return dict(
        stitches=n["STITCH"],
        jumps=n["JUMP"],
        cuts=n["TRIM"],
        color_changes=n["COLOR_CHANGE"],
        longest_move_mm=round(max(hops, default=0), 2),
        jump_travel_mm=round(math.fsum(hops), 1),
    )


def outside(doc, decoded):
    """Decoded stitches whose full segment leaves the permitted shapes.

    Machine points are exact tenths of a millimeter. 1e-6 mm only absorbs binary
    rounding of those decimals and is far below one grid step.
    """
    from shapely import STRtree, linestrings
    from shapely.ops import unary_union

    allowed = unary_union(
        [shape(p["compensated"]).buffer(1e-6) for p in doc["plans"] if p["layers"]]
    )
    here, legs = (0.0, 0.0), []
    for (op, *_), point in zip(decoded["rows"], decoded["points"][1:], strict=True):
        spot = tuple(v / 10 for v in point)
        if op == "STITCH":
            legs.append((here, spot))
        here = spot
    tree = STRtree(list(getattr(allowed, "geoms", [allowed])))
    inside = set(tree.query(linestrings(legs), predicate="covered_by")[0].tolist())
    return len(legs), len(legs) - len(inside)


def export(doc, hoop, out, strict_out):
    rows = {}
    limits = Profile(width=hoop[0], height=hoop[1])
    try:
        data, *_ = compile_planned(doc, limits)
        decoded = decode(data)
        n, off = outside(doc, decoded)
        (strict_out / "design.dst").write_bytes(data)
        rows["strict"] = dict(
            sha256=sha(data),
            bytes=len(data),
            interop=external(data, decoded),
            decoded_stitches=n,
            decoded_outside=off,
        )
    except ValueError as error:
        rows["strict"] = dict(blocked=str(error))
    for key in PROFILES:
        try:
            data, _, _, chart, info = compile_controller(doc, key, limits)
        except ValueError as error:
            rows[key] = dict(blocked=str(error))
            continue
        decoded = decode(data)
        n, off = outside(doc, decoded)
        folder = out / "experimental" / key
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "design.dst").write_bytes(data)
        write(folder / "thread_chart.json", chart)
        rows[key] = dict(
            sha256=sha(data),
            bytes=len(data),
            interop=external(data, decoded),
            decoded_stitches=n,
            decoded_outside=off,
            cuts=len(info["cut_starts"]),
            records=info["records"],
            lowest_coverage=round(min(info["coverage"].values(), default=1), 4),
        )
    return rows


def structure(graph, doc):
    plans = {p["object"]["id"]: p for p in doc["plans"]}
    rows = []
    for o in graph.objects:
        p = plans.get(o.id)
        used = p["object"] if p else {}
        rows.append(
            dict(
                id=o.id,
                kind=o.kind,
                label=o.label,
                color=o.color,
                parent=o.parent,
                wanted=o.intent.technique,
                used=used.get("technique", "none"),
                reason=o.intent.reason,
                alternatives=list(o.intent.alternatives),
                review=o.review,
                status=p["status"] if p else "excluded",
                evidence=o.evidence.basis,
                visible_mm2=round(o.evidence.visible_area_mm2, 3),
                inferred_mm2=round(o.evidence.inferred_area_mm2, 3),
                minimum_design_width_mm=o.minimum_design_width_mm,
                coverage=p["coverage"].get("top", {}).get("area_ratio") if p else None,
                issues=[i["message"] for i in p["issues"]] if p else [],
                attempts=used.get("attempts", []),
            )
        )
    return rows


def run(case, out):
    out.mkdir(parents=True, exist_ok=False)
    raw = Path(case["file"]).read_bytes()
    if sha(raw) != case["sha256"]:
        raise ValueError("the artwork file has changed")
    old = case.get("config", {})
    width = case.get("width_mm") or old["width_mm"]
    hoop = case.get("hoop_mm") or [
        old.get("hoop_width", 100),
        old.get("hoop_height", 100),
    ]
    cfg = InterpretConfig(
        width_mm=width,
        crop=tuple(case["crop"]) if case.get("crop") else None,
        exclude=tuple(map(tuple, case.get("exclude", ()))),
    )
    start = time.perf_counter()
    done = convert(raw, cfg, name=case.get("title", case["id"]))
    seconds = time.perf_counter() - start
    graph, doc = done.graph, done.document
    native = canonical(doc)
    verify(parse(native))
    (out / "design.stai").write_bytes(native)
    write(out / "object_graph.json", graph.to_dict())
    write(out / "source_audit.json", done.audit)
    write(out / "thread_chart.json", dict(doc["threads"]))
    rows = structure(graph, doc)
    write(out / "objects.json", rows)
    sewn, density = maps(graph, doc, out)
    comparison(graph, case["file"], sewn, done.audit, out)
    rails = rail_sheet(graph, out)
    lines = {}
    for o in graph.active:
        if o.kind == "line_drawing" and len(lines) < 6:
            members = [
                linework.Line(s.a, s.b, s.points, max(s.widths)) for s in o.strokes
            ]
            lines[o.id] = linework.compare_techniques(members)
    result = dict(
        id=case["id"],
        title=case.get("title"),
        source=dict(
            file=case["file"],
            sha256=case["sha256"],
            size_px=graph.source["size_px"],
            crop_px=graph.source["crop_px"],
            exclude_px=graph.source["exclude_px"],
            excluded_because=case.get("excluded_because", []),
            color_reading=graph.metrics["color_reading"],
            mm_per_pixel=round(graph.metrics["mm_per_source_pixel"], 4),
        ),
        size_mm=[round(graph.width_mm, 2), round(graph.height_mm, 2)],
        quality=done.quality,
        native_sha256=sha(native),
        reasons=done.reasons,
        decisions=decisions(graph),
        notes=list(graph.notes),
        objects=dict(Counter(o.kind for o in graph.objects)),
        techniques=dict(Counter(r["used"] for r in rows)),
        relations=dict(Counter(f"{r.kind}/{r.evidence}" for r in graph.relations)),
        inferred_mm2=graph.metrics["inferred_area_mm2"],
        too_small=graph.metrics["too_small"],
        needed_width_mm=max(
            (o.minimum_design_width_mm or 0 for o in graph.active), default=0
        ),
        travel=travel(doc),
        density=density,
        audit={k: v for k, v in done.audit.items() if not isinstance(v, list)},
        fidelity=fidelity.measure(raw, graph, doc)[0],
        lost_marks=len(done.audit["lost_marks"]),
        rail_reversals=sum(r["reversed_rail_steps"] for r in rails),
        line_techniques=lines,
        seconds=round(seconds, 2),
        peak_memory_mb=round(
            getattr(psutil.Process().memory_info(), "peak_wset", 0) / 2**20, 1
        ),
        physical="UNVERIFIED",
    )
    if done.quality == "SUPPORTED":
        result["export"] = export(doc, hoop, out, out)
    elif any(o.kind == "mark" for o in graph.active):
        # What would follow if the owner accepted the listed omissions.
        again = convert(
            raw,
            cfg,
            name=case.get("title", case["id"]),
            revisions=[
                dict(parent_sha256=graph.sha256, edits=[dict(op="accept_omissions")])
            ],
        )
        folder = out / "evaluation"
        folder.mkdir()
        (folder / "design.stai").write_bytes(canonical(again.document))
        write(folder / "object_graph.json", again.graph.to_dict())
        result["evaluation"] = dict(
            note="Omissions accepted for measurement only. Not an owner approval.",
            quality=again.quality,
            reasons=again.reasons,
            travel=travel(again.document),
            export=export(again.document, hoop, folder, folder)
            if again.quality == "SUPPORTED"
            else None,
        )
    write(out / "result.json", result)
    return result


def main(manifest, key, out):
    if Path(manifest).as_posix() not in ALLOWED:
        raise SystemExit("only disclosed development manifests are accepted")
    cases = json.loads(Path(manifest).read_text(encoding="utf-8"))
    cases = cases["cases"] if isinstance(cases, dict) else cases
    case = next(c for c in cases if c["id"] == key)
    r = run(case, Path(out) / key)
    a = r["audit"]
    print(
        key,
        r["quality"],
        r["travel"],
        f"missing {a['missing_share']:.2%} extra {a['extra_share']:.2%}",
        f"wrong {a['wrong_color_share'] or 0:.2%} lost {r['lost_marks']}",
        f"{r['seconds']} s {r['peak_memory_mb']} MB",
        r.get("export") or (r.get("evaluation") or {}).get("export"),
        r["reasons"][:3],
    )


if __name__ == "__main__":
    main(*sys.argv[1:4])
