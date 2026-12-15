"""Disposable Linux browser acceptance. The interruption drill targets only our own child."""

import hashlib
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

from benchmark_phase11 import artwork
from playwright.sync_api import sync_playwright
from stitchai_engine.dst_reader import decode


def run(root, out, test_server=None):
    assert (
        (sys.platform == "linux" or test_server)
        and (root / "studio.sqlite3").exists()
        and not list(root.glob("*.src"))
        and not (root / "session.json").exists()
    )

    def record(name, value):
        (out / (name + ".json")).write_text(json.dumps(value, indent=2))

    cmd = test_server or [
        str(root / "runtime/bin/python"),
        "-I",
        str(Path(__file__).with_name("local.py").resolve()),
    ]
    flags = ["--root", str(root), "--port", "8897", "--no-browser"]
    start = time.monotonic()
    proc = subprocess.Popen(cmd + ["start"] + flags)
    try:
        for _ in range(1800 if test_server else 600):
            if (root / "session.json").exists():
                break
            assert proc.poll() is None
            time.sleep(0.1)
        else:
            raise TimeoutError("Disposable Studio did not publish a session")
        port, token = json.loads((root / "session.json").read_bytes())
        origin = f"http://127.0.0.1:{port}"
        timing = dict(startup_s=time.monotonic() - start)
        with sync_playwright() as client:
            browser = client.chromium.launch(
                executable_path=os.getenv("STITCHAI_CHROMIUM"), args=["--disable-gpu"]
            )
            page = browser.new_page(viewport=dict(width=1440, height=1030))
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.set_default_timeout(90000)

            def get(path):
                res = page.request.get(
                    origin + "/api/" + path,
                    headers={"Authorization": "Bearer " + token},
                )
                assert res.ok
                return res.json()

            def shot(name, full=False):
                page.wait_for_timeout(200)
                assert not errors, errors
                page.screenshot(path=out / (name + ".png"), full_page=full)
                print(name, flush=True)

            def click(selector):
                page.locator("#" + selector).click()

            page.goto(origin + "/#" + token)
            page.locator(".hero").wait_for()
            assert "#" not in page.url
            shot("dashboard")
            page.set_viewport_size(dict(width=390, height=844))
            assert page.evaluate("document.documentElement.scrollWidth<=390")
            shot("mobile")
            page.set_viewport_size(dict(width=1440, height=1030))
            page.get_by_text("Create design", exact=True).click()
            page.locator(".card").first.wait_for()
            shot("new_design")
            page.locator(".card").first.click()
            for k, v in dict(
                name="Signal patch",
                description="Two bold fields of red and blue for a jacket patch.",
                style="Geometric",
                colors="Red and blue",
                application="Jacket sleeve",
            ).items():
                page.locator("[name=" + k + "]").fill(v)
            page.locator("[name=category]").select_option("Abstract")
            if test_server:
                page.locator("[name=outline]").fill("Continuous dark edge")
                page.locator("[name=direction]").select_option("embroidery")
            shot("creative_brief", True)
            page.locator("#brief button").click()
            if test_server:
                page.locator("#batch").wait_for()
                shot("offline_handoff", True)
                page.locator("#batch").set_input_files(
                    dict(
                        name="invalid.zip",
                        mimeType="application/zip",
                        buffer=b"invalid",
                    )
                )
                click("importBatch")
                page.get_by_text("Invalid SDXL result ZIP", exact=False).wait_for()
                shot("invalid_archive", True)
                page.reload()
                imported = time.monotonic()
            page.locator("#file").set_input_files(
                dict(
                    name="reference.png", mimeType="image/png", buffer=artwork("multi")
                )
            )
            click("save")
            page.locator("#approve").wait_for()
            if test_server:
                timing["fixture_import_to_review_s"] = time.monotonic() - imported
                page.locator("#full[src]").wait_for()
                click("zoom")
                click("bigger")
                click("backdrop")
                assert page.locator("#large").evaluate(
                    "im=>im.width===im.naturalWidth*2"
                )
                click("close")
                started = time.monotonic()
            p = "creative/" + get("creative")["projects"][0]["id"]
            first = get(p)["concepts"][0]
            if test_server:
                timing["gallery_queries_s"] = time.monotonic() - started
                start_scan = time.monotonic()
                get(p + "/art/" + first["id"] + "/assessment")
                timing["assessment_request_s"] = time.monotonic() - start_scan
            path = origin + "/api/" + p + "/art/" + first["id"]
            denial = page.request.post(
                path + "/digitize", headers={"Authorization": "Bearer " + token}
            )
            assert denial.status == 409 and not get("jobs")
            record(
                "approval_gate_report",
                dict(denied=denial.status, jobs_before_approval=0),
            )
            page.locator("#operation").select_option("scale")
            page.locator("#value").fill("75")
            edited = time.monotonic()
            click("revise")
            page.locator(".thumb").nth(1).wait_for()
            assert (
                page.locator("#full[src]").evaluate(
                    "async img=>{await img.decode();return img.naturalWidth}"
                )
                == 90
            )
            if test_server:
                timing["scale_revision_to_gallery_s"] = time.monotonic() - edited
            row = get(p)["concepts"][0]
            assert row["parent"] == first["id"] and row["hash"] != first["hash"]
            old = page.request.get(path, headers={"Authorization": "Bearer " + token})
            assert old.body() == artwork("multi")
            record(
                "artwork_revision_report",
                dict(original=first, revision=row, original_unchanged=True),
            )
            shot("sketch_gallery", True)
            if test_server:
                assert page.locator("#generate").is_disabled()
                click("compare")
                page.locator("#comparison section").nth(1).wait_for()
                page.locator("#comparison img").last.evaluate("img=>img.decode()")
                shot("comparison", True)
                record(
                    "stitchability_report",
                    get(p + "/art/" + first["id"] + "/assessment"),
                )
            page.locator(".thumb").nth(1).click()
            assert (
                page.locator("#full[src]").evaluate(
                    "async img=>{await img.decode();return img.naturalWidth}"
                )
                == 120
            )
            click("approve")
            page.locator("#convert").wait_for()
            shot("artwork_approval", True)
            record("creative_workflow_report", get(p))
            start = time.monotonic()
            click("convert")
            page.locator("#workbench").wait_for()
            page.locator("#workbench:not([inert])").wait_for()
            timing["approval_to_preview_s"] = time.monotonic() - start
            job = get("jobs")[0]
            assert job["hash"] == first["hash"]
            info = json.loads(job["result"])
            record(
                "embroidery_integration_report",
                dict(
                    id=job["id"],
                    concept=job["project"],
                    source=job["hash"],
                    result=info,
                ),
            )
            shot("successful_conversion", True)
            page.locator('button[data-view="vector"]').click()
            shot("embroidery_studio")
            assert (
                info["machine"] == "REJECTED"
                and not page.get_by_role(
                    "button", name="design.dst", exact=True
                ).count()
            )
            assert (
                page.request.get(
                    origin + "/api/jobs/" + job["id"] + "/design.dst",
                    headers={"Authorization": "Bearer " + token},
                ).status
                == 404
            )
            record("blocked_export", get("jobs/" + job["id"] + "/validation.json"))
            page.goto(origin + "/?view=ideas&mode=direct")
            page.locator("[name=name]").fill("Red sample")
            page.locator("#brief button").click()
            page.locator("#file").set_input_files(
                dict(name="red.png", mimeType="image/png", buffer=artwork("single"))
            )
            click("save")
            click("approve")
            click("convert")
            page.locator("#workbench:not([inert])").wait_for()
            info = json.loads(get("jobs")[0]["result"])
            record("direct_import", info)
            button = page.get_by_role("button", name="design.dst", exact=True)
            button.scroll_into_view_if_needed()
            with page.expect_download() as dl:
                button.click()
            data = dl.value.path().read_bytes()
            assert (
                decode(data)
                and hashlib.sha256(data).hexdigest() == info["files"]["design.dst"]
            )
            shot("export_validation")
            record("browser_timings", timing)
            if test_server:
                browser.close()
                return
            page.goto(origin + "/index.html")
            page.locator("#name").fill("Interruption drill")
            page.locator("#upload").set_input_files(
                dict(name="patch.png", mimeType="image/png", buffer=artwork("single"))
            )
            click("submit")
            for _ in range(180):
                j = get("jobs")[0]
                if j["name"] == "Interruption drill":
                    diag = get("jobs/" + j["id"] + "/diagnostics")
                    worker = next(
                        (v["pid"] for v in diag["events"] if v["kind"] == "started"),
                        None,
                    )
                    if worker:
                        assert (
                            int(
                                Path(f"/proc/{worker}/stat")
                                .read_text()
                                .split(") ")[1]
                                .split()[1]
                            )
                            == proc.pid
                        )
                        os.kill(worker, signal.SIGKILL)
                        break
                time.sleep(0.04)
            else:
                raise RuntimeError("No live child for drill")
            button = page.get_by_text("Download diagnostics")
            button.wait_for()
            with page.expect_download() as dl:
                button.click()
            data = dl.value.path().read_bytes()
            assert token.encode() not in data and str(root).encode() not in data
            diag = json.loads(data)
            assert not diag["published"] and diag["stage"] == "WORKER_INTERRUPTED"
            record("linux_interruption_drill", diag)
            shot("error_diagnostics", True)
            browser.close()
    finally:
        try:
            if (root / "session.json").exists():
                subprocess.run(cmd + ["stop"] + flags, check=True, timeout=90)
                assert proc.wait(30) == 0
        finally:
            # A slow start can leave our disposable child holding the workspace lock.
            if proc.poll() is None:
                proc.terminate()
                proc.wait(30)


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]))
