"""Sanitized, offline preflight. Does not inspect any project, session or customer file."""

import json
import platform
import re
import shutil
import socket
import sqlite3
import struct
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def version(program):
    path = shutil.which(program)
    if path:
        try:
            result = subprocess.run(
                [path, "--version"],
                capture_output=True,
                text=True,
                timeout=10,
                check=True,
            )
            if re.fullmatch(r"v?\d+\.\d+\.\d+", result.stdout.strip()):
                return result.stdout.strip().lstrip("v")
        except (OSError, subprocess.SubprocessError, UnicodeError):
            pass
    return None


def measure():
    win = sys.platform == "win32"
    node = version("node")
    report = dict(
        native_windows="PENDING" if win else "BLOCKED",
        python=platform.python_version(),
        bits=struct.calcsize("P") * 8,
        python_supported=sys.version_info[:2] == (3, 12)
        and struct.calcsize("P") == 8
        and platform.machine().lower() in ("amd64", "x86_64"),
        node=node,
        node_supported=bool(node and node.split(".")[0] in {"22", "24"}),
        npm=version("npm.cmd" if win else "npm"),
        manual_checks={
            k: "PENDING"
            for k in "setup launch open_browser spawn convert edit undo redo cancel restart backup restore shutdown file_lock_recovery port_collision_recovery".split()
        },
    )
    try:
        with TemporaryDirectory(prefix="Studio પરીક્ષણ ") as temp:
            db = Path(temp) / "probe.sqlite3"
            c = sqlite3.connect(db)
            try:
                c.execute("create table t(x)")
                c.execute("insert into t values(1)")
                c.commit()
            finally:
                c.close()
            c = sqlite3.connect(db)
            try:
                report["unicode_sqlite"] = c.execute("select x from t").fetchone() == (
                    1,
                )
            finally:
                c.close()
    except (OSError, sqlite3.Error):
        report["unicode_sqlite"] = False
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", 8765))
            report["default_port_available"] = True
        except OSError:
            report["default_port_available"] = False
    return report


if __name__ == "__main__":
    dest = Path("StitchAI-128-diagnostic.json")
    with dest.open("x", encoding="utf8") as stream:
        json.dump(measure(), stream, indent=2)
    print(dest.name)
