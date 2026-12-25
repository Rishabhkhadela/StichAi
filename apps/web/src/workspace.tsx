import { useEffect, useRef, useState, useTransition } from "react";
import { Areas } from "./areas";
import { useList, request, upload, useImage } from "./api";
import { Badge, Modal, useAction, useSpace, dirty } from "./ui";
import {
  type P,
  type Version,
  type Design,
  type Job,
  type FileRow,
  type HistoryRow,
  type Rgb,
  defaults,
  numeric,
  readings,
  check,
  fromHex,
  toHex,
  date,
  pretty,
} from "./domain";
import {
  ArrowRight,
  Plus,
  Search,
  UploadCloud,
  FolderOpen,
  Pencil,
  Archive,
  ImageIcon,
  ChevronRight,
} from "lucide-react";
function Thumb({ job }: { job?: Job }) {
  const files = useList<FileRow>(
    "jobs/" + job?.id + "/artifacts",
    false,
    job?.state === "SUCCEEDED",
  );
  const f = files.data?.find(
    (x) =>
      x.name ===
      (job?.quality === "SUPPORTED" ? "transparent.png" : "normalized.png"),
  );
  const url = useImage(f ? "artifacts/" + f.id + "/download" : undefined);
  return (
    <div className="thumb">
      {url ? <img src={url} alt="Design preview" /> : <ImageIcon />}
    </div>
  );
}
export function JobList({ rows }: { rows: HistoryRow[] }) {
  const { projects } = useSpace(),
    a = useAction();
  return rows.length ? (
    <div className="panel table">
      {rows.map((j) => (
        <button key={j.id} onClick={() => a.go("/jobs/" + j.id)}>
          <span>
            <b>{projects.find((p) => p.id === j.project_id)?.name}</b>
            <small>{date(j.created)}</small>
          </span>
          <Badge value={j.state} />
          <Badge value={j.quality} />
          <span>DST · {pretty(j.machine)}</span>
          <ChevronRight />
        </button>
      ))}
    </div>
  ) : (
    <p className="panel muted">No matching jobs yet.</p>
  );
}
export function Home({ area }: { area: string }) {
  const { projects, jobs, w } = useSpace(),
    a = useAction(),
    [search, set] = useState(""),
    [page, index] = useState(0);
  const home = area === "dashboard",
    list = home || area === "projects",
    rows = projects
      .filter((p) => p.name.toLowerCase().includes(search.toLowerCase()))
      .reverse(),
    history =
      area === "exports"
        ? jobs.filter((j) => j.machine !== "NOT_REQUESTED")
        : jobs;
  const limit = home ? 3 : 9;
  return (
    <div className="stack">
      <div className="row between">
        <div>
          <p className="eyebrow">{w.name}</p>
          <h1>{pretty(area)}</h1>
        </div>
        {w.role !== "viewer" && (
          <button className="primary" onClick={() => a.go("/projects/new")}>
            <Plus />
            New design
          </button>
        )}
      </div>
      {home && (
        <section className="banner">
          <div>
            <h2>Bring a logo to life</h2>
            <p>
              Start with a clean PNG or JPEG. Check every stitch before
              exporting.
            </p>
            <a className="btn" href="/help">
              Studio guide <ArrowRight />
            </a>
          </div>
          <img src="/thread.png" alt="Sample embroidered landscape" />
        </section>
      )}
      {list && (
        <>
          <div className="row between">
            <h2>{home ? "Recent projects" : "All projects"}</h2>
            {home ? (
              <a href="/projects">View all →</a>
            ) : (
              <label className="search">
                <Search />
                <input
                  type="search"
                  placeholder="Find a project"
                  aria-label="Search projects"
                  value={search}
                  onChange={(e) => {
                    set(e.target.value);
                    index(0);
                  }}
                />
              </label>
            )}
          </div>
          <div className="cards">
            {rows.slice(page * limit, (page + 1) * limit).map((p) => {
              const job = jobs.find((j) => j.project_id === p.id);
              return (
                <button
                  className="card"
                  key={p.id}
                  onClick={() => a.go("/projects/" + p.id)}
                >
                  <Thumb
                    job={jobs.find(
                      (j) => j.project_id === p.id && j.state === "SUCCEEDED",
                    )}
                  />
                  <span className="row between">
                    <b>{p.name}</b>
                    {job && <Badge value={job.quality} />}
                  </span>
                  <small>{date(p.created)}</small>
                </button>
              );
            })}
          </div>
          {!rows.length && (
            <div className="empty">
              <FolderOpen />
              <h2>
                {search
                  ? "No matching projects"
                  : "Your first design starts here"}
              </h2>
              <p>
                {w.role === "viewer"
                  ? "Your workspace has no visible projects."
                  : "Create a project to keep your artwork and its versions together."}
              </p>
            </div>
          )}
        </>
      )}
      {area !== "projects" && (
        <>
          <h2>
            {home
              ? "Recent activity"
              : area === "exports"
                ? "Export requests"
                : "Processing history"}
          </h2>
          <JobList
            rows={history.slice(
              page * limit,
              page * limit + (home ? 5 : limit),
            )}
          />
        </>
      )}
      {!home && (
        <div className="row">
          <button disabled={!page} onClick={() => index(page - 1)}>
            Previous
          </button>
          Page {page + 1}
          <button
            disabled={(page + 1) * limit >= (list ? rows : history).length}
            onClick={() => index(page + 1)}
          >
            Next
          </button>
        </div>
      )}
    </div>
  );
}
export function Project({ project: p }: { project: P }) {
  const a = useAction(),
    { jobs, w } = useSpace(),
    [modal, set] = useState("");
  const versions = useList<Version>("projects/" + p.id + "/versions"),
    vs = versions.data || [],
    rows = jobs.filter((j) => j.project_id === p.id);
  return (
    <div className="stack">
      <div className="row between">
        <h1>{p.name}</h1>
        <div className="row">
          {w.role !== "viewer" && (
            <button onClick={() => set("Rename")}>
              <Pencil />
              Rename
            </button>
          )}
          {["admin", "owner"].includes(w.role) && (
            <button onClick={() => set("Archive")}>
              <Archive />
              Archive
            </button>
          )}
        </div>
      </div>
      <Thumb job={rows.find((j) => j.state === "SUCCEEDED")} />
      <div className="row">
        {!!vs.length && (
          <button className="primary" onClick={() => a.go("/studio/" + p.id)}>
            Open Studio <ArrowRight />
          </button>
        )}
        {w.role !== "viewer" && (
          <button onClick={() => set("Upload")}>Upload artwork</button>
        )}
      </div>
      {modal === "Upload" && <Wizard project={p} />}
      <h2>Version history</h2>
      {versions.error && <p role="alert">Versions unavailable.</p>}
      {vs
        .slice()
        .reverse()
        .map((v, i) => {
          const prev = vs[vs.length - i - 2],
            j = rows.find((r) => r.version_id === v.id);
          return (
            <div className="panel" key={v.id}>
              <div className="row between">
                <b>
                  v{vs.length - i} · {v.config.width_mm} mm ·{" "}
                  {v.config.strategy}
                </b>
                <small>{date(v.created)}</small>
                {j && <Badge value={j.state} />}
                <button onClick={() => a.go("/studio/" + p.id + "?v=" + v.id)}>
                  Open version
                </button>
              </div>
              {prev && (
                <details>
                  <summary>Compare with previous</summary>
                  {(Object.keys(v.config) as (keyof Design)[])
                    .filter(
                      (k) => String(v.config[k]) !== String(prev.config[k]),
                    )
                    .map((k) => (
                      <p key={k}>
                        {pretty(k)} · {String(prev.config[k])} →{" "}
                        {String(v.config[k])}
                      </p>
                    ))}
                  {v.source_id !== prev.source_id
                    ? "Artwork replaced"
                    : JSON.stringify(v.config) === JSON.stringify(prev.config)
                      ? "Same settings"
                      : ""}
                </details>
              )}
            </div>
          );
        })}
      <h2>Job history</h2>
      <JobList rows={rows} />
      {modal && modal !== "Upload" && (
        <Modal title={modal + " project"} close={() => set("")}>
          <form
            className="stack"
            onSubmit={(e) => {
              e.preventDefault();
              const name = new FormData(e.currentTarget).get("name");
              a.run(async () => {
                await request(
                  "projects/" + p.id,
                  name ? { name } : undefined,
                  name ? "PATCH" : "DELETE",
                );
                if (!name) {
                  const jobIds = new Set(rows.map((row) => row.id));
                  a.cache.removeQueries({
                    predicate: ({ queryKey: [kind, id] }) =>
                      kind === "projects/" + p.id + "/versions" ||
                      (typeof kind === "string" &&
                        kind.startsWith("jobs/") &&
                        jobIds.has(kind.split("/")[1])) ||
                      (kind === "job" && jobIds.has(String(id))),
                  });
                }
                await Promise.all([
                  a.cache.invalidateQueries({
                    queryKey: ["projects?workspace_id=" + w.id],
                  }),
                  a.cache.invalidateQueries({
                    queryKey: ["workspaces/" + w.id + "/jobs"],
                  }),
                ]);
                set("");
                if (!name) a.go("/dashboard");
              });
            }}
          >
            {modal === "Archive" ? (
              <p>
                Archiving removes workspace access to {p.name} and all
                downloads. The server retains the records.
              </p>
            ) : (
              <label>
                Project name
                <input
                  name="name"
                  required
                  defaultValue={p.name}
                  maxLength={100}
                />
              </label>
            )}
            {a.notice}
            <button className="primary" disabled={a.busy}>
              Confirm {modal.toLowerCase()}
            </button>
          </form>
        </Modal>
      )}
    </div>
  );
}
type Field = keyof typeof numeric;
/** A color of the picture that a person names, or nothing to let StitchAI find it. */
export function Tone({
  label,
  value,
  set,
}: {
  label: string;
  value?: number[] | null;
  set: (c: Rgb | null) => void;
}) {
  return (
    <>
      <label>
        <input
          type="checkbox"
          checked={!!value}
          onChange={(e) => set(e.target.checked ? [255, 255, 255] : null)}
        />
        {label}: name the color
      </label>
      {value && (
        <label>
          {label}: color in the picture
          <input
            type="color"
            value={toHex(value)}
            onChange={(e) => set(fromHex(e.target.value))}
          />
        </label>
      )}
    </>
  );
}
export function Config({
  d,
  set,
  section = 0,
  picture,
}: {
  d: Design;
  set: (x: Design) => void;
  section?: number;
  picture?: string;
}) {
  const { limits, experimental } = useSpace();
  function number(k: Field) {
    const [label, unit, min, max] = numeric[k];
    return (
      <label key={k} title={label + " · " + min + " to " + max}>
        {label} ({unit})
        <input
          type="number"
          min={min}
          max={k === "size" ? Math.min(limits.preview, max) : max}
          step={k === "size" || k === "max_colors" ? 1 : 0.01}
          value={Number.isNaN(d[k]) ? "" : d[k]}
          onChange={(e) => set({ ...d, [k]: e.target.valueAsNumber })}
        />
      </label>
    );
  }
  return (
    <div className="settings stack">
      {section !== 3 && (
        <>
          <h3>Size & colors</h3>
          <div className="fields">
            {number("width_mm")}
            {number("max_colors")}
          </div>
          <label>
            Scale to
            <select
              value={d.bounds}
              onChange={(e) =>
                set({ ...d, bounds: e.target.value as Design["bounds"] })
              }
            >
              <option value="artwork">Artwork bounds</option>
              <option value="canvas">Whole canvas</option>
            </select>
          </label>
          <small>Height follows the selected bounds.</small>
          <label>
            Read artwork as
            <select
              value={d.interpretation || "regions"}
              onChange={(e) =>
                set({
                  ...d,
                  interpretation: e.target.value as Design["interpretation"],
                })
              }
            >
              {Object.entries(readings).map(([k, t]) => (
                <option key={k} value={k}>
                  {t}
                </option>
              ))}
            </select>
          </label>
          <small>
            Automatic keeps the color region result when it is complete.
            Otherwise it reads lines, columns, fills and layers.
          </small>
          {(d.interpretation || "regions") !== "regions" && (
            <details>
              <summary>Several artworks in one picture</summary>
              <label>
                Artwork in the picture (1 = first from the left)
                <input
                  type="number"
                  min={1}
                  max={16}
                  value={d.artwork == null ? "" : d.artwork + 1}
                  onChange={(e) =>
                    set({
                      ...d,
                      artwork: e.target.value
                        ? Math.max(0, e.target.valueAsNumber - 1)
                        : null,
                    })
                  }
                />
              </label>
            </details>
          )}
          {(d.interpretation || "regions") !== "regions" && (
            <details>
              <summary>Cloth color</summary>
              <small>
                Cloth is not sewn. Name its color if the design has cloth and
                artwork the wrong way round, or if a wall or table around the
                cloth was sewn.
              </small>
              <Tone
                label="Bare cloth"
                value={d.cloth_rgb}
                set={(c) => set({ ...d, cloth_rgb: c })}
              />
              <Tone
                label="Surroundings of the cloth"
                value={d.surroundings_rgb}
                set={(c) => set({ ...d, surroundings_rgb: c })}
              />
            </details>
          )}
          {(d.interpretation || "regions") !== "regions" && (
            <details>
              <summary>
                Mark artwork and cloth
                {d.areas?.length ? " · " + d.areas.length : ""}
              </summary>
              <small>
                Use this where a pale part was left out, or where a stain, a
                fold or the paper was sewn. Your areas overrule the automatic
                reading.
              </small>
              <Areas
                picture={picture}
                value={d.areas || []}
                set={(areas) => set({ ...d, areas })}
              />
            </details>
          )}
        </>
      )}
      {section !== 2 && (
        <>
          <h3>Stitch settings</h3>
          <label>
            Strategy
            <select
              value={d.strategy}
              onChange={(e) =>
                set({ ...d, strategy: e.target.value as Design["strategy"] })
              }
            >
              {["auto", "running", "satin", "tatami"].map((x) => (
                <option key={x} value={x}>
                  {pretty(x)}
                </option>
              ))}
            </select>
          </label>
          <p className="muted">
            Auto selects outlines, satin columns or fills by region. Explicit
            strategies apply to all regions.
          </p>
          {(d.interpretation || "regions") !== "regions" && (
            <p className="muted">
              Objects and layers choose their own stitch types. They are sewn
              without underlay or compensation, so these settings only apply to
              color regions.
            </p>
          )}
          <details>
            <summary>Stitch parameters</summary>
            {(
              [
                "running_length",
                "satin_spacing",
                "tatami_angle",
                "running_max_mm",
                "satin_max_mm",
                "merge_delta",
              ] as Field[]
            ).map(number)}
          </details>
          <details>
            <summary>Underlay & compensation</summary>
            <small>Layers follow selection order. Experimental settings.</small>
            {(["CENTER_WALK", "EDGE_WALK", "ZIGZAG", "TATAMI"] as const).map(
              (x) => (
                <label key={x}>
                  <input
                    type="checkbox"
                    checked={d.underlays.includes(x)}
                    onChange={(e) => {
                      const vals = d.underlays.filter(
                        (t) => t !== "NONE" && t !== x,
                      );
                      set({
                        ...d,
                        underlays: e.target.checked
                          ? [...vals, x]
                          : vals.length
                            ? vals
                            : ["NONE"],
                      });
                    }}
                  />
                  {pretty(x)}
                </label>
              ),
            )}
            {number("compensation_mm")}
            <label>
              <input
                type="checkbox"
                checked={d.optimized}
                onChange={(e) => set({ ...d, optimized: e.target.checked })}
              />
              Optimize sequence
            </label>
          </details>
          <details>
            <summary>Hoop & machine</summary>
            <p>Strict DST · centered hoop</p>
            {number("hoop_width")}
            {number("hoop_height")}
            {experimental && (
              <label>
                Extra test file for trained operators
                <select
                  value={d.controller || ""}
                  onChange={(e) =>
                    set({
                      ...d,
                      controller: (e.target.value ||
                        null) as Design["controller"],
                    })
                  }
                >
                  <option value="">None</option>
                  {[
                    "brother-pr1050x-j5",
                    "brother-pr1050x-j8",
                    "melco-summit-j4",
                  ].map((k) => (
                    <option key={k}>{k}</option>
                  ))}
                </select>
              </label>
            )}
          </details>
          <details>
            <summary>Preview appearance</summary>
            <small>Visual only. A new job rerenders the design.</small>
            {number("size")}
            <label>
              Fabric
              <select
                value={d.fabric}
                onChange={(e) =>
                  set({ ...d, fabric: e.target.value as Design["fabric"] })
                }
              >
                {["linen", "plain", "dark", "denim"].map((x) => (
                  <option key={x}>{x}</option>
                ))}
              </select>
            </label>
          </details>
        </>
      )}
      {check(d) && <p role="alert">{check(d)}</p>}
    </div>
  );
}
export function useGenerate() {
  // A refetch may expose the saved version before the navigation commits.
  // Keep editor navigation locked until the destination takes over.
  const [switching, navigate] = useTransition();
  const a = useAction(),
    pending = useRef<{ payload: string; vid: string; key: string } | null>(
      null,
    );
  async function submit(
    pid: string,
    source: string,
    d: Design,
    generate: boolean,
    existing?: string,
    edited?: string,
  ) {
    if (check(d)) throw Error(check(d));
    const payload = JSON.stringify([pid, source, d, existing, edited]);
    // The server copies object edits itself. It never takes them from a page.
    const config = { ...d };
    delete config.object_revisions;
    if (pending.current?.payload !== payload) {
      const v =
        existing ||
        (
          await request<Version>("projects/" + pid + "/versions", {
            source_id: source,
            config,
            keep_edits_from: edited,
          })
        ).id;
      pending.current = { payload, vid: v, key: crypto.randomUUID() };
    }
    const { vid, key } = pending.current;
    const job = generate
      ? await request<Job>(
          "jobs",
          { version_id: vid, export: true },
          "POST",
          undefined,
          key,
        )
      : null;
    dirty.current = false;
    await a.cache.invalidateQueries();
    navigate(() =>
      a.go(job ? "/jobs/" + job.id : "/studio/" + pid + "?v=" + vid),
    );
    pending.current = null;
  }
  return { ...a, busy: a.busy || switching, submit };
}
export function Wizard({ project }: { project?: P }) {
  const { w, limits } = useSpace(),
    a = useGenerate(),
    [step, next] = useState(1),
    [name, title] = useState(project?.name || ""),
    [file, choose] = useState<File>(),
    [src, setSrc] = useState(""),
    [d, set] = useState({
      ...defaults,
      size: Math.min(defaults.size, limits.preview),
    }),
    [progress, update] = useState(0),
    ctrl = useRef<AbortController | null>(null),
    pid = useRef(project?.id),
    [source, uploaded] = useState(""),
    [dim, dimensions] = useState("");
  useEffect(() => {
    if (!file) return;
    const url = URL.createObjectURL(file);
    queueMicrotask(() => setSrc(url));
    return () => URL.revokeObjectURL(url);
  }, [file]);
  useEffect(() => {
    const warn = (e: BeforeUnloadEvent) => {
      if (dirty.current) e.preventDefault();
    };
    window.addEventListener("beforeunload", warn);
    return () => {
      window.removeEventListener("beforeunload", warn);
      ctrl.current?.abort();
      dirty.current = false;
    };
  }, []);
  function pick(f?: File) {
    if (!f) return;
    a.set("");
    uploaded("");
    dimensions("");
    if (
      !["image/jpeg", "image/png"].includes(f.type) ||
      f.size > limits.bytes
    ) {
      choose(undefined);
      a.set("Choose a PNG or JPEG within the upload limit.");
      return;
    }
    choose(f);
    dirty.current = true;
    if (!pid.current && !name)
      title(f.name.replace(/\.[^.]+$/, "").slice(0, 100));
  }
  if (w.role === "viewer") return <p>Viewer access is read only.</p>;
  return (
    <div className="wizard stack">
      <h1>{project ? "New artwork" : "New design"}</h1>
      <div className="rail">
        {["Artwork", "Size & colors", "Stitches", "Review"].map((t, i) => (
          <span key={t} className={step === i + 1 ? "current" : ""}>
            {i + 1}. {t}
          </span>
        ))}
      </div>
      <div className="panel stack">
        {step === 1 ? (
          <>
            <label>
              Project name
              <input
                maxLength={100}
                value={name}
                disabled={!!project || !!source || a.busy}
                onChange={(e) => title(e.target.value)}
                placeholder="Name your design"
              />
            </label>
            <label
              className="drop"
              onDragOver={(e) => e.preventDefault()}
              onDrop={(e) => {
                e.preventDefault();
                if (!a.busy) pick(e.dataTransfer.files[0]);
              }}
            >
              {file && src ? (
                <>
                  <img
                    src={src}
                    alt="Selected artwork"
                    onLoad={(e) =>
                      dimensions(
                        e.currentTarget.naturalWidth +
                          " × " +
                          e.currentTarget.naturalHeight +
                          " px",
                      )
                    }
                  />
                  <b>{file.name}</b>
                  {dim} · {Math.ceil(file.size / 1024)} KB
                </>
              ) : (
                <>
                  <UploadCloud />
                  <b>Drop your artwork here</b>or browse files
                </>
              )}
              <input
                className="sr-only"
                aria-label="Upload artwork"
                type="file"
                disabled={a.busy}
                accept="image/png,image/jpeg"
                onChange={(e) => pick(e.target.files?.[0])}
              />
            </label>
            <small>
              PNG or JPEG · {limits.bytes / 1048576} MiB · {limits.side} px per
              side · {limits.pixels / 1000000} MP. White backgrounds are
              included.
            </small>
            {a.busy && (
              <>
                <progress value={progress} max={100} />
                <button onClick={() => ctrl.current?.abort()}>
                  Cancel upload
                </button>
              </>
            )}
          </>
        ) : step === 4 ? (
          <>
            <h2>{name}</h2>
            <img className="review" src={src} alt="Logo" />
            <p>
              {d.width_mm} mm wide · {d.max_colors} colors max · {d.strategy} ·{" "}
              {d.hoop_width} × {d.hoop_height} mm hoop
            </p>
            <p>
              Generation creates an immutable version and requests strict DST
              validation. Physical approval is separate.
            </p>
          </>
        ) : (
          <Config d={d} set={set} section={step} picture={src} />
        )}
        {a.notice}
        <div className="row between">
          {step > 1 && (
            <button disabled={a.busy} onClick={() => next(step - 1)}>
              Back
            </button>
          )}
          <button
            className="primary"
            disabled={a.busy || !!check(d) || !name.trim() || !file}
            onClick={() =>
              a.run(async () => {
                if (step === 1 && !source) {
                  ctrl.current = new AbortController();
                  update(0);
                  if (!pid.current) {
                    pid.current = (
                      await request<P>("projects", { name, workspace_id: w.id })
                    ).id;
                    await a.cache.invalidateQueries({
                      queryKey: ["projects?workspace_id=" + w.id],
                    });
                  }
                  uploaded(
                    await upload(
                      pid.current,
                      file!,
                      ctrl.current.signal,
                      update,
                    ),
                  );
                }
                if (step === 4) await a.submit(pid.current!, source, d, true);
                else next(step + 1);
              })
            }
          >
            {a.busy
              ? "Working…"
              : step === 4
                ? "Generate stitches"
                : "Continue"}{" "}
            <ArrowRight />
          </button>
        </div>
      </div>
    </div>
  );
}
