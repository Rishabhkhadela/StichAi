// A person draws what the reading missed. Every correction becomes an edit of the
// objects. The service plans and checks new stitches from them, in a new version.
import { useMemo, useState, type KeyboardEvent, type MouseEvent } from "react";
import type { Canvas } from "./decisions";
import { fromHex, pretty, toHex } from "./domain";
import type { Look } from "./look";
import {
  drawn,
  end,
  far,
  pick,
  simpler,
  toMm,
  toPixel,
  type Edit,
  type Graph,
  type Point,
  type Shape,
} from "./geometry";

type RGB = [number, number, number];
const tools = {
  choose: [
    "Choose an object",
    "Click an object to change its thread or stitches.",
  ],
  add_line: ["Draw a missing line", "Click along the line, then finish it."],
  extend_line: [
    "Extend a line",
    "Click the end of a line first, then go on from there.",
  ],
  join_lines: [
    "Join two line ends",
    "Click both ends that belong together. Both lines need the same thread.",
  ],
  set_outline: [
    "Change an outline",
    "Choose an object, then move its corners with the mouse or the arrow keys.",
  ],
  protect_opening: [
    "Protect an opening: this is cloth",
    "Click around the cloth that has to stay visible.",
  ],
  add_area: [
    "Draw a missing area: this is artwork",
    "Click around the part that is not sewn.",
  ],
} as const;
type Tool = keyof typeof tools;
const least: Partial<Record<Tool, number>> = {
  add_line: 2,
  extend_line: 2,
  join_lines: 2,
  protect_opening: 3,
  add_area: 3,
};
/** One correction as a person made it. Some need two edits, for example a new thread. */
export type Correction = { text: string; edits: Edit[]; path?: Point[] };
type State = {
  past: Correction[][];
  now: Correction[];
  next: Correction[][];
};
const empty: State = { past: [], now: [], next: [] };

export function Corrections({
  graph,
  canvas,
  picture,
  stitches,
  look,
  busy,
  save,
}: {
  graph: Graph;
  canvas: Canvas;
  picture?: string;
  stitches?: string;
  look?: Look;
  busy: boolean;
  save: (edits: Edit[]) => void;
}) {
  const [state, keep] = useState<State>(empty),
    [tool, switchTo] = useState<Tool>("choose"),
    [path, draw] = useState<Point[]>([]),
    [chosen, choose] = useState(""),
    [corner, hold] = useState(-1),
    [dragging, drag] = useState(false),
    [zoom, scale] = useState(1),
    [below, show] = useState<"picture" | "stitches">("picture"),
    [thread, take] = useState(Object.keys(graph.colors)[0]),
    [fresh, mix] = useState("#808080"),
    [width, thicken] = useState(0.6),
    [why, tell] = useState("");
  const [w, h] = canvas.size_px,
    box = look?.box_px || [0, 0, w, h],
    byId = useMemo(() => new Map(graph.objects.map((o) => [o.id, o])), [graph]),
    shapes = useMemo(
      () =>
        graph.objects
          .filter((o) => o.review !== "excluded")
          .map((o) => ({ o, d: drawn(canvas, o) })),
      [graph, canvas],
    ),
    object = byId.get(chosen),
    // Threads of this version and those that a correction adds.
    colors = useMemo(() => {
      const all: Record<string, readonly number[]> = { ...graph.colors };
      for (const c of state.now)
        for (const e of c.edits)
          if (e.op === "add_thread") all[e.color as string] = e.rgb as RGB;
      return all;
    }, [graph, state.now]);

  function add(c: Correction) {
    keep((s) => ({ past: [...s.past, s.now], now: [...s.now, c], next: [] }));
    draw([]);
    tell("");
  }
  const undo = () =>
    keep((s) =>
      s.past.length
        ? {
            past: s.past.slice(0, -1),
            now: s.past[s.past.length - 1],
            next: [s.now, ...s.next],
          }
        : s,
    );
  const redo = () =>
    keep((s) =>
      s.next.length
        ? { past: [...s.past, s.now], now: s.next[0], next: s.next.slice(1) }
        : s,
    );
  function change(t: Tool) {
    switchTo(t);
    tell("");
    hold(-1);
    draw(t === "set_outline" && object ? corners(object) : []);
  }
  const corners = (o: Shape): Point[] =>
    o.geometry ? simpler(o.geometry.coordinates[0]) : [];
  function select(o?: Shape) {
    choose(o?.id || "");
    hold(-1);
    if (tool === "set_outline") {
      draw(o ? corners(o) : []);
      tell(
        o && !o.geometry
          ? "This is a thin line without an outline. Extend it, or draw a new one."
          : "",
      );
    }
  }
  function at(e: { clientX: number; clientY: number }, svg: Element): Point {
    const r = svg.getBoundingClientRect();
    return toMm(canvas, [
      box[0] + ((e.clientX - r.left) / r.width) * (box[2] - box[0]),
      box[1] + ((e.clientY - r.top) / r.height) * (box[3] - box[1]),
    ]);
  }
  function click(e: MouseEvent<SVGSVGElement>) {
    const p = at(e, e.currentTarget);
    if (tool === "choose" || tool === "set_outline") {
      if (tool === "set_outline" && path.length && !dragging && corner >= 0) {
        // The place where a corner was let go is no new choice.
        hold(-1);
        return;
      }
      select(pick(graph.objects, p));
      return;
    }
    const first = tool === "extend_line" && !path.length;
    if (first || tool === "join_lines") {
      const near = end(graph.objects, p);
      if (!near) return tell("No end of a drawn line is close to this place.");
      if (tool === "join_lines" && path.length === 1) {
        const one = end(graph.objects, path[0]);
        if (one && one.o.color !== near.o.color)
          return tell("These lines have different threads. Change one first.");
      }
      tell("");
      if (first) choose(near.o.id);
      draw(path.length >= 2 ? [near.at] : [...path, near.at]);
      return;
    }
    if (path.length < 400) draw([...path, p]);
  }
  function finish() {
    const ends = path.map((p) => end(graph.objects, p, 0.05)?.o.id || "");
    if (tool === "add_line")
      add({
        text: "Line in " + name(thread),
        path,
        edits: [
          { op: "add_line", points: path, width_mm: width, color: thread },
        ],
      });
    else if (tool === "extend_line")
      add({
        text: "Longer line",
        path,
        edits: [{ op: "extend_line", object: ends[0], points: path }],
      });
    else if (tool === "join_lines")
      add({
        text: "Joined line ends",
        path,
        edits: [
          { op: "join_lines", object: ends[0], other: ends[1], points: path },
        ],
      });
    else if (tool === "protect_opening")
      add({
        text: "Protected opening",
        path,
        edits: [{ op: "protect_opening", outline: path }],
      });
    else if (tool === "add_area")
      add({
        text: "Area in " + name(thread),
        path,
        edits: [{ op: "add_area", outline: path, color: thread }],
      });
  }
  function reshape() {
    if (!object?.geometry) return;
    add({
      text: "New outline of " + object.label,
      path,
      edits: [
        {
          op: "set_outline",
          object: object.id,
          outline: path,
          holes: object.geometry.coordinates.slice(1).map((r) => simpler(r)),
        },
      ],
    });
  }
  function newThread(): string {
    const used = Object.keys(colors).map((c) => +(c.match(/\d+$/)?.[0] || 0)),
      key = "ink-" + (Math.max(0, ...used) + 1);
    add({
      text: "New thread " + fresh,
      edits: [{ op: "add_thread", color: key, rgb: fromHex(fresh) }],
    });
    take(key);
    return key;
  }
  function move(k: number, p: Point) {
    draw(path.map((q, i) => (i === k ? p : q)));
  }
  function press(e: KeyboardEvent, k: number) {
    const step = e.shiftKey ? 1 : 0.1,
      way: Record<string, Point> = {
        ArrowLeft: [-step, 0],
        ArrowRight: [step, 0],
        ArrowUp: [0, step],
        ArrowDown: [0, -step],
      };
    if (way[e.key]) {
      e.preventDefault();
      move(k, [
        Math.round((path[k][0] + way[e.key][0]) * 1000) / 1000,
        Math.round((path[k][1] + way[e.key][1]) * 1000) / 1000,
      ]);
    } else if (e.key === "Delete" && path.length > 3) {
      e.preventDefault();
      draw(path.filter((_, i) => i !== k));
    }
  }
  /** The color of the picture at the middle of the chosen object. */
  function sample() {
    if (!picture || !object) return;
    const ring = object.geometry?.coordinates[0] || object.strokes[0].points,
      middle = object.geometry
        ? (ring
            .slice(1)
            .reduce((s, p) => [s[0] + p[0], s[1] + p[1]], [0, 0])
            .map((n) => n / (ring.length - 1)) as Point)
        : ring[Math.floor(ring.length / 2)],
      [x, y] = toPixel(canvas, middle),
      img = new Image();
    img.onload = () => {
      const sheet = document.createElement("canvas");
      sheet.width = sheet.height = 5;
      const pen = sheet.getContext("2d");
      if (!pen) return;
      const k = img.naturalWidth / w;
      pen.drawImage(img, -(x * k - 2), -(y * k - 2));
      const d = pen.getImageData(0, 0, 5, 5).data,
        middle = [0, 1, 2].map((c) => {
          const all = Array.from({ length: 25 }, (_, i) => d[4 * i + c]);
          return all.sort((a, b) => a - b)[12];
        });
      mix(toHex(middle));
    };
    img.src = picture;
  }
  const name = (c: string) => "T" + (Object.keys(colors).indexOf(c) + 1);
  const text = (points: Point[]) =>
    points.map((p) => toPixel(canvas, p).join(",")).join(" ");
  const closed = ["protect_opening", "add_area", "set_outline"].includes(tool),
    ready = path.length >= (least[tool] || Infinity),
    dot = 4 / zoom / ((900 / (box[2] - box[0])) * canvas.mm_per_pixel) || 1,
    r = Math.min(dot * canvas.mm_per_pixel, (box[2] - box[0]) / 120);
  const edits = state.now.flatMap((c) => c.edits);
  return (
    <div className="desk">
      <div className="stack">
        <div className="row">
          <button
            type="button"
            aria-label="Smaller"
            disabled={zoom <= 1}
            onClick={() => scale(zoom / 2)}
          >
            −
          </button>
          <span>{zoom * 100}%</span>
          <button
            type="button"
            aria-label="Larger"
            disabled={zoom >= 16}
            onClick={() => scale(zoom * 2)}
          >
            +
          </button>
          <button type="button" disabled={!state.past.length} onClick={undo}>
            Undo
          </button>
          <button type="button" disabled={!state.next.length} onClick={redo}>
            Redo
          </button>
          {(["picture", "stitches"] as const).map((v) => (
            <button
              type="button"
              key={v}
              aria-pressed={below === v}
              onClick={() => show(v)}
            >
              {v === "picture" ? "Over the picture" : "Over the stitches"}
            </button>
          ))}
        </div>
        <div
          className="pane"
          tabIndex={0}
          role="region"
          aria-label="Artwork to correct"
        >
          <svg
            viewBox={`${box[0]} ${box[1]} ${box[2] - box[0]} ${box[3] - box[1]}`}
            role="img"
            aria-label="Click to correct the artwork"
            style={{ width: zoom * 100 + "%" }}
            onClick={click}
            onPointerMove={(e) => {
              if (dragging && corner >= 0) move(corner, at(e, e.currentTarget));
            }}
            onPointerUp={() => drag(false)}
            onPointerLeave={() => drag(false)}
          >
            {below === "picture" && picture && (
              <image href={picture} width={w} height={h} />
            )}
            {below === "stitches" && stitches && (
              <image
                href={stitches}
                x={box[0]}
                y={box[1]}
                width={box[2] - box[0]}
                height={box[3] - box[1]}
              />
            )}
            {shapes.map(({ o, d }) => (
              <path
                key={o.id}
                d={d}
                fillRule="evenodd"
                className={
                  (o.geometry ? "" : "line ") + (o.id === chosen ? "on" : "")
                }
              />
            ))}
            {state.now.map(
              (c, i) =>
                c.path && (
                  <polyline key={i} className="plan" points={text(c.path)} />
                ),
            )}
            {closed ? (
              <polygon className="plan" points={text(path)} />
            ) : (
              <polyline className="plan" points={text(path)} />
            )}
            {path.map((p, i) => {
              const [cx, cy] = toPixel(canvas, p);
              return tool === "set_outline" ? (
                <circle
                  key={i}
                  cx={cx}
                  cy={cy}
                  r={r}
                  tabIndex={0}
                  role="button"
                  aria-label={"Corner " + (i + 1)}
                  onPointerDown={() => {
                    hold(i);
                    drag(true);
                  }}
                  onKeyDown={(e) => press(e, i)}
                  onFocus={() => hold(i)}
                />
              ) : (
                <circle key={i} cx={cx} cy={cy} r={r} />
              );
            })}
          </svg>
        </div>
      </div>
      <div className="stack tray">
        <label>
          Tool
          <select value={tool} onChange={(e) => change(e.target.value as Tool)}>
            {Object.entries(tools).map(([k, [t]]) => (
              <option key={k} value={k}>
                {t}
              </option>
            ))}
          </select>
        </label>
        <small>{tools[tool][1]}</small>
        {why && <p role="alert">{why}</p>}
        {["add_line", "add_area"].includes(tool) && (
          <label>
            Thread
            <select value={thread} onChange={(e) => take(e.target.value)}>
              {Object.entries(colors).map(([k, c]) => (
                <option key={k} value={k}>
                  {name(k)} {toHex(c)}
                </option>
              ))}
            </select>
          </label>
        )}
        {tool === "add_line" && (
          <label>
            Line width (mm)
            <input
              type="number"
              min={0.3}
              max={1.2}
              step={0.1}
              value={width}
              onChange={(e) => thicken(Number(e.target.value))}
            />
          </label>
        )}
        {least[tool] && (
          <div className="row">
            <button
              type="button"
              disabled={!ready || !(width >= 0.3 && width <= 1.2)}
              onClick={finish}
            >
              Finish
            </button>
            <button
              type="button"
              disabled={!path.length}
              onClick={() => draw(path.slice(0, -1))}
            >
              Take back the last point
            </button>
          </div>
        )}
        {object && (tool === "choose" || tool === "set_outline") && (
          <Chosen
            key={object.id}
            o={object}
            colors={colors}
            name={name}
            add={add}
          />
        )}
        {tool === "set_outline" && object?.geometry && (
          <div className="row">
            <button
              type="button"
              disabled={
                path.length < 3 ||
                (path.length === corners(object).length &&
                  corners(object).every((p, i) => far(p, path[i]) < 1e-6))
              }
              onClick={reshape}
            >
              Use this outline
            </button>
            <button
              type="button"
              disabled={corner < 0 || path.length >= 400}
              onClick={() => {
                const a = path[corner],
                  b = path[(corner + 1) % path.length];
                draw([
                  ...path.slice(0, corner + 1),
                  [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2],
                  ...path.slice(corner + 1),
                ]);
              }}
            >
              Add a corner after this one
            </button>
            <button
              type="button"
              disabled={corner < 0 || path.length < 4}
              onClick={() => {
                draw(path.filter((_, i) => i !== corner));
                hold(-1);
              }}
            >
              Remove this corner
            </button>
          </div>
        )}
        <details>
          <summary>Bring back a lost color</summary>
          <label>
            Color of the new thread
            <input
              type="color"
              value={fresh}
              onChange={(e) => mix(e.target.value)}
            />
          </label>
          <div className="row">
            <button
              type="button"
              disabled={!object || !picture}
              onClick={sample}
            >
              Take it from the picture
            </button>
            <button type="button" onClick={newThread}>
              Add this thread
            </button>
          </div>
          <small>
            Then choose an object and give it this thread, or draw an area with
            it. The new thread is sewn last. A color that contradicts the
            picture keeps the version in review.
          </small>
        </details>
        <h3>Corrections · {state.now.length}</h3>
        {!state.now.length && <p>Nothing is changed yet.</p>}
        <ol>
          {state.now.map((c, i) => (
            <li key={i}>{c.text}</li>
          ))}
        </ol>
        <button
          type="button"
          className="primary"
          disabled={busy || !edits.length || edits.length > 200}
          onClick={() => save(edits)}
        >
          Sew a new version with {state.now.length}{" "}
          {state.now.length === 1 ? "correction" : "corrections"}
        </button>
        <small>
          The dashed lines only show what you drew. The new version gets new
          stitches, all checks run again, and this version stays as it is.
        </small>
      </div>
    </div>
  );
}

/** Thread and stitch type of one object. */
function Chosen({
  o,
  colors,
  name,
  add,
}: {
  o: Shape;
  colors: Record<string, readonly number[]>;
  name: (c: string) => string;
  add: (c: Correction) => void;
}) {
  const [color, paint] = useState(o.color),
    [technique, stitchAs] = useState(o.intent.technique);
  const edits: Edit[] = [
    ...(color !== o.color ? [{ op: "set_color", object: o.id, color }] : []),
    ...(technique !== o.intent.technique
      ? [{ op: "set_technique", object: o.id, technique }]
      : []),
  ];
  return (
    <section className="panel stack" aria-label="Chosen object">
      <b>{o.label}</b>
      <label>
        Thread of this object
        <select value={color} onChange={(e) => paint(e.target.value)}>
          {Object.entries(colors).map(([k, c]) => (
            <option key={k} value={k}>
              {name(k)} {toHex(c)}
            </option>
          ))}
        </select>
      </label>
      <label>
        Stitch type of this object
        <select value={technique} onChange={(e) => stitchAs(e.target.value)}>
          {[o.intent.technique, ...o.intent.alternatives].map((t) => (
            <option key={t} value={t}>
              {pretty(t)}
            </option>
          ))}
        </select>
      </label>
      <div className="row">
        <button
          type="button"
          disabled={!edits.length}
          onClick={() =>
            add({
              text:
                o.label +
                (color !== o.color ? " in " + name(color) : "") +
                (technique !== o.intent.technique
                  ? " as " + pretty(technique).toLowerCase()
                  : ""),
              edits,
            })
          }
        >
          Note this change
        </button>
        <button
          type="button"
          onClick={() =>
            add({
              text: "Without " + o.label,
              edits: [{ op: "exclude", object: o.id }],
            })
          }
        >
          Leave it out
        </button>
      </div>
    </section>
  );
}
