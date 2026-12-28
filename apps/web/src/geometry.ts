// The objects of a finished version as shapes over the picture. Millimeters have
// their origin in the middle of the design with y pointing up, pixels do not.
import type { Canvas } from "./decisions";

export type Point = [number, number];
export type Shape = {
  id: string;
  label: string;
  kind: string;
  color: string;
  geometry: { type: string; coordinates: Point[][] } | null;
  strokes: { a: number; b: number; points: Point[]; widths: number[] }[];
  intent: { technique: string; alternatives: string[] };
  review: string;
};
export type Graph = {
  width_mm: number;
  height_mm: number;
  colors: Record<string, Point | [number, number, number]>;
  objects: Shape[];
};
export type Edit = { op: string } & Record<string, unknown>;

export const toPixel = (c: Canvas, [x, y]: Point): Point => [
  c.center_px[0] + x / c.mm_per_pixel,
  c.center_px[1] - y / c.mm_per_pixel,
];
export const toMm = (c: Canvas, [x, y]: Point): Point => [
  Math.round((x - c.center_px[0]) * c.mm_per_pixel * 1000) / 1000,
  Math.round((c.center_px[1] - y) * c.mm_per_pixel * 1000) / 1000,
];
export const far = (a: Point, b: Point) => Math.hypot(a[0] - b[0], a[1] - b[1]);
const line = (c: Canvas, points: Point[]) =>
  points
    .map((p) =>
      toPixel(c, p)
        .map((n) => n.toFixed(2))
        .join(" "),
    )
    .join("L");
/** One path for an object: its outline with openings, or its center lines. */
export const drawn = (c: Canvas, o: Shape) =>
  o.geometry
    ? o.geometry.coordinates.map((r) => "M" + line(c, r) + "Z").join("")
    : o.strokes.map((s) => "M" + line(c, s.points)).join("");

const inside = ([x, y]: Point, ring: Point[]) => {
  let odd = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [a, b] = ring[i],
      [c, d] = ring[j];
    if (b > y !== d > y && x < ((c - a) * (y - b)) / (d - b) + a) odd = !odd;
  }
  return odd;
};
const beside = (p: Point, points: Point[]) => {
  let best = Infinity;
  for (let i = 1; i < points.length; i++) {
    const [a, b] = [points[i - 1], points[i]],
      size = far(a, b) ** 2,
      t = size
        ? Math.min(
            1,
            Math.max(
              0,
              ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) /
                size,
            ),
          )
        : 0;
    best = Math.min(
      best,
      far(p, [a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])]),
    );
  }
  return best;
};
const area = (ring: Point[]) =>
  Math.abs(
    ring.reduce((sum, [x, y], i) => {
      const [a, b] = ring[(i + 1) % ring.length];
      return sum + x * b - a * y;
    }, 0) / 2,
  );
/** The object that a click means. A small one wins over a large one below it. */
export function pick(objects: Shape[], p: Point, reach = 1): Shape | undefined {
  const near = objects
    .filter((o) => o.review !== "excluded")
    .flatMap((o) => {
      const [outer, ...holes] = o.geometry?.coordinates || [];
      if (outer && inside(p, outer) && !holes.some((h) => inside(p, h)))
        return [{ o, d: 0, size: area(outer) }];
      const d = Math.min(
        ...(outer ? [beside(p, outer)] : []),
        ...o.strokes.map((s) => beside(p, s.points)),
      );
      return d <= reach ? [{ o, d, size: 0 }] : [];
    });
  near.sort((a, b) => a.d - b.d || a.size - b.size);
  return near[0]?.o;
}
/** The nearest end of a drawn line. */
export function end(objects: Shape[], p: Point, reach = 4) {
  let best: { o: Shape; at: Point; d: number } | undefined;
  for (const o of objects) {
    if (o.kind !== "line_drawing" || o.review === "excluded") continue;
    for (const s of o.strokes)
      for (const at of [s.points[0], s.points[s.points.length - 1]]) {
        const d = far(at, p);
        if (d <= reach && (!best || d < best.d)) best = { o, at, d };
      }
  }
  return best;
}
/** Fewer corners, none further from the line than `slack` millimeters. */
export function simpler(ring: Point[], slack = 0.1): Point[] {
  const closed = far(ring[0], ring[ring.length - 1]) < 1e-6,
    points = closed ? ring.slice(0, -1) : ring;
  if (points.length < 5) return points;
  const keep = (from: number, to: number): number[] => {
    let worst = 0,
      at = -1;
    for (let i = from + 1; i < to; i++) {
      const d = beside(points[i % points.length], [
        points[from % points.length],
        points[to % points.length],
      ]);
      if (d > worst) [worst, at] = [d, i];
    }
    return worst > slack ? [...keep(from, at), at, ...keep(at, to)] : [];
  };
  let half = 1;
  for (let i = 2; i < points.length; i++)
    if (far(points[i], points[0]) > far(points[half], points[0])) half = i;
  return [0, ...keep(0, half), half, ...keep(half, points.length)].map(
    (i) => points[i % points.length],
  );
}
