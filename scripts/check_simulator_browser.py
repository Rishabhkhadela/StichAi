"""Local Chromium smoke test and measured Canvas playback. Requires Playwright."""

import json, shutil, statistics
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
out = ROOT / "outputs/phase10"
with sync_playwright() as pw:
    browser = pw.chromium.launch(
        executable_path=os.getenv("STITCHAI_CHROMIUM") or shutil.which("chromium"),
        args=["--no-sandbox", "--disable-dev-shm-usage"],
    )
    page = browser.new_page(
        viewport={"width": 1280, "height": 800}, device_scale_factor=1
    )
    problems = []
    page.on("pageerror", lambda error: problems.append(str(error)))
    page.goto((out / "multiple-layers/simulator.html").as_uri())
    page.locator("#counter").wait_for()
    assert page.evaluate("n===scene.events.length && n>0")
    page.screenshot(path=str(out / "browser-thread.png"))
    page.locator("#first").click()
    assert page.evaluate("n===0")
    page.locator("#next").click()
    assert page.evaluate("n===1")
    page.locator("#back").click()
    assert page.evaluate("n===0")
    page.locator("#play").click()
    page.wait_for_timeout(400)
    page.locator("#play").click()
    assert page.evaluate("n>0 && !playing")
    page.locator("#last").click()
    page.locator("#mode").select_option("density")
    page.screenshot(path=str(out / "browser-density.png"))
    page.locator("#file").set_input_files(
        str(out / "red-blue-red/simulation_scene.json")
    )
    page.wait_for_function("scene.blocks.length===3")
    page.locator("#blocks button").nth(2).click()
    assert page.evaluate("n===scene.blocks[2].start+1")
    page.locator("#file").set_input_files(str(out / "near-hole/simulation_scene.json"))
    page.wait_for_function("scene.export_status==='rejected'")
    page.locator("#mode").select_option("compare")
    page.locator("#boundary").check()
    page.screenshot(path=str(out / "browser-rejection.png"))
    page.goto((out / "interactive-10000.html").as_uri())
    page.wait_for_function("n===10000")
    metrics = page.evaluate(
        """async()=>{const result={};for(const [key,fn] of Object.entries({
        seek:()=>seek(Math.floor(n===10000?5000:10000)),pan:()=>{cx+=.01;paint(true)},zoom:()=>magnify(1.001)})){
        const samples=[];for(let i=0;i<6;i++){const t=performance.now();fn();ctx.getImageData(0,0,1,1);samples.push(performance.now()-t)}result[key+'_ms']=samples}
        seek(0);const frames=[];let previous=performance.now();for(let i=0;i<45;i++){await new Promise(requestAnimationFrame);const t=performance.now();frames.push(t-previous);previous=t;seek(n+10)}
        result.frame_ms=frames.slice(2);result.load_ms=performance.getEntriesByType('navigation')[0].loadEventEnd;
        result.first_paint=performance.getEntriesByType('paint').map(e=>[e.name,e.startTime]);return result}"""
    )
    metrics["median_fps"] = 1000 / statistics.median(metrics["frame_ms"])
    metrics["browser"] = browser.version
    metrics["page_errors"] = problems
    (out / "browser_benchmark.json").write_text(json.dumps(metrics, indent=2))
    assert not problems, problems
    browser.close()
