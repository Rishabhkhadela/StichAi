"""Collect the two fixed development PNGs locally. No upload or Studio changes."""

import argparse
import os
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

APPROVED = {
    "c69616939ca2e4c2fcb3a5788654ca667b48ce2c1d7b6972571e4f84f7403409": "four-color.png",
    "6eda24761c286551e6dc35245b339aa35f268de9a5aa80a4082566f8c979f36d": "version6.png",
}


def collect(root, output):
    if not root.is_dir():
        raise FileNotFoundError(root)
    found = {}
    for base, dirs, files in os.walk(root):
        dirs[:] = sorted(
            d
            for d in dirs
            if d
            not in {".git", ".venv", "node_modules", ".next", "__pycache__", "runtime"}
            and not (Path(base) / d).is_symlink()
            and not getattr(Path(base) / d, "is_junction", lambda: False)()
        )
        for name in sorted(files):
            path = Path(base) / name
            if path.suffix.lower() not in {".png", ".src"} or path.is_symlink():
                continue
            try:
                if path.stat().st_size > 8 * 1024 * 1024 or not path.is_file():
                    continue
                data = path.read_bytes()
            except OSError:
                continue
            label = APPROVED.get(sha256(data).hexdigest())
            if label and label not in found:
                found[label] = data
                print("Matched", label, path)
        if len(found) == len(APPROVED):
            break
    missing = set(APPROVED.values()) - found.keys()
    if missing:
        raise FileNotFoundError(
            "Missing approved bytes for " + ", ".join(sorted(missing))
        )
    with ZipFile(output, "x") as archive:
        for label, data in sorted(found.items()):
            archive.writestr(label, data)
    with ZipFile(output) as archive:
        if {
            sha256(archive.read(label)).hexdigest(): label
            for label in archive.namelist()
        } != APPROVED:
            raise ValueError("ZIP verification failed")
    print("Verified", output.resolve())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=Path(r"D:\Stich"))
    parser.add_argument("--out", type=Path, default=Path("StitchAI-botanicals.zip"))
    args = parser.parse_args()
    collect(args.root, args.out)
