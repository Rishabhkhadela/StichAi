import { chromium } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
import ts from "typescript";
const browser = await chromium.launch({
  executablePath: process.env.STITCHAI_CHROMIUM || undefined,
  args: ["--disable-gpu", "--no-sandbox"],
});
try {
  const p = await browser.newPage();
  const prior = execFileSync(
    "git",
    ["show", "aa2e425:apps/simulator/playback.ts"],
    { encoding: "utf8" },
  );
  const present = readFileSync("../simulator/playback.ts", "utf8");
  for (const [name, src] of [
    ["before", prior],
    ["after", present],
  ]) {
    const js = ts
      .transpileModule(src, {
        compilerOptions: {
          target: ts.ScriptTarget.ES2022,
          module: ts.ModuleKind.ES2022,
        },
      })
      .outputText.replace(/export /g, "");
    await p.addScriptTag({
      content: "(()=>{" + js + ";window." + name + "=Playback})()",
    });
  }
  const cases = [];
  for (const fixture of ["repeated", "hole", "rounded", "layers", "workload"]) {
    const payload =
      fixture === "workload"
        ? execFileSync(
            "python",
            [
              "-c",
              "import sys,json;sys.path.insert(0,'scripts');from benchmark_phase10 import synthetic;print(json.dumps(synthetic(100000)))",
            ],
            { cwd: "../..", maxBuffer: 310000000, encoding: "utf8" },
          )
        : readFileSync(
            fixture === "repeated"
              ? "tests/repeated.json"
              : fixture === "layers"
                ? "../../outputs/phase10/multiple-layers/simulation_scene.json"
                : "../../outputs/phase11/" + fixture + "/simulation_scene.json",
            "utf8",
          );
    const results = await p.evaluate((text) => {
      const scene = JSON.parse(text),
        n = scene.events.length,
        results = [];
      for (const opts of [
        {
          mode: "Thread",
          under: true,
          top: true,
          jumps: false,
          coverage: false,
        },
        {
          mode: "Technical",
          under: false,
          top: true,
          jumps: true,
          coverage: true,
        },
        {
          mode: "Grid comparison",
          under: true,
          top: true,
          jumps: false,
          coverage: false,
        },
      ]) {
        const build = (K) => {
          const c = document.createElement("canvas");
          c.width = 1440;
          c.height = 1080;
          return new K(c, scene, opts);
        };
        const ref = build(window.before),
          next = build(window.after);
        const counts = [
          n,
          Math.floor(0.51 * n),
          n,
          Math.floor(0.25 * n),
          Math.floor(0.76 * n),
          0,
          n,
        ];
        for (const index of counts) {
          ref.seek(index);
          next.seek(index);
          const pixels = (x) =>
            new Uint32Array(
              x.canvas.getContext("2d").getImageData(0, 0, 1440, 1080).data
                .buffer,
            );
          const a = pixels(ref),
            b = pixels(next);
          if (
            a.some((v, i) => v !== b[i]) ||
            ref.prefix[index] !== next.prefix[index]
          )
            throw Error("Rendering changed " + opts.mode + " " + index);
          const pt = next.point(scene.events[Math.max(0, index - 1)].end);
          if (next.hit(...pt) !== ref.hit(...pt))
            throw Error("Needle selection changed");
        }
        const count = next.checkpoints.size;
        next.dispose();
        if (count > 4 || next.checkpoints.size)
          throw Error("Checkpoint budget");
        results.push({ mode: opts.mode, prefixes: counts, checkpoints: count });
      }
      return results;
    }, payload);
    cases.push({ fixture, results });
  }
  writeFileSync(
    "../../outputs/phase12.7/render/pixel_regression.json",
    JSON.stringify(
      { reference: "aa2e425", dimensions: [1440, 1080], identical: true, cases },
      null,
      2,
    ),
  );
} finally {
  await browser.close();
}
