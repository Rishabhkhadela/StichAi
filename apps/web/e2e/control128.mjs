// Isolate load, drawing and reverse seeks. Both revisions run in one browser.
import { chromium } from "@playwright/test";
import ts from "typescript";
import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
import { createHash } from "node:crypto";
const source = {
  baseline: execFileSync(
    "git",
    ["show", "7b34b67:apps/simulator/playback.ts"],
    { encoding: "utf8" },
  ),
  candidate: readFileSync("../simulator/playback.ts", "utf8"),
};
const payload = execFileSync(
  "python",
  [
    "-c",
    "import sys,json;sys.path.insert(0,'scripts');from benchmark_phase10 import synthetic;print(json.dumps(synthetic(100000)))",
  ],
  { cwd: "../..", encoding: "utf8", maxBuffer: 200 * 1024 ** 2 },
);
const browser = await chromium.launch({
  executablePath: process.env.STITCHAI_CHROMIUM || undefined,
  args: ["--disable-gpu", "--no-sandbox"],
});
const rows = [];
try {
  for (let pair = 0; pair < 3; pair++) {
    for (const version of pair % 2
      ? ["candidate", "baseline"]
      : ["baseline", "candidate"]) {
      const page = await browser.newPage({
        viewport: { width: 1440, height: 1080 },
      });
      await page.setContent('<canvas width="1440" height="1080"></canvas>');
      const js = ts
        .transpileModule(source[version], {
          compilerOptions: {
            target: ts.ScriptTarget.ES2022,
            module: ts.ModuleKind.ES2022,
          },
        })
        .outputText.replace(/export /g, "");
      await page.addScriptTag({ content: js + ";window.Playback=Playback" });
      const metrics = await page.evaluate((json) => {
        const canvas = document.querySelector("canvas"),
          ctx = canvas.getContext("2d"),
          now = () => performance.now();
        const t = now(),
          scene = JSON.parse(json),
          parsed = now() - t;
        const start = now(),
          sim = new window.Playback(canvas, scene, {
            mode: "Thread",
            top: true,
            under: true,
            coverage: false,
            jumps: false,
          });
        const draw = (n) => {
          const a = now();
          sim.seek(n);
          ctx.getImageData(0, 0, 1, 1);
          return now() - a;
        };
        draw(1);
        const initial = now() - start,
          n = scene.events.length,
          full = draw(n),
          quarter = draw(Math.floor(n / 4)),
          half = draw(Math.floor(n / 2)),
          reverse = draw(Math.floor(n / 8));
        const playback = Array.from({ length: 45 }, (_, i) =>
          draw(Math.floor(n / 8) + 20 * (i + 1)),
        );
        sim.reset();
        const warm = draw(n);
        const a = now();
        sim.reset();
        draw(0);
        const reset = now() - a;
        const off = document.createElement("canvas");
        off.width = canvas.width;
        off.height = canvas.height;
        const offscreen = off.getContext("2d");
        sim.seek(n);
        ctx.getImageData(0, 0, 1, 1);
        const copies = [];
        for (let i = 0; i < 10; i++) {
          let t = now();
          offscreen.drawImage(canvas, 0, 0);
          offscreen.getImageData(0, 0, 1, 1);
          copies.push(now() - t);
        }
        sim.dispose();
        return {
          parsed,
          initial,
          full,
          quarter,
          half,
          reverse,
          playback,
          warm,
          reset,
          copies,
          n,
        };
      }, payload);
      rows.push({ pair, version, ...metrics });
      console.log(pair, version, metrics.full);
      await page.close();
    }
  }
  const digest = (s) =>
    createHash("sha256").update(s.replaceAll("\r\n", "\n")).digest("hex");
  writeFileSync(
    "../../outputs/phase12.8/render/runs.json",
    JSON.stringify(
      {
        browser: browser.version(),
        baseline: digest(source.baseline),
        candidate: digest(source.candidate),
        scene: digest(payload),
        rows,
      },
      null,
      2,
    ),
  );
} finally {
  await browser.close();
}
