import { chromium } from "@playwright/test";
import ts from "typescript";
import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
import os from "node:os";
const browser = await chromium.launch({
  executablePath: process.env.STITCHAI_CHROMIUM || undefined,
  args: ["--disable-gpu", "--no-sandbox"],
});
const code = ts
  .transpileModule(readFileSync("../simulator/playback.ts", "utf8"), {
    compilerOptions: {
      target: ts.ScriptTarget.ES2022,
      module: ts.ModuleKind.ES2022,
    },
  })
  .outputText.replace(/export /g, "");
const results = [];
try {
  for (const n of [0, 1000, 10000, 50000, 100000]) {
    const json = n
      ? execFileSync(
          "python",
          [
            "-c",
            `import sys,json;sys.path.insert(0,'scripts');from benchmark_phase10 import synthetic;print(json.dumps(synthetic(${n})))`,
          ],
          { cwd: "../..", encoding: "utf8", maxBuffer: 128 * 1024 ** 2 },
        )
      : readFileSync("tests/repeated.json", "utf8");
    const page = await browser.newPage({
      viewport: { width: 1440, height: 1080 },
    });
    await page.setContent('<canvas width="1440" height="1080"></canvas>');
    await page.addScriptTag({ content: code + ";window.Playback=Playback" });
    const data = await page.evaluate(async (text) => {
      const c = document.querySelector("canvas"),
        ctx = c.getContext("2d"),
        now = () => performance.now(),
        frame = () => new Promise((resolve) => requestAnimationFrame(resolve));
      let t = now();
      const s = JSON.parse(text),
        sim = new window.Playback(c, s, {
          mode: "Thread",
          top: true,
          under: true,
          coverage: false,
          jumps: false,
        });
      window.live = sim;
      const load = now() - t,
        total = s.events.length;
      const draw = (count) => {
        const start = now();
        sim.seek(count);
        ctx.getImageData(0, 0, 1, 1);
        return now() - start;
      };
      const redraw = draw(total),
        seek = draw(Math.floor(total / 2));
      if (s.blocks.length === 3) {
        if (
          s.blocks.map((b) => b.color).join() != "red,blue,red" ||
          sim.prefix[total] !== 3
        )
          throw Error("bad order");
        sim.reset();
        for (let i = 0; i < total; i++) {
          const before = c.toDataURL();
          sim.seek(i + 1);
          if ((before !== c.toDataURL()) !== (s.events[i].op === "STITCH"))
            throw Error("incorrect movement rendering");
        }
        return {
          fixture: "red-blue-red",
          order: s.blocks.map((b) => b.color),
          stitches: sim.prefix[total],
          events: total,
          pixel_check: true,
        };
      }
      const warm = draw(total);
      sim.reset();
      await frame();
      t = now();
      for (let i = 1; i <= 45; i++) {
        sim.seek(i * 20);
        await frame();
      }
      const fps = 45000 / (now() - t);
      const move = async (transform) => {
        const start = now();
        c.style.transform = transform;
        c.getBoundingClientRect();
        await frame();
        return now() - start;
      };
      const pan = await move("translate(14px,33px)"),
        zoom = await move("scale(1.3)");
      if (sim.painted !== 900 || sim.prefix[total] !== total)
        throw Error("bad prefix");
      return {
        events: total,
        load_ms: load,
        full_redraw_ms: redraw,
        cached_full_seek_ms: warm,
        back_seek_ms: seek,
        fps,
        pan_ms: pan,
        zoom_ms: zoom,
      };
    }, json);
    const session = await page.context().newCDPSession(page);
    await session.send("HeapProfiler.collectGarbage");
    data.js_heap_bytes = (await session.send("Runtime.getHeapUsage")).usedSize;
    results.push(data);
    console.log(data);
    await page.close();
  }
  const save = (key, value) =>
    writeFileSync(
      "../../outputs/phase12.1/" + key + ".json",
      JSON.stringify(value, null, 2),
    );
  save("simulator_performance", results);
  save("browser_benchmark", {
    browser: browser.version(),
    cpu: os.cpus()[0].model,
    os: os.release(),
    node: process.version,
    available_parallelism: os.availableParallelism(),
    method:
      "Headless Chromium, GPU disabled, isolated Studio Playback class at 1440x1080. One fresh tab per size. 45 rAF frames of 20 additional events. Seek back to half, pixel readback. CSS transforms through next frame. CDP JS heap after GC with renderer retained. No GPU memory measurement.",
    results,
  });
} finally {
  await browser.close();
}
