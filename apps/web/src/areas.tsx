// Parts of the picture that a person marks as artwork or as bare cloth.
import { useState, type MouseEvent } from "react";

export type Area = { kind: "artwork" | "cloth"; points: [number, number][] };
export const kinds = {
  artwork: "Artwork: sew it",
  cloth: "Cloth: leave it bare",
} as const;
const MOST = 64,
  CORNERS = 400;

/** Areas that another program proposed for this picture, or a clear refusal. */
export function proposed(text: string, size: [number, number]): Area[] {
  let data: { areas?: Area[]; size_px?: number[] } | null;
  try {
    data = JSON.parse(text);
  } catch {
    throw Error("This file holds no proposed areas.");
  }
  const list = data?.areas;
  if (!Array.isArray(list) || !list.length || list.length > MOST)
    throw Error("This file holds no proposed areas.");
  if (data?.size_px?.[0] !== size[0] || data.size_px[1] !== size[1])
    throw Error("These areas belong to a picture of another size.");
  return list.map(({ kind, points }) => {
    const ok =
      kind in kinds &&
      Array.isArray(points) &&
      points.length >= 3 &&
      points.length <= CORNERS &&
      points.every((p) => p.length === 2 && p.every(Number.isFinite));
    if (!ok) throw Error("This file holds no proposed areas.");
    return { kind, points };
  });
}

export function Areas({
  picture,
  value,
  set,
}: {
  picture?: string;
  value: Area[];
  set: (areas: Area[]) => void;
}) {
  const [kind, choose] = useState<Area["kind"]>("artwork"),
    [draft, draw] = useState<Area["points"]>([]),
    [size, measure] = useState<[number, number]>([0, 0]),
    [refused, refuse] = useState("");
  const line = Math.max(1, Math.max(...size) / 250);
  function add(e: MouseEvent<SVGSVGElement>) {
    const box = e.currentTarget.getBoundingClientRect();
    if (!box.width || !box.height || draft.length >= CORNERS) return;
    const at = (v: number, from: number, all: number, px: number) =>
      Math.round(Math.min(1, Math.max(0, (v - from) / all)) * px * 10) / 10;
    draw([
      ...draft,
      [
        at(e.clientX, box.left, box.width, size[0]),
        at(e.clientY, box.top, box.height, size[1]),
      ],
    ]);
  }
  const text = (points: Area["points"]) =>
    points.map((p) => p.join(",")).join(" ");
  if (!picture) return <p>The picture is not loaded yet.</p>;
  return (
    <div className="stack">
      <label>
        The next area is
        <select
          value={kind}
          onChange={(e) => choose(e.target.value as Area["kind"])}
        >
          {Object.entries(kinds).map(([k, t]) => (
            <option key={k} value={k}>
              {t}
            </option>
          ))}
        </select>
      </label>
      <div className="areas">
        <img
          src={picture}
          alt="Picture to mark areas in"
          onLoad={(e) =>
            measure([
              e.currentTarget.naturalWidth,
              e.currentTarget.naturalHeight,
            ])
          }
        />
        {size[0] > 0 && (
          <svg
            viewBox={"0 0 " + size.join(" ")}
            preserveAspectRatio="none"
            role="img"
            aria-label="Click to set the corners of an area"
            onClick={add}
          >
            {value.map((a, i) => (
              <polygon key={i} className={a.kind} points={text(a.points)} />
            ))}
            {draft.length > 0 && (
              <>
                <polyline
                  className={"draft " + kind}
                  points={text(draft)}
                  strokeWidth={line}
                />
                {draft.map((p, i) => (
                  <circle key={i} cx={p[0]} cy={p[1]} r={1.6 * line} />
                ))}
              </>
            )}
          </svg>
        )}
      </div>
      <small>
        Click around the part, corner by corner. A later area lies on top of an
        earlier one.
      </small>
      <div className="row">
        <button
          type="button"
          disabled={draft.length < 3 || value.length >= MOST}
          onClick={() => {
            set([...value, { kind, points: draft }]);
            draw([]);
          }}
        >
          Add this area
        </button>
        <button
          type="button"
          disabled={!draft.length}
          onClick={() => draw(draft.slice(0, -1))}
        >
          Take back the last corner
        </button>
      </div>
      <label>
        Load proposed areas · optional
        <input
          type="file"
          accept=".json,application/json"
          disabled={!size[0]}
          onChange={async (e) => {
            const file = e.currentTarget.files?.[0];
            e.currentTarget.value = "";
            if (!file) return;
            try {
              set(proposed(await file.text(), size));
              refuse("");
            } catch (why) {
              refuse((why as Error).message);
            }
          }}
        />
      </label>
      {refused && <p role="alert">{refused}</p>}
      <small>
        Another program can propose areas, for example an AI cut-out. They
        replace the list below. Check each one and remove what is wrong.
      </small>
      {value.map((a, i) => (
        <div className="row between" key={i}>
          <span>
            Area {i + 1} · {kinds[a.kind]}
          </span>
          <button
            type="button"
            aria-label={"Remove area " + (i + 1)}
            onClick={() => set(value.filter((_, k) => k !== i))}
          >
            Remove
          </button>
        </div>
      ))}
    </div>
  );
}
