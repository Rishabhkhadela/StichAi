// Decisions about disputed places, ways to sew one artwork, and sizes.
// Every value comes from the published review file. Nothing is measured here.
import { useState } from "react";

type RGB = [number, number, number];
export type Answer = "artwork" | "cloth";
export type Disputed = {
  id: string;
  kind: "faint" | "texture";
  at_mm: [number, number] | null;
  area_mm2: number;
  outline: [number, number][];
  rgb: RGB;
  cloth_rgb: RGB;
  contrast: number;
  read_as: Answer;
  why: string;
  decision: Answer | null;
  objects: string[];
  places?: number;
};
export type Canvas = {
  size_px: [number, number];
  center_px: [number, number];
  mm_per_pixel: number;
};
export type SizeRow = {
  width_mm: number;
  height_mm: number;
  estimated: boolean;
  details_share: number;
  details_not_sewn: number;
  openings: number;
  openings_open: number;
  fits_selected_hoop: boolean | null;
  machines: string[];
  stitches: number;
  color_changes: number;
  cuts: number;
  coarse_picture: boolean;
  // Versions of an older engine do not have these.
  class?: string;
  reasons?: string[];
};
export type Sizes = {
  sizes: SizeRow[];
  minimum_width_mm: number | null;
  advised_width_mm: number | null;
  why: string;
  notes: string[];
};
export type Marks = Record<string, { marks: number; feasible: number }>;

const tone = (c: RGB) => ({ background: "rgb(" + c.join(",") + ")" });
const title = (p: Disputed) =>
  p.places
    ? p.places + " smaller places"
    : "Place " + Number(p.id.split("-")[1]);

/** The picture with the outline of every disputed place. */
export function PlaceMap({
  rows,
  canvas,
  picture,
  active,
  choose,
}: {
  rows: Disputed[];
  canvas: Canvas;
  picture?: string;
  active: string;
  choose: (id: string) => void;
}) {
  const [w, h] = canvas.size_px,
    px = ([x, y]: [number, number]) => [
      canvas.center_px[0] + x / canvas.mm_per_pixel,
      canvas.center_px[1] - y / canvas.mm_per_pixel,
    ];
  return (
    <svg
      viewBox={`0 0 ${w} ${h}`}
      role="img"
      aria-label="Artwork with the disputed places"
      className="places"
    >
      {picture && <image href={picture} width={w} height={h} />}
      {rows
        .filter((p) => p.outline.length)
        .map((p) => (
          <polygon
            key={p.id}
            points={p.outline.map((q) => px(q).join(",")).join(" ")}
            className={p.id === active ? "on" : ""}
            onClick={() => choose(p.id)}
          >
            <title>{title(p)}</title>
          </polygon>
        ))}
    </svg>
  );
}

/** Places that look alike: about the same color, on the same side of the reading. */
export function alike(rows: Disputed[], reach = 24) {
  const out: { rgb: RGB; read_as: string; rows: Disputed[] }[] = [];
  for (const p of [...rows].sort((a, b) => b.area_mm2 - a.area_mm2)) {
    const near = out.find(
      (g) =>
        g.read_as === p.read_as &&
        Math.hypot(...g.rgb.map((c, i) => c - p.rgb[i])) <= reach,
    );
    if (near) near.rows.push(p);
    else out.push({ rgb: p.rgb, read_as: p.read_as, rows: [p] });
  }
  return out;
}

/** The chosen place enlarged, with its edge. */
function CloseUp({
  p,
  canvas,
  picture,
}: {
  p: Disputed;
  canvas: Canvas;
  picture: string;
}) {
  const f = canvas.mm_per_pixel,
    ring = p.outline.map(([x, y]) => [
      canvas.center_px[0] + x / f,
      canvas.center_px[1] - y / f,
    ]),
    [xs, ys] = [0, 1].map((k) => ring.map((q) => q[k])),
    x = Math.min(...xs),
    y = Math.min(...ys),
    wide = Math.max(Math.max(...xs) - x, Math.max(...ys) - y, 3 / f),
    room = 0.35 * wide;
  return (
    <svg
      viewBox={[x - room, y - room, wide + 2 * room, wide + 2 * room].join(" ")}
      role="img"
      aria-label={title(p) + " enlarged"}
      className="places"
    >
      <image
        href={picture}
        width={canvas.size_px[0]}
        height={canvas.size_px[1]}
      />
      <polygon
        className="edge"
        points={ring.map((q) => q.join(",")).join(" ")}
      />
    </svg>
  );
}

/** What is pale artwork and what is bare cloth. Nothing is chosen beforehand. */
export function Places({
  rows,
  canvas,
  picture,
  busy,
  save,
}: {
  rows: Disputed[];
  canvas: Canvas;
  picture?: string;
  busy: boolean;
  save: (answers: Record<string, Answer>) => void;
}) {
  const [answers, set] = useState<Record<string, Answer>>({}),
    [active, choose] = useState(rows[0]?.id || "");
  if (!rows.length)
    return <p>Both comparisons with the picture agree everywhere.</p>;
  const n = Object.keys(answers).length,
    // The many small places already are one answer.
    groups = alike(rows.filter((p) => !p.places)),
    near = rows.find((p) => p.id === active);
  return (
    <div className="stack">
      <p>
        Two comparisons look at the artwork. One uses a fixed contrast, the
        other one the cloth of this picture. They disagree at these places. Only
        you can tell what was meant.
      </p>
      <PlaceMap
        rows={rows}
        canvas={canvas}
        picture={picture}
        active={active}
        choose={choose}
      />
      {picture && !!near?.outline.length && (
        <CloseUp p={near} canvas={canvas} picture={picture} />
      )}
      <p role="status">
        {n} of {rows.length} answered
      </p>
      {groups
        .filter((g) => g.rows.length > 1)
        .map((g) => (
          <section
            className="panel stack"
            key={g.rows[0].id}
            aria-label={"Alike: " + g.rows.map(title).join(", ")}
          >
            <b>
              <i className="swatch" style={tone(g.rgb)} /> {g.rows.length}{" "}
              places look alike ·{" "}
              {g.rows.reduce((s, p) => s + p.area_mm2, 0).toFixed(1)} mm²
            </b>
            <small>{g.rows.map(title).join(", ")}</small>
            <div className="row">
              {(["artwork", "cloth"] as const).map((v) => (
                <button
                  type="button"
                  key={v}
                  aria-pressed={g.rows.every((p) => answers[p.id] === v)}
                  onClick={() =>
                    set({
                      ...answers,
                      ...Object.fromEntries(g.rows.map((p) => [p.id, v])),
                    })
                  }
                >
                  All of them are {v}
                </button>
              ))}
            </div>
          </section>
        ))}
      {rows.map((p) => (
        <fieldset
          key={p.id}
          className="panel"
          onFocus={() => choose(p.id)}
          onMouseEnter={() => choose(p.id)}
        >
          <legend>
            {title(p)} · {p.area_mm2.toFixed(1)} mm²
          </legend>
          <p>
            <i className="swatch" style={tone(p.rgb)} /> on cloth{" "}
            <i className="swatch" style={tone(p.cloth_rgb)} /> · now read as{" "}
            {p.read_as}
            {p.decision && " · you decided: " + p.decision}
          </p>
          <small>{p.why}</small>
          {(["artwork", "cloth"] as const).map((v) => (
            <label key={v}>
              <input
                type="radio"
                name={p.id}
                checked={answers[p.id] === v}
                onChange={() => set({ ...answers, [p.id]: v })}
              />
              {v === "artwork"
                ? "Artwork: it has to be sewn"
                : "Cloth: nothing is drawn here"}
            </label>
          ))}
        </fieldset>
      ))}
      <button disabled={busy || !n} onClick={() => save(answers)}>
        Make a version with {n} {n === 1 ? "decision" : "decisions"}
      </button>
      <small>
        Places without an answer stay open. The new version is sewn and compared
        with the picture again.
      </small>
    </div>
  );
}

const known: Record<string, string> = {
  converted: "Converted and measured",
  estimated: "Estimate, convert to verify",
  simplify: "Too many shapes, needs a simpler design",
  unsupported: "Not possible",
};
/** What each width could show. Only the converted size is measured. */
export function SizeTable({ d }: { d: Sizes }) {
  return (
    <div className="stack">
      <p>
        {d.minimum_width_mm
          ? `From ${d.minimum_width_mm} mm wide almost everything can be shown. ` +
            `${d.advised_width_mm ?? d.minimum_width_mm} mm is advised.`
          : "No size of this field shows enough of the details."}{" "}
        {d.why}.
      </p>
      <div
        className="compare"
        tabIndex={0}
        role="region"
        aria-label="What each width could show"
      >
        <table>
          <thead>
            <tr>
              {["Width", "What is known", "Details", "Openings", "Stitches"]
                .concat("Threads", "Cuts", "Machine field")
                .map((t) => (
                  <th scope="col" key={t}>
                    {t}
                  </th>
                ))}
            </tr>
          </thead>
          <tbody>
            {d.sizes.map((s) => (
              <tr key={s.width_mm}>
                <th scope="row">
                  {s.width_mm} mm{s.estimated ? "" : " (this version)"}
                </th>
                <td>
                  {s.class
                    ? known[s.class] || s.class
                    : known[s.estimated ? "estimated" : "converted"]}
                  {s.reasons?.map((t) => (
                    <small key={t}>{t[0].toUpperCase() + t.slice(1)}.</small>
                  ))}
                </td>
                <td>{(100 * s.details_share).toFixed(1)}%</td>
                <td>
                  {s.openings ? `${s.openings_open} of ${s.openings}` : "none"}
                </td>
                <td>{s.stitches.toLocaleString("en")}</td>
                <td>{s.color_changes} changes</td>
                <td>{s.cuts}</td>
                <td>
                  {s.fits_selected_hoop === false
                    ? "Larger than your hoop"
                    : s.machines.length
                      ? s.machines.join(", ")
                      : "No listed field"}
                  {s.coarse_picture ? " · picture too coarse" : ""}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {d.notes.map((t) => (
        <small key={t}>{t}.</small>
      ))}
      <small>
        Widths that you have really converted stand side by side under “Compare
        versions”.
      </small>
    </div>
  );
}

const kinds: Record<string, string> = {
  decoration: "Meaningful decoration",
  stroke: "Fine strokes",
  accent: "Small color accents",
  uncertain: "Unclear, you decide",
  grain: "Texture or grain",
  noise: "Noise of the picture",
};
/** What the marks that are not sewn most likely are. */
export function MarkKinds({ marks }: { marks: Marks }) {
  const rows = Object.entries(marks).filter(([, v]) => v.marks);
  if (!rows.length) return <p>No mark is too small to sew.</p>;
  return (
    <>
      {rows.map(([k, v]) => (
        <p key={k}>
          {kinds[k] || k} · {v.marks}
          <small>
            {v.feasible} of them can be sewn as one stitch if you allow a small
            enlargement.
          </small>
        </p>
      ))}
    </>
  );
}

/** Three ways to sew one artwork at the same size. */
export function Ways({
  changed,
  approved,
  small,
  savings,
  busy,
  make,
}: {
  changed: boolean;
  approved: boolean;
  small: number;
  savings: number;
  busy: boolean;
  make: (mode: "optimized" | "production") => void;
}) {
  return (
    <div className="stack">
      <p>
        <b>Maximum Fidelity</b> {changed ? "" : "This is the version you see. "}
        It sews what the picture shows. What thread cannot show stays listed
        with the reason.
      </p>
      <p>
        <b>Professional Embroidery</b> Recommended for most artwork. It keeps
        every thread. Small marks grow to one stitch, narrow openings stay open
        and rows follow bent shapes.
      </p>
      <button
        className="primary"
        disabled={busy || !small}
        onClick={() => make("optimized")}
      >
        Prepare Professional Embroidery
      </button>
      <p>
        <b>Production Optimized</b> The same, with fewer cuts. Only threads that
        hardly differ share a spool, and loose specks go. Joining clearly
        different colors stays a decision of its own.
      </p>
      <button
        disabled={busy || !(small || savings)}
        onClick={() => make("production")}
      >
        Prepare Production Optimized
      </button>
      <small>
        {changed
          ? approved
            ? "You approved the changes of this version."
            : "This version has visible changes. It is complete only after an approval."
          : "Both are new versions with visible changes. Look at their stitches first, then approve them. This version stays as it is."}
      </small>
    </div>
  );
}
