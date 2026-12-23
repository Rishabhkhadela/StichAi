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
from stitchai_engine.controller import PROFILES, compile_controller, interpret
from stitchai_engine.dst_reader import decode
from stitchai_engine.grid_planning import compile_planned
from stitchai_engine.interpret import InterpretConfig
from stitchai_engine.machine_export import Profile
from stitchai_engine.object_conversion import convert
from stitchai_engine.stai import canonical

LISTS = (
    Path("datasets/dst1321/development.json"),
    Path("datasets/release_candidates/challenge.json"),
)
# Design, fabric preparation, and what the sample answers.
SAMPLES = (
    (
        "counter",
        None,
        "Does the opening stay open? No cuts, so the strict file is used.",
    ),
    ("bracket", None, "Do square satin ends and corners close cleanly?"),
    ("monogram", None, "Fabric comparison, plain. Measure gaps and width."),
    ("monogram", "cotton", "Fabric comparison, cotton amounts, sewn on cotton."),
    ("monogram", "knit", "Fabric comparison, knit amounts, sewn on knit."),
    ("vine", None, "Do narrow curved stems keep even width?"),
    ("fishpatch", None, "Do black outlines meet the fills without gaps?"),
    ("hibiscus", None, "Do four neighboring shades register?"),
)
CHECKS = (
    "Every cut happened where listed. No extra cuts, stops or moves",
    "Measured width and height in mm against the design",
    "Largest gap or overlap between threads in mm",
    "Openings, narrow stems and small details that stayed readable",
    "Puckering, thread breaks, loose loops and tie security, front and back",
    "Photo IDs, disposition, operator signature and reviewer",
)


def record(title, question, data, chart, count, settings, size):
    actual = decode(data)
    rows, pts = actual["rows"], actual["points"]
    cuts, changes = (
        interpret(rows, count)[:2]
        if count
        else ([], [i for i, r in enumerate(rows) if r[0] == "COLOR_CHANGE"])
    )
    kinds = [r[0] for r in rows]
    html = f"""<section>{preview(rows, pts, chart)}<strong>EXPERIMENTAL · UNVERIFIED</strong>
<h1>{title}</h1><p>{size[0]:.1f} × {size[1]:.1f} mm · {kinds.count("STITCH")} stitches · {len(cuts)} cuts</p>
<code>{sha(data)}</code><p><b>{question}</b></p>
<p>Qualified operator only. Use scrap. Confirm the file hash, trace the hoop and check
all import events before sewing. Stop for any discrepancy. {settings}</p>"""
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
        (f"Cut at {i}", mm(pts[i]), mm(pts[i + count]), None)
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
    pages, index = [], []
    for key, fabric, question in SAMPLES:
        case = cases[key]
        raw = Path(case["file"]).read_bytes()
        if sha(raw) != case["sha256"]:
            raise ValueError("the artwork file has changed")
        cfg = InterpretConfig(width_mm=case["config"]["width_mm"])
        done = convert(raw, cfg, name=key)
        if fabric:
            step = dict(
                parent_sha256=done.graph.sha256, edits=[dict(op="fabric", name=fabric)]
            )
            done = convert(raw, cfg, name=key, revisions=[step])
        if done.quality != "SUPPORTED":
            raise ValueError(f"{key} is not ready: {done.reasons}")
        doc, name = done.document, key + (f"-{fabric}" if fabric else "")
        size = done.graph.width_mm, done.graph.height_mm
        config = case["config"]
        limits = Profile(
            width=config.get("hoop_width", 100), height=config.get("hoop_height", 100)
        )
        targets = {}
        try:
            targets["strict"] = compile_planned(doc, limits)[0]
        except ValueError:
            for profile in PROFILES:
                targets[profile] = compile_controller(doc, profile, limits)[0]
        for profile, data in targets.items():
            actual = decode(data)
            _, off = outside(doc, actual)
            if external(data, actual) != "matched" or off:
                raise ValueError(f"{name} failed the independent check")
            folder = out / name / profile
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
                f"{name} · {profile}", question, data, chart, count, settings, size
            )
            (folder / "operator_record.html").write_text(
                HEAD + page + TAIL, encoding="utf-8", newline="\n"
            )
            sums = {p.name: sha(p.read_bytes()) for p in sorted(folder.iterdir())}
            (folder / "checksums.json").write_text(
                json.dumps(sums, indent=1), newline="\n"
            )
            pages.append(page)
            index.append(
                dict(sample=name, target=profile, question=question, sha256=sha(data))
            )
            print(name, profile, len(data), "bytes")
    (out / "operator_records.html").write_text(
        HEAD + "".join(pages) + TAIL, encoding="utf-8", newline="\n"
    )
    (out / "index.json").write_text(json.dumps(index, indent=1), newline="\n")
    (out / "README.md").write_text(
        "# Supervised sew-out samples\n\n"
        "Nothing here has been sewn. No file is approved for production.\n\n"
        "1. Choose the folder for your machine. `strict` files contain no cuts.\n"
        "2. Check the file against `checksums.json` and trace the hoop.\n"
        "3. Load the threads in the order of `thread_chart.csv`.\n"
        "4. Sew on scrap with stabilizer, and fill in `operator_record.html`.\n"
        "5. Sew the three monogram samples on the named fabrics. Their measured gaps\n"
        "   and widths decide whether the fabric amounts are right.\n",
        encoding="utf-8",
        newline="\n",
    )


if __name__ == "__main__":
    main(Path(sys.argv[1]))
