// Phase 10 scene and incremental prefix rendering adapted for the Studio viewport.
export type Point = [number, number];
export type Movement = {
  index: number;
  op: string;
  block: number;
  start: Point;
  end: Point;
  length: number;
  role?: string;
  layer?: number;
  strategy?: string;
  region?: string;
  time: number;
  invalid?: boolean;
  quantized?: Point[];
};
export type Shape = { type: string; coordinates: Point[][] | Point[][][] };
export type Scene = {
  events: Movement[];
  bounds: number[];
  blocks: {
    start: number;
    stitches: number;
    rgb: number[] | null;
    color: string;
  }[];
  regions: { region: string; uncovered?: Shape; coverage?: unknown }[];
  stats: {
    penetrations: number;
    estimated_seconds: number;
    underlay: number;
    top: number;
  };
};
export type Options = {
  top: boolean;
  under: boolean;
  jumps: boolean;
  mode: string;
  coverage: boolean;
  hoop?: number[];
};
export function visible(e: Movement, o: Options) {
  return !(
    (e.role === "UNDERLAY" && !o.under) ||
    (e.role === "TOP_STITCH" && !o.top)
  );
}
export function line(
  c: CanvasRenderingContext2D,
  a: Point,
  b: Point,
  color: string,
  w: number,
) {
  c.strokeStyle = color;
  c.lineWidth = w;
  c.beginPath();
  c.moveTo(a[0], a[1]);
  c.lineTo(b[0], b[1]);
  c.stroke();
}
export class Playback {
  painted = 0;
  // At most four RGBA backing stores, local to this scene and visibility state.
  private checkpoints = new Map<number, HTMLCanvasElement>();
  private stride = Infinity;
  private colors: string[];
  private nextCheckpoint = Infinity;
  private snapshot(index: number) {
    if (this.checkpoints.has(index)) return;
    const bitmap = document.createElement("canvas");
    bitmap.width = this.canvas.width;
    bitmap.height = this.canvas.height;
    const context = bitmap.getContext("2d");
    if (!context) return;
    context.drawImage(this.canvas, 0, 0);
    this.checkpoints.set(index, bitmap);
  }
  dispose() {
    for (const b of this.checkpoints.values()) {
      b.width = 0;
      b.height = 0;
    }
    this.checkpoints.clear();
    this.grid.clear();
    this.colors = [];
    this.painted = 0;
    this.scene = { ...this.scene, events: [], blocks: [], regions: [] };
    this.prefix = new Uint32Array(0);
  }
  prefix: Uint32Array;
  grid = new Map<string, number[]>();
  scale: number;
  ox: number;
  oy: number;
  constructor(
    public canvas: HTMLCanvasElement,
    public scene: Scene,
    public options: Options,
  ) {
    this.colors = scene.blocks.map(({ rgb }) =>
      rgb ? "rgb(" + rgb.join(",") + ")" : "#737c90",
    );
    if (
      scene.events.length >= 5000 &&
      canvas.width * canvas.height <= 1440 * 1080 &&
      typeof document !== "undefined"
    ) {
      const count = scene.events.length >= 20000 ? 4 : 2;
      this.stride = Math.ceil(scene.events.length / count);
    }
    const [l, b, r, t] = scene.bounds;
    this.scale =
      0.81 *
      Math.min(
        canvas.width / Math.max(1, r - l),
        canvas.height / Math.max(1, t - b),
      );
    this.ox = (canvas.width - (l + r) * this.scale) / 2;
    this.oy = (canvas.height + (t + b) * this.scale) / 2;
    this.prefix = new Uint32Array(scene.events.length + 1);
    scene.events.forEach((e, i) => {
      this.prefix[i + 1] = this.prefix[i] + Number(e.op === "STITCH");
      if (e.op === "STITCH") {
        const key = this.key(...e.end);
        if (!this.grid.has(key)) this.grid.set(key, []);
        this.grid.get(key)!.push(i);
      }
    });
    this.reset();
  }
  key(x: number, y: number) {
    return Math.floor(x) + "," + Math.floor(y);
  }
  hit(x: number, y: number) {
    const u = (x - this.ox) / this.scale,
      v = (this.oy - y) / this.scale;
    let best = 12 / this.scale,
      hit = -1;
    const r = Math.min(12, Math.ceil(best));
    for (let i = -r; i <= r; i++)
      for (let j = -r; j <= r; j++)
        for (const k of this.grid.get(this.key(u + i, v + j)) || []) {
          const e = this.scene.events[k];
          if (k >= this.painted || !visible(e, this.options)) continue;
          const d = Math.hypot(u - e.end[0], v - e.end[1]);
          if (d <= best) {
            hit = k;
            best = d;
          }
        }
    return hit;
  }
  point([x, y]: Point): Point {
    return [this.ox + x * this.scale, this.oy - y * this.scale];
  }
  reset() {
    this.painted = 0;
    const c = this.canvas.getContext("2d")!;
    c.clearRect(0, 0, this.canvas.width, this.canvas.height);
    c.lineCap = "round";
    if (this.options.coverage)
      for (const region of this.scene.regions) {
        const shape = region.uncovered;
        if (!shape) continue;
        const polygons = (
          shape.type === "Polygon" ? [shape.coordinates] : shape.coordinates
        ) as Point[][][];
        for (const poly of polygons) {
          c.beginPath();
          for (const ring of poly) {
            ring.forEach((p, i) =>
              i ? c.lineTo(...this.point(p)) : c.moveTo(...this.point(p)),
            );
            c.closePath();
          }
          c.fillStyle = "#ff404080";
          c.fill("evenodd");
        }
      }
  }
  seek(count: number) {
    count = Math.min(this.scene.events.length, Math.max(0, Math.trunc(count)));
    let best = count >= this.painted ? this.painted : 0;
    for (const key of this.checkpoints.keys())
      if (key <= count && key > best) best = key;
    if (count < this.painted || best > this.painted) {
      this.reset();
      if (best) {
        const ctx = this.canvas.getContext("2d")!;
        ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);
        ctx.drawImage(this.checkpoints.get(best)!, 0, 0);
        this.painted = best;
      }
    }
    this.nextCheckpoint =
      (Math.floor(this.painted / this.stride) + 1) * this.stride;
    const c = this.canvas.getContext("2d")!,
      o = this.options;
    const threadWidth = Math.max(1, this.scale * 0.32),
      pigment = threadWidth * 0.78,
      highlight = Math.max(0.5, threadWidth * 0.17);
    for (
      ;
      this.painted < Math.min(count, this.scene.events.length);
      this.painted++
    ) {
      if (this.painted === this.nextCheckpoint) {
        this.snapshot(this.painted);
        this.nextCheckpoint += this.stride;
      }
      const e = this.scene.events[this.painted];
      if (!visible(e, o)) continue;
      // The three strokes share a path and screen coordinates only within one
      // movement. Batching across movements changes overlap and alpha order.
      if (e.op === "STITCH" && o.mode === "Thread") {
        const ax = this.ox + e.start[0] * this.scale,
          ay = this.oy - e.start[1] * this.scale,
          bx = this.ox + e.end[0] * this.scale,
          by = this.oy - e.end[1] * this.scale,
          dx = bx - ax,
          dy = by - ay,
          len = Math.hypot(dx, dy) || 1,
          shift = (0.19 * threadWidth * (dx - dy) * Math.SQRT1_2) / len,
          x = (-dy * shift) / len,
          y = (dx * shift) / len;
        c.beginPath();
        c.moveTo(ax, ay);
        c.lineTo(bx, by);
        c.strokeStyle = "#49504a";
        c.lineWidth = threadWidth;
        c.stroke();
        c.strokeStyle = this.colors[e.block] ?? "#737c90";
        c.lineWidth = pigment;
        c.stroke();
        c.beginPath();
        c.moveTo(ax + x, ay + y);
        c.lineTo(bx + x, by + y);
        c.strokeStyle = "#ffffff5c";
        c.lineWidth = highlight;
        c.stroke();
        continue;
      }
      const a = this.point(e.start),
        b = this.point(e.end);
      if (e.op === "JUMP" && o.jumps) {
        c.setLineDash([5, 5]);
        line(c, a, b, "#b56529", 1);
        c.setLineDash([]);
      }
      if (e.op !== "STITCH") continue;
      const color = this.colors[e.block] ?? "#737c90";
      if (o.mode === "Grid comparison") {
        line(c, a, b, "#3169a6", 3);
        if (e.quantized)
          line(
            c,
            this.point(e.quantized[0]),
            this.point(e.quantized[1]),
            e.invalid ? "#d21c29" : "#9246a3",
            1.6,
          );
      } else line(c, a, b, color, 1.5);
    }
    if (
      Number.isFinite(this.stride) &&
      (count === this.scene.events.length || count === this.nextCheckpoint)
    )
      this.snapshot(count);
  }
}
