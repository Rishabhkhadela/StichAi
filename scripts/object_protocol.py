"""Freeze the object evaluation, or check that nothing changed since.

python scripts/object_protocol.py freeze RECORD.json
python scripts/object_protocol.py check RECORD.json

The record names the commit, the rules, the code and the library versions of one later
evaluation. This script never opens a picture, a manifest or an independent case.
"""

import hashlib
import json
import platform
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = ROOT / "docs/schemas/object-evaluation-protocol.json"
CODE = (
    "packages/embroidery-engine/src/stitchai_engine",
    "services/api/stitchai_api",
    "services/local",
    "scripts/object_benchmark.py",
    "scripts/object_evaluate.py",
    "scripts/complex_challenge.py",
)


def git(*args):
    return subprocess.run(
        ["git", "-C", str(ROOT), *args], capture_output=True, text=True, check=True
    ).stdout.strip()


def digest(data):
    # Line endings depend on the checkout, not on the content.
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def code_hash():
    total = hashlib.sha256()
    files = []
    for name in CODE:
        path = ROOT / name
        files += [path] if path.is_file() else sorted(path.rglob("*.py"))
    for path in sorted(files, key=lambda p: p.relative_to(ROOT).as_posix()):
        total.update(path.relative_to(ROOT).as_posix().encode())
        total.update(digest(path.read_bytes()).encode())
    return total.hexdigest()


def limits():
    """The limits the code really uses. They must equal the written ones."""
    from stitchai_engine import object_conversion as c
    from stitchai_engine.object_digitizer import TARGET

    return dict(
        missing_share_at_most=c.MISSING,
        extra_share_at_most=c.EXTRA,
        wrong_color_share_at_most=c.WRONG_COLOR,
        thread_color_difference_at_most=c.THREAD_COLOR,
        object_coverage_at_least=TARGET,
    )


def state():
    rules = json.loads(PROTOCOL.read_text(encoding="utf-8"))
    used, written = limits(), rules["supported_needs"]
    wrong = [k for k, v in used.items() if written[k] != v]
    if wrong:
        raise SystemExit("the protocol and the code disagree on: " + ", ".join(wrong))
    return dict(
        protocol=rules["name"],
        protocol_sha256=digest(PROTOCOL.read_bytes()),
        commit=git("rev-parse", "HEAD"),
        code_sha256=code_hash(),
        python=platform.python_version(),
        libraries={k: version(k) for k in ("numpy", "Pillow", "shapely")},
    )


def main(action, record):
    record = Path(record)
    if action == "freeze":
        if git("status", "--porcelain", "--untracked-files=no"):
            raise SystemExit("commit all changes first")
        with record.open("x", encoding="utf-8", newline="\n") as f:
            json.dump(dict(state(), independent_run="not authorized"), f, indent=1)
        print("frozen at", git("rev-parse", "--short", "HEAD"))
    elif action == "check":
        saved = json.loads(record.read_text(encoding="utf-8"))
        changed = [k for k, v in state().items() if saved.get(k) != v]
        if changed:
            raise SystemExit("the freeze has ended. Changed: " + ", ".join(changed))
        print("unchanged")
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
