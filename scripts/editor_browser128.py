"""Exercise a disposable local installation. Never use personal storage."""

import argparse, hashlib, json, os, sys, subprocess, time
from pathlib import Path
from playwright.sync_api import sync_playwright
from stitchai_engine.stai import parse, verify
from stitchai_engine.grid_planning import compile_planned
from stitchai_engine.machine_export import Profile
from stitchai_engine.dst_reader import decode


def run(root, out, repo, cycles):
    assert (
        (root / "studio.sqlite3").exists()
        and not list(root.glob("*.src"))
        and not (root / "session.json").exists()
    )
    out.mkdir(parents=True, exist_ok=False)

    def cmd(action):
        return [
            sys.executable,
            str(repo / "scripts/local.py"),
            action,
            "--root",
            str(root),
            "--no-browser",
        ]

    proc = subprocess.Popen(cmd("start"))
    try:
        for _ in range(600):
            if (root / "session.json").exists():
                break
            assert proc.poll() is None
            time.sleep(0.1)
        port, token = json.loads((root / "session.json").read_bytes())
        with sync_playwright() as client:
            browser = client.chromium.launch(
                executable_path=os.getenv("STITCHAI_CHROMIUM"), args=["--disable-gpu"]
            )
            page = browser.new_page(viewport=dict(width=1500, height=1080))
            page.set_default_timeout(25000)
            errors = []
            page.on("pageerror", lambda err: errors.append(str(err)))
            page.on(
                "console",
                lambda msg: (
                    print(msg.text[:130], flush=True)
                    if msg.type == "error" and token not in msg.text
                    else None
                ),
            )
            page.add_init_script("""let live=new Set(),timers=new Set();const create=URL.createObjectURL,revoke=URL.revokeObjectURL,st=setTimeout,ct=clearTimeout;
            URL.createObjectURL=b=>{const v=create(b);live.add(v);return v};
            URL.revokeObjectURL=v=>{live.delete(v);revoke(v)};
            window.setTimeout=(fn,ms,...args)=>{const id=st(()=>{timers.delete(id);fn(...args)},ms);timers.add(id);return id};
            window.clearTimeout=id=>{timers.delete(id);ct(id)};
            window.measure=()=>({urls:live.size,timers:timers.size,entries:performance.getEntries().length,canvasBytes:[...document.querySelectorAll('canvas')].reduce((s,c)=>s+c.width*c.height*4,0),versions:document.querySelectorAll('#list button').length})""")
            page.goto(f"http://127.0.0.1:{port}/index.html#{token}")
            cdp = page.context.new_cdp_session(page)
            url = f"http://127.0.0.1:{port}/api/jobs"

            def get(path=""):
                return page.request.get(
                    url + path, headers={"Authorization": "Bearer " + token}
                )

            def click(id):
                page.locator("#" + id).click()

            def ready():
                page.locator("#workbench").wait_for()
                page.wait_for_function("!document.getElementById('workbench').inert")
                page.evaluate("scrollTo(0,0)")
                assert not errors, errors

            def upload(case, title):
                click("new")
                page.locator("#name").fill(title)
                page.locator("#upload").set_input_files(
                    str(
                        next((out.parent / "before/regression" / case).glob("source.*"))
                    )
                )
                click("submit")
                ready()

            def latest():
                row = get().json()[0]
                return row["id"], get("/" + row["id"] + "/editing.json").json()

            def collect(name):
                key, r = latest()
                d = out / name
                d.mkdir()
                for f in [
                    "editing.json",
                    "design.stai",
                    "configuration.json",
                    "realistic.png",
                    "validation.json",
                    "thread_chart.csv",
                    "source",
                    "design.dst",
                ]:
                    res = get("/" + key + "/" + f)
                    if f == "design.dst" and not r["dst"]:
                        assert (
                            res.status == 404
                            and not page.locator("#downloads")
                            .get_by_text("design.dst")
                            .count()
                        )
                        continue
                    if f == "thread_chart.csv" and not r["dst"] and res.status == 404:
                        continue
                    assert res.ok
                    (d / ("source.png" if f == "source" else f)).write_bytes(res.body())
                raw = (d / "design.stai").read_bytes()
                assert hashlib.sha256(raw).hexdigest() == r["native"]
                doc = verify(parse(raw))
                if r["dst"]:
                    b = (d / "design.dst").read_bytes()
                    a, moves, *_ = compile_planned(doc, Profile())
                    assert (
                        b == a
                        and decode(b) == moves
                        and hashlib.sha256(b).hexdigest() == r["dst"]
                    )
                    (d / "decoded.json").write_text(json.dumps(moves))
                page.screenshot(path=out / (name + ".png"))
                print(name, r["machine"], flush=True)
                return dict(id=key, **r)

            def save():
                old = page.locator("#heading").inner_text()
                assert page.locator("#downloads").is_hidden()
                click("apply")
                page.wait_for_function(
                    "old=>document.querySelector('#heading').textContent!==old",
                    arg=old,
                    timeout=8000,
                )
                ready()

            def recolor(color):
                page.locator("#thread").evaluate(
                    "(el,v)=>{el.value=v;el.dispatchEvent(new Event('input',{bubbles:true}))}",
                    color,
                )

            def memory(i):
                cdp.send("HeapProfiler.collectGarbage")
                return dict(
                    cycle=i,
                    workers=len(page.workers),
                    **page.evaluate("window.measure()"),
                    **cdp.send("Memory.getDOMCounters"),
                    **cdp.send("Runtime.getHeapUsage"),
                )

            def visit(id):
                old = page.locator("#heading").inner_text()
                click(id)
                page.wait_for_function(
                    "old=>document.querySelector('#heading').textContent!==old", arg=old
                )
                ready()

            try:
                upload("multi", "Color study")
                assert page.locator("#layers button").count() >= 2
                click('layers button[data-region="1"]')
                page.locator("#layers input").first.uncheck()
                click("larger")
                click("fit")
                page.locator("#layers input").first.check()
                box = page.locator("#map").bounding_box()
                x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
                page.mouse.move(x, y)
                page.mouse.down()
                page.mouse.move(x + 35, y + 21)
                page.mouse.up()
                click("fit")
                known = latest()[1]
                t = known["transform"]
                scale = (
                    0.9
                    * min(1280 / t["canvas_width_px"], 730 / t["canvas_height_px"])
                    / t["mm_per_pixel"]
                )
                from shapely.geometry import shape

                for view in ("normalized", "segmented", "vector", "thread"):
                    click('views button[data-view="' + view + '"]')
                    for i in (0, 1):
                        point = shape(
                            known["regions"][i]["geometry"]
                        ).representative_point()
                        l, b, r, h = t["source_bounds_px"]
                        dx = (
                            point.x
                            + ((l + r - t["canvas_width_px"]) / 2) * t["mm_per_pixel"]
                        )
                        dy = (
                            -point.y
                            + ((b + h - t["canvas_height_px"]) / 2) * t["mm_per_pixel"]
                        )
                        xx, yy = (
                            x + dx * scale * box["width"] / 1280,
                            y + dy * scale * box["height"] / 730,
                        )
                        page.mouse.move(xx, yy)
                        assert page.locator("#layers button.hover").get_attribute(
                            "data-region"
                        ) == str(i)
                        page.mouse.click(xx, yy)
                        assert page.locator("#layers button.active").get_attribute(
                            "data-region"
                        ) == str(i)
                page.screenshot(path=out / "palette.png")
                recolor("#9a3053")
                save()
                multi = collect("multicolor")
                assert (
                    multi["regions"][0]["thread"] == known["regions"][0]["thread"]
                    and multi["regions"][1]["thread"] != known["regions"][1]["thread"]
                )
                upload("hole", "Counter study")
                click('views button[data-view="vector"]')
                page.screenshot(path=out / "counter.png")
                upload("single", "Studio sample")
                parent = collect("original")
                page.select_option("#method", "tatami")
                page.fill("#amount", "90")
                recolor("#156579")
                save()
                child = collect("edited")
                assert (
                    child["dst"]
                    and child["parent"] == parent["id"]
                    and child["source"] == parent["source"]
                    and child["settings"] != parent["settings"]
                    and child["native"] != parent["native"]
                )
                assert child["regions"][0]["angle"] == 90
                visit("undo")
                assert parent["id"][:6] in page.inner_text("#heading")
                visit("redo")
                assert child["id"][:6] in page.inner_text("#heading")
                page.select_option("#method", "running")
                save()
                rejected = collect("rejected")
                assert not rejected["dst"] and not rejected["regions"][0]["stitches"]
                visit("undo")
                samples = [memory(0)]
                for i in range(1, cycles + 1):
                    recolor("#" + format(0x184561 + i * 1729, "06x"))
                    save()
                    visit("undo")
                    visit("redo")
                    samples.append(memory(i))
                    print(i, samples[-1]["usedSize"], flush=True)
                for r in (parent, child):
                    for key, f in [("dst", "design.dst"), ("native", "design.stai")]:
                        assert (
                            hashlib.sha256(
                                get("/" + r["id"] + "/" + f).body()
                            ).hexdigest()
                            == r[key]
                        )
                click("new")
                cleared = memory(-1)
                assert not cleared["urls"] and not errors
                (out / "results.json").write_text(
                    json.dumps(
                        dict(
                            samples=samples,
                            cleared=cleared,
                            errors=errors,
                            views=4,
                            ids=[r["id"] for r in [parent, child, rejected]],
                            history_sha_recheck=True,
                        ),
                        indent=2,
                    )
                )
            except Exception:
                print(
                    errors,
                    page.inner_text("#message"),
                    page.inner_text("#draft"),
                    flush=True,
                )
                page.screenshot(path=out / "problem.png")
                raise
            finally:
                browser.close()
    finally:
        if proc.poll() is None:
            subprocess.run(cmd("stop"), check=True)
            assert proc.wait(25) == 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--cycles", type=int, default=12)
    a = parser.parse_args()
    run(a.root.resolve(), a.output.resolve(), a.repo.resolve(), a.cycles)
