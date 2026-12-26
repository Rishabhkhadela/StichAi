"""Seal a set of customer pictures that nobody in development has seen.

    unseen_set.py ready FOLDER RIGHTS.json             what is still missing
    unseen_set.py seal FOLDER RIGHTS.json MANIFEST.json
    unseen_set.py check MANIFEST.json
    unseen_set.py groups MANIFEST.json OUTPUT          results by kind, level and size

The first three are for the person who chooses the pictures, not for a developer. See
docs/UNSEEN_ARTWORK_PROTOCOL.md. FOLDER holds one folder for each kind of artwork, with
the pictures inside. RIGHTS names for every picture who confirmed the rights and when,
how difficult it looks, and how wide in mm a customer would want it:

    {"vector/rose.png": {"confirmed_by": "...", "date": "2027-01-15",
                         "level": "medium", "wanted_mm": 80}}

The manifest gets neutral names such as `u01`. Only its SHA-256, printed at the end,
goes to the developers before the run. Nothing is converted here, and nothing leaves the
computer. `groups` only reads a finished run.
"""

import hashlib
import json
import re
import sys
from collections import Counter
from datetime import date
from pathlib import Path

from PIL import Image

KINDS = {
    "vector": "clean vector artwork",
    "flat": "high-resolution flat illustration",
    "sketch": "hand-drawn sketch",
    "traditional": "traditional decorative embroidery artwork",
    "lettering": "ornamental lettering",
    "photograph": "photograph of existing embroidery",
    "low": "low-resolution or noisy artwork",
}
LEAST = 3
SIZES = [50, 100, 150, 200]
# About thirty pictures. The rest of the balance leaves room for what customers send.
TOTAL = range(28, 33)
LEVELS = ("simple", "medium", "complex")
LEAST_LEVEL = 8
# Widths a customer asks for: up to a cap or chest, and a bag, a cushion or a back.
WANTED = 30, 400
SMALL, LARGE, LEAST_SIZE = 75, 125, 5
PICTURES = (".png", ".jpg", ".jpeg")


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def used_before(datasets=Path(__file__).parents[1] / "datasets"):
    """Hashes of all artwork that the repository names. It finds exact copies only."""
    return {
        sha
        for p in Path(datasets).rglob("*.json")
        for sha in re.findall("[0-9a-f]{64}", p.read_text("utf-8"))
    }


def missing(folder, rights, known=None):
    """Everything that keeps the set from being sealed, for the collector only."""
    folder = Path(folder).resolve()
    given = json.loads(Path(rights).read_text("utf-8"))
    files = [p for p in sorted(folder.rglob("*")) if p.is_file()]
    found = [p for p in files if p.suffix.lower() in PICTURES]
    out = [f"{p.name} is no PNG or JPEG" for p in files if p not in found]
    out += [
        f"{p.relative_to(folder).as_posix()} lies in no folder of a kind"
        for p in found
        if p.parent.parent != folder or p.parent.name not in KINDS
    ]
    if len(found) not in TOTAL:
        out.append(f"{len(found)} pictures, wanted {TOTAL[0]} to {TOTAL[-1]}")
    known, levels, wide = used_before() if known is None else known, Counter(), []
    names = {p.relative_to(folder).as_posix(): p for p in found}
    out += [
        f"rights name {k}, which is not there" for k in sorted(set(given) - set(names))
    ]
    for key, p in names.items():
        row = given.get(key) or {}
        if digest(p) in known:
            out.append(f"{key} was used in development")
        try:
            if date.fromisoformat(row.get("date")) > date.today():
                out.append(f"{key}: the rights are dated in the future")
        except (TypeError, ValueError):
            out.append(f"{key}: no date of the rights, such as 2027-01-15")
        if not str(row.get("confirmed_by") or "").strip(" .?-"):
            out.append(f"{key}: nobody confirmed the rights")
        if row.get("level") in LEVELS:
            levels[row["level"]] += 1
        else:
            out.append(f"{key}: level must be {', '.join(LEVELS)}")
        wanted = row.get("wanted_mm")
        if type(wanted) in (int, float) and WANTED[0] <= wanted <= WANTED[1]:
            wide.append(wanted)
        else:
            out.append(f"{key}: wanted_mm must be {WANTED[0]} to {WANTED[1]}")
    kinds = Counter(p.parent.name for p in found)
    out += [f"fewer than {LEAST} of {k}" for k in KINDS if kinds[k] < LEAST]
    out += [f"fewer than {LEAST_LEVEL} {k}" for k in LEVELS if levels[k] < LEAST_LEVEL]
    if sum(v <= SMALL for v in wide) < LEAST_SIZE:
        out.append(f"fewer than {LEAST_SIZE} wanted at most {SMALL} mm wide")
    if sum(v > LARGE for v in wide) < LEAST_SIZE:
        out.append(f"fewer than {LEAST_SIZE} wanted more than {LARGE} mm wide")
    return out


def judged(right):
    """What the collector said about a picture, in the words of the run."""
    out = {}
    if right.get("level"):
        out["class"] = right["level"]
    if right.get("wanted_mm"):
        # The run has four sizes. The one nearest to the wish is the main one.
        wanted = right["wanted_mm"]
        out.update(wanted_mm=wanted, main_mm=min(SIZES, key=lambda s: abs(s - wanted)))
    return out


def seal(folder, rights, manifest):
    folder, manifest = Path(folder).resolve(), Path(manifest)
    if manifest.exists():
        raise SystemExit("this set is sealed already")
    given = json.loads(Path(rights).read_text("utf-8"))
    names = {p.name for p in folder.iterdir() if p.is_dir()}
    if names - set(KINDS):
        raise SystemExit(f"unknown kinds: {sorted(names - set(KINDS))}")
    found = [
        p
        for kind in KINDS
        for p in sorted((folder / kind).glob("*"))
        if p.suffix.lower() in PICTURES
    ]
    few = [k for k in KINDS if sum(p.parent.name == k for p in found) < LEAST]
    if few:
        raise SystemExit(f"fewer than {LEAST} pictures: {few}")
    out, seen = [], {}
    for p in found:
        key = p.relative_to(folder).as_posix()
        right = given.get(key) or {}
        if not (right.get("confirmed_by") and right.get("date")):
            raise SystemExit(f"no confirmed rights for {key}")
        sha = digest(p)
        if sha in seen:
            raise SystemExit(f"{key} is the same picture as {seen[sha]}")
        seen[sha] = key
        with Image.open(p) as im:
            size = list(im.size)
        out.append(
            dict(
                file=str(p),
                sha256=sha,
                size_px=size,
                crop=[0, 0, *size],
                category=KINDS[p.parent.name],
                sizes_mm=SIZES,
                license="rights confirmed, private",
                rights=right,
                **judged(right),
            )
        )
    # The order says nothing about the pictures.
    out.sort(key=lambda c: c["sha256"])
    out = [dict(id=f"u{n:02}", title=f"u{n:02}", **c) for n, c in enumerate(out, 1)]
    text = json.dumps(dict(set="unseen", cases=out), indent=1, ensure_ascii=False)
    manifest.write_text(text, "utf-8", newline="\n")
    print(len(out), "pictures sealed. Give only this to the developers:")
    print(digest(manifest))


def check(manifest):
    cases = json.loads(Path(manifest).read_text("utf-8"))["cases"]
    wrong = [c["id"] for c in cases if digest(c["file"]) != c["sha256"]]
    if wrong:
        raise SystemExit(f"changed since the set was sealed: {wrong}")
    print(len(cases), "pictures unchanged", digest(manifest))


def groups(manifest, run):
    """Finished results in groups, each picture at its main size.

    A picture without a result counts as failed. No average hides a weak group.
    """
    from complex_summary import LIMIT_S, done, files_of, load, table

    data = json.loads(Path(manifest).read_text("utf-8"))["cases"]
    rows = {
        (r["id"], r["width_mm"]): r
        for r in load(Path(run))
        if r.get("mode", "fidelity") == "fidelity"
    }
    head = ["Pictures", f"Within {LIMIT_S} s", "Complete", "With a test file"]
    out = []
    for title, name in (
        ("Kind", lambda c: c["category"]),
        ("Level", lambda c: c.get("class", "not judged")),
        ("Main size", lambda c: f"{c.get('main_mm', 100)} mm"),
    ):
        body = {}
        for c in data:
            r = rows.get((c["id"], c.get("main_mm", 100)))
            ok = r is not None and done(r)
            line = body.setdefault(name(c), [0, 0, 0, 0])
            line[0] += 1
            line[1] += ok and r["seconds"] <= LIMIT_S
            line[2] += ok and r["native"] == "complete"
            line[3] += ok and bool(files_of(r)[1])
        out.append(table([title, *head], [[k, *v] for k, v in sorted(body.items())]))
    return "\n\n".join(out)


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "ready":
        open_ = missing(*sys.argv[2:])
        print("\n".join(open_) or "ready to be sealed")
        sys.exit(bool(open_))
    elif len(sys.argv) == 5 and sys.argv[1] == "seal":
        if missing(*sys.argv[2:4]):
            raise SystemExit("not ready. `ready` tells what is missing")
        seal(*sys.argv[2:])
    elif len(sys.argv) == 4 and sys.argv[1] == "groups":
        print(groups(*sys.argv[2:]))
    elif len(sys.argv) == 3 and sys.argv[1] == "check":
        check(sys.argv[2])
    else:
        raise SystemExit(__doc__)
