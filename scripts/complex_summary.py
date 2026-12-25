"""Tables of a complex artwork run in Markdown, taken only from its measured rows.

    complex_summary.py RUN_FOLDER > tables.md

No number is typed by hand. A design that failed keeps its row.
"""

import argparse
import json
from collections import Counter
from pathlib import Path
from statistics import median

from complex_challenge import NAMED, ranked

LIMIT_S = 180
LIMIT = "controller limit"
# The targets of the owner's directive. They are compared, never adjusted.
MISSING, WRONG, NATIVE, FILES, OPENINGS = 0.02, 0.02, 0.95, 0.90, 0.95


def load(folder):
    alone = folder / "timing.json"
    alone = json.loads(alone.read_text("utf-8")) if alone.is_file() else {}
    rows = []
    for p in folder.glob("*/row.json"):
        row = json.loads(p.read_text("utf-8"))
        # Measured again with nothing else running. Only for exactly the same stitches.
        again = alone.get(p.parent.name)
        if again and again["native_sha256"] == row["native_sha256"]:
            row["seconds"] = again["seconds"]
            row["technical"] = (
                "complete" if row["seconds"] <= LIMIT_S else "over the time limit"
            )
        color = p.parent / "cloth.json"
        if color.is_file():
            row["cloth"] = json.loads(color.read_text("utf-8"))["color"]
        rows.append(row)
    begun = folder / "started.json"
    if begun.is_file():
        names = json.loads(begun.read_text("utf-8"))["inputs"]
    else:
        names = [c["id"] for c in cases()]
    order = {key: n for n, key in enumerate(names)}
    return sorted(
        rows, key=lambda r: (order[r["id"]], r["width_mm"], r.get("mode", "fidelity"))
    )


def cases():
    path = Path("datasets/complex_artwork/development.json")
    return json.loads(path.read_text("utf-8"))["cases"]


def table(head, body):
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    return "\n".join(lines + ["| " + " | ".join(map(str, r)) + " |" for r in body])


def share(v):
    return "–" if v is None else f"{100 * v:.1f} %"


def done(r):
    return r["technical"] != "failed"


def files_of(r):
    good = [k for k, f in (r.get("files") or {}).items() if "blocked" not in f]
    return [k for k in good if k == "strict"], [k for k in good if k != "strict"]


def shown(r):
    """Open causes without the one that every design with cuts has."""
    found = ranked(r, r["causes"]) if done(r) else r["causes"]
    return [v for v in found if not (v[0] == LIMIT and v[1].startswith("strict"))]


def unchanged(r):
    """The files hold everything that the picture shows, with nothing left out."""
    return r.get("basis") == "as drawn"


def rate(part, whole):
    return f"{part} of {whole} ({100 * part / whole:.0f} %)" if whole else "none"


def targets(rows):
    """The directive's targets against one group of runs."""
    n = len(rows)
    ok = [r for r in rows if done(r)]
    clear = [r for r in ok if r["fidelity"]["missing_share"] is not None]
    found = sum(r["decorative_openings"]["found"] for r in ok)
    kept = sum(r["decorative_openings"]["kept"] for r in ok)
    files = [
        f for r in ok for f in (r.get("files") or {}).values() if "blocked" not in f
    ]
    seconds = [r["seconds"] for r in ok]
    inside = [r for r in ok if r["seconds"] <= LIMIT_S]
    return [
        ["Converted at all", rate(len(ok), n), "100 %"],
        [f"Converted within {LIMIT_S} s", rate(len(inside), n), "100 %"],
        [
            "Complete native design",
            rate(sum(r["native"] == "complete" for r in ok), n),
            "95 %",
        ],
        [
            "At least one experimental DST",
            rate(sum(bool(files_of(r)[1]) for r in ok), n),
            "90 %",
        ],
        [
            "– of these with every mark of the picture",
            sum(bool(files_of(r)[1]) and unchanged(r) for r in ok),
            "",
        ],
        [
            "– of these without tiny marks or pale parts, needs approval",
            sum(bool(files_of(r)[1]) and not unchanged(r) for r in ok),
            "",
        ],
        ["Strict DST", rate(sum(bool(files_of(r)[0]) for r in ok), n), "–"],
        [
            "Area with thread at least 98 %",
            rate(sum(r["fidelity"]["missing_share"] <= MISSING for r in clear), n),
            "all",
        ],
        [
            "Wrong color at most 2 %",
            rate(
                sum((r["fidelity"]["wrong_color_share"] or 0) <= WRONG for r in ok), n
            ),
            "all",
        ],
        ["Decorative openings kept", rate(kept, found), "95 %"],
        [
            "Files with an invalid movement, hoop or shape violation",
            sum(
                bool(
                    f["decoded_outside"] or f["invalid_movements"] or f["outside_hoop"]
                )
                for f in files
            ),
            "0",
        ],
        [
            "Files decoded by two independent readers with equal result",
            rate(sum(f["interop"] == "matched" for f in files), len(files)),
            "all",
        ],
        [
            "Median time",
            f"{median(seconds):.0f} s" if seconds else "–",
            "under 60 s",
        ],
        ["Longest time", f"{max(seconds):.0f} s" if seconds else "–", "180 s"],
    ]


def designs(rows):
    body = []
    several = len({r["width_mm"] for r in rows}) > 1
    for r in rows:
        name = f"{r['id']}, {r['width_mm']:g} mm" if several else r["id"]
        if not done(r):
            body.append([name, "no", *["–"] * 7, r["causes"][0][1]])
            continue
        f, o, t = r["fidelity"], r["objects"], r["travel"]
        strict, other = files_of(r)
        made = "strict" if strict else f"{len(other)} experimental" if other else "no"
        if (strict or other) and o["too_small"]:
            made += f", {o['too_small']} tiny marks left out"
        if (strict or other) and "pale parts" in r["basis"]:
            made += ", pale parts left as cloth"
        if (strict or other) and "photo edge" in r["basis"]:
            made += ", photo edge left out"
        body.append(
            [
                name,
                f"{r['seconds']:.0f} s",
                f"{o['complete']} / {o['sewable']}",
                share(f["missing_share"]),
                share(f["extra_share"]),
                share(f["wrong_color_share"]),
                share(r.get("color_shift", {}).get("share")),
                f"{t['stitches']} / {t['cuts']}",
                made,
                "; ".join(f"{a}: {b}" for a, b in shown(r)[:2]) or "–",
            ]
        )
    head = [
        "Design",
        "Time",
        "Objects",
        "Missing",
        "Extra",
        "Wrong color",
        "Color shift",
        "Stitches / cuts",
        "Files",
        "Largest open causes",
    ]
    return table(head, body)


def spread(v):
    return f"{v['median_mm']:.2f} / {v['p95_mm']:.2f}" if v else "–"


def measures(rows):
    """What the main table has no room for. These numbers have no limit of their own."""
    body = []
    several = len({r["width_mm"] for r in rows}) > 1
    for r in filter(done, rows):
        f, o, t = r["fidelity"], r["objects"], r["travel"]
        kept = r["decorative_openings"]
        named = o["sewable"] + o["too_small"]
        body.append(
            [
                f"{r['id']}, {r['width_mm']:g} mm" if several else r["id"],
                r.get("cloth", "–"),
                f"{o['complete']} / {named}, {f['lost_marks']} not recognized",
                share(f["wrong_color_share_with_edges"]),
                share(r.get("pale_parts_share")),
                f"{kept['kept']} / {kept['found']}",
                spread(f["centerline"]),
                spread(f["boundary"]),
                share((f["direction"] or {}).get("within_25_deg")),
                share(f["overlap"]["share"]),
                r["peak_landings"],
                f"{f['stitch_mm']['shortest']:.2f} – {f['stitch_mm']['longest']:.2f}",
                t["jumps"],
                f"{t['jump_travel_mm'] / 1000:.1f} m",
                f"{r['peak_memory_mb']} MB",
            ]
        )
    head = [
        "Design",
        "Cloth color it needs",
        "Objects sewn, of all named",
        "Wrong color with edges",
        "Pale parts not sewn, of the picture",
        "Openings kept",
        "Center line off, median / 95 % (mm)",
        "Boundary off, median / 95 % (mm)",
        "Rows along the visible thread",
        "Overlap",
        "Most landings in 0.5 mm",
        "Stitch length (mm)",
        "Jumps",
        "Needle-up travel",
        "Memory",
    ]
    return table(head, body)


def sizes(rows):
    """How each design behaves over the sizes, and what every detail would need."""
    widths = sorted({r["width_mm"] for r in rows})
    body = []
    for key in dict.fromkeys(r["id"] for r in rows):
        mine = {r["width_mm"]: r for r in rows if r["id"] == key}
        cells = []
        for w in widths:
            r = mine.get(w)
            if r is None or not done(r):
                cells.append("not converted" if r else "not run")
                continue
            files = "files" if any(files_of(r)) else "no file"
            cells.append(
                f"{share(r['fidelity']['missing_share'])}, "
                f"{r['objects']['too_small']} too small, {files}"
            )
        good = [w for w, r in mine.items() if done(r) and any(files_of(r))]
        need = [r.get("needed_width_mm") for r in mine.values() if done(r)]
        body.append(
            [
                key,
                *cells,
                f"{min(good):g} mm" if good else "none tested",
                f"{max(need):.0f} mm" if any(need) else "–",
            ]
        )
    head = [
        "Design",
        *(f"{w:g} mm" for w in widths),
        "Smallest size with a file",
        "Width that every detail needs",
    ]
    return table(head, body)


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("run", type=Path)
    a = p.parse_args()
    rows = load(a.run)
    plain = [r for r in rows if r.get("mode", "fidelity") == "fidelity"]
    for w in sorted({r["width_mm"] for r in plain}):
        mine = [r for r in plain if r["width_mm"] == w]
        print(f"\n### {w:g} mm, artwork as drawn\n")
        print(table(["Target", "Result", "Wanted"], targets(mine)))
        print()
        print(designs(mine))
        print("\nMore measures\n")
        print(measures(mine))
    for mode in (NAMED, "simplified", "optimized", "enlarged"):
        mine = [r for r in rows if r.get("mode") == mode]
        if mine:
            print(f"\n### Mode: {mode}, proposed changes that need approval\n")
            print(designs(mine))
    if len({r["width_mm"] for r in plain}) > 1:
        print("\n### Sizes\n")
        print(sizes(plain))
    kinds = Counter((shown(r) or [["none", ""]])[0][0] for r in plain)
    print("\n### Largest open cause of every run\n")
    print(table(["Cause", "Runs"], kinds.most_common()))


if __name__ == "__main__":
    main()
