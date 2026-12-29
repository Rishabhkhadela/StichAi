// Decisions about one object version. Every value comes from published files.
import { useState } from "react";
import { useQueries, useQuery } from "@tanstack/react-query";
import { Modal, useAction, useSpace } from "./ui";
import {
  type S,
  type Job,
  type FileRow,
  type Region,
  type Report,
  type Version,
  date,
  pretty,
} from "./domain";
import { read, request, download, useImage } from "./api";
import {
  MarkKinds,
  Places,
  SizeTable,
  Ways,
  type Canvas,
  type Disputed,
  type Marks,
  type Sizes,
} from "./decisions";
import { Corrections } from "./corrections";
import type { Graph } from "./geometry";
import { LookList, SideBySide, type Look } from "./look";
import { useGenerate } from "./workspace";

type RGB = [number, number, number];
type Fit = { machine: string; fits: boolean; turned_90_degrees: boolean };
type Place = {
  at_mm?: [number, number];
  from_mm?: number | [number, number];
  to_mm?: number | [number, number];
  objects?: string[];
  edits: number[];
};
export type Proposal = {
  key: string;
  title: string;
  reason: string;
  visible_change: string;
  separate?: boolean;
  // Two clearly different colors. Only a decision of its own joins them.
  another_color?: boolean;
  details: Place[];
};
export type Question = {
  question: string;
  advice: string;
  objects: string[];
  edit: { op: string } & Record<string, unknown>;
};
type Detail = { cause: string; message: string; advice: string };
export type Review = {
  size_mm: [number, number];
  fits: Fit[];
  larger: null | {
    width_mm: number;
    height_mm: number;
    fits: Fit[];
    details_solved: number;
    details_listed: number;
  };
  limits: { features: Detail[]; limits: string };
  proposals: Proposal[];
  // Versions made before these facts existed do not have them.
  picture?: Canvas;
  places?: Disputed[];
  economies?: Proposal[];
  marks?: Marks;
  sizes?: Sizes;
  visits?: null | { profile: string; found: boolean };
  look?: Look;
  sewing?: {
    stitches: number;
    jumps: number;
    cuts: number;
    thread_changes: number;
    sewn_mm: number;
    needle_up_mm: number;
    estimated_minutes: number;
    minutes_for_cuts: number;
  };
  threads: {
    color: string;
    rgb: RGB;
    objects: number;
    area_mm2: number;
    difference_from_picture?: number | null;
    closest: null | { color: string; difference: number };
  }[];
  order: {
    steps: { color: string; objects: string[] }[];
    rules: {
      front: string;
      behind: string;
      evidence: string;
      places: number;
    }[];
  };
  changes: { op: string; text: string }[];
};
export type Layer = Region & {
  object: string;
  label: string;
  technique: string;
  alternatives: string[];
  review: string;
};
type Machine = {
  profile: string;
  level: string;
  status: string;
  reason: string | null;
  note: string;
  more_visits?: boolean;
  machine?: string;
  turned_90_degrees?: boolean;
  settings?: string;
};
/** Comparison of the sewn thread with lines that the picture shows. */
export type Direction = {
  looked_at_mm2: number;
  clear_mm2: number;
  close_share?: number;
  mean_difference_deg?: number;
  offers: Question[];
};
export type ObjectReport = Report & {
  machines?: Machine[];
  controller?: { profile: string; status: string; reason: string | null };
  interpretation?: {
    used: string;
    size_mm: [number, number];
    audit: Record<string, number | null>;
    moves: { cuts?: number };
    details?: { counts?: Record<string, number> };
    decisions?: Question[];
    direction?: Direction;
  };
};
export const causes: Record<string, string> = {
  engine_limit: "Large enough, but not solved by Studio",
  picture_limit: "Too coarse in the picture",
  thread_limit: "Too small for thread at this size",
  other_family: "Another stitch type can sew it",
  needs_choice: "Waits for your decision",
};
const mm = (v: [number, number]) =>
  v.map((n) => n.toFixed(1)).join(" × ") + " mm";
export const fits = (rows: Fit[]) =>
  rows
    .map(
      (f) =>
        f.machine +
        (!f.fits
          ? ": too large"
          : f.turned_90_degrees
            ? ": fits when turned by 90°"
            : ": fits"),
    )
    .join(" · ");
const size = (v?: number | [number, number]) =>
  v === undefined ? "" : typeof v === "number" ? v.toFixed(2) : v[0].toFixed(2);
export const place = (p: Place, i: number) =>
  "Place " +
  (i + 1) +
  (p.at_mm
    ? " at " + p.at_mm.map((n) => n.toFixed(1)).join(", ") + " mm"
    : "") +
  (p.from_mm !== undefined
    ? " · " + size(p.from_mm) + " → " + size(p.to_mm) + " mm"
    : "");
const share = (n?: number | null) =>
  n == null ? "—" : (100 * n).toFixed(2) + "%";

// The numbers of one version, in the order of the comparison table.
export function facts(r: ObjectReport): [string, string][] {
  const i = r.interpretation,
    a = i?.audit || {},
    open = i?.details?.counts;
  return [
    ["Size", i ? mm(i.size_mm) : "—"],
    ["State", pretty(r.quality)],
    ["Strict DST", pretty(r.machine)],
    [
      "Details not sewn as drawn",
      open ? String(Object.values(open).reduce((x, y) => x + y, 0)) : "—",
    ],
    ["Without thread", share(a.missing_share)],
    ["Other color", share(a.wrong_color_share)],
    ["Other color, edges included", share(a.wrong_color_share_with_edges)],
    ["Outside the drawing", share(a.extra_share)],
    ["Stitches", r.stitches.toLocaleString("en")],
    ["Cuts", String(i?.moves.cuts ?? r.diagnostics?.trims?.length ?? 0)],
  ];
}
export function Offer({
  p,
  names,
  busy,
  accept,
}: {
  p: Proposal;
  names: (text: string) => string;
  busy: boolean;
  accept: (places?: number[]) => void;
}) {
  const [on, choose] = useState(() => p.details.map(() => true)),
    [yes, agree] = useState(false);
  const picked = on.flatMap((v, i) => (v ? [i] : []));
  return (
    <section className="panel stack" aria-label={names(p.title)}>
      <b>{names(p.title)}</b>
      <p>{names(p.reason)}</p>
      <p>What changes: {names(p.visible_change)}.</p>
      {p.separate && (
        <small>
          This is a separate design decision. No candidate includes it.
        </small>
      )}
      {p.details.length > 1 && (
        <details>
          <summary>
            {picked.length} of {p.details.length} places chosen
          </summary>
          {p.details.map((d, i) => (
            <label key={i}>
              <input
                type="checkbox"
                checked={on[i]}
                onChange={(e) =>
                  choose(on.map((v, k) => (k === i ? e.target.checked : v)))
                }
              />
              {place(d, i)}
            </label>
          ))}
        </details>
      )}
      <label>
        <input
          type="checkbox"
          checked={yes}
          onChange={(e) => agree(e.target.checked)}
        />
        I accept this change to my artwork
      </label>
      <button
        disabled={busy || !yes || !picked.length}
        onClick={() =>
          accept(picked.length === p.details.length ? undefined : picked)
        }
      >
        Make a version with this change
      </button>
    </section>
  );
}
const answers: Record<string, string> = {
  confirm_ground: "This reading is right",
  confirm_order: "The order is right",
  accept_omissions: "Leave these marks out",
  confirm: "Sew it as shown",
  set_angle: "Turn the rows",
};
export function Directions({
  d,
  busy,
  save,
}: {
  d: Direction;
  busy: boolean;
  save: (edits: object[]) => void;
}) {
  const seen = d.looked_at_mm2 ? d.clear_mm2 / d.looked_at_mm2 : 0;
  return (
    <details>
      <summary>Thread direction · {d.offers.length}</summary>
      <p>
        {d.close_share === undefined
          ? "The picture shows no clear thread direction."
          : `The picture shows a clear direction on ${share(seen)} of the artwork. ` +
            `There, ${share(d.close_share)} of the thread runs the same way.`}{" "}
        The view “Direction” shows the picture on the left and the thread on the
        right. A color stands for a direction.
      </p>
      {!!d.offers.length && (
        <Questions rows={d.offers} busy={busy} save={save} />
      )}
    </details>
  );
}
/** Open questions about the reading. Only a person can answer them. */
export function Questions({
  rows,
  busy,
  save,
}: {
  rows: Question[];
  busy: boolean;
  save: (edits: object[]) => void;
}) {
  if (!rows.length) return <p>No open question about the artwork.</p>;
  return (
    <>
      {rows.slice(0, 40).map((q, i) => (
        <section className="panel stack" key={i} aria-label={q.question}>
          <b>{q.question}</b>
          <p>{q.advice}</p>
          <small>
            {q.objects.length} {q.objects.length === 1 ? "object" : "objects"}:{" "}
            {q.objects.slice(0, 6).join(", ")}
            {q.objects.length > 6 ? " …" : ""}
          </small>
          <button disabled={busy} onClick={() => save([q.edit])}>
            {answers[q.edit.op] || "Confirm"}
          </button>
        </section>
      ))}
    </>
  );
}
export function LayerRow({
  o,
  busy,
  save,
}: {
  o: Layer;
  busy: boolean;
  save: (edits: object[]) => void;
}) {
  const [technique, use] = useState(o.technique),
    [row, space] = useState("");
  const edits = [
    ...(technique !== o.technique
      ? [{ op: "set_technique", object: o.object, technique }]
      : []),
    ...(row
      ? [{ op: "set_spacing", object: o.object, spacing_mm: Number(row) }]
      : []),
  ];
  const out = o.status === "excluded";
  return (
    <details>
      <summary>
        {o.label} · {pretty(o.strategy)} · {o.status}
      </summary>
      <small>{o.object}</small>
      <p>{o.reason}</p>
      {o.issues.map((v, i) => (
        <p className="warn" key={i}>
          {v.message}
        </p>
      ))}
      <label>
        Stitch type
        <select value={technique} onChange={(e) => use(e.target.value)}>
          {[o.technique, ...o.alternatives].map((t) => (
            <option key={t} value={t}>
              {pretty(t)}
            </option>
          ))}
        </select>
      </label>
      <label>
        Row distance (mm)
        <input
          type="number"
          min={0.3}
          max={0.8}
          step={0.05}
          placeholder="unchanged"
          value={row}
          onChange={(e) => space(e.target.value)}
        />
      </label>
      <div className="row">
        <button
          disabled={
            busy ||
            !edits.length ||
            (!!row && !(Number(row) >= 0.3 && Number(row) <= 0.8))
          }
          onClick={() => save(edits)}
        >
          Make a version with this edit
        </button>
        <button
          disabled={busy || (out && technique === "none")}
          onClick={() =>
            save([{ op: out ? "include" : "exclude", object: o.object }])
          }
        >
          {out ? "Sew it again" : "Leave it out"}
        </button>
      </div>
    </details>
  );
}
export function MachineRows({
  rows,
  test,
  file,
  get,
  busy,
  search,
}: {
  rows: Machine[];
  test?: ObjectReport["controller"];
  file?: FileRow;
  get: (f: FileRow) => void;
  busy: boolean;
  search?: (profile: string) => void;
}) {
  const [yes, agree] = useState(false);
  return (
    <>
      {rows.map((m) => (
        <p key={m.profile}>
          <b>{m.machine || "Strict DST"}</b> · {m.profile} ·{" "}
          {m.level === "strict" ? pretty(m.status) : "Test only"}
          <small>
            {m.reason ? m.reason + " " : ""}
            {m.turned_90_degrees ? "It fits when turned by 90°. " : ""}
            {m.settings ? "Needs: " + m.settings + ". " : ""}
            {m.note}
          </small>
          {m.more_visits && search && (
            <button disabled={busy} onClick={() => search(m.profile)}>
              Look for an order with more thread stops
            </button>
          )}
        </p>
      ))}
      {test && (
        <section className="panel stack" aria-label="Machine test file">
          <b>Test file for {test.profile}</b>
          <p className="warn">
            Not a qualified export. No machine has confirmed this file. Only a
            trained operator may run it, on scrap fabric, with the listed
            settings and one hand at the stop button.
          </p>
          {file ? (
            <>
              <label>
                <input
                  type="checkbox"
                  checked={yes}
                  onChange={(e) => agree(e.target.checked)}
                />
                I am a trained operator and accept this unverified test
              </label>
              <button disabled={busy || !yes} onClick={() => get(file)}>
                Download test package
              </button>
            </>
          ) : (
            <p>No test file. {test.reason ? pretty(test.reason) : ""}</p>
          )}
        </section>
      )}
    </>
  );
}
// Finished versions of the same artwork, next to each other.
function Compare({ v, versions }: { v: Version; versions: Version[] }) {
  const { jobs } = useSpace(),
    a = useAction();
  const rows = versions
    .filter((x) => x.source_id === v.source_id)
    .flatMap((x) => {
      const j = jobs.find(
        (j) => j.version_id === x.id && j.state === "SUCCEEDED",
      );
      return j ? [{ x, j }] : [];
    })
    .slice(-4);
  const reports = useQueries({
    queries: rows.map(({ j }) => ({
      queryKey: ["jobs/" + j.id + "/results"],
      queryFn: ({ signal }: { signal: AbortSignal }) =>
        read<ObjectReport>("jobs/" + j.id + "/results", signal),
    })),
  });
  if (rows.length < 2)
    return <p>Finish another version of this artwork to compare it here.</p>;
  const tables = reports.map((r) => (r.data ? facts(r.data) : null));
  const names = tables.find(Boolean)?.map((f) => f[0]) || [];
  return (
    <div className="compare">
      <table>
        <thead>
          <tr>
            <th />
            {rows.map(({ x, j }) => (
              <th key={x.id}>
                <button onClick={() => a.go("/jobs/" + j.id)}>
                  v{versions.indexOf(x) + 1}
                </button>
                {x.id === v.id && <small>open</small>}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {names.map((n, i) => (
            <tr key={n}>
              <th scope="row">{n}</th>
              {tables.map((t, k) => (
                <td key={k}>{t ? t[i][1] : "…"}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
function useApproval(j: Job) {
  const path = "jobs/" + j.id + "/approval";
  return useQuery({
    queryKey: [path],
    queryFn: ({ signal }) => read<S["Approval"]>(path, signal),
  });
}
function Decision({ j, required }: { j: Job; required: boolean }) {
  const { w } = useSpace(),
    a = useAction(),
    path = "jobs/" + j.id + "/approval",
    q = useApproval(j);
  const now = q.data;
  if (!now) return null;
  const decide = () =>
    a.run(async () => {
      const next = await request<S["Approval"]>(path, {
        approved: !now.approved,
        expected: now.native,
      });
      a.cache.setQueryData([path], next);
    });
  return (
    <section className="stack" aria-label="Artwork approval">
      <h3>Artwork approval</h3>
      <p>
        {now.approved && now.decided
          ? "Approved on " + date(now.decided) + "."
          : "Not approved yet. Check the stitches in the playback first."}
      </p>
      {required && !now.approved && (
        <small>
          This version differs from the artwork on purpose. Its machine files
          open only after an approval.
        </small>
      )}
      {["owner", "admin"].includes(w.role) ? (
        <button disabled={a.busy} onClick={decide}>
          {now.approved ? "Withdraw the approval" : "Approve this artwork"}
        </button>
      ) : (
        <small>An owner or admin of this workspace decides.</small>
      )}
      {a.notice}
      <small>{now.covers}</small>
    </section>
  );
}
export function Objects({
  j,
  v,
  versions,
  r,
  review,
  files,
}: {
  j: Job;
  v: Version;
  versions: Version[];
  r: ObjectReport;
  review: Review;
  files: FileRow[];
}) {
  const { w } = useSpace(),
    a = useGenerate();
  const native = files.find((f) => f.name === "design.stai")?.sha256,
    locked = a.busy || w.role === "viewer" || !native,
    approved = !!useApproval(j).data?.approved,
    [shown, show] = useState(false),
    [desk, open] = useState<"" | "compare" | "correct">(""),
    file = (name: string) => {
      const id = files.find((f) => f.name === name)?.id;
      return id && `artifacts/${id}/download`;
    },
    picture = useImage(shown || desk ? file("normalized.png") : undefined),
    stitches = useImage(desk ? file("look.png") : undefined),
    graphPath = file("object_graph.json"),
    graph = useQuery({
      queryKey: ["graph", graphPath],
      queryFn: ({ signal }) => read<Graph>(graphPath!, signal),
      enabled: !!desk && !!graphPath,
      staleTime: Infinity,
    }).data;
  const spool = (c: string) =>
    "T" + (review.threads.findIndex((t) => t.color === c) + 1);
  const names = (text: string) => text.replace(/\bink-\d+\b/g, spool);
  // A change is saved as a version of its own and sewn at once.
  const make = (path: string, body: object) =>
    a.run(async () => {
      const next = await request<Version>("jobs/" + j.id + "/" + path, {
        ...body,
        expected: native,
      });
      await a.submit(v.project_id, v.source_id, next.config, true, next.id);
    });
  const layers = (r.regions as Layer[]).filter((o) => o.object),
    questions = r.interpretation?.decisions || [],
    small = review.proposals.filter((p) => !p.separate).length,
    economies = review.economies || [],
    known = new Set(review.proposals.map((p) => p.key)),
    offered = [
      ...review.proposals,
      ...economies
        .filter((p) => !known.has(p.key))
        .map((p) => ({ ...p, separate: true })),
    ],
    places = review.places,
    larger = review.larger;
  return (
    <div className="stack">
      <p>
        {review.changes.length
          ? "Changed in this version: " +
            review.changes.map((c) => c.text).join(", ") +
            "."
          : "This version follows the artwork without changes."}{" "}
        {mm(review.size_mm)}.
      </p>
      {!desk && a.notice}
      {desk && review.picture && (
        <Modal
          wide
          title={
            desk === "correct"
              ? "Correct the artwork"
              : "Picture, objects and stitches"
          }
          close={() => open("")}
        >
          {a.notice}
          {desk === "compare" ? (
            <SideBySide
              canvas={review.picture}
              picture={picture}
              stitches={stitches}
              graph={graph}
              look={review.look}
            />
          ) : graph ? (
            <Corrections
              graph={graph}
              canvas={review.picture}
              picture={picture}
              stitches={stitches}
              look={review.look}
              busy={locked}
              save={(edits) => make("objects", { edits })}
            />
          ) : (
            <p role="status">Loading the objects…</p>
          )}
        </Modal>
      )}
      {review.look && (
        <details open={review.look.doubtful}>
          <summary>
            Does it look right?
            {review.look.doubtful ? " · please compare" : ""}
          </summary>
          <LookList
            d={review.look}
            busy={locked}
            larger={!!review.larger}
            open={() => open("compare")}
            again={(mode) => make("candidates", { mode })}
          />
        </details>
      )}
      {review.picture && graphPath && (
        <button disabled={locked} onClick={() => open("correct")}>
          Correct lines, areas, openings and threads
        </button>
      )}
      <Decision j={j} required={!!v.config.object_revisions?.length} />
      <details open={!!questions.length}>
        <summary>Open questions · {questions.length}</summary>
        <Questions
          rows={questions}
          busy={locked}
          save={(edits) => make("objects", { edits })}
        />
      </details>
      {places && review.picture && (
        <details onToggle={(e) => show(e.currentTarget.open)}>
          <summary>
            Artwork or cloth · {places.length}{" "}
            {places.length === 1 ? "place" : "places"}
          </summary>
          <Places
            rows={places}
            canvas={review.picture}
            picture={picture}
            busy={locked}
            save={(answers) => make("places", { answers })}
          />
        </details>
      )}
      <details>
        <summary>Three ways to sew it</summary>
        <Ways
          changed={!!review.changes.length}
          approved={approved}
          small={small}
          savings={economies.filter((p) => !p.another_color).length}
          busy={locked}
          make={(mode) => make("candidates", { mode })}
        />
      </details>
      {review.sizes && (
        <details>
          <summary>Which size shows how much</summary>
          <SizeTable d={review.sizes} />
        </details>
      )}
      {r.interpretation?.direction && (
        <Directions
          d={r.interpretation.direction}
          busy={locked}
          save={(edits) => make("objects", { edits })}
        />
      )}
      <details open={!!offered.length}>
        <summary>Offered changes · {offered.length}</summary>
        {!offered.length && <p>Nothing to decide at this size.</p>}
        {review.visits && !review.visits.found && (
          <p>
            No order with more thread stops was found that{" "}
            {review.visits.profile} can carry.
          </p>
        )}
        {offered.map((p) => (
          <Offer
            key={p.key}
            p={p}
            names={names}
            busy={locked}
            accept={(places) =>
              make("proposals/" + p.key, { accepted: true, places })
            }
          />
        ))}
      </details>
      <details>
        <summary>Versions to compare</summary>
        <p>{fits(review.fits)}.</p>
        {larger ? (
          <>
            <button
              disabled={locked}
              onClick={() => make("candidates", { mode: "enlarged" })}
            >
              Prepare the larger version
            </button>
            <small>
              {mm([larger.width_mm, larger.height_mm])}. {larger.details_solved}{" "}
              of {larger.details_listed} listed details are large enough there.{" "}
              {fits(larger.fits)}. Your edits stay behind, because the artwork
              is read again.
            </small>
          </>
        ) : (
          <small>A larger design would not solve a listed detail.</small>
        )}
        <Compare v={v} versions={versions} />
      </details>
      <details>
        <summary>
          Details not sewn as drawn · {review.limits.features.length}
        </summary>
        {!review.limits.features.length && <p>Every visible detail is sewn.</p>}
        {review.marks && <MarkKinds marks={review.marks} />}
        {Object.entries(causes).map(([cause, title]) => {
          const mine = review.limits.features.filter((f) => f.cause === cause);
          return mine.length ? (
            <details key={cause}>
              <summary>
                {title} · {mine.length}
              </summary>
              {mine.slice(0, 40).map((f, i) => (
                <p key={i}>
                  {f.message} {f.advice}
                </p>
              ))}
              {mine.length > 40 && (
                <small>{mine.length - 40} more are in review.json.</small>
              )}
            </details>
          ) : null;
        })}
        <small>{review.limits.limits}</small>
      </details>
      {review.sewing && (
        <details>
          <summary>
            Sewing time · about {Math.round(review.sewing.estimated_minutes)}{" "}
            minutes
          </summary>
          <p>
            {review.sewing.stitches.toLocaleString("en")} stitches,{" "}
            {review.sewing.cuts.toLocaleString("en")} cuts,{" "}
            {review.sewing.thread_changes} thread changes,{" "}
            {(review.sewing.sewn_mm / 1000).toFixed(1)} m of sewn thread. The
            cuts alone take about {Math.round(review.sewing.minutes_for_cuts)}{" "}
            minutes.
          </p>
          <small>
            This is an estimate for comparing versions. It assumes 800 stitches
            a minute, 7 seconds for a cut and 9 seconds for a thread change. No
            machine has confirmed it.
          </small>
        </details>
      )}
      <details>
        <summary>Threads · {review.threads.length}</summary>
        {review.threads.map((t) => (
          <p key={t.color}>
            <i
              className="swatch"
              style={{ background: "rgb(" + t.rgb.join(",") + ")" }}
            />{" "}
            {spool(t.color)} · {t.objects} objects · {t.area_mm2.toFixed(0)} mm²
            {t.closest && t.closest.difference < 22 && (
              <small>
                Close to {spool(t.closest.color)} (difference{" "}
                {t.closest.difference}). They stay separate unless you accept a
                change.
              </small>
            )}
          </p>
        ))}
      </details>
      <details>
        <summary>Sewing order · {review.order.steps.length} blocks</summary>
        <ol>
          {review.order.steps.map((s, i) => (
            <li key={i}>
              {spool(s.color)} · {s.objects.length} objects
            </li>
          ))}
        </ol>
        {review.order.rules.map((x, i) => (
          <small key={i}>
            {spool(x.front)} in front of {spool(x.behind)} ·{" "}
            {{ visible: "seen", inferred: "assumed", user: "your choice" }[
              x.evidence
            ] || x.evidence}{" "}
            · {x.places} {x.places === 1 ? "place" : "places"}
          </small>
        ))}
      </details>
      <details>
        <summary>Objects and layers · {layers.length}</summary>
        {layers.map((o) => (
          <LayerRow
            key={o.object}
            o={o}
            busy={locked}
            save={(edits) => make("objects", { edits })}
          />
        ))}
      </details>
      <details>
        <summary>Machines</summary>
        <MachineRows
          rows={r.machines || []}
          test={r.controller}
          file={files.find((f) => f.name.startsWith("experimental-"))}
          busy={a.busy}
          get={(f) => a.run(() => download(f, j, true))}
          search={
            locked || review.visits
              ? undefined
              : (profile) => make("candidates", { mode: "visits", profile })
          }
        />
      </details>
    </div>
  );
}
