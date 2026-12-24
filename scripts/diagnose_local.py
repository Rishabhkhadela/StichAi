"""Everything needed to find out why a local conversion stopped, in one safe file.

    diagnose_local.py                    the computer only
    diagnose_local.py --root FOLDER      also the last conversions of this data folder

Works offline and changes nothing. The report holds no artwork, file names, project
names, folder paths, addresses or session tokens. Only known fields are copied.
"""

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import socket
import sqlite3
import struct
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services/local"))
import studio_runtime as runtime  # noqa: E402

LAST = 12
# Fields of a recorded event that may leave the computer. Everything else stays.
PLAIN = {"code", "reason", "timeout", "stage", "published", "errno", "winerror"}
PLAIN |= {"peak_kib", "free_mib", "exception", "python", "bits", "engine", "commit"}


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


def studio():
    """The version of this copy and of its packages, or what is missing."""
    try:
        return runtime.identity()
    except Exception as error:
        return dict(incomplete=type(error).__name__, run_with="<runtime> of the folder")


def measure():
    win = sys.platform == "win32"
    node = version("node")
    report = dict(
        native_windows="PENDING" if win else "BLOCKED",
        system=f"{platform.system()} {platform.release()} {platform.version()}",
        python=platform.python_version(),
        bits=struct.calcsize("P") * 8,
        python_supported=sys.version_info[:2] == (3, 12)
        and struct.calcsize("P") == 8
        and platform.machine().lower() in ("amd64", "x86_64"),
        node=node,
        node_supported=bool(node and node.split(".")[0] in {"22", "24"}),
        npm=version("npm.cmd" if win else "npm"),
        studio=studio(),
        processors=os.cpu_count(),
        free_memory_mib=runtime.free_memory(),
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


def moment(stamp):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(stamp))


def clean(kind, stamp, info):
    """One recorded event with its known, simple fields only."""
    row = dict(time=moment(stamp), event=str(kind)[:30])
    for k, v in info.items():
        if k in PLAIN and (v is None or type(v) in (int, float, bool)):
            row[k] = v
        elif k in PLAIN and re.fullmatch(r"[\w.:-]{1,60}", str(v)):
            row[k] = str(v)
        elif k == "trace" and isinstance(v, list):
            # File and function names of the program, never a folder.
            row[k] = [
                [
                    re.sub(r"[^\w.<>]", "?", str(x).replace("\\", "/").split("/")[-1])[
                        :60
                    ]
                    for x in f
                ]
                for f in v[-6:]
            ]
    return row


def files(root, key, status, result):
    """Whether the results of a conversion were published, and are still intact."""
    folder = root / (key + ".out")
    if not folder.is_dir():
        return dict(published=False, unexpected=status == "done")
    try:
        listed = json.loads(result)["files"]
        broken = 0
        for name, checksum in listed.items():
            file = folder / Path(name).name
            good = file.is_file() and not file.is_symlink()
            broken += (
                not good or hashlib.sha256(file.read_bytes()).hexdigest() != checksum
            )
        return dict(published=True, files=len(listed), damaged=broken)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return dict(published=True, files=None, damaged="no readable list of files")


def conversions(root):
    """The last conversions, newest first. The database is opened read-only."""
    file = root / "studio.sqlite3"
    if not file.is_file():
        return dict(found=False)
    try:
        db = sqlite3.connect(file.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)
        try:
            jobs = db.execute(
                "SELECT id,created,engine,status,stage,result FROM jobs"
                " ORDER BY rowid DESC LIMIT ?",
                (LAST,),
            ).fetchall()
            totals = dict(
                db.execute(
                    "SELECT status,count(*) FROM jobs GROUP BY status"
                ).fetchall()
            )
            told = {
                j[0]: db.execute(
                    "SELECT kind,stamp,info FROM worker_events WHERE job=? ORDER BY rowid",
                    (j[0],),
                ).fetchall()
                for j in jobs
            }
        finally:
            db.close()
    except sqlite3.Error as error:
        return dict(found=True, unreadable=type(error).__name__)
    rows = []
    for number, (key, created, engine, status, stage, result) in enumerate(jobs, 1):
        events = [(k, t, json.loads(i)) for k, t, i in told[key]]
        why = runtime.explain(status, stage, [dict(i, kind=k) for k, _, i in events])
        beats = [i for k, _, i in events if k == "heartbeat"]
        free = [b["free_mib"] for b in beats if b.get("free_mib") is not None]
        kinds = {k for k, _, _ in events}
        rows.append(
            dict(
                number=number,
                started=moment(created),
                engine=str(engine)[:20],
                status=status,
                stage=str(stage)[:40],
                cause=why["cause"] if why else None,
                message=why["title"] if why else None,
                worker_exit_code=next(
                    (i.get("code") for k, _, i in events[::-1] if k == "exit"), None
                ),
                cancelled_by_user="cancel_requested" in kinds,
                time_limit_seconds=next(
                    (i.get("timeout") for k, _, i in events if k == "starting"), None
                ),
                time_limit_reached=stage == "TIMEOUT",
                studio_closed_during_it=stage == "INTERRUPTED",
                peak_memory_mib=max((b.get("peak_kib") or 0 for b in beats), default=0)
                // 1024
                or None,
                least_free_memory_mib=min(free, default=None),
                results=files(root, key, status, result),
                events=[clean(k, t, i) for k, t, i in events if k != "heartbeat"],
            )
        )
    try:
        disk = shutil.disk_usage(root).free // 2**20
    except OSError:
        disk = None
    return dict(found=True, totals=totals, free_disk_mib=disk, last=rows)


# Crashes of Python and Node, low memory and unexpected restarts. Names of other
# programs are left out.
WINDOWS = r"""
$from = (Get-Date).AddDays(-7); $rows = @()
$want = @(
 @{LogName='Application'; ProviderName='Application Error'; StartTime=$from},
 @{LogName='System'; ProviderName='Microsoft-Windows-Resource-Exhaustion-Detector'; StartTime=$from},
 @{LogName='System'; ProviderName='Microsoft-Windows-Kernel-Power'; Id=41; StartTime=$from},
 @{LogName='System'; ProviderName='EventLog'; Id=6008; StartTime=$from})
foreach ($w in $want) {
 try { foreach ($e in Get-WinEvent -FilterHashtable $w -MaxEvents 40 -ErrorAction Stop) {
  $r = @{time=$e.TimeCreated.ToString('yyyy-MM-dd HH:mm:ss'); id=$e.Id; source=$e.ProviderName}
  if ($e.ProviderName -eq 'Application Error') {
   $r.program = [string]$e.Properties[0].Value; $r.module = [string]$e.Properties[3].Value
   $r.code = [string]$e.Properties[6].Value }
  $rows += New-Object PSObject -Property $r } } catch {} }
ConvertTo-Json -Compress -InputObject @($rows)
"""


def windows_log():
    if sys.platform != "win32":
        return None
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", WINDOWS],
            capture_output=True,
            text=True,
            timeout=60,
        ).stdout
        found = json.loads(out or "[]")
    except (OSError, ValueError, subprocess.SubprocessError):
        return dict(readable=False)
    rows, others = [], 0
    for e in found:
        program = str(e.get("program") or "")
        if program and not re.fullmatch(r"(?i)(python\w*|node)\.exe", program):
            others += 1
            continue
        keep = dict(time=str(e["time"]), source=str(e["source"]), id=e["id"])
        for k in ("program", "module", "code"):
            if e.get(k) and re.fullmatch(r"[\w.-]{1,60}", str(e[k])):
                keep[k] = str(e[k])
        rows.append(keep)
    return dict(readable=True, days=7, events=rows, crashes_of_other_programs=others)


def summary(report):
    """What a person should read first."""
    c = report["computer"]
    lines = [
        f"Python {c['python']} ({c['bits']}-bit), Node {c['node'] or 'not found'}, "
        f"{c['free_memory_mib']} MiB memory free"
    ]
    if not c["python_supported"]:
        lines.append("PROBLEM: Studio needs 64-bit Python 3.12.")
    if "incomplete" in c["studio"]:
        lines.append("This Python is not the one of Studio, or setup is incomplete.")
    if not c["node_supported"]:
        lines.append("PROBLEM: Setup needs Node 22 or 24.")
    data = report["conversions"]
    if data and not data["found"]:
        lines.append("This folder holds no Studio data. Check --root.")
    for row in (data or {}).get("last", ()):
        text = f"{row['started']}  {row['status']}"
        if row["cause"]:
            code = row["worker_exit_code"]
            text += f": {row['message']} [{row['cause']}, exit code {code}]"
        lines.append(text)
    log = report["windows_log"]
    if log and log.get("events"):
        lines.append(f"Windows recorded {len(log['events'])} related events in 7 days.")
    return lines


def main():
    ask = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ask.add_argument("--root", type=Path, help="the data folder of Studio")
    ask.add_argument("--out", type=Path, help="name of the new report file")
    a = ask.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")
    report = dict(
        format="stitchai-local-diagnostic-2",
        made=moment(time.time()),
        computer=measure(),
        conversions=conversions(a.root.expanduser()) if a.root else None,
        windows_log=windows_log(),
    )
    dest = a.out or Path(time.strftime("StitchAI-diagnostic-%Y%m%d-%H%M%S.json"))
    with dest.open("x", encoding="utf8") as stream:
        json.dump(report, stream, indent=2)
    print(*summary(report), sep="\n")
    print("Report:", dest.name)


if __name__ == "__main__":
    main()
