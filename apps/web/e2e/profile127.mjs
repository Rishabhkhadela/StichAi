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
  .transpileModule(
    execFileSync("git", ["show", "aa2e425:apps/simulator/playback.ts"], {
      encoding: "utf8",
    }),
    {
      compilerOptions: {
        target: ts.ScriptTarget.ES2022,
        module: ts.ModuleKind.ES2022,
      },
    },
  )
  .outputText.replace(/export /g, "");
const results = [];
try {
  for (const n of [100000]) {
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
      const times = {},
        calls = {},
        measure = (name, dt) => {
          times[name] = (times[name] || 0) + dt;
          calls[name] = (calls[name] || 0) + 1;
        };
      const s = JSON.parse(text),
        parsed = now() - t,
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
      const context = new Proxy(ctx, {
        get(target, key) {
          const v = target[key];
          if (typeof v !== "function") return v;
          return (...args) => {
            const a = now(),
              r = v.apply(target, args);
            measure(
              key === "stroke"
                ? target.strokeStyle === "#49504a"
                  ? "shadow"
                  : target.strokeStyle.startsWith("rgba")
                    ? "highlight"
                    : "color"
                : key === "drawImage"
                  ? "composite"
                  : "path",
              now() - a,
            );
            return r;
          };
        },
        set(t, k, v) {
          let a = now();
          t[k] = v;
          measure("state", now() - a);
          return true;
        },
      });
      const native = HTMLCanvasElement.prototype.getContext;
      c.getContext = () => context;
      HTMLCanvasElement.prototype.getContext = function (...args) {
        const v = native.apply(this, args);
        if (!v.mark) {
          const orig = v.drawImage.bind(v);
          v.drawImage = (...args) => {
            const a = now();
            orig(...args);
            measure("composite", now() - a);
          };
          v.mark = true;
        }
        return v;
      };
      let a = now(),
        checksum = 0;
      for (const e of s.events) checksum += e.end[0] + e.start[1];
      const iteration = now() - a;
      a = now();
      sim.seek(total);
      const submit = now() - a;
      a = now();
      ctx.getImageData(0, 0, 1, 1);
      const readback = now() - a;
      a = now();
      await frame();
      await frame();
      return {
        times,
        calls,
        submit,
        readback,
        twoFrames: now() - a,
        iteration,
        checksum,
        parsed,
        load,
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
      "../../outputs/phase12.7/render/profile-" + key + ".json",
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
