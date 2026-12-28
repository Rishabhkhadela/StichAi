// What the eye would notice: the original beside the real stitches of this version.
// Every place and color comes from the published review file.
import { useRef, useState, type ReactNode, type UIEvent } from "react";
import type { Canvas } from "./decisions";
import { drawn, toPixel, type Graph } from "./geometry";

type RGB = [number, number, number];
type Box = [number, number, number, number];
export type Finding = {
  kind: string;
  major: boolean;
  share: number;
  area_mm2: number;
  rgb?: RGB;
  with_rgb?: RGB;
  sewn_as_rgb?: RGB;
  places: { box_mm: Box; area_mm2: number }[];
};
export type Look = {
  version: string;
  measured: boolean;
  doubtful: boolean;
  likeness?: number;
  finer_than_thread_share?: number;
  findings: Finding[];
  advice?: string[];
  box_px?: Box;
};
export const found: Record<string, [string, string]> = {
  color_lost: [
    "A color of the picture is missing",
    "This part is wide enough for thread, but it is sewn in another color.",
  ],
  colors_merged: [
    "Two colors share one thread",
    "The picture shows two colors here. Both are sewn with the same thread.",
  ],
  wrong_patch: [
    "A place has a clearly different color",
    "The stitches differ from the picture at first sight.",
  ],
  pattern_lost: [
    "A pattern is not recognizable",
    "The arrangement of light and dark differs from the picture.",
  ],
  shading_lost: [
    "Shading or hatching is gone",
    "The picture changes between light and dark here. The stitches do not.",
  ],
  not_sewn: [
    "Pale parts are not sewn",
    "They differ from the cloth, but no thread lies here.",
  ],
};
const tone = (c: RGB) => ({ background: "rgb(" + c.join(",") + ")" });
const percent = (n: number) => (100 * n).toFixed(n < 0.1 ? 1 : 0) + "%";

export function LookList({
  d,
  busy,
  larger,
  open,
  again,
}: {
  d: Look;
  busy: boolean;
  larger: boolean;
  open: () => void;
  again: (mode: "shades" | "enlarged") => void;
}) {
  const advice = d.advice || [];
  if (!d.measured) return <p>There is nothing to compare in this picture.</p>;
  return (
    <div className="stack">
      <p className={d.doubtful ? "warn" : ""}>
        {d.doubtful
          ? "These stitches look different from your picture. Compare both before you approve this version."
          : "No large visible difference was found."}
      </p>
      <button type="button" onClick={open}>
        Compare picture and stitches
      </button>
      {d.findings.map((f, i) => (
        <section
          className="panel stack"
          key={i}
          aria-label={found[f.kind]?.[0]}
        >
          <b>
            {found[f.kind]?.[0] || f.kind} · {percent(f.share)}
            {f.major ? "" : " · small"}
          </b>
          {f.rgb && (
            <p>
              <i className="swatch" style={tone(f.rgb)} /> in the picture
              {f.with_rgb && (
                <>
                  {" "}
                  and <i className="swatch" style={tone(f.with_rgb)} />
                </>
              )}
              {f.sewn_as_rgb && (
                <>
                  {" "}
                  · <i className="swatch" style={tone(f.sewn_as_rgb)} /> in the
                  stitches
                </>
              )}
            </p>
          )}
          <small>{found[f.kind]?.[1]}</small>
        </section>
      ))}
      {advice.includes("shades") && (
        <>
          <button type="button" disabled={busy} onClick={() => again("shades")}>
            Read again with light and dark shades kept apart
          </button>
          <small>
            This makes a new version with more threads. It also needs more color
            changes and usually more cuts. Edits of this version stay behind.
          </small>
        </>
      )}
      {advice.includes("larger") && larger && (
        <>
          <button
            type="button"
            disabled={busy}
            onClick={() => again("enlarged")}
          >
            Prepare the larger version
          </button>
          <small>
            {percent(d.finer_than_thread_share || 0)} of the artwork is finer
            than thread at this size. No other thread color can show it.
          </small>
        </>
      )}
      {advice.includes("places") && (
        <small>
          Decide under “Artwork or cloth” which pale parts have to be sewn.
        </small>
      )}
      <small>
        This check compares the picture with the finished stitches. It decides
        nothing and does not replace your own look or a sewn sample.
      </small>
    </div>
  );
}

const views = ["Picture", "Objects", "Stitches"] as const;
/** The three stages at the same place and scale. They scroll together. */
export function SideBySide({
  canvas,
  picture,
  stitches,
  graph,
  look,
}: {
  canvas: Canvas;
  picture?: string;
  stitches?: string;
  graph?: Graph;
  look?: Look;
}) {
  const [zoom, scale] = useState(1),
    [marks, mark] = useState(true),
    panes = useRef<(HTMLDivElement | null)[]>([]);
  const [w, h] = canvas.size_px,
    box = look?.box_px || [0, 0, w, h],
    place: Record<string, number> = {
      x: box[0],
      y: box[1],
      width: box[2] - box[0],
      height: box[3] - box[1],
    };
  const follow = (e: UIEvent<HTMLDivElement>) => {
    const { scrollLeft, scrollTop } = e.currentTarget;
    for (const other of panes.current)
      if (other && other !== e.currentTarget) {
        if (Math.abs(other.scrollLeft - scrollLeft) > 1)
          other.scrollLeft = scrollLeft;
        if (Math.abs(other.scrollTop - scrollTop) > 1)
          other.scrollTop = scrollTop;
      }
  };
  const inside: Record<(typeof views)[number], ReactNode> = {
    Picture: picture && <image href={picture} width={w} height={h} />,
    Objects: graph?.objects
      .filter((o) => o.review !== "excluded" && o.kind !== "mark")
      .map((o) => {
        const c = "rgb(" + (graph.colors[o.color] || [0, 0, 0]).join(",") + ")";
        return (
          <path
            key={o.id}
            d={drawn(canvas, o)}
            fillRule="evenodd"
            fill={o.geometry ? c : "none"}
            stroke={c}
            strokeWidth={0.3 / canvas.mm_per_pixel}
          />
        );
      }),
    Stitches: stitches && <image href={stitches} {...place} />,
  };
  return (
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
        {!!look?.findings.length && (
          <label>
            <input
              type="checkbox"
              checked={marks}
              onChange={(e) => mark(e.target.checked)}
            />
            Show the places that differ
          </label>
        )}
      </div>
      <div className="three">
        {views.map((name, i) => (
          <figure key={name}>
            <figcaption>
              {name === "Objects" ? "Objects of this version" : name}
            </figcaption>
            <div
              className="pane"
              tabIndex={0}
              role="region"
              aria-label={name + " to scroll"}
              ref={(e) => {
                panes.current[i] = e;
              }}
              onScroll={follow}
            >
              <svg
                viewBox={[place.x, place.y, place.width, place.height].join(
                  " ",
                )}
                role="img"
                aria-label={name}
                style={{ width: zoom * 100 + "%" }}
              >
                {inside[name] || (
                  <text x={place.x} y={place.y + place.height / 2}>
                    …
                  </text>
                )}
                {marks &&
                  look?.findings.flatMap((f, k) =>
                    f.places.map((p, n) => {
                      const [x0, y1] = toPixel(canvas, [
                          p.box_mm[0],
                          p.box_mm[1],
                        ]),
                        [x1, y0] = toPixel(canvas, [p.box_mm[2], p.box_mm[3]]);
                      return (
                        <rect
                          key={k + "-" + n}
                          className={f.major ? "major" : ""}
                          x={x0}
                          y={y0}
                          width={x1 - x0}
                          height={y1 - y0}
                        >
                          <title>{found[f.kind]?.[0] || f.kind}</title>
                        </rect>
                      );
                    }),
                  )}
              </svg>
            </div>
          </figure>
        ))}
      </div>
    </div>
  );
}
