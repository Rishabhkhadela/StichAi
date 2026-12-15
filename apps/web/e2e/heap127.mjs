import { chromium } from "@playwright/test";
import { writeFileSync } from "node:fs";
const out = process.env.STITCHAI_EVIDENCE;
if (!out?.endsWith("/") || !process.env.STUDIO_BROWSER_TEST)
  throw Error(
    "Select a new evidence directory with a trailing slash and disposable browser test services.",
  );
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
  const snapshot = async (label) => {
    const chunks = [],
      receive = ({ chunk }) => chunks.push(chunk);
    c.on("HeapProfiler.addHeapSnapshotChunk", receive);
    try {
      await c.send("HeapProfiler.takeHeapSnapshot", { reportProgress: false });
    } finally {
      c.off("HeapProfiler.addHeapSnapshotChunk", receive);
    }
    const { snapshot, nodes, strings, edges } = JSON.parse(chunks.join(""));
    const meta = snapshot.meta,
      fields = meta.node_fields,
      step = fields.length,
      classes = new Map(),
      incoming = new Map();
    const shapes={query:0,cache:0,store:0}; let detached = 0,
      dom = 0,
      offset = 0;
    const ef = meta.edge_fields;
    for (let j = 0; j < nodes.length; j += step) {
      const type = meta.node_types[0][nodes[j]],
        name = strings[nodes[j + 1]];
      const detach = nodes[j + fields.indexOf("detachedness")];
      if (detach === 2) {
        detached++;
        if (type === "native" && /HTML|Element|Text|^</.test(name)) dom++;
      }
      const key = type + ":" + name,
        count = nodes[j + fields.indexOf("edge_count")];
      if (
        ["object", "native", "closure", "array"].includes(type) &&
        /^[a-zA-Z0-9_.$ ()<>-]{0,75}$/.test(name) &&
        !name.includes("http")
      ) {
        if (type==="object") {
           let flags=0;
           for(let ix=offset;ix<offset+count*ef.length;ix+=ef.length){
             if(meta.edge_types[0][edges[ix]]!=="property")continue;
             const prop=strings[edges[ix+ef.indexOf("name_or_index")]];
             flags |= ({queryKey:1,queryHash:2,getState:4,setState:8,subscribe:16,queries:32,mutations:64})[prop] || 0;
           }
           if((flags&3)===3)shapes.query++;
           if((flags&28)===28)shapes.store++;
           if((flags&96)===96)shapes.cache++;
        }
        let o = classes.get(key) || [0, 0];
        o[0]++;
        o[1] += nodes[j + fields.indexOf("self_size")];
        classes.set(key, o);
        for (let k = offset; k < offset + count * ef.length; k += ef.length) {
          let to = edges[k + ef.indexOf("to_node")],
            target = strings[nodes[to + 1]];
          if (
            [
              "HTMLCanvasElement",
              "Uint32Array",
              "Animation",
              "ResizeObserver",
              "Blob",
              "Worker",
              "HTMLImageElement",
              "EventListener",
              "Detached HTMLCanvasElement",
            ].includes(target) &&
            meta.edge_types[0][edges[k]] !== "weak"
          ) {
            const pair = key + " -> " + target;
            incoming.set(pair, (incoming.get(pair) || 0) + 1);
          }
        }
      }
      offset += count * ef.length;
    }
    save(label, {
      detached,
      detachedDomCandidates: dom, propertySignatures:shapes,
      classes: Object.fromEntries(classes),
      references: Object.fromEntries(incoming),
    });
  };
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
    const create=URL.createObjectURL.bind(URL),revoke=URL.revokeObjectURL.bind(URL), live=new Set();
    URL.createObjectURL=(...args)=>{const u=create(...args);live.add(u);return u};
    URL.revokeObjectURL=(url)=>{live.delete(url);return revoke(url)};
    const tids=new Set(),iids=new Set();
    const timer=window.setTimeout.bind(window),interval=window.setInterval.bind(window);
    const cancel=window.clearTimeout.bind(window),cancelInterval=window.clearInterval.bind(window);
    window.setTimeout=(fn,ms,...args)=>{
        if (typeof fn!=="function") return timer(fn,ms,...args);
        const id=timer(function(){tids.delete(id);return fn.apply(this,args)},ms);
        tids.add(id);return id;
    };
    window.setInterval=(...args)=>{const id=interval(...args);iids.add(id);return id};
    window.clearInterval=id=>{tids.delete(id);iids.delete(id);cancelInterval(id)};
    window.clearTimeout=id=>{tids.delete(id);iids.delete(id);cancel(id)};
    window.qaMemory=()=>({resources:performance.getEntriesByType("resource").length,entries:performance.getEntries().length,blobUrls:live.size,timeouts:tids.size,intervals:iids.size,canvasPixels:[...document.querySelectorAll("canvas")].reduce((n,c)=>n+c.width*c.height,0)});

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
  while (i < 12) {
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
    const duration=2500;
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
    row.beforeCollection=await p.evaluate(()=>window.qaMemory());
    if (process.env.CLEAR_TIMINGS==="1") await p.evaluate(()=>performance.clearResourceTimings());
    row.closed_js = await sample();
    row.retained=await p.evaluate(()=>window.qaMemory());
    row.counters = await c.send("Memory.getDOMCounters");
    row.workers = p.workers().length;
    if (i === 3) await snapshot("warm");
    row.elapsed_seconds = (performance.now() - start) / 1000;
    samples.push(row);
    console.log(i, n, Math.round(row.elapsed_seconds), row.closed_js);
    if (i < 4) {
      rows.push(row);
      save("full_application_performance", rows);
    }
    save("sustained_browser_report", {
      method:
        "Production Next UI, synthetic Phase 10 scenes seeded for performance only. Chromium rAF and observed timeline changes over 2.5 seconds at 5x. Playwright action plus two frames. Post-GC CDP JS bytes. No GPU or total memory estimate.",
      samples,
      seconds: row.elapsed_seconds,
    });
    i++;
  }
  await snapshot("end");
} finally {
  await b.close();
}
