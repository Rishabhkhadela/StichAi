"""Run only with a freshly set up, disposable Studio data root. No external requests."""

import argparse
import hashlib
import json
import os
import platform
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from contextlib import closing, contextmanager
from io import BytesIO
from pathlib import Path

HERE = Path(__file__).resolve().parent


def check(value):
    if not value:
        raise RuntimeError("Smoke assertion failed")


def run(root, port, report):
    sys.path.insert(0, str(HERE))
    import local

    local.runtime_check()
    from PIL import Image
    from stitchai_engine.dst_reader import decode
    from stitchai_engine.grid_planning import compile_planned
    from stitchai_engine.machine_export import Profile
    from stitchai_engine.stai import parse, verify
    from studio_runtime import identity

    report["runtime"] = identity()
    session = root / "session.json"
    report["step"] = "Verify disposable data folder"
    check(
        not session.exists()
        and not list(root.glob("*.src"))
        and (root / "studio.sqlite3").is_file()
    )
    with closing(sqlite3.connect(root / "studio.sqlite3")) as db:
        for table in ["briefs", "jobs"]:
            check(db.execute("SELECT count(*) FROM " + table).fetchone()[0] == 0)
    client = urllib.request.build_opener(
        urllib.request.ProxyHandler({}), local.LocalOnly()
    )

    @contextmanager
    def server():
        report["step"] = "Start Studio"
        start = time.perf_counter()
        proc = subprocess.Popen(
            [
                sys.executable,
                "-I",
                str(HERE / "local.py"),
                "start",
                "--root",
                str(root),
                "--no-browser",
                "--port",
                str(port),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            for _ in range(600):
                if session.exists():
                    break
                check(proc.poll() is None)
                time.sleep(0.1)
            local.require_owner(root)
            actual, token = local.session_state(root)
            check(actual == port)

            def call(route, data=None, binary=False):
                raw = isinstance(data, bytes)
                r = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/" + route,
                    data if raw or data is None else json.dumps(data).encode(),
                    headers={
                        "Authorization": "Bearer " + token,
                        "Content-Type": "image/png" if raw else "application/json",
                    },
                )
                with client.open(r, timeout=15) as res:
                    b = res.read()
                return b if binary else json.loads(b)

            try:
                check(call("ready")["ready"])
                report.setdefault("startup_s", []).append(time.perf_counter() - start)
                yield call
            finally:
                if proc.poll() is None:
                    call("stop", {})
                check(proc.wait(25) == 0 and not session.exists())
                report["shutdowns"] = report.get("shutdowns", 0) + 1
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(10)

    with server() as call:
        report["step"] = "Create creative project"
        project = (
            "creative/"
            + call("creative", dict(name="Smoke", description="Simple patch"))["id"]
        )
        buf = BytesIO()
        Image.new("RGBA", (120, 60), "red").save(buf, "PNG")
        source = call(project + "/art", buf.getvalue())
        art = project + "/art/" + source["id"]
        report["step"] = "Approval gate"
        try:
            call(art + "/digitize", {})
        except urllib.error.HTTPError as exc:
            check(exc.code == 409)
        else:
            raise RuntimeError
        report["preflight"] = call(
            art + "/decide", dict(action="approve", hash=source["hash"])
        )
        report["step"] = "Convert sample"
        start = time.perf_counter()
        job = "jobs/" + call(art + "/digitize", {})["id"] + "/"
        for _ in range(800):
            row = call("jobs")[0]
            if row["status"] in ("done", "failed", "cancelled"):
                break
            time.sleep(0.25)
        report["conversion_s"] = time.perf_counter() - start
        report["worker_status"] = row["status"]
        report["worker_stage"] = row["stage"]
        diag = report["diagnostics"] = call(job + "diagnostics")
        check(diag["published"] and any(e["kind"] == "started" for e in diag["events"]))
        report["step"] = "Verify published files"
        start = time.perf_counter()
        hashes = json.loads(row["result"])["files"]
        for name in ["technical.png", "realistic.png", "design.stai", "design.dst"]:
            data = call(job + name, binary=True)
            check(hashlib.sha256(data).hexdigest() == hashes[name])
            if name.endswith(".png"):
                Image.open(BytesIO(data)).verify()
            elif name.endswith(".stai"):
                doc = verify(parse(data))
            else:
                binary, moves, *_ = compile_planned(doc, Profile())
                check(binary == data and moves == decode(data))
                report["decoded_movements"] = len(moves["rows"])
        report["download_and_verify_s"] = time.perf_counter() - start
    with server() as call:
        report["step"] = "Reopen project and verify persisted bytes"
        check(call(project)["concepts"][0]["hash"] == source["hash"])
        for name, h in hashes.items():
            check(hashlib.sha256(call(job + name, binary=True)).hexdigest() == h)
        report["persisted_files"] = len(hashes)
    report.update(step="Complete", status="PASS")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--port", type=int, default=8877)
    parser.add_argument("--report", type=Path, default=Path("windows-smoke.json"))
    parser.add_argument("--private", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve()
    py = root / (
        "runtime/Scripts/python.exe" if os.name == "nt" else "runtime/bin/python"
    )
    if not args.private and py.is_file():
        raise SystemExit(
            subprocess.call(
                [
                    str(py),
                    "-I",
                    str(Path(__file__).resolve()),
                    *sys.argv[1:],
                    "--private",
                ]
            )
        )
    report = dict(
        status="FAILED", system=platform.system(), step="Check installed dependencies"
    )
    try:
        check(args.private and py.is_file())
        run(root, args.port, report)
    except (Exception, SystemExit) as e:
        report["error"] = type(e).__name__
        report["winerror"] = getattr(e, "winerror", None)
    with args.report.open("x", encoding="utf8") as out:
        json.dump(report, out, indent=2)
    print(report["status"], report["step"], args.report)
    raise SystemExit(int(report["status"] != "PASS"))
