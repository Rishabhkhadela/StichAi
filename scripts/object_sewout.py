"""Supervised sew-out packets for designs converted as objects.

python scripts/object_sewout.py OUTPUT

Every packet holds the source, native design, machine file, thread chart, technical
preview, decoded event list, a blank operator record and checksums. The machine files
are experimental. A qualified operator must sew them on scrap before anything else.
"""

import csv
import io
import json
import shutil
import sys
from pathlib import Path

from benchmark_phase9 import external
from object_benchmark import maps, outside, sha
from sew_sheets import HEAD, TAIL, mm, preview, table
from stitchai_engine.controller import (
    AT_LEAST,
    PROFILES,
    compile_controller,
    interpret,
)
from stitchai_engine.dst_reader import decode
from stitchai_engine.grid_planning import compile_planned
from stitchai_engine.interpret import InterpretConfig
from stitchai_engine.machine_export import Profile
from stitchai_engine.object_conversion import convert
from stitchai_engine.stai import canonical

LISTS = (
    Path("datasets/dst1321/development.json"),
    Path("datasets/release_candidates/challenge.json"),
    Path("datasets/ornaments/manifest.json"),
)
# In the order they should be sewn. A later group only makes sense after the earlier
# ones are clean. Group, design, fabric preparation, and what the sample answers.
SAMPLES = (
    ("1 single color, no cuts", "counter", None, "Does the opening stay open?"),
    ("1 single color, no cuts", "leaf", None, "Is a plain fill flat and closed?"),
    ("2 lettering", "capital", None, "Do satin letters keep their width and corners?"),
    ("2 lettering", "monogram", None, "Do two letters stay readable after one cut?"),
    ("3 geometric", "bracket", None, "Do square satin ends and corners close cleanly?"),
    (
        "3 geometric",
        "geometric-sampler",
        None,
        "Do rings, grid lines and triangles meet without gaps?",
    ),
    ("4 floral, several threads", "blossom", None, "Do small petals keep their edge?"),
    (
        "4 floral, several threads",
        "hibiscus",
        None,
        "Do four neighboring shades register?",
    ),
    (
        "4 floral, several threads",
        "fishpatch",
        None,
        "Do black outlines meet the fills without gaps?",
    ),
    ("5 linework", "vine", None, "Do narrow curved stems keep even width?"),
    ("5 linework", "mirrored-moth", None, "Do fine double lines stay open and even?"),
    (
        "6 fabric comparison",
        "bracket",
        "cotton",
        "How much narrower do satin bars sew out than planned?",
    ),
    (
        "6 fabric comparison",
        "bracket",
        "knit",
        "How much narrower do satin bars sew out than planned?",
    ),
    (
        "6 fabric comparison",
        "bracket",
        "denim",
        "How much narrower do satin bars sew out than planned?",
    ),
    (
        "6 fabric comparison",
        "leaf",
        "cotton",
        "How far does a fill pull in, and do its rows stay closed?",
    ),
    (
        "6 fabric comparison",
        "leaf",
        "knit",
        "How far does a fill pull in, and do its rows stay closed?",
    ),
    (
        "6 fabric comparison",
        "leaf",
        "denim",
        "How far does a fill pull in, and do its rows stay closed?",
    ),
)
# Credit that must stay with everything made from these pictures. See RIGHTS.md.
TWEMOJI = (
    "Twemoji graphic by Twitter, Inc. and other contributors, licensed under CC BY 4.0"
    " (https://creativecommons.org/licenses/by/4.0/), from"
    " https://github.com/jdecked/twemoji. Changed: converted to stitches."
)
CREDITS = {"hibiscus": TWEMOJI, "fishpatch": TWEMOJI}
CHECKS = (
    "Every cut happened where listed. No extra cuts, stops or moves",
    "Measured width and height in mm against the design",
    "Largest gap or overlap between threads in mm",
    "Openings, narrow stems and small details that stayed readable",
    "Puckering, thread breaks, loose loops and tie security, front and back",
    "Photo IDs, disposition, operator signature and reviewer",
)


def look(plan):
    """How one object is sewn: technique, row distance, and whether rows were added."""
    o = plan["object"]
    way = o.get("technique"), o.get("spacing_mm")
    tries = [
        a
        for a in o.get("attempts", ())
        if (a.get("technique"), a.get("spacing_mm")) == way
    ]
    return *way, bool(tries and tries[-1].get("repaired"))


def underlay(doc):
    """What lies below the visible stitches, in words, by stitch type."""
    out = {}
    for p in doc["plans"]:
        report = p["object"].get("report", {})
        kind = {"tatami": "fill", "running": "line"}.get(p["strategy"], p["strategy"])
        below = report.get("fabric_foundation") or (
            "center run" if p["strategy"] == "satin" else "none"
        )
        if look(p)[2]:
            below = "added rows" if below == "none" else below + " and added rows"
        out.setdefault(kind, set()).add(below)
    return "; ".join(f"{k}: {', '.join(sorted(v))}" for k, v in sorted(out.items()))


def widening(graph):
    fabric = graph.metrics.get("fabric")
    if not fabric:
        return "none"
    return (
        f"{fabric['allowance_mm']:g} mm per side for {fabric['name']}, not calibrated"
    )


def entry(rows, pts, start):
    """Where the needle comes down again after a cut."""
    for i in range(start, len(rows)):
        if rows[i][0] == "STITCH":
            return pts[i]
    return pts[-1]


def record(title, question, data, chart, count, settings, size, facts, at_least):
    actual = decode(data)
    rows, pts = actual["rows"], actual["points"]
    cuts, changes = (
        interpret(rows, count, at_least=at_least)[:2]
        if count
        else ([], [i for i, r in enumerate(rows) if r[0] == "COLOR_CHANGE"])
    )
    kinds = [r[0] for r in rows]
    html = f"""<section>{preview(rows, pts, chart)}<strong>EXPERIMENTAL · UNVERIFIED</strong>
<h1>{title}</h1><p>{size[0]:.1f} × {size[1]:.1f} mm · {kinds.count("STITCH")} stitches · {len(cuts)} cuts</p>
<code>{sha(data)}</code><p><b>{question}</b></p>
<p>Qualified operator only. Use scrap. Confirm the file hash, trace the hoop and check
all import events before sewing. Stop for any discrepancy. {settings}</p>"""
    html += table(["Fact", "Planned"], list(facts.items()))
    html += table(
        ["Setup", "Observed", "Setup", "Observed"],
        [
            ("Operator / date", None, "Run ID", None),
            ("Machine / controller", None, "Firmware / importer", None),
            ("Trim settings", None, "Tie settings", None),
            ("Hoop", None, "Needle / speed", None),
            ("Fabric / grain", None, "Stabilizer", None),
        ],
    )
    html += table(
        ["Sequence", "Intended", "Stitches", "Actual needle / spool"],
        [(i + 1, c["hex"], c["stitches"], None) for i, c in enumerate(chart)],
    )
    events = [
        (f"Cut at {i}", mm(pts[i]), mm(entry(rows, pts, i)), None)
        if i in cuts
        else (f"Color change at {i}", mm(pts[i]), "", None)
        for i in sorted(cuts + changes)
    ]
    html += table(
        ["Expected event · DST record", "X, Y mm", "Next entry", "Observed"],
        events or [("No cuts or color changes", "", "", None)],
    )
    html += table(["Inspection", "Result"], [(c, None) for c in CHECKS])
    return html + "</section>"


def charted(doc, rows):
    """Thread chart in sewing order, counted from the decoded file."""
    blocks, counts = [], [0]
    for c in doc["commands"]:
        if c["op"] == "STITCH" and (not blocks or blocks[-1] != c["color"]):
            blocks.append(c["color"])
    for row in rows:
        if row[0] == "COLOR_CHANGE":
            counts.append(0)
        counts[-1] += row[0] == "STITCH"
    return [
        dict(
            sequence=i + 1,
            thread=k,
            hex="#%02x%02x%02x" % tuple(doc["threads"][k]),
            stitches=n,
        )
        for i, (k, n) in enumerate(zip(blocks, counts, strict=True))
    ]


def main(out):
    out.mkdir(parents=True, exist_ok=False)
    cases = {}
    for path in LISTS:
        rows = json.loads(path.read_text(encoding="utf-8"))
        rows = rows["cases"] if isinstance(rows, dict) else rows
        cases.update({c["id"]: c for c in rows})
    pages, index, plain = [], [], {}
    for group, key, fabric, question in SAMPLES:
        case = cases[key]
        raw = Path(case["file"]).read_bytes()
        if sha(raw) != case["sha256"]:
            raise ValueError("the artwork file has changed")
        config = case.get("config", {})
        cfg = InterpretConfig(width_mm=case.get("width_mm") or config["width_mm"])
        done = convert(raw, cfg, name=key)
        if fabric:
            step = dict(
                parent_sha256=done.graph.sha256, edits=[dict(op="fabric", name=fabric)]
            )
            done = convert(raw, cfg, name=key, revisions=[step])
        if done.quality != "SUPPORTED":
            raise ValueError(f"{key} is not ready: {done.reasons}")
        doc, name = done.document, key + (f"-{fabric}" if fabric else "")
        ways = [(p["object"]["id"], look(p)) for p in doc["plans"]]
        if fabric and ways != plain[key]:
            raise ValueError(f"{name} differs from the plain file in more than fabric")
        plain.setdefault(key, ways)
        size = done.graph.width_mm, done.graph.height_mm
        hoop = case.get("hoop_mm") or (
            config.get("hoop_width", 100),
            config.get("hoop_height", 100),
        )
        limits = Profile(width=hoop[0], height=hoop[1])
        facts = {
            "Size": f"{size[0]:.1f} × {size[1]:.1f} mm",
            "Smallest sewing field": f"{hoop[0]:g} × {hoop[1]:g} mm",
            "Underlay": underlay(doc),
            "Widening": widening(done.graph),
            "Artwork": CREDITS.get(key) or case.get("license") or "Project drawing",
        }
        targets, blocked = {}, {}
        try:
            targets["strict"] = compile_planned(doc, limits)[0]
        except ValueError:
            for profile in PROFILES:
                if profile == "brother-pr1050x-j8" and "brother-pr1050x-j5" in targets:
                    # The usual count works. A second Brother file only invites mistakes.
                    continue
                try:
                    targets[profile] = compile_controller(doc, profile, limits)[0]
                except ValueError as error:
                    blocked[profile] = str(error)
        if not targets:
            raise ValueError(f"{name} has no machine file: {blocked}")
        for profile, data in targets.items():
            actual = decode(data)
            _, off = outside(doc, actual)
            if external(data, actual) != "matched" or off:
                raise ValueError(f"{name} failed the independent check")
            # Files that depend on a controller setting never lie beside strict ones.
            kind = "strict" if profile == "strict" else "experimental"
            folder = out / kind / name / ("" if kind == "strict" else profile)
            folder.mkdir(parents=True)
            count, settings = PROFILES.get(
                profile, (None, "No cuts. Turn automatic jump cuts off.")
            )
            chart = charted(doc, actual["rows"])
            (folder / "design.dst").write_bytes(data)
            (folder / "design.stai").write_bytes(canonical(doc))
            shutil.copyfile(
                case["file"], folder / ("source" + Path(case["file"]).suffix)
            )
            text = io.StringIO()
            table_ = csv.DictWriter(text, list(chart[0]), lineterminator="\n")
            table_.writeheader()
            table_.writerows(chart)
            (folder / "thread_chart.csv").write_text(text.getvalue(), newline="\n")
            maps(done.graph, doc, folder)
            events = [
                dict(record=i, op=r[0], at_mm=[v / 10 for v in actual["points"][i + 1]])
                for i, r in enumerate(actual["rows"])
                if r[0] != "STITCH"
            ]
            (folder / "events.json").write_text(json.dumps(events), newline="\n")
            page = record(
                f"{group} · {name} · {profile}",
                question,
                data,
                chart,
                count,
                settings,
                size,
                facts,
                profile in AT_LEAST,
            )
            (folder / "operator_record.html").write_text(
                HEAD + page + TAIL, encoding="utf-8", newline="\n"
            )
            sums = {p.name: sha(p.read_bytes()) for p in sorted(folder.iterdir())}
            (folder / "checksums.json").write_text(
                json.dumps(sums, indent=1), newline="\n"
            )
            pages.append(page)
            count_of = [r[0] for r in actual["rows"]].count
            cuts = sum(c["op"] == "TRIM" for c in doc["commands"])
            index.append(
                dict(
                    group=group,
                    sample=name,
                    target=profile,
                    folder=folder.relative_to(out).as_posix(),
                    question=question,
                    **{k.lower().replace(" ", "_"): v for k, v in facts.items()},
                    stitches=count_of("STITCH"),
                    threads=len(chart),
                    expected_cuts=cuts,
                    blocked=blocked,
                    sha256=sha(data),
                )
            )
            print(name, profile, len(data), "bytes")
    (out / "operator_records.html").write_text(
        HEAD + "".join(pages) + TAIL, encoding="utf-8", newline="\n"
    )
    (out / "index.json").write_text(json.dumps(index, indent=1), newline="\n")
    (out / "README.md").write_text(
        "# Supervised sew-out samples\n\n"
        "Nothing here has been sewn. No file is approved for production.\n\n"
        "A qualified operator must watch every sample from the first stitch.\n\n"
        "1. Sew the groups in order. Stop when a group shows a fault.\n"
        "2. Files in `strict` contain no cuts and need no machine setting. Files in\n"
        "   `experimental` are sorted by machine and need the setting on their record.\n"
        "   `index.json` lists every sample with its folder in sewing order.\n"
        "3. Check the file against `checksums.json` and trace the hoop.\n"
        "4. Load the threads in the order of `thread_chart.csv`.\n"
        "5. Sew on scrap with stabilizer, and fill in `operator_record.html`.\n"
        "6. For the fabric comparison, use `bracket` for satin and `leaf` for a fill.\n"
        "   Sew the plain file and the prepared file side by side on each cloth. Both\n"
        "   use the same stitch types and row distance, so the preparation is the only\n"
        "   difference. The measured widths and gaps decide whether its amounts are\n"
        "   right.\n\n"
        "Credits: hibiscus and fishpatch. " + TWEMOJI + " All other artwork was drawn\n"
        "for this project.\n",
        encoding="utf-8",
        newline="\n",
    )


if __name__ == "__main__":
    main(Path(sys.argv[1]))
