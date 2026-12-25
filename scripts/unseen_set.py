"""Seal a set of customer pictures that nobody in development has seen.

    unseen_set.py seal FOLDER RIGHTS.json MANIFEST.json
    unseen_set.py check MANIFEST.json

Run by the person who chooses the pictures, not by a developer. See
docs/UNSEEN_ARTWORK_PROTOCOL.md. FOLDER holds one folder for each kind of artwork, with
the pictures inside. RIGHTS names for every picture who confirmed the rights and when:

    {"vector/rose.png": {"confirmed_by": "...", "date": "2027-01-15"}}

The manifest gets neutral names such as `u01`. Only its SHA-256, printed at the end,
goes to the developers before the run. Nothing is converted here, and nothing leaves the
computer.
"""

import hashlib
import json
import sys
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


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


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
        if p.suffix.lower() in (".png", ".jpg", ".jpeg")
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


if __name__ == "__main__":
    if len(sys.argv) == 5 and sys.argv[1] == "seal":
        seal(*sys.argv[2:])
    elif len(sys.argv) == 3 and sys.argv[1] == "check":
        check(sys.argv[2])
    else:
        raise SystemExit(__doc__)
