"""A separate candidate revision that adds what the reading of a design missed.

    python scripts/dot_candidate.py reference-b OUT [--lines FILE]

Without FILE it adds the dots of the outline color that no line meets. FILE holds pieces
of lines that a person drew after the artwork, as lists of points in millimeters.

The approved design is converted as before and never changed. The candidate keeps its
thread order. Everything is written to OUT, which must not be a public folder: the
pictures come from private references. Nobody but the owner can approve the candidate.
"""

import argparse
import hashlib
import html
import json
import sys
from collections import Counter
from itertools import groupby
from pathlib import Path

from PIL import Image, ImageDraw
from shapely.geometry import LineString, Point, Polygon

sys.path.insert(0, str(Path(__file__).parent))
import complex_challenge as runner  # noqa: E402
from complex_challenge import write  # noqa: E402
from stitchai_engine import interpret as reading  # noqa: E402
from stitchai_engine import linework  # noqa: E402
from stitchai_engine.object_conversion import differences  # noqa: E402
from stitchai_engine.object_digitizer import digitize  # noqa: E402
from stitchai_engine.object_graph import apply_edits  # noqa: E402
from stitchai_engine.source_audit import audit, scene  # noqa: E402
from stitchai_engine.stai import stored  # noqa: E402

MANIFEST = Path("datasets/object_references/manifest.json")


def missed_dots(raw, cfg):
    """Outlines in millimeters of the outline color's dots that no line meets."""
    found = []
    real = reading._Builder.without_line

    def seen(self, parts, strokes):
        dots = real(self, parts, strokes)
        found.extend((self.frame.shape(g)) for g in dots)
        return dots

    reading._Builder.without_line = seen
    try:
        reading.interpret(
            raw, reading.replace(cfg, loose_dots=True), name="looking for dots"
        )
    finally:
        reading._Builder.without_line = real
    return found


def stitches(doc):
    out = {}
    for c in doc["commands"]:
        if c["op"] == "STITCH":
            out.setdefault(c["region"], []).append(tuple(c["point"]))
    return out


def threads(doc):
    return [
        k
        for k, _ in groupby(c["color"] for c in doc["commands"] if c["op"] == "STITCH")
    ]


def facts(doc):
    n = Counter(c["op"] for c in doc["commands"])
    return dict(
        stitches=n["STITCH"],
        cuts=n["TRIM"],
        color_changes=n["COLOR_CHANGE"],
        thread_order=threads(doc),
        most_landings_on_half_mm=runner.peak_landings(doc),
    )


def landings(doc, shape, reach=0.2):
    """Needle points on a dot, of its own thread and of everything below it."""
    own, all_, area = [], [], shape.buffer(reach)
    for c in doc["commands"]:
        if c["op"] == "STITCH" and area.contains(Point(c["point"])):
            all_.append(tuple(c["point"]))
            if c["region"].startswith("region-added-"):
                own.append(tuple(c["point"]))
    near = 0
    for x, y in all_:
        near = max(near, sum((x - u) ** 2 + (y - v) ** 2 <= 0.25 for u, v in all_))
    return dict(
        own_thread=len(own),
        all_threads=len(all_),
        per_mm2=round(len(all_) / area.area, 1),
        most_within_half_mm=near,
    )


def close_up(seen, graph, doc, shape, size=520, reach=5.0):
    """The same place in the artwork and as thread, side by side."""
    c = shape.centroid
    a, b = (
        seen.pixel(c.x - reach, c.y + reach),
        seen.pixel(c.x + reach, c.y - reach),
    )
    box = [int(round(v / seen.k)) for v in (*a, *b)]
    left = (
        seen.im.convert("RGB").crop(box).resize((size, size), Image.Resampling.LANCZOS)
    )
    f = size / (2 * reach)

    def at(p):
        return (p[0] - c.x + reach) * f, (c.y + reach - p[1]) * f

    right = Image.new("RGB", (size, size), "#f6f3ec")
    pen = ImageDraw.Draw(right)
    width = max(2, round(0.4 * f))
    for p, q, rgb in runner.planned(doc):
        if min(abs(p[0] - c.x), abs(q[0] - c.x)) < 2 * reach:
            pen.line([at(p), at(q)], fill=tuple(rgb), width=width)
            for e in (p, q):
                x, y = at(e)
                pen.ellipse([x - 2, y - 2, x + 2, y + 2], fill="#ffffff")
    both = Image.new("RGB", (2 * size + 12, size), "white")
    both.paste(left, (0, 0))
    both.paste(right, (size + 12, 0))
    return both


def run(key, out, manifest=MANIFEST, lines=()):
    data = json.loads(manifest.read_text(encoding="utf-8"))
    case = {c["id"]: c for c in data["cases"]}[key]
    raw = Path(case["file"]).read_bytes()
    if hashlib.sha256(raw).hexdigest() != case["sha256"]:
        raise SystemExit("the reference is not the recorded file")
    out.mkdir(parents=True)
    cfg = reading.InterpretConfig(
        width_mm=case["width_mm"],
        crop=tuple(case["crop"]),
        exclude=tuple(tuple(e) for e in case["exclude"]),
    )
    graph = reading.interpret(raw, cfg, name="logo")
    doc, _ = digitize(graph)
    order = [k.removeprefix("color-") for k in dict.fromkeys(threads(doc))]
    dark = min(graph.colors, key=lambda k: sum(graph.colors[k]))
    dots = [] if lines else missed_dots(raw, cfg)
    edits = [dict(op="keep_order", order=order)] + [
        dict(
            op="add_dot",
            color=dark,
            outline=[[round(x, 3), round(y, 3)] for x, y in g.exterior.coords[:-1]],
        )
        for g in dots
    ]
    edits += [
        dict(op="add_line", color=dark, points=points, width_mm=0.6) for points in lines
    ]
    changed = apply_edits(graph, edits)
    other, _ = digitize(changed)
    before, after = scene(raw, graph, doc), scene(raw, changed, other)
    found = dict(
        original=audit(raw, graph, doc, before),
        candidate=audit(raw, changed, other, after),
    )
    hoop = tuple(case["hoop_mm"])
    row = dict(
        id=key,
        status="CANDIDATE, waits for the owner. The approved design is unchanged.",
        source_sha256=case["sha256"],
        width_mm=case["width_mm"],
        edits=edits,
        dots=[],
    )
    documents = dict(original=(graph, doc), candidate=(changed, other))
    for name, (g, d) in documents.items():
        folder = out / name
        folder.mkdir()
        (folder / "design.stai").write_bytes(stored(d))
        write(folder / "object_graph.json", g.to_dict())
        a = found[name]
        row[name] = dict(
            facts(d),
            native=d["status"],
            differences=differences(a),
            missing_share=a["missing_share"],
            extra_share=a["extra_share"],
            wrong_color_share=a["wrong_color_share"],
            stai_sha256=hashlib.sha256(
                (folder / "design.stai").read_bytes()
            ).hexdigest(),
            files=runner.exported(d, hoop, folder),
        )
        data = None
        for k, f in row[name]["files"].items():
            if "blocked" not in f and data is None:
                at = folder if k == "strict" else folder / "experimental" / k
                data = ((at / "design.dst").read_bytes(), d)
        seen = before if name == "original" else after
        runner.views(raw, cfg, g, d, seen, data, folder)
    one, two = stitches(doc), stitches(other)
    row["objects_with_other_stitches"] = sorted(
        k.removeprefix("region-") for k in one if one[k] != two.get(k)
    )
    row["objects_with_same_stitches"] = sum(one[k] == two.get(k) for k in one)
    plans = {p["object"]["id"]: p for p in other["plans"]}
    added = [e for e in edits if e["op"].startswith("add_")]
    for n, e in enumerate(added, 1):
        if e["op"] == "add_dot":
            shape = Polygon(e["outline"])
        else:
            shape = LineString(e["points"]).buffer(e["width_mm"] / 2)
        plan = plans[f"added-{n:03d}"]
        _, _, long, short = linework.bar(shape)
        row["dots"].append(
            dict(
                object=f"added-{n:03d}",
                at_mm=[round(v, 1) for v in shape.centroid.coords[0]],
                area_mm2=round(shape.area, 2),
                size_mm=[round(long, 2), round(short, 2)],
                construction=plan["object"]["technique"],
                enlarged=next(
                    o.reasons for o in changed.objects if o.id == f"added-{n:03d}"
                ),
                stitches=len(two[f"region-added-{n:03d}"]),
                status=plan["status"],
                landings_before=landings(doc, shape),
                landings_after=landings(other, shape),
            )
        )
        close_up(before, graph, doc, shape).save(out / f"dot_{n}_original.png")
        close_up(after, changed, other, shape).save(out / f"dot_{n}_candidate.png")
    write(out / "comparison.json", row)
    page(row, out)
    return row


def page(row, out):
    e = html.escape
    head = "<tr><th></th><th>Approved original</th><th>Candidate</th></tr>"
    rows = []
    for title, key in (
        ("Stitches", "stitches"),
        ("Cuts", "cuts"),
        ("Color changes", "color_changes"),
        ("Thread order", "thread_order"),
        (
            "Most needle points in one half-millimeter square",
            "most_landings_on_half_mm",
        ),
        ("Artwork without thread", "missing_share"),
        ("Wrong color", "wrong_color_share"),
        ("Findings", "differences"),
    ):
        cells = "".join(
            f"<td>{e(str(row[k][key]))}</td>" for k in ("original", "candidate")
        )
        rows.append(f"<tr><th>{title}</th>{cells}</tr>")
    for k in row["original"]["files"]:
        cells = "".join(
            f"<td>{e(row[n]['files'][k].get('blocked', 'exported and read back'))}</td>"
            for n in ("original", "candidate")
        )
        rows.append(f"<tr><th>File for {e(k)}</th>{cells}</tr>")
    dots = "".join(
        f"<h2>Part {n}: {d['area_mm2']} mm², sewn as {e(d['construction'])}</h2>"
        f"<p>{d['stitches']} stitches. Needle points on and around the dot: "
        f"{d['landings_before']['all_threads']} before, "
        f"{d['landings_after']['all_threads']} after. {e(' '.join(d['enlarged']))}</p>"
        f"<p>Original: artwork, thread</p><img src=dot_{n}_original.png>"
        f"<p>Candidate: artwork, thread</p><img src=dot_{n}_candidate.png>"
        for n, d in enumerate(row["dots"], 1)
    )
    (out / "index.html").write_text(
        "<!doctype html><meta charset=utf-8><title>Candidate with added parts</title>"
        "<style>body{font:16px system-ui;max-width:1100px;margin:2rem auto;padding:0 1rem}"
        "td,th{border:1px solid #ccc;padding:.4rem .6rem;text-align:left}"
        "table{border-collapse:collapse}img{max-width:100%}"
        ".two{display:grid;grid-template-columns:1fr 1fr;gap:1rem}</style>"
        f"<h1>{e(row['id'])}: candidate with {len(row['dots'])} added parts</h1>"
        f"<p><b>{e(row['status'])}</b> Private: do not publish.</p>"
        f"<table>{head}{''.join(rows)}</table>"
        f"<p>{row['objects_with_same_stitches']} objects keep exactly the same stitches. "
        f"Others: {e(', '.join(row['objects_with_other_stitches']))}.</p>"
        "<div class=two><div><h2>Original, read from its file</h2>"
        "<img src=original/decoded.webp></div><div><h2>Candidate, read from its file</h2>"
        f"<img src=candidate/decoded.webp></div></div>{dots}",
        encoding="utf-8",
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("case")
    p.add_argument("out", type=Path)
    p.add_argument("--manifest", type=Path, default=MANIFEST)
    p.add_argument("--lines", type=Path)
    a = p.parse_args()
    lines = json.loads(a.lines.read_text(encoding="utf-8")) if a.lines else ()
    row = run(a.case, a.out, a.manifest, lines)
    print(json.dumps(row["dots"], indent=1))
    for k in ("original", "candidate"):
        files = {n: "blocked" not in f for n, f in row[k]["files"].items()}
        print(k, row[k]["stitches"], row[k]["cuts"], row[k]["differences"], files)


if __name__ == "__main__":
    main()
