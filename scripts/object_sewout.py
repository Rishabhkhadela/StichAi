"""Supervised sew-out packets for designs converted as objects.

python scripts/object_sewout.py OUTPUT            packets of the project's own artwork
python scripts/object_sewout.py OUTPUT --private  the owner's references, kept apart

Every packet holds the source, native design, machine file, thread chart, a preview drawn
from the decoded machine file, the decoded event list, a blank operator record and
checksums. The machine files are experimental. A qualified operator must sew them on
scrap before anything else. Packets of the references show third-party artwork and
candidates that the owner has not approved. They never belong in a public package.
"""

import csv
import io
import json
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from benchmark_phase9 import external
from object_benchmark import maps, outside, sha
from sew_sheets import HEAD, TAIL, mm, preview, table
from stitchai_engine import design_modes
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
from stitchai_engine.object_digitizer import LINES
from stitchai_engine.stai import canonical

LISTS = (
    Path("datasets/dst1321/development.json"),
    Path("datasets/release_candidates/challenge.json"),
    Path("datasets/ornaments/manifest.json"),
    Path("datasets/complex_artwork/development.json"),
)
PRIVATE = Path("datasets/object_references/manifest.json")


@dataclass(frozen=True)
class Sample:
    """One packet. The groups are in the order in which they should be sewn."""

    group: str
    case: str
    question: str
    # A fabric recipe, one technique for all lines, or every change that was offered.
    fabric: str | None = None
    lines: str | None = None
    offered: bool = False
    cloth: str = "cotton"
    # Another width than the one of the artwork list.
    width_mm: float | None = None

    @property
    def name(self):
        extra = self.fabric or self.lines or ("changed" if self.offered else "")
        if not extra and self.group == CLOTH:
            extra = "plain"
        return f"{self.case}-{extra.replace('_', '-')}" if extra else self.case


ONE = "1 strict, one color"
LETTER = "2 strict, lettering"
AREA = "3 strict, filled area"
MANY = "4 several threads, experimental"
CROSS = "5 ornamental monogram, candidate"
DRAWN = "6 linework, running against double running"
CLOTH = "7 plain, cotton and knit, matched"
COMPLEX = "8 complex artwork, candidate"
WIDTH = "How much narrower do satin bars sew out than planned?"
PULL = "How far does a fill pull in, and do its rows stay closed?"
PASSES = "Which one gives an even line, and which keeps small openings clear?"
SAMPLES = (
    Sample(ONE, "counter", "Does the opening stay open?"),
    Sample(ONE, "leaf", "Is a plain fill flat and closed?"),
    Sample(LETTER, "capital", "Do satin letters keep their width and corners?"),
    Sample(AREA, "disc", "Does a round fill stay round and flat?"),
    Sample(AREA, "panel", "Do straight edges and corners of a fill stay sharp?"),
    Sample(MANY, "monogram", "Do two letters stay readable after one cut?"),
    Sample(MANY, "blossom", "Do small petals keep their edge?"),
    Sample(MANY, "geometric-sampler", "Do rings, lines and triangles meet?"),
    Sample(MANY, "hibiscus", "Do four neighboring shades register?"),
    Sample(MANY, "fishpatch", "Do black outlines meet the fills without gaps?"),
    # At its listed 82 mm the drawn lines are too thick for a single running line.
    Sample(DRAWN, "mirrored-moth", PASSES, lines="running", width_mm=65),
    Sample(DRAWN, "mirrored-moth", PASSES, lines="double_running", width_mm=65),
    Sample(CLOTH, "bracket", WIDTH, cloth="cotton and knit"),
    Sample(CLOTH, "bracket", WIDTH, fabric="cotton"),
    Sample(CLOTH, "bracket", WIDTH, fabric="knit", cloth="knit"),
    Sample(CLOTH, "leaf", PULL, cloth="cotton and knit"),
    Sample(CLOTH, "leaf", PULL, fabric="cotton"),
    Sample(CLOTH, "leaf", PULL, fabric="knit", cloth="knit"),
    Sample(COMPLEX, "celtic", "Do 39 crossings stay readable at 50 mm?", width_mm=50),
)
REFERENCES = (
    Sample(
        CROSS,
        "reference-a",
        "Do the narrow openings stay clear, and is split satin free of a visible line?",
        offered=True,
    ),
    Sample("B primary candidate", "reference-b", "Do both purples stay apart?"),
    Sample("C primary candidate", "reference-c", PASSES, lines="running"),
    Sample("C primary candidate", "reference-c", PASSES, lines="double_running"),
)
# A start from general practice. Nothing here was sewn, so the operator decides.
CLOTHS = {
    "cotton": "Medium woven cotton",
    "knit": "Cotton jersey",
    "cotton and knit": "Medium woven cotton, then a second sample on cotton jersey",
}
BACKING = "One layer of medium cut-away, the same for every sample of a group"
# Credit that must stay with everything made from these pictures. See RIGHTS.md.
TWEMOJI = (
    "Twemoji graphic by Twitter, Inc. and other contributors, licensed under CC BY 4.0"
    " (https://creativecommons.org/licenses/by/4.0/), from"
    " https://github.com/jdecked/twemoji. Changed: converted to stitches."
)
CREDITS = {"hibiscus": TWEMOJI, "fishpatch": TWEMOJI}
MACHINES = {
    "strict": "Any machine that reads Tajima DST",
    "brother-pr1050x-j5": "Brother PR1050X",
    "brother-pr1050x-j8": "Brother PR1050X",
    "melco-summit-j4": "Melco SUMMIT",
}
PRIVATE_NOTE = """**PRIVATE. Third-party artwork without confirmed rights. Do not share.**
"""
README = """# Supervised sew-out samples

Nothing here has been sewn. No file is approved for production.

A qualified operator must watch every sample from the first stitch.

1. Sew the groups in order. Stop when a group shows a fault. Each later group only
   makes sense after the earlier ones are clean.
2. Files in `strict` contain no cuts and need no machine setting. Files in
   `experimental` are sorted by machine and need the setting on their record.
3. Check the file against `checksums.json` and trace the hoop.
4. Load the threads in the order of `thread_chart.csv`.
5. Sew on scrap with stabilizer, and fill in `operator_record.html`. Cloth and
   stabilizer on the record are a start from general practice. Write down what was used.
6. GROUP5
7. Compare the samples of the linework group and of the cloth group side by side. Within
   a group the files differ in one point only, so a difference on the cloth has one cause.
   Sew both samples of a pair on the same machine with the same jump count.
8. No file widens a shape against pull except the ones named after a cloth. Satin and
   fills will sew out narrower than drawn. The measured difference is the result we need.
9. Group 8 comes last, and only if the operator agrees after groups 1 to 4.
"""
GROUP5 = (
    "Group 5, the ornamental monogram, is a reference of the owner. Its packet is built\n"
    "   apart with `--private` and is not part of this folder.",
    "These are candidates of the owner's references. Sew them only after groups 1 to 4 of\n"
    "   the other folder are clean. The owner has not approved any change to a drawing.",
)
TABLE = (
    "| Order | Group | Sample | File for | Stitches | Threads | Cuts |",
    "|---:|---|---|---|---:|---:|---:|",
)
CHECKS = (
    "Every cut happened where listed. No extra cuts, stops or moves",
    "Measured width and height in mm against the design",
    "Largest gap or overlap between threads in mm",
    "Openings, narrow stems and small details that stayed readable",
    "Puckering, thread breaks, loose loops and tie security, front and back",
    "Visible line, ridge or hole row inside wide satin",
    "Photo IDs front and back with a ruler, disposition, operator signature and reviewer",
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
    return "; ".join(f"{k}: {' or '.join(sorted(v))}" for k, v in sorted(out.items()))


def widening(graph):
    fabric = graph.metrics.get("fabric")
    if not fabric:
        return "none, so expect satin and fills to sew out narrower than drawn"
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


def prepared(sample, raw, cfg):
    """The conversion of one sample, and the changes made to the drawing for it."""
    done = convert(raw, cfg, name=sample.case)
    graph, edits, notes = done.graph, [], []
    if sample.fabric:
        edits = [dict(op="fabric", name=sample.fabric)]
    elif sample.lines:
        lines = [o for o in graph.active if o.intent.technique in LINES]
        edits = [
            dict(op="set_technique", object=o.id, technique=sample.lines)
            for o in lines
            if o.intent.technique != sample.lines
        ]
    if edits:
        step = dict(parent_sha256=graph.sha256, edits=edits)
        done = convert(raw, cfg, name=sample.case, revisions=[step])
    if sample.offered:
        base = design_modes.candidate("fidelity", raw, graph)
        better = design_modes.optimized(raw, base)
        # Only what the candidate itself contains, step by step.
        steps, now = [], graph
        for p in better.proposals:
            if p.get("separate"):
                continue
            notes.append(p["title"])
            steps.append(dict(parent_sha256=now.sha256, edits=p["edits"]))
            now = design_modes.apply_edits(now, p["edits"])
        done = convert(raw, cfg, name=sample.case, revisions=steps)
        if done.graph.sha256 != better.graph.sha256:
            raise ValueError("the changed drawing differs from the offered candidate")
    return done, notes


def main(out, private=False):
    out.mkdir(parents=True, exist_ok=False)
    cases = {}
    for path in (PRIVATE,) if private else LISTS:
        rows = json.loads(path.read_text(encoding="utf-8"))
        rows = rows["cases"] if isinstance(rows, dict) else rows
        cases.update({c["id"]: c for c in rows})
    pages, index, plain = [], [], {}
    for sample in REFERENCES if private else SAMPLES:
        group, key, question = sample.group, sample.case, sample.question
        case = cases[key]
        raw = Path(case["file"]).read_bytes()
        if sha(raw) != case["sha256"]:
            raise ValueError("the artwork file has changed")
        config = case.get("config", {})
        cfg = InterpretConfig(
            width_mm=sample.width_mm or case.get("width_mm") or config["width_mm"],
            crop=tuple(case["crop"]) if case.get("crop") else None,
            exclude=tuple(map(tuple, case.get("exclude", ()))),
        )
        done, notes = prepared(sample, raw, cfg)
        if done.quality != "SUPPORTED":
            raise ValueError(f"{key} is not ready: {done.reasons}")
        doc, name = done.document, sample.name
        ways = [(p["object"]["id"], look(p)) for p in doc["plans"]]
        if sample.fabric and ways != plain[key]:
            raise ValueError(f"{name} differs from the plain file in more than fabric")
        if not sample.lines:
            plain.setdefault(key, ways)
        size = done.graph.width_mm, done.graph.height_mm
        hoop = case.get("hoop_mm") or (
            config.get("hoop_width", 100),
            config.get("hoop_height", 100),
        )
        limits = Profile(width=hoop[0], height=hoop[1])
        rights = CREDITS.get(key) or case.get("license") or "Project drawing"
        if private:
            rights = "Third-party artwork. Private. Rights are not confirmed"
        facts = {
            "Size": f"{size[0]:.1f} × {size[1]:.1f} mm",
            "Hoop": f"sewing field of at least {hoop[0]:g} × {hoop[1]:g} mm",
            "Cloth to start with": CLOTHS[sample.cloth],
            "Stabilizer to start with": BACKING,
            "Underlay": underlay(doc),
            "Pull compensation": widening(done.graph),
            "Changes to the drawing": "; ".join(notes)
            + (". The owner has not approved them" if notes else "none"),
            "Artwork": rights,
        }
        targets, blocked = {}, {}
        try:
            targets["strict"] = compile_planned(doc, limits)[0]
        except ValueError:
            for profile in PROFILES:
                if (
                    profile == "brother-pr1050x-j8"
                    and "brother-pr1050x-j5" in targets
                    and not sample.lines
                ):
                    # The usual count works. A second Brother file only invites mistakes.
                    # A pair to compare keeps both, so that one count fits both samples.
                    continue
                try:
                    targets[profile] = compile_controller(doc, profile, limits)[0]
                except ValueError as error:
                    blocked[profile] = str(error)
        if not targets:
            raise ValueError(f"{name} has no machine file: {blocked}")
        if group in (ONE, LETTER, AREA) and "strict" not in targets:
            raise ValueError(f"{name} needs cuts and does not belong in {group}")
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
            machine = MACHINES[profile]
            shown = {"Machine profile": f"{machine}. {settings}", **facts}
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
            (folder / "decoded_preview.svg").write_text(
                preview(actual["rows"], actual["points"], chart).replace(
                    "<svg", '<svg xmlns="http://www.w3.org/2000/svg"', 1
                ),
                encoding="utf-8",
                newline="\n",
            )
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
                shown,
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
                    **{k.lower().replace(" ", "_"): v for k, v in shown.items()},
                    stitches=count_of("STITCH"),
                    threads=len(chart),
                    expected_cuts=cuts,
                    blocked=blocked,
                    sha256=sha(data),
                )
            )
            print(name, profile, len(data), "bytes", cuts, "cuts")
    (out / "operator_records.html").write_text(
        HEAD + "".join(pages) + TAIL, encoding="utf-8", newline="\n"
    )
    (out / "index.json").write_text(json.dumps(index, indent=1), newline="\n")
    text = [PRIVATE_NOTE if private else "", README.replace("GROUP5", GROUP5[private])]
    text += TABLE
    for n, row in enumerate(index, 1):
        text.append(
            f"| {n} | {row['group']} | {row['sample']} | {row['target']} |"
            f" {row['stitches']} | {row['threads']} | {row['expected_cuts']} |"
        )
    if not private:
        text.append(
            "\nCredits: hibiscus and fishpatch. " + TWEMOJI + " All other artwork was"
            " drawn for this project."
        )
    (out / "README.md").write_text(
        "\n".join(text).lstrip() + "\n", encoding="utf-8", newline="\n"
    )


if __name__ == "__main__":
    main(Path(sys.argv[1]), "--private" in sys.argv[2:])
