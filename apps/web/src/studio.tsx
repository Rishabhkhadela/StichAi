import { useEffect, useLayoutEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useRouter, useSearchParams } from "next/navigation";
import {
  Download,
  PanelLeft,
  PanelRight,
  History,
  ShieldCheck,
  Layers,
  Save,
  Play,
  Check,
  FileDown,
} from "lucide-react";
import { type Scene } from "../../simulator/playback";
import {
  useSpace,
  useAction,
  Modal,
  Back,
  Badge,
  Logo,
  Loading,
  dirty,
  leave,
} from "./ui";
import {
  type S,
  type Job,
  type HistoryRow,
  type P,
  type Design,
  type Version,
  type FileRow,
  type Report,
  type Region,
  pretty,
  terminal,
  canDST,
  retryable,
  date,
  explain,
  check,
  sameReading,
} from "./domain";
import { useImage, useList, read, request, download } from "./api";
import { useGenerate, Config } from "./workspace";
import { Viewport, change, useView, seek } from "./viewer";
import { Objects, type ObjectReport, type Review } from "./objects";

function Exports({
  files,
  j,
  label,
}: {
  files: FileRow[];
  j: Job;
  label: string;
}) {
  const a = useAction(),
    [message, set] = useState("");
  return (
    <>
      <p>
        {label} · DST {pretty(j.machine)} · Physical approval unverified
      </p>
      {!canDST(j) && <button disabled>Design.dst unavailable</button>}
      {a.notice}
      <p role="status">{message}</p>
      {files
        .filter((f) => !f.name.startsWith("experimental-"))
        .map((f) => (
          <button
            className="file"
            key={f.id}
            disabled={a.busy || (f.name === "design.dst" && !canDST(j))}
            onClick={() =>
              a.run(async () => {
                await download(f, j);
                set(f.name + " verified · download started");
              })
            }
          >
            <FileDown />
            <span>
              {f.name}
              <small>
                {(f.size / 1024).toFixed(1)} KB · {pretty(f.validation)}
              </small>
            </span>
            <Download />
          </button>
        ))}
    </>
  );
}
function Tracking({ job: j }: { job: Job }) {
  const events = useQuery({
    queryKey: ["events", j.id, j.updated],
    queryFn: ({ signal }) =>
      read<S["Event"][]>("jobs/" + j.id + "/events", signal),
    gcTime: 0,
  });
  const a = useAction(),
    { w } = useSpace();
  const act = (name: string) =>
    a.run(async () => {
      const updated = await request<Job>(
        "jobs/" + j.id + "/" + name,
        {},
        "POST",
      );
      a.cache.setQueryData(["job", j.id], updated);
      await a.cache.invalidateQueries();
    });
  return (
    <div className="tracking stack">
      <h2>{pretty(j.state)}</h2>
      <div className="row between">
        <span>{pretty(j.stage)}</span>
        {j.progress}%
      </div>
      <progress value={j.progress} max={100} />
      <small>
        Job {j.id} · Attempt {j.number}
      </small>
      {j.error && (
        <p className="warn" role="alert">
          {explain(j.error)}
        </p>
      )}
      {w.role !== "viewer" &&
        (["QUEUED", "RUNNING"].includes(j.state) ? (
          <button disabled={a.busy} onClick={() => act("cancel")}>
            Cancel job
          </button>
        ) : retryable(j) ? (
          <button disabled={a.busy} onClick={() => act("retry")}>
            Retry job
          </button>
        ) : null)}
      {j.state === "CANCEL_REQUESTED" && (
        <p>Waiting for the worker to stop safely…</p>
      )}
      {a.notice}
      <details>
        <summary>Attempt history</summary>
        {events.data?.map((e) => (
          <p key={e.id}>
            {date(e.created)} · {e.number} · {pretty(e.stage)}{" "}
            {e.error && explain(e.error)}
          </p>
        ))}
      </details>
    </div>
  );
}
export function Status({ j }: { j: Job }) {
  return (
    <div className="status" role="status">
      {[
        ["Job", j.state],
        ["Design", j.quality],
        ["DST", j.machine],
      ].map(([t, x]) => (
        <div className="row between" key={t}>
          {t}
          <Badge value={x} />
        </div>
      ))}
      <small>Physical approval · Unverified</small>
    </div>
  );
}
export function GridDetails({
  data,
  source,
  processed,
}: {
  data: NonNullable<Report["diagnostics"]>;
  source?: string;
  processed?: string;
}) {
  return (
    <details>
      <summary>Artwork and machine grid</summary>
      <p>{data.preprocessing}</p>
      {source && processed && (
        <div className="row">
          <img width="46%" alt="Original artwork" src={source} />
          <img width="46%" alt="Processed artwork" src={processed} />
        </div>
      )}
      <p>Strict DST · {data.profile} · 0.1 mm grid</p>
      <p>
        {data.grid} · {data.adjustments} adjusted points
      </p>
      <small>
        Experimental trim conventions are disabled. Physical approval pending.
      </small>
    </details>
  );
}
function Validation({
  j,
  r,
  processed,
  source,
}: {
  j: Job;
  r?: Report;
  processed?: string;
  source?: string;
}) {
  return (
    <div className="stack">
      <Status j={j} />
      {r && (
        <>
          <p>
            {canDST(j)
              ? "Digital checks passed for the published DST, including hoop, stitch length and containment. Test on your machine before use."
              : r.reason
                ? explain(r.reason)
                : "No published DST."}
          </p>
          {r.diagnostics && (
            <GridDetails
              data={r.diagnostics}
              source={source}
              processed={processed}
            />
          )}
          {r.diagnostics?.trims?.map((t, i) => (
            <p key={"trim-" + i}>
              Cut at {t.at.map((x) => x.toFixed(2)).join(", ")} mm · {t.reason}
            </p>
          ))}
          {r.warnings.map((v, i) => (
            <p className="warn" key={i}>
              {typeof v === "string" ? explain(v) : JSON.stringify(v)}
            </p>
          ))}
          {(r.regions as Region[]).map((region, i) => (
            <section key={region.region}>
              <h3>
                Region {i + 1} · {region.strategy}
              </h3>
              <p>
                {region.reason} · {region.status}
              </p>
              {region.features && (
                <small>
                  {region.features.vertices} vertices · {region.features.holes}{" "}
                  holes
                  {region.features.branches
                    ? " · Branches detected. Check narrow junctions."
                    : ""}
                </small>
              )}
              {region.partition?.verified && (
                <details>
                  <summary>
                    {region.partition.cells.length} pieces checked together
                  </summary>
                  {region.partition.cells.map((x) => (
                    <p key={x.id}>
                      {x.id} · {x.candidate} candidate · {x.area.toFixed(2)} mm²
                    </p>
                  ))}
                </details>
              )}
              {region.tip && (
                <p>
                  {region.tip.below_minimum_mm2.toFixed(2)} mm² below minimum
                  width
                </p>
              )}
              {region.coverage != null && (
                <p>
                  Modeled area {(100 * region.coverage).toFixed(2)}% ·{" "}
                  {region.residual?.toFixed(3)} mm² uncovered
                </p>
              )}
              {region.issues.map((issue, k) => (
                <p key={k}>{issue.message}</p>
              ))}
            </section>
          ))}
          <small>
            Missing diagnostic measurements are unavailable. Coverage describes
            geometry only.
          </small>
        </>
      )}
      <Tracking job={j} />
    </div>
  );
}
export function Studio({
  project,
  selected,
}: {
  project: P;
  selected?: HistoryRow;
}) {
  const vs = useList<Version>("projects/" + project.id + "/versions");
  const { jobs } = useSpace();
  const params = useSearchParams();
  const id = selected?.version_id || params.get("v");
  const v = id ? vs.data?.find((v) => v.id === id) : vs.data?.at(-1);
  const job = selected || jobs.find((j) => j.version_id === v?.id);
  if (vs.isLoading) return <Loading />;
  return v ? (
    <Editor
      key={v.id + (job?.id || "")}
      p={project}
      initial={job}
      versions={vs.data!}
      v={v}
    />
  ) : (
    <div className="panel">
      <Back /> Version unavailable.
    </div>
  );
}
function Editor({
  p,
  initial,
  v,
  versions,
}: {
  p: P;
  initial?: HistoryRow;
  v: Version;
  versions: Version[];
}) {
  const { w } = useSpace(),
    a = useGenerate(),
    router = useRouter();
  const [d, set] = useState<Design>(v.config),
    [tab, select] = useState("Design"),
    [modal, show] = useState(""),
    [left, L] = useState(true),
    [right, R] = useState(true);
  const [mobile, panel] = useState("");
  const changed = JSON.stringify(d) !== JSON.stringify(v.config);
  const q = useQuery<Job>({
    queryKey: ["job", initial?.id],
    initialData: initial,
    enabled: !!initial,
    staleTime: 0,
    queryFn: ({ signal }) => read<Job>("jobs/" + initial!.id, signal),
    refetchInterval: (q) =>
      q.state.error || terminal(q.state.data?.state || "")
        ? false
        : Math.min(4500, 700 + q.state.dataUpdateCount * 150),
  });
  const j = q.data,
    done = j?.state === "SUCCEEDED",
    root = "jobs/" + j?.id;
  const files = useList<FileRow>(root + "/artifacts", false, done);
  function path(name: string) {
    const f = files.data?.find((x) => x.name === name);
    return f ? "artifacts/" + f.id + "/download" : undefined;
  }
  const scenePath = path("simulation_scene.json");
  const sceneQ = useQuery({
    queryKey: ["scene", scenePath],
    queryFn: ({ signal }) => read<Scene>(scenePath!, signal),
    enabled: !!scenePath,
    gcTime: 0,
    staleTime: Infinity,
  });
  const s = sceneQ.data;
  const r = useQuery({
    queryKey: [root + "/results"],
    gcTime: 0,
    queryFn: ({ signal }) => read<Report>(root + "/results", signal),
    enabled: done,
  }).data;
  const reviewPath = path("review.json");
  const review = useQuery({
    queryKey: ["review", reviewPath],
    queryFn: ({ signal }) => read<Review>(reviewPath!, signal),
    enabled: !!reviewPath,
    staleTime: Infinity,
  }).data;
  const source = useImage("versions/" + v.id + "/source", j?.number);
  const processed = useImage(path("processed.png"));
  const mode = useView((v) => v.mode);
  const src = useImage(
    path(
      (
        {
          Technical: "technical.png",
          Transparent: "transparent.png",
          Direction: "direction.png",
        } as Record<string, string>
      )[mode] || "realistic.png",
    ),
  );
  const label = "v" + (versions.findIndex((x) => x.id === v.id) + 1);
  useLayoutEffect(() => {
    change({ ...useView.getInitialState(), mode: "Artwork" });
    return () => {
      change({ playing: false });
      dirty.current = false;
    };
  }, []);
  useEffect(() => {
    if (s) {
      change({
        mode: s.events.length ? "Realistic" : "Artwork",
        n: s.events.length,
      });
    }
  }, [s]);
  useEffect(() => {
    dirty.current = changed;
    const warn = (e: BeforeUnloadEvent) => {
      if (dirty.current) e.preventDefault();
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [changed]);
  const edited = !!v.config.object_revisions?.length,
    follows = edited && sameReading(d, v.config);
  function save(generate: boolean) {
    a.run(() =>
      a.submit(
        p.id,
        v.source_id,
        d,
        generate,
        !changed && generate ? v.id : undefined,
        follows ? v.id : undefined,
      ),
    );
  }
  const disabled =
    w.role === "viewer" ||
    a.busy ||
    !!check(d) ||
    Boolean(j && !terminal(j.state));
  return (
    <main className="studio">
      <header className="bar">
        <Back />
        <Logo />
        <b>{p.name}</b>
        <select
          aria-label="Version"
          disabled={a.busy}
          value={v.id}
          onChange={(e) => {
            if (leave())
              router.push("/studio/" + p.id + "?v=" + e.target.value);
          }}
        >
          {versions.map((x, i) => (
            <option key={x.id} value={x.id}>
              v{i + 1}
            </option>
          ))}
        </select>
        <button
          title="Version history"
          disabled={a.busy}
          onClick={() => a.go("/projects/" + p.id)}
        >
          <History />
        </button>
        <span className="grow" />
        {changed && (
          <small>
            Unsaved settings
            {edited && !follows ? " · object edits stay behind" : ""}
          </small>
        )}
        {w.role !== "viewer" && (
          <>
            <button
              title="Save version"
              aria-label="Save version"
              disabled={disabled}
              onClick={() => save(false)}
            >
              <Save />
              <span>Save version</span>
            </button>
            <button
              className="primary"
              disabled={disabled}
              onClick={() => save(true)}
            >
              <Play />
              Generate
            </button>
          </>
        )}
        <button
          className="dark"
          disabled={
            !done || !files.data || !!files.error || !!q.error || changed
          }
          onClick={() => show("Export files")}
        >
          <Download />
          Export
        </button>
      </header>
      {a.notice}
      {(q.error || files.error || sceneQ.error) && (
        <button className="warn" onClick={() => a.cache.invalidateQueries()}>
          Connection interrupted. Retry loading
        </button>
      )}
      <div className="mobileTabs">
        {["Inspect", "", "Settings"].map((x) => (
          <button key={x} aria-pressed={mobile === x} onClick={() => panel(x)}>
            {x || "Preview"}
          </button>
        ))}
      </div>
      <div className={"work " + (mobile || "view")}>
        <aside className={"inspector " + (!left ? "collapsed" : "")}>
          <button title="Toggle inspector" onClick={() => L(!left)}>
            <PanelLeft />
            {left && "Design info"}
          </button>
          {left && (
            <>
              {source && (
                <img src={source} className="source" alt="Source artwork" />
              )}
              <small>
                {v.config.width_mm} mm · {pretty(v.config.strategy)} · {label}
              </small>
              {s && (
                <>
                  <h3>Thread blocks · {s.blocks.length}</h3>
                  {s.blocks.map((b, i) => (
                    <button
                      className="block"
                      key={i}
                      onClick={() => {
                        seek(b.start);
                        panel("");
                      }}
                    >
                      <i
                        style={{
                          background: b.rgb
                            ? "rgb(" + b.rgb.join(",") + ")"
                            : "#aaa",
                        }}
                      />
                      <span>
                        {i + 1} ·{" "}
                        {b.rgb
                          ? "#" +
                            b.rgb
                              .map((n) => n.toString(16).padStart(2, "0"))
                              .join("")
                              .toUpperCase()
                          : "Unknown"}
                        <small>{b.stitches} stitches</small>
                      </span>
                    </button>
                  ))}
                  <h3>
                    <Layers /> Layers
                  </h3>
                  <p>
                    {s.stats.top} top · {s.stats.underlay} underlay
                  </p>
                </>
              )}
              <h3>Regions · {r?.regions.length ?? "—"}</h3>
              {(r?.regions as Region[] | undefined)?.map((x, i) => (
                <details key={x.region}>
                  <summary>
                    {i + 1}. {pretty(x.strategy)} · {x.status}
                  </summary>
                  <small>{x.region}</small>
                  <p>{x.reason}</p>
                  <pre>
                    {JSON.stringify(
                      s?.regions.find((z) => z.region === x.region)?.coverage,
                      null,
                      2,
                    )}
                  </pre>
                </details>
              ))}
              <a href="/help">Limitations & guide</a>
            </>
          )}
        </aside>
        <div className="center">
          {j && !done ? (
            <Tracking job={j} />
          ) : (
            <>
              <Viewport
                src={source}
                d={v.config}
                scene={s}
                url={src}
                direction={!!path("direction.png")}
              />
              {j && (
                <button
                  className={canDST(j) ? "result" : "result caution"}
                  onClick={() => show("Validation")}
                >
                  <ShieldCheck />
                  {pretty(j.quality)} · DST {pretty(j.machine)}{" "}
                  {r?.reason ? " · " + explain(r.reason) : ""}
                </button>
              )}
            </>
          )}
        </div>
        <aside className={"properties " + (!right ? "collapsed" : "")}>
          <div className="row">
            <button title="Toggle settings" onClick={() => R(!right)}>
              <PanelRight />
            </button>
            {right &&
              ["Design", ...(review ? ["Objects"] : []), "Validation"].map(
                (t) => (
                  <button
                    aria-pressed={t === tab}
                    key={t}
                    onClick={() => select(t)}
                  >
                    {t}
                  </button>
                ),
              )}
          </div>
          {right &&
            (tab === "Design" ? (
              <>
                <fieldset disabled={w.role === "viewer"}>
                  <Config d={d} set={set} picture={source} />
                </fieldset>
                {changed && (
                  <button onClick={() => set(v.config)}>Discard changes</button>
                )}
                {j && <Status j={j} />}
              </>
            ) : tab === "Objects" && j && r && review ? (
              <Objects
                j={j}
                v={v}
                versions={versions}
                r={r as ObjectReport}
                review={review}
                files={files.data || []}
              />
            ) : j ? (
              <Validation j={j} r={r} processed={processed} source={source} />
            ) : (
              <p>Generate stitches to run checks.</p>
            ))}
        </aside>
      </div>
      {modal && j && (
        <Modal title={modal} close={() => show("")}>
          {modal === "Validation" ? (
            <Validation j={j} r={r} processed={processed} source={source} />
          ) : (
            <Exports j={j} label={label} files={files.data || []} />
          )}
        </Modal>
      )}
    </main>
  );
}
