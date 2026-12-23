"""Build and compare the three design modes of one disclosed picture.

    design_modes.py build MANIFEST CASE base|enlarged OUT [WIDTH_MM]
    design_modes.py sheet CASE OUT

``base`` builds the fidelity and the optimized candidate. ``enlarged`` runs apart, so
that its time and memory stay separate. ``sheet`` joins the results of one case.

Every candidate is a suggestion. The original artwork and its result stay unchanged,
and a DST made from proposed changes is written to an ``experimental`` folder only.
"""

import json
import sys
import time
from pathlib import Path

import psutil
from object_benchmark import ALLOWED, SCALE, export, maps, sha, write
from PIL import Image, ImageDraw
from stitchai_engine import design_modes as modes
from stitchai_engine.interpret import InterpretConfig, interpret
from stitchai_engine.object_conversion import differences, hold_for_review
from stitchai_engine.object_digitizer import digitize
from stitchai_engine.object_graph import apply_edits
from stitchai_engine.source_audit import audit
from stitchai_engine.stai import canonical, parse, verify

TONES = dict(
    engine_limit="#e00000",
    picture_limit="#8a2be2",
    thread_limit="#ff7a00",
    other_family="#0a8f3c",
    needs_choice="#1c5fd1",
)


def case_of(manifest, key):
    if Path(manifest).as_posix() not in ALLOWED:
        raise SystemExit("only disclosed development manifests are accepted")
    cases = json.loads(Path(manifest).read_text(encoding="utf-8"))
    cases = cases["cases"] if isinstance(cases, dict) else cases
    case = next(c for c in cases if c["id"] == key)
    raw = Path(case["file"]).read_bytes()
    if sha(raw) != case["sha256"]:
        raise ValueError("the artwork file has changed")
    return case, raw


def memory():
    return round(getattr(psutil.Process().memory_info(), "peak_wset", 0) / 2**20, 1)


def overlay(sewn, limits, out):
    """Every detail that cannot be sewn as drawn, circled by its cause."""
    marked = sewn.copy()
    pen = ImageDraw.Draw(marked)
    for row in limits["features"]:
        x = sewn.width / 2 + row["at_mm"][0] * SCALE
        y = sewn.height / 2 - row["at_mm"][1] * SCALE
        r = 7 + SCALE * max(row["size_mm"][1], 0.4)
        pen.ellipse([x - r, y - r, x + r, y + r], outline=TONES[row["cause"]], width=4)
    marked.save(out / "unsupported_details.png")


def save(c, raw, hoop, out, seconds):
    out.mkdir(parents=True)
    doc = c.document
    native = canonical(doc)
    verify(parse(native))
    (out / "design.stai").write_bytes(native)
    write(out / "object_graph.json", c.graph.to_dict())
    write(out / "size_limits.json", c.limits)
    write(out / "source_audit.json", c.audit)
    write(out / "thread_chart.json", dict(doc["threads"]))
    write(out / "proposals.json", c.proposals)
    sewn, _ = maps(c.graph, doc, out)
    overlay(sewn, c.limits, out)
    rows = None
    changed = c.mode == "optimized" and c.graph.revision > 1
    if doc["status"] == "supported" and not c.differences:
        # Proposed changes are not approved artwork. Their files stay experimental.
        strict = out / "experimental" / "proposal" if changed else out
        strict.mkdir(parents=True, exist_ok=True)
        rows = dict(basis="as built", files=export(doc, hoop, out, strict))
    elif any(o.kind == "mark" for o in c.graph.active):
        graph = apply_edits(c.graph, [dict(op="accept_omissions")])
        again, _ = digitize(graph)
        found = differences(audit(raw, graph, again))
        if found and again["status"] == "supported":
            again = hold_for_review(again, "source_difference", "; ".join(found))
        if again["status"] == "supported":
            folder = out / "experimental" / "marks_left_out"
            folder.mkdir(parents=True)
            (folder / "design.stai").write_bytes(canonical(again))
            rows = dict(
                basis="very small marks left out for measurement, not approved",
                files=export(again, hoop, folder, folder),
            )
    return modes.summary(c, seconds=seconds, peak_mb=memory(), exports=rows)


def build(manifest, key, part, out, wanted=None):
    case, raw = case_of(manifest, key)
    out = Path(out) / key
    old = case.get("config", {})
    width = case.get("width_mm") or old["width_mm"]
    cfg = dict(
        crop=tuple(case["crop"]) if case.get("crop") else None,
        exclude=tuple(map(tuple, case.get("exclude", ()))),
    )
    name = case.get("title", key)
    start = time.perf_counter()

    def took():
        return round(time.perf_counter() - start, 1)

    if part == "enlarged":
        wanted = float(wanted)
        graph = interpret(raw, InterpretConfig(width_mm=wanted, **cfg), name=name)
        c = modes.candidate("enlarged", raw, graph)
        seconds = took()
        hoop = [
            max(100.0, c.graph.width_mm + 2 * modes.EDGE),
            max(100.0, c.graph.height_mm + 2 * modes.EDGE),
        ]
        rows = [save(c, raw, hoop, out / "enlarged", seconds)]
    else:
        graph = interpret(raw, InterpretConfig(width_mm=width, **cfg), name=name)
        base = modes.candidate("fidelity", raw, graph)
        seconds = took()
        hoop = case.get("hoop_mm") or [
            max(100.0, base.graph.width_mm + 2 * modes.EDGE),
            max(100.0, base.graph.height_mm + 2 * modes.EDGE),
        ]
        start = time.perf_counter()
        better = modes.optimized(raw, base)
        extra = took()
        rows = [
            save(base, raw, hoop, out / "fidelity", seconds),
            save(better, raw, hoop, out / "optimized", round(seconds + extra, 1)),
        ]
        rows[0]["suggested_enlarged_width_mm"] = modes.enlarged_width(base)
    for row in rows:
        row["case"] = key
        write(out / f"{row['mode']}.json", row)
        print(
            key,
            row["mode"],
            f"{row['width_mm']} x {row['height_mm']} mm",
            row["status"],
            f"openings {row['openings']['in_picture']}",
            f"marks not sewn {row['marks_not_sewn']}",
            f"missing {row['missing_share']:.2%}",
            f"stitches {row['stitches']} cuts {row['cuts']}",
            row["limits"],
            f"{row['seconds']} s {row['peak_memory_mb']} MB",
            row["differences"],
            row["exports"]
            and {
                k: v.get("blocked") or f"{v['decoded_outside']} outside"
                for k, v in row["exports"]["files"].items()
            },
        )


def sheet(key, out):
    """The picture's candidates side by side, each scaled to the same height."""
    out = Path(out) / key
    views = []
    for mode in modes.MODES:
        file = out / mode / "sewn.png"
        if file.exists():
            row = json.loads((out / f"{mode}.json").read_text(encoding="utf-8"))
            with Image.open(file) as im:
                view = im.convert("RGB")
            view = view.resize((round(view.width * 1200 / view.height), 1200))
            views.append((mode, row, view))
    wide = sum(v.width for *_, v in views) + 20 * (len(views) - 1)
    page = Image.new("RGB", (wide, 1260), "white")
    pen = ImageDraw.Draw(page)
    x = 0
    for mode, row, view in views:
        page.paste(view, (x, 60))
        pen.text(
            (x + 8, 8),
            f"{mode}  {row['width_mm']} x {row['height_mm']} mm  "
            f"{row['stitches']} stitches  {row['cuts']} cuts",
            fill="black",
            font_size=22,
        )
        x += view.width + 20
    page.save(out / "candidates.png")


if __name__ == "__main__":
    if sys.argv[1] == "build":
        build(*sys.argv[2:])
    else:
        sheet(*sys.argv[2:])
