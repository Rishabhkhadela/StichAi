type Point = [number, number];
type Movement = {
  index: number;
  op: string;
  start: Point;
  end: Point;
  block: number;
  length: number;
  time: number;
  role?: string;
  tag?: string;
  layer?: number;
  path?: string;
  strategy?: string;
  region?: string;
  quantized?: Point[];
  original?: Point;
  source_index?: number;
  duplicate?: boolean;
  near_duplicate?: boolean;
  invalid?: boolean;
  error?: number;
};
type Scene = {
  version: number;
  events: Movement[];
  name: string;
  kind: string;
  bounds: number[];
  blocks: { stitches: number; start: number; color: string; rgb: number[] | null }[];
  regions: any[];
  warnings: string[];
  stats: any;
  source_status: string;
  export_status: string;
  hoop: number[] | null;
  native_segments?: Record<string, Point[]>;
};
const el = (id: string) => document.getElementById(id) as HTMLInputElement;
const canvas = el("view") as unknown as HTMLCanvasElement,
  ctx = canvas.getContext("2d")!;
const cache = document.createElement("canvas"),
  ink = cache.getContext("2d")!;
let scene: Scene,
  n = 0,
  painted = 0,
  zoom = 1,
  cx = 0,
  cy = 0,
  raf = 0,
  version = 0,
  selected = -1;
let activeBlock = 0;
let cells = new Map<string, number[]>(),
  wide: number[] = [],
  step = 1;
function indexScene(s: Scene) {
  cells = new Map();
  wide = [];
  step = Math.max(1, s.bounds[2] - s.bounds[0], s.bounds[3] - s.bounds[1]) / 48;
  for (const e of s.events) {
    if (e.op !== "STITCH") continue;
    const xs = [e.start[0], e.end[0]]
      .sort((a, b) => a - b)
      .map((v) => Math.floor(v / step));
    const ys = [e.start[1], e.end[1]]
      .sort((a, b) => a - b)
      .map((v) => Math.floor(v / step));
    if ((xs[1] - xs[0] + 1) * (ys[1] - ys[0] + 1) > 32) {
      wide.push(e.index);
      continue;
    }
    for (let x = xs[0]; x <= xs[1]; x++)
      for (let y = ys[0]; y <= ys[1]; y++) {
        const key = x + "," + y;
        let bin = cells.get(key);
        if (!bin) {
          bin = [];
          cells.set(key, bin);
        }
        bin.push(e.index);
      }
  }
}
function nearby(x: number, y: number) {
  const X = (x - canvas.width / 2) / zoom + cx,
    Y = cy - (y - canvas.height / 2) / zoom,
    r = 9 / zoom;
  if (r > 4 * step) return scene.events.map((e) => e.index);
  const found = new Set(wide);
  for (let a = Math.floor((X - r) / step); a <= Math.floor((X + r) / step); a++)
    for (
      let b = Math.floor((Y - r) / step);
      b <= Math.floor((Y + r) / step);
      b++
    ) {
      for (const i of cells.get(a + "," + b) || []) found.add(i);
    }
  return found;
}

let drag: number[] | null = null,
  moved = false,
  playing = false,
  elapsed = 0,
  previous = 0;
const toScreen = (p: Point): Point => [
  (p[0] - cx) * zoom + canvas.width / 2,
  (cy - p[1]) * zoom + canvas.height / 2,
];
function stroke(a: Point, b: Point, color: string, w: number) {
  ink.beginPath();
  ink.strokeStyle = color;
  ink.lineWidth = w;
  ink.lineCap = "round";
  ink.moveTo(...a);
  ink.lineTo(...b);
  ink.stroke();
}
function background() {
  ink.fillStyle = el("fabric").value === "Dark" ? "#363b3c" : "#eeeae0";
  ink.fillRect(0, 0, canvas.width, canvas.height);
  if (el("fabric").value === "Linen") {
    ink.fillStyle = "#ddd8cd";
    for (let i = 0; i < canvas.width; i += 5)
      ink.fillRect(i, 0, 1, canvas.height);
    for (let i = 0; i < canvas.height; i += 5)
      ink.fillRect(0, i, canvas.width, 1);
  }
  if (el("mode").value === "coverage") {
    for (const r of scene.regions) {
      const g = r.uncovered;
      if (!g) continue;
      for (const poly of g.type === "Polygon"
        ? [g.coordinates]
        : g.coordinates) {
        ink.beginPath();
        for (const ring of poly) {
          ring.forEach((p: Point, i: number) =>
            i ? ink.lineTo(...toScreen(p)) : ink.moveTo(...toScreen(p)),
          );
          ink.closePath();
        }
        ink.fillStyle = "#da7269";
        ink.fill("evenodd");
      }
    }
  }
  if (el("boundary").checked && scene.hoop) {
    const h = scene.hoop,
      a = toScreen([h[0], h[3]]),
      b = toScreen([h[2], h[1]]);
    ink.strokeStyle = "#515956";
    ink.strokeRect(...a, b[0] - a[0], b[1] - a[1]);
  }
  if (el("boundary").checked)
    for (const r of scene.regions) {
      const g = r.original;
      if (!g) continue;
      for (const poly of g.type === "Polygon" ? [g.coordinates] : g.coordinates)
        for (const ring of poly) {
          ink.beginPath();
          ring.forEach((p: Point, i: number) =>
            i ? ink.lineTo(...toScreen(p)) : ink.moveTo(...toScreen(p)),
          );
          ink.strokeStyle = "#79837a";
          ink.lineWidth = 1;
          ink.stroke();
        }
    }
}
const density = new Map<string, number>();
function drawEvent(e: Movement) {
  if (
    (el("visibility").value === "Selected only" && e.block !== activeBlock) ||
    (el("visibility").value === "Through selected" && e.block > activeBlock)
  )
    return;
  const a = toScreen(e.start),
    b = toScreen(e.end),
    mode = el("mode").value;
  if (
    (e.role === "UNDERLAY" && !el("under").checked) ||
    (e.role === "TOP_STITCH" && !el("top").checked)
  )
    return;
  if (e.op === "TRIM" && el("jump").checked) {
    ink.fillStyle = "#b22a80";
    ink.fillRect(b[0] - 3, b[1] - 3, 6, 6);
    return;
  }
  if (e.op === "JUMP" && el("jump").checked) {
    ink.setLineDash([4, 4]);
    stroke(a, b, "#bc7132", 1);
    ink.setLineDash([]);
    return;
  }
  if (e.op !== "STITCH") return;
  const rgb = scene.blocks[e.block].rgb,
    color = rgb ? "rgb(" + rgb.join(",") + ")" : el("fallback").value;
  if (mode === "duplicate") {
    if (e.duplicate || e.near_duplicate) {
      ink.fillStyle = e.duplicate ? "#9b245d" : "#c87921";
      ink.fillRect(b[0] - 2, b[1] - 2, 4, 4);
    }
    return;
  }
  if (mode === "quantized") {
    const pts = e.quantized;
    if (pts)
      stroke(
        toScreen(pts[0]),
        toScreen(pts[1]),
        e.invalid ? "#c43c32" : "#794694",
        2,
      );
    else stroke(a, b, "#794694", 2);
    return;
  }
  if (mode === "coverage") {
    stroke(a, b, "rgba(59,88,69,.3)", 1);
    return;
  }
  if (mode === "split") {
    const src = e.quantized
        ? [e.start, e.end]
        : scene.native_segments?.[String(e.source_index)],
      dst = e.quantized || [e.start, e.end];
    if (!src) return;
    const side = (p: Point, m: number): Point => {
      const [x, y] = toScreen(p);
      return [
        x / 2 + (canvas.width * m) / 2,
        (y - canvas.height / 2) / 2 + canvas.height / 2,
      ];
    };
    stroke(side(src[0], 0), side(src[1], 0), "#356aae", 2);
    stroke(
      side(dst[0], 1),
      side(dst[1], 1),
      e.invalid ? "#c53825" : "#9847aa",
      2,
    );
    return;
  }
  if (mode === "error") {
    const k = Math.min(1, (e.error || 0) / 0.070711);
    stroke(
      a,
      b,
      "rgb(" + Math.round(k * 240) + ",60," + Math.round((1 - k) * 230) + ")",
      2,
    );
    return;
  }
  if (mode === "compare") {
    stroke(a, b, "#356aae", 3);
    const pts = e.quantized || scene.native_segments?.[String(e.source_index)];
    if (pts) {
      ink.globalAlpha = Number(el("opacity").value) / 100;
      stroke(
        toScreen(pts[0]),
        toScreen(pts[1]),
        e.invalid ? "#bb301e" : "#9847aa",
        2,
      );
      ink.globalAlpha = 1;
    }
    return;
  }
  if (mode === "density") {
    const x = Math.floor(e.end[0] * 2),
      y = Math.floor(e.end[1] * 2),
      key = x + "," + y,
      k = (density.get(key) || 0) + 1;
    density.set(key, k);
    const p = toScreen([x / 2, (y + 1) / 2]);
    ink.fillStyle = "rgb(" + Math.min(255, 70 + k * 22) + ",60,80)";
    ink.fillRect(...p, Math.max(1, zoom / 2), Math.max(1, zoom / 2));
    return;
  }
  if (mode === "quality") {
    stroke(a, b, "hsl(" + Math.max(0, 220 - e.length * 27) + " 65% 47%)", 2);
    return;
  }
  if (mode === "technical") {
    stroke(a, b, color, 1.5);
    return;
  }
  const w = Math.max(1, zoom * 0.32);
  stroke(a, b, "#49504a", w);
  stroke(a, b, color, w * 0.78);
  const dx = b[0] - a[0],
    dy = b[1] - a[1],
    len = Math.hypot(dx, dy) || 1,
    angle = (Number(el("light").value) * Math.PI) / 180;
  const shift =
      (0.19 * w * (-dy * Math.cos(angle) + dx * Math.sin(angle))) / len,
    ox = (-dy * shift) / len,
    oy = (dx * shift) / len;
  stroke(
    [a[0] + ox, a[1] + oy],
    [b[0] + ox, b[1] + oy],
    "rgba(255,255,255,.36)",
    Math.max(0.5, w * 0.17),
  );
}
function paint(reset = false) {
  if (!scene) return;
  if (reset || painted > n) {
    painted = 0;
    density.clear();
    background();
  }
  for (; painted < n; painted++) drawEvent(scene.events[painted]);
  ctx.drawImage(cache, 0, 0);
  const e = scene.events[n - 1],
    p = toScreen(e ? e.end : [0, 0]);
  ctx.beginPath();
  ctx.arc(...p, 4, 0, 2 * Math.PI);
  ctx.fillStyle = "#df572d";
  ctx.fill();
  ctx.strokeStyle = "white";
  ctx.stroke();
  el("timeline").value = String(n);
  el("counter").textContent = n + " / " + scene.events.length;
  el("scale").textContent = zoom.toFixed(1) + " px/mm";
  const s = scene.events[selected >= 0 ? selected : n - 1];
  el("info").textContent = s
    ? [
        s.op + " · command " + (s.index + 1),
        s.end.map((x) => x.toFixed(2)).join(", ") + " mm",
        s.length.toFixed(3) + " mm movement",
        s.start.map((x) => x.toFixed(2)).join(", ") + " mm start",
        s.region || "Region unavailable",
        s.path || "Path unavailable",
        scene.blocks[s.block].color,
        [s.role, s.strategy, s.tag].filter(Boolean).join(" · "),
        "Block " + (s.block + 1) + " · " + s.time.toFixed(2) + " estimated s",
      ].join("\n")
    : "Origin · 0, 0 mm";
}
function fit(b: number[]) {
  cx = (b[0] + b[2]) / 2;
  cy = (b[1] + b[3]) / 2;
  zoom =
    0.84 *
    Math.min(
      canvas.width / Math.max(1, b[2] - b[0]),
      canvas.height / Math.max(1, b[3] - b[1]),
    );
  paint(true);
}
function resize() {
  const r = canvas.getBoundingClientRect();
  canvas.width = cache.width = Math.max(1, Math.round(r.width));
  canvas.height = cache.height = Math.max(1, Math.round(r.height));
  if (scene) fit(scene.bounds);
}
function seek(value: number) {
  selected = -1;
  n = Math.max(0, Math.min(scene.events.length, value));
  elapsed = scene.events[n - 1]?.time || 0;
  paint();
}
function pause() {
  playing = false;
  cancelAnimationFrame(raf);
  el("play").textContent = "Play";
}
function tick(t: number) {
  if (!playing) return;
  elapsed += ((t - previous) / 1000) * parseFloat(el("speed").value);
  previous = t;
  while (n < scene.events.length && scene.events[n].time <= elapsed) n++;
  paint();
  if (n === scene.events.length) pause();
  else raf = requestAnimationFrame(tick);
}
function load(s: Scene) {
  if (
    s.version !== 1 ||
    !Array.isArray(s.events) ||
    s.events.length > 200000 ||
    s.bounds.length !== 4 ||
    !s.bounds.every(Number.isFinite)
  )
    throw Error("Invalid scene or command limit");
  for (const [i, e] of s.events.entries())
    if (
      e.index !== i ||
      !Number.isFinite(e.time) ||
      ![...e.start, ...e.end].every(Number.isFinite) ||
      !s.blocks[e.block]
    )
      throw Error("Invalid timeline");
  pause();
  activeBlock = 0;
  scene = s;
  indexScene(s);
  n = s.events.length;
  selected = -1;
  el("timeline").max = String(n);
  el("name").textContent = s.name;
  el("state").textContent = s.kind + " · " + s.source_status;
  el("warn").textContent = [
    s.export_status === "rejected" ? "Machine export rejected" : "",
    ...s.warnings,
  ]
    .filter(Boolean)
    .join("\n");
  el("summary").textContent =
    (s.stats.counts.STITCH || 0) +
    " stitches · " +
    s.blocks.length +
    " thread blocks";
  el("blocks").replaceChildren();
  for (const [i, b] of s.blocks.entries()) {
    const button = document.createElement("button"),
      dot = document.createElement("span");
    dot.className = "dot";
    dot.style.background = b.rgb ? "rgb(" + b.rgb.join(",") + ")" : "#889199";
    button.append(
      dot,
      document.createTextNode(
        i +
          1 +
          "  " +
          b.color +
          (b.rgb ? "" : " · unknown RGB") +
          " · " +
          s.blocks[i].stitches +
          " stitches",
      ),
    );
    button.onclick = () => {
      pause();
      activeBlock = i;
      seek(b.start + 1);
      paint(true);
    };
    el("blocks").append(button);
  }
  for (const option of Array.from(
    (el("mode") as unknown as HTMLSelectElement).options,
  )) {
    option.disabled =
      ["compare", "split", "error", "coverage"].includes(option.value) &&
      !s.regions.length;
  }
  if (
    !s.regions.length &&
    ["compare", "split", "error", "coverage"].includes(el("mode").value)
  )
    el("mode").value = "technical";
  el("hoop").disabled = !s.hoop;
  resize();
  version++;
}
el("file").onchange = async () => {
  const f = el("file").files?.[0];
  if (!f) return;
  try {
    if (f.size > 128 * 1024 * 1024) throw Error("Scene exceeds 128 MiB");
    load(JSON.parse(await f.text()));
  } catch (e) {
    el("warn").textContent = String(e);
  }
};
el("timeline").oninput = () => {
  pause();
  seek(Number(el("timeline").value));
};
for (const [id, fn] of Object.entries({
  first: () => seek(0),
  back: () => seek(n - 1),
  next: () => seek(n + 1),
  last: () => seek(scene.events.length),
}))
  el(id).onclick = () => {
    if (scene) {
      pause();
      fn();
    }
  };
el("play").onclick = () => {
  if (!scene) return;
  if (playing) {
    pause();
    return;
  }
  if (n === scene.events.length) seek(0);
  playing = true;
  el("play").textContent = "Pause";
  previous = performance.now();
  raf = requestAnimationFrame(tick);
};
el("fit").onclick = () => scene && fit(scene.bounds);
el("hoop").onclick = () => scene?.hoop && fit(scene.hoop);
function magnify(f: number) {
  zoom = Math.max(0.01, Math.min(2000, zoom * f));
  paint(true);
}
el("plus").onclick = () => magnify(1.3);
el("minus").onclick = () => magnify(1 / 1.3);
for (const id of [
  "mode",
  "jump",
  "under",
  "top",
  "boundary",
  "fabric",
  "light",
  "fallback",
  "opacity",
  "visibility",
])
  el(id).oninput = () => paint(true);
canvas.onwheel = (e) => {
  e.preventDefault();
  magnify(e.deltaY < 0 ? 1.15 : 1 / 1.15);
};
canvas.onpointerdown = (e) => {
  drag = [e.clientX, e.clientY];
  moved = false;
  canvas.setPointerCapture(e.pointerId);
};
canvas.onpointermove = (e) => {
  if (!drag) return;
  let dx = e.clientX - drag[0],
    dy = e.clientY - drag[1];
  if (dx || dy) {
    moved = true;
    cx -= dx / zoom;
    cy += dy / zoom;
    drag = [e.clientX, e.clientY];
    paint(true);
  }
};
canvas.onpointerup = (e) => {
  drag = null;
  if (moved || !scene) return;
  let best = 9;
  selected = -1;
  for (const i of nearby(e.offsetX, e.offsetY)) {
    if (i >= n) continue;
    const s = scene.events[i];
    if (s.op !== "STITCH") continue;
    const a = toScreen(s.start),
      b = toScreen(s.end),
      dx = b[0] - a[0],
      dy = b[1] - a[1],
      t = Math.max(
        0,
        Math.min(
          1,
          ((e.offsetX - a[0]) * dx + (e.offsetY - a[1]) * dy) /
            (dx * dx + dy * dy || 1),
        ),
      );
    const d = Math.hypot(a[0] + t * dx - e.offsetX, a[1] + t * dy - e.offsetY);
    if (d <= best) {
      best = d;
      selected = i;
    }
  }
  paint();
};
el("blockEnd").onclick = () => {
  if (scene) {
    pause();
    seek(scene.blocks[activeBlock + 1]?.start ?? scene.events.length);
  }
};
new ResizeObserver(resize).observe(el("surface"));
const initial = JSON.parse(el("initial").textContent || "null");
if (initial) load(initial);
