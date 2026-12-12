import { chromium } from "@playwright/test";
import { writeFileSync } from "node:fs";
const out = "../../outputs/phase12.1/";
const save = (name, v) =>
  writeFileSync(out + name + ".json", JSON.stringify(v, null, 2));
const b = await chromium.launch({
  executablePath: process.env.STITCHAI_CHROMIUM || undefined,
  args: ["--disable-gpu", "--no-sandbox"],
});
try {
  const p = await b.newPage({
    baseURL: "http://127.0.0.1:3000",
    viewport: { width: 1440, height: 900 },
  });
  const c = await p.context().newCDPSession(p);
  const button = (name) => p.getByRole("button", { name, exact: true }).first();
  const click = (name) => button(name).click();
  const timeline = p.getByLabel("Timeline");
  const sample = async () => {
    await c.send("HeapProfiler.collectGarbage");
    return (await c.send("Runtime.getHeapUsage")).usedSize;
  };
  const wait = () =>
    p.evaluate(
      () =>
        new Promise((r) =>
          requestAnimationFrame(() => requestAnimationFrame(() => r(0))),
        ),
    );
  const measure = async (fn) => {
    const t = performance.now();
    await fn();
    await wait();
    return +(performance.now() - t).toFixed(2);
  };
  p.on("pageerror", (e) => console.log("page error", e.name));
  await p.addInitScript(() => {
    const raw = Response.prototype.json;
    Response.prototype.json = async function () {
      if (!this.url.endsWith("/download")) return raw.call(this);
      const text = await this.text(),
        t = performance.now(),
        value = JSON.parse(text);
      window.sceneParse = performance.now() - t;
      window.sceneUrl = this.url;
      return value;
    };
    performance.setResourceTimingBufferSize(3000);
  });
  await p.goto("/login");
  await p.getByLabel("Email address").fill("studio@test.invalid");
  await p.getByLabel("Password").fill(process.env.STUDIO_BROWSER_TEST);
  await click("Sign in");
  await button("Jobs").waitFor();
  const start = performance.now(),
    rows = [],
    sizes = [1000, 10000, 50000, 100000],
    samples = [];
  let i = 0;
  while (performance.now() - start < 900000 || i < 4) {
    const n = sizes[i % 4],
      row = { movements: n };
    await click("Jobs");
    const project = p
      .locator(".table button")
      .filter({ hasText: new RegExp("Synthetic " + n + "(?![0-9])") })
      .first();
    row.open_ms = await measure(async () => {
      await project.click();
      await timeline.waitFor();
      await p.waitForFunction(
        (n) =>
          document.querySelector("[aria-label=Timeline]")?.max === String(n),
        n,
      );
    });
    Object.assign(
      row,
      await p.evaluate(() => ({
        scene_download_ms: performance.getEntriesByName(window.sceneUrl).at(-1)
          ?.duration,
        parse_ms: window.sceneParse,
      })),
    );
    row.first_canvas_ms = await measure(async () => {
      await click("Simulation");
      await p.locator("canvas").waitFor();
      await p
        .locator("canvas")
        .evaluate((el) => el.getContext("2d").getImageData(0, 0, 1, 1).width);
    });
    if (i === 3) await p.screenshot({ path: out + "studio-100k.png" });
    row.reverse_ms = await measure(() => timeline.fill(String(n / 2)));
    row.forward_ms = await measure(() => timeline.fill(String(n)));
    row.pan_ms = await measure(async () => {
      const box = await p.locator(".stage").boundingBox();
      await p.mouse.move(box.x + 90, box.y + 100);
      await p.mouse.down();
      await p.mouse.move(box.x + 120, box.y + 130);
      await p.mouse.up();
    });
    row.zoom_ms = await measure(() => p.getByTitle("Zoom in").click());
    row.layer_ms = await measure(() =>
      p.getByLabel("Top", { exact: true }).uncheck(),
    );
    await p.getByLabel("Top", { exact: true }).check();
    row.block_ms = await measure(() => click("Thread block 1"));
    await p.getByLabel("Speed").selectOption("5");
    await click("Play");
    const duration = i < 4 ? 2500 : 16000;
    const fps = await p.evaluate(
      (ms) =>
        new Promise((resolve) => {
          const t = performance.now(),
            bar = document.querySelector("[aria-label=Timeline]");
          let count = 0,
            changes = 0,
            prev = bar.value;
          function step(now) {
            count++;
            if (prev !== bar.value) {
              changes++;
              prev = bar.value;
            }
            if (now - t < ms) requestAnimationFrame(step);
            else
              resolve({
                raf_fps: (1000 * count) / (now - t),
                timeline_updates_per_s: (1000 * changes) / (now - t),
                position: Number(prev),
              });
          }
          requestAnimationFrame(step);
        }),
      duration,
    );
    Object.assign(row, fps);
    if (await button("Pause").isVisible()) await click("Pause");
    if (!row.position) throw Error("Playback stalled");
    row.open_js = await sample();
    await click("Dashboard");
    await button("Jobs").waitFor();
    await wait();
    row.closed_js = await sample();
    row.elapsed_seconds = (performance.now() - start) / 1000;
    samples.push(row);
    console.log(i, n, Math.round(row.elapsed_seconds), row.closed_js);
    if (i < 4) {
      rows.push(row);
      save("full_application_performance", rows);
    }
    save("sustained_browser_report", {
      method:
        "Production Next UI, synthetic Phase 10 scenes seeded for performance only. Chromium rAF and observed timeline changes over 2.5 or 16 seconds at 5x. Playwright action plus two frames. Post-GC CDP JS bytes. No GPU or total memory estimate.",
      samples,
      seconds: row.elapsed_seconds,
    });
    i++;
  }
} finally {
  await b.close();
}
