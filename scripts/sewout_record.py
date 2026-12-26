"""Records of the first five supervised sew-outs, and what may be sewn next.

    sewout_record.py state PACKETS RECORDS          what is sewn, and what may come next
    sewout_record.py blank PACKETS RECORDS SAMPLE   an empty form for the next sample

PACKETS is a folder made by object_sewout.py. It is only read. RECORDS is a folder
elsewhere. Every sewing gets a folder of its own there, such as `counter-1`, with
`record.json`, a sheet to print, and the photographs.

The order is fixed: counter, leaf, capital, disc, panel. A sample opens only when the one
before it was sewn without a fault and its record is complete. Everything else in the
packets waits for all five. See docs/SEWOUT_RECORDS.md.

This script checks that a record is whole and fits its packet. It cannot know whether
somebody really sewed. Nothing here fills in a value for the operator.
"""

import hashlib
import json
import math
import re
import sys
from datetime import date
from html import escape
from pathlib import Path

from PIL import Image

SCHEMA = "sewout-record-1"
ORDER = ("counter", "leaf", "capital", "disc", "panel")
TITLES = dict(
    counter="Counter",
    leaf="Leaf",
    capital="Capital lettering",
    disc="Disc",
    panel="Panel",
)
# Words that fill a cell without saying anything.
EMPTY = {
    "",
    "-",
    "--",
    "?",
    "x",
    "n/a",
    "na",
    "none",
    "unknown",
    "tbd",
    "todo",
    "pending",
}
# Smaller pictures show no threads.
PHOTO_PIXELS = 800

# Every field once: name, kind, what to write. The form, the blank record and the check
# all come from here.
BEFORE = (
    ("operator", "text", "Name or initials"),
    ("operator_qualification", "text", "Training or years on this machine"),
    ("sewn_on", "date", "Day of the sewing, as 2027-01-31"),
    ("machine_model", "text", "Maker, model and firmware"),
    ("hoop", "text", "Hoop and its clear field in mm"),
    ("fabric", "text", "Material, weight, knit or weave"),
    ("stabilizer", "text", "Kind and layers. Write 'no stabilizer' if there was none"),
    ("needle", "text", "System, point and size"),
    ("thread", "text", "Brand, material, weight and color, and the bobbin thread"),
    ("speed_per_minute", "count", "Stitches per minute"),
    (
        "sewn_file_sha256",
        "sha",
        "Of the file that the machine got, taken from that file",
    ),
)
# Written down before the first stitch. The project has no tested tolerances to offer.
LIMITS = (
    ("limit_thread_breaks", "count", "Most thread breaks that are acceptable"),
    ("limit_gap_mm", "mm", "Widest acceptable gap where cloth shows"),
    ("limit_pull_mm", "mm", "Largest acceptable shift of an edge"),
    ("limit_registration_mm", "mm", "Largest acceptable misfit between parts"),
)
AFTER = (
    ("thread_breaks", "count", "Number of breaks. 0 if there was none"),
    ("widest_gap_mm", "mm", "Widest gap inside the design where cloth shows"),
    ("pull_distortion_mm", "mm", "Largest shift of a sewn edge against the plan"),
    ("registration_mm", "mm", "Largest misfit between parts that should meet"),
    ("finished_width_mm", "mm", "Measured after the hoop is off"),
    ("finished_height_mm", "mm", "Measured after the hoop is off"),
    (
        "other_faults",
        "faults",
        "A list. Puckering, loops, a closed opening. [] if none",
    ),
    ("answer", "text", "Answer to the question of this sample, in words"),
    ("result", "result", "'clean' or 'fault', decided by the operator"),
)
PHOTOS = (("photo_front", "Front, with a ruler"), ("photo_back", "Back, with a ruler"))
FIELDS = BEFORE + LIMITS + AFTER
MEASURED = dict(
    thread_breaks="limit_thread_breaks",
    widest_gap_mm="limit_gap_mm",
    pull_distortion_mm="limit_pull_mm",
    registration_mm="limit_registration_mm",
)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def packet(packets, sample):
    """One untouched packet: its folder, the hash of its machine file and its size."""
    rows = json.loads(Path(packets, "index.json").read_text("utf-8"))
    found = [r for r in rows if r["sample"] == sample and r["target"] == "strict"]
    if len(found) != 1:
        raise SystemExit(f"the packets hold no single strict file for {sample}")
    folder = Path(packets, found[0]["folder"])
    sums = json.loads((folder / "checksums.json").read_text("utf-8"))
    wrong = [
        n
        for n, s in sums.items()
        if not (folder / n).exists() or digest(folder / n) != s
    ]
    if wrong or sums.get("design.dst") != found[0]["sha256"]:
        raise SystemExit(f"the packet of {sample} was changed: {wrong or 'design.dst'}")
    size = re.findall("[0-9.]+", found[0]["size"])
    return dict(
        folder=folder,
        sha256=sums["design.dst"],
        size_mm=(float(size[0]), float(size[1])),
        question=found[0]["question"],
        files=set(sums.values()),
    )


def _wrong(kind, value):
    """What is wrong with one value, or None."""
    if value is None:
        return "is empty"
    if kind == "text":
        if not isinstance(value, str) or value.strip().lower() in EMPTY:
            return "says nothing"
    elif kind == "date":
        try:
            if date.fromisoformat(value) > date.today():
                return "lies in the future"
        except (TypeError, ValueError):
            return "is no date such as 2027-01-31"
    elif kind == "sha":
        if not isinstance(value, str) or not re.fullmatch(
            "[0-9a-f]{64}", value.lower()
        ):
            return "is no SHA-256"
    elif kind == "count":
        if type(value) is not int or value < 0:
            return "is no whole number"
    elif kind == "mm":
        number = type(value) in (int, float) and math.isfinite(value)
        if not number or value < 0:
            return "is no measure in mm"
    elif kind == "faults":
        if not isinstance(value, list) or any(_wrong("text", v) for v in value):
            return "is no list of words"
    elif value not in ("clean", "fault"):
        return "must be 'clean' or 'fault'"
    return None


def _photo(folder, given, known):
    """Check one photograph. Returns its hash, or what is wrong with it."""
    if not isinstance(given, dict) or not given.get("file") or not given.get("sha256"):
        return None, "is missing"
    name = given["file"]
    if not isinstance(name, str) or Path(name).name != name:
        return None, "must lie beside the record"
    at = folder / name
    if not at.is_file():
        return None, f"has no file {name}"
    sha = digest(at)
    if sha != str(given["sha256"]).lower():
        return None, "is another file than the one with this checksum"
    if sha in known:
        return None, "is a file of the packet or was used before"
    try:
        with Image.open(at) as im:
            im.load()
            side = max(im.size)
    except (OSError, ValueError, Image.DecompressionBombError):
        return None, "is no readable picture"
    if side < PHOTO_PIXELS:
        return None, f"is smaller than {PHOTO_PIXELS} pixels"
    return sha, None


def check(folder, sample, number, plan, used=(), test=False):
    """Read one record. Gives `clean`, `fault` or `incomplete`, and why.

    `test` lets the automatic tests use records that are marked as invented. The
    commands never set it, so such a record can open nothing.
    """
    folder = Path(folder)
    try:
        record = json.loads((folder / "record.json").read_text("utf-8"))
        if not isinstance(record, dict):
            raise ValueError
    except (OSError, ValueError):
        return dict(state="incomplete", why=["there is no readable record.json"])
    why, faults = [], []
    marked = "test_data" in record
    if marked and not test:
        why.append("test_data: this record is invented and counts for nothing")
    head = dict(schema=SCHEMA, sample=sample, attempt=number)
    why += [f"{k} must be {v!r}" for k, v in head.items() if record.get(k) != v]
    names = {f[0] for f in FIELDS} | {p[0] for p in PHOTOS} | set(head)
    names |= {"changed_since_last", "notes", "test_data"}
    why += [f"{k} is no field of this form" for k in sorted(set(record) - names)]
    broken = set()
    for name, kind, _ in FIELDS:
        wrong = _wrong(kind, record.get(name))
        if wrong:
            broken.add(name)
            why.append(f"{name} {wrong}")
    if number > 1 and _wrong("text", record.get("changed_since_last")):
        why.append("changed_since_last must say what was done otherwise this time")
    if "speed_per_minute" not in broken and not 1 <= record["speed_per_minute"] <= 2000:
        why.append("speed_per_minute is no speed of an embroidery machine")
    if "sewn_file_sha256" not in broken:
        if record["sewn_file_sha256"].lower() != plan["sha256"]:
            why.append("sewn_file_sha256 names another file than the one in the packet")
    shrink = []
    for name, planned in zip(
        ("finished_width_mm", "finished_height_mm"), plan["size_mm"], strict=True
    ):
        if name in broken:
            continue
        if not planned / 2 <= record[name] <= planned * 2:
            why.append(
                f"{name} does not fit the planned {planned:.1f} mm. Is it in mm?"
            )
        shrink.append(round(record[name] - planned, 2))
    known, photos = set(plan["files"]) | set(used), []
    for name, _ in PHOTOS:
        sha, wrong = _photo(folder, record.get(name), known)
        if wrong:
            why.append(f"{name} {wrong}")
        else:
            known.add(sha)
            photos.append(sha)
    out = dict(photos=photos, day=record.get("sewn_on"), test=marked)
    if why:
        return dict(out, state="incomplete", why=why)
    if record["result"] == "fault":
        faults.append("the operator found a fault")
    faults += record["other_faults"]
    faults += [
        f"{name} is {record[name]}, and the limit was {record[limit]}"
        for name, limit in MEASURED.items()
        if record[name] > record[limit]
    ]
    state = "fault" if faults else "clean"
    return dict(out, state=state, why=faults, size_against_plan_mm=shrink)


def attempts(records, sample):
    """The folders of one sample in the order of sewing."""
    found = []
    for p in Path(records).glob(f"{sample}-*"):
        number = p.name.removeprefix(sample + "-")
        if p.is_dir() and re.fullmatch("[1-9][0-9]*", number):
            found.append((int(number), p))
    return sorted(found)


def state(packets, records, test=False):
    """Where the five samples stand. The latest sewing of each one decides."""
    rows, used, open_, before = [], set(), True, None
    for sample in ORDER:
        plan = packet(packets, sample)
        row = dict(sample=sample, sha256=plan["sha256"], sewings=[])
        rows.append(row)
        last = None
        for expected, (number, folder) in enumerate(attempts(records, sample), 1):
            last = check(folder, sample, number, plan, used, test)
            used.update(last.pop("photos", ()))
            if number != expected:
                last["state"] = "incomplete"
                last["why"].append(f"the sewing with number {expected} is missing")
            elif not open_:
                last["state"] = "incomplete"
                last["why"].append("sewn before the samples ahead of it were clean")
            elif before and last["state"] != "incomplete" and last["day"] < before:
                last["state"] = "incomplete"
                last["why"].append("sewn on an earlier day than the sample ahead of it")
            row["sewings"].append(dict(folder=folder.name, **last))
        row["state"] = (
            ("open" if last is None else last["state"]) if open_ else "locked"
        )
        before = last["day"] if last and last["state"] == "clean" else before
        open_ = row["state"] == "clean"
    states = [r["state"] for r in rows]
    sewn = [s for r in rows for s in r["sewings"] if s["state"] in ("clean", "fault")]
    physical = (
        "BLOCKED, no real record exists"
        if not sewn
        else "TEST DATA, says nothing"
        if any(s["test"] for s in sewn)
        else "STOPPED, a sample has a fault"
        if "fault" in states
        else "FIRST FIVE CLEAN, on this machine and material only"
        if set(states) == {"clean"}
        else "UNFINISHED"
    )
    turn = next((r["sample"] for r in rows if r["state"] != "clean"), None)
    return dict(
        physical=physical,
        next=turn,
        later_packets="locked" if turn else "the owner and the operator decide",
        samples=rows,
    )


def form(sample, number, plan):
    """The sheet to print. Every cell is empty except what the packet itself says."""
    from sew_sheets import HEAD, TAIL, table

    width, height = plan["size_mm"]
    drawing = (plan["folder"] / "decoded_preview.svg").read_text("utf-8")
    html = f"""<section>{drawing}<strong>EXPERIMENTAL · NOT SEWN YET</strong>
<h1>{ORDER.index(sample) + 1}. {TITLES[sample]} · sewing {number}</h1>
<p><b>{escape(plan["question"])}</b> Planned size {width:.1f} × {height:.1f} mm.</p>
<p>The packet names this checksum: <code>{plan["sha256"]}</code></p>
<p>Qualified operator only. Use scrap, check the checksum of the file on the machine,
trace the hoop, and watch every stitch. Stop at any surprise. An empty cell means that
the sample does not count. Copy everything into record.json afterwards.</p>"""
    for title, fields in (
        ("Before the first stitch", BEFORE),
        ("Limits, written down before the first stitch", LIMITS),
        ("After the hoop is off", AFTER),
    ):
        rows = [(name, text, None) for name, _, text in fields]
        html += f"<h2>{title}</h2>" + table(
            ["Field", "What to write", "Observed"], rows
        )
    if number > 1:
        text = "What was done otherwise than last time. Change one thing only"
        html += table(["Field", "", "Observed"], [("changed_since_last", text, None)])
    rows = [(name, text, None, None) for name, text in PHOTOS]
    html += table(["Photograph", "", "File name", "SHA-256"], rows)
    html += table(["Signature of the operator", "Reviewed by"], [(None, None)])
    return HEAD + html + "</section>" + TAIL


def blank(packets, records, sample):
    """An empty form for the sample whose turn it is. Nothing is overwritten."""
    if sample not in ORDER:
        raise SystemExit(f"the first samples are {', '.join(ORDER)}")
    if Path(records).resolve().is_relative_to(Path(packets).resolve()):
        raise SystemExit("keep the records outside the packets, which never change")
    now = state(packets, records)
    row = now["samples"][ORDER.index(sample)]
    if row["state"] == "locked":
        raise SystemExit(f"{sample} is locked. {now['next']} comes first")
    if row["state"] == "clean":
        raise SystemExit(f"{sample} is done")
    if row["state"] == "incomplete":
        raise SystemExit(f"finish the record in {row['sewings'][-1]['folder']} first")
    number = len(row["sewings"]) + 1
    folder = Path(records, f"{sample}-{number}")
    folder.mkdir(parents=True, exist_ok=False)
    record = dict(schema=SCHEMA, sample=sample, attempt=number)
    record |= {name: None for name, *_ in FIELDS}
    record |= {name: dict(file=None, sha256=None) for name, _ in PHOTOS}
    record |= dict(notes="", **(dict(changed_since_last=None) if number > 1 else {}))
    text = json.dumps(record, indent=1) + "\n"
    (folder / "record.json").write_text(text, "utf-8", newline="\n")
    sheet = form(sample, number, packet(packets, sample))
    (folder / "sheet.html").write_text(sheet, "utf-8", newline="\n")
    return folder


def main(args):
    if len(args) == 3 and args[0] == "state":
        now = state(*args[1:])
        print(json.dumps(now, indent=1, ensure_ascii=False))
        bad = {"fault", "incomplete"} & {
            s["state"] for r in now["samples"] for s in r["sewings"][-1:]
        }
        return 1 if bad else 0
    if len(args) == 4 and args[0] == "blank":
        print("empty form in", blank(*args[1:]))
        return 0
    raise SystemExit(__doc__)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
