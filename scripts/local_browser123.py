"""Disposable real browser drill. Requires --root pointing at a fresh setup, no real jobs."""

import argparse
import hashlib
import json
import os
import platform
import shutil
import sqlite3
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import psutil
from playwright.sync_api import sync_playwright
from stitchai_engine.dst_reader import decode
from stitchai_engine.grid_planning import compile_planned
from stitchai_engine.machine_export import Profile
from stitchai_engine.stai import parse, verify


def run():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument(
        "--out", type=Path, default=Path("outputs/phase12.3/browser-local")
    )
    args = parser.parse_args()
    out = args.out
    root = args.root.resolve()
    if (
        not (root / "studio.sqlite3").is_file()
        or (root / "session.json").exists()
        or list(root.glob("*.src"))
    ):
        raise SystemExit("Empty disposable setup required")
    out.mkdir(parents=True, exist_ok=False)

    def command(action, path):
        return [
            sys.executable,
            "scripts/local.py",
            action,
            "--root",
            str(path),
            "--no-browser",
            "--pending",
            "1",
        ]

    def launch(where):
        start = time.perf_counter()
        p = subprocess.Popen(command("start", where))
        for _ in range(650):
            if (where / "session.json").exists():
                break
            if p.poll() is not None:
                raise RuntimeError("Launcher failed")
            time.sleep(0.1)
        else:
            p.terminate()
            raise TimeoutError("Studio did not become ready")
        port, key = json.load(open(where / "session.json"))
        return p, f"http://127.0.0.1:{port}/index.html#{key}", time.perf_counter() - start

    def stop(p, where):
        subprocess.run(command("stop", where), check=True)
        assert p.wait(25) == 0
        assert not (where / "session.json").exists()

    def memory(p):
        total = 0
        for proc in psutil.Process(p.pid).children(recursive=True):
            try:
                total += proc.memory_info().rss
            except psutil.NoSuchProcess:
                pass
        return total

    p, url, elapsed = launch(root)
    stats = dict(
        startup_s=elapsed,
        idle_bytes=memory(p),
        cases={},
        method=platform.system()
        + ", summed server and child RSS, 100 ms sampling. Shared pages may double count. Browser measured separately.",
    )
    where = root
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                executable_path=os.environ.get("STITCHAI_CHROMIUM"),
                args=["--disable-gpu"],
            )
            page = browser.new_page(viewport=dict(width=1440, height=1030))
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(url)
            page.wait_for_timeout(450)
            assert "#" not in page.url
            collision = subprocess.run(
                command("doctor", root.parent / "collision"),
                capture_output=True,
                text=True,
            )
            assert collision.returncode and "unavailable" in collision.stderr
            stats["port_collision"] = True
            assert page.request.get(page.url.rstrip("/") + "/api/jobs").status == 401
            stats["unauthorized_denied"] = True
            for key, filename in [
                ("lettering", "lettering.png"),
                ("jpeg", "jpeg.jpg"),
                ("multi", "multi.png"),
                ("fragmented", "fragmented.jpg"),
            ]:
                page.locator("#new").click()
                page.locator("#name").fill("Atelier · ભરત " + key)
                page.locator("#upload").set_input_files(
                    {
                        "name": "નમૂનો " + filename,
                        "mimeType": "image/jpeg"
                        if filename.endswith(".jpg")
                        else "image/png",
                        "buffer": (
                            Path("datasets/evaluation/development") / filename
                        ).read_bytes(),
                    }
                )
                start = time.perf_counter()
                page.locator("#submit").click()
                peak = 0
                stages = []
                for i in range(300):
                    msg = page.locator("#message").inner_text()
                    if not stages or msg != stages[-1]:
                        stages.append(msg)
                    peak = max(peak, memory(p))
                    if "Strict DST" in msg or "failed" in msg:
                        break
                    page.wait_for_timeout(100)
                print(key, stages, errors, flush=True)
                if key == "fragmented":
                    assert "RESOURCE LIMIT EXCEEDED" in msg
                    page.get_by_role("button", name="Compare palettes").click()
                    page.get_by_role(
                        "button", name="Set limit to 2", exact=True
                    ).wait_for()
                    page.screenshot(path=str(out / "palettes.png"), full_page=True)
                    assert not page.locator("#downloads button").count()
                    stats["unpublished_rejection"] = True
                    continue
                assert "Strict DST" in msg
                page.locator("#images img").nth(4).wait_for(timeout=7000)
                for im in page.locator("#images img").all():
                    im.evaluate("img=>img.decode()")
                row = stats["cases"][key] = dict(
                    peak_bytes=peak,
                    submit_to_preview_s=time.perf_counter() - start,
                    progress=stages,
                )
                page.screenshot(path=str(out / (key + ".png")), full_page=True)
                page.locator("#play").click()
                page.wait_for_timeout(250)
                assert int(page.locator("#seek").input_value()) > 0
                data = {}
                for name in ["design.stai", "design.dst", "validation.json"]:
                    button = page.get_by_role("button", name=name, exact=True)
                    if key == "multi" and name.endswith("dst"):
                        assert not button.count()
                        continue
                    with page.expect_download() as down:
                        button.click()
                    data[name] = down.value.path().read_bytes()
                doc = verify(parse(data["design.stai"]))
                report = json.loads(data["validation.json"])
                row.update(
                    stage_ms=report["stage_ms"],
                    machine=report["machine"],
                    native_verified=True,
                    sha256={k: hashlib.sha256(v).hexdigest() for k, v in data.items()},
                )
                if "design.dst" in data:
                    binary, decoded, *_ = compile_planned(doc, Profile())
                    assert binary == data["design.dst"] and decode(binary) == decoded
                    row["decoded_records"] = len(decoded["rows"])
            page.locator("#new").click()
            page.locator("#name").fill("Retry · નમૂનો")
            page.locator("#upload").set_input_files(
                "datasets/evaluation/development/lettering.png"
            )
            page.locator("#submit").click()
            page.get_by_role("button", name="Cancel", exact=True).click()
            page.get_by_role("button", name="Retry", exact=True).wait_for()
            page.screenshot(path=str(out / "cancelled.png"), full_page=True)
            page.get_by_role("button", name="Retry", exact=True).click()
            page.get_by_role("button", name="design.dst", exact=True).wait_for()
            page.screenshot(path=str(out / "retry.png"), full_page=True)
            with sqlite3.connect(root / "studio.sqlite3") as conn:
                prior, last = conn.execute(
                    "select id,project,status,retry_of,hash from jobs order by rowid"
                ).fetchall()[-2:]
                assert prior[2] == "cancelled" and last[2] == "done"
                assert (
                    prior[1] == last[1]
                    and prior[0] != last[0]
                    and prior[0] == last[3]
                    and prior[4] == last[4]
                )
            stats.update(unicode_upload=True, immutable_retry=True)
            c = page.context.new_cdp_session(page)
            c.send("HeapProfiler.collectGarbage")
            stats["browser_heap"] = c.send("Runtime.getHeapUsage")
            assert not errors
            stop(p, root)
            stats["disk_bytes"] = sum(
                f.stat().st_size
                for f in root.glob("**/*")
                if f.is_file() and "runtime" not in f.parts
            )
            with TemporaryDirectory() as backup:
                copy = Path(backup) / "data"
                shutil.copytree(
                    root,
                    copy,
                    ignore=shutil.ignore_patterns(
                        "runtime", "session.json", "studio.lock"
                    ),
                )
                with sqlite3.connect(copy / "studio.sqlite3") as conn:
                    assert conn.execute("pragma integrity_check").fetchone() == ("ok",)
                    assert conn.execute("select count(*) from jobs").fetchone() == (6,)
                # Restore to a separate application root with its own runtime alias.
                if os.name == "nt":
                    subprocess.run(command("setup", copy), check=True)
                else:
                    (copy / "runtime").symlink_to(
                        root / "runtime", target_is_directory=True
                    )
                where = copy
                p, url, _ = launch(where)
                try:
                    page.goto("about:blank")
                    page.goto(url)
                    page.locator("#list button").first.wait_for()
                    assert page.locator("#list button").count() == 6
                    page.locator("#list button").last.click()
                    page.locator("#images img").nth(4).wait_for()
                    with page.expect_download() as down:
                        page.get_by_role(
                            "button", name="design.dst", exact=True
                        ).click()
                    assert (
                        hashlib.sha256(down.value.path().read_bytes()).hexdigest()
                        == stats["cases"]["lettering"]["sha256"]["design.dst"]
                    )
                    stats["restored"] = True
                    browser.close()
                    (out / "local_performance_report.json").write_text(
                        json.dumps(stats, indent=2)
                    )
                finally:
                    stop(p, where)
    finally:
        if p.poll() is None:
            stop(p, where)


if __name__ == "__main__":
    run()
