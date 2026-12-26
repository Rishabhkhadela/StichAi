import { Playback } from "./playback.js";
import { mountAreas } from "./areas.js";
import { mount } from "./editor.js";
import {
  CAUSES,
  compareVersions,
  hoopFor,
  modeOf,
  mountReview,
} from "./review.js";
let editor,
  dirty = false,
  historyRows = [],
  generation = 0;
const redo = new Map();
const el = (id) => document.getElementById(id),
  canvas = el("canvas"),
  form = el("form"),
  seek = el("seek");
if (location.hash) {
  sessionStorage.studio = location.hash.slice(1);
  history.replaceState(null, "", location.pathname + location.search);
}
const marked = mountAreas();
let picture = null;
// The picture for marking areas is only loaded when somebody opens that part.
async function showPicture() {
  if (!el("areaBox").open) return;
  const file = el("upload").files[0],
    key = file ? file.name + file.size + file.lastModified : current?.id;
  if (picture?.key === key) return;
  if (picture) URL.revokeObjectURL(picture.url);
  picture = null;
  marked.show(null);
  if (!key) return;
  const blob = file || (await (await api("/" + key + "/source")).blob());
  picture = { key, url: URL.createObjectURL(blob) };
  marked.show(picture.url);
}
const pictureChanged = () => showPicture().catch((e) => say(e.message));
el("areaBox").addEventListener("toggle", pictureChanged);
el("upload").addEventListener("change", () => {
  marked.fill();
  pictureChanged();
});
let current = null,
  sim,
  frame,
  urls = [],
  paletteUrls = [],
  revision = 0,
  signature = "",
  busy = false;
const say = (v) => (el("message").textContent = v);
async function api(path, opts = {}) {
  const res = await fetch("/api/jobs" + path, {
    ...opts,
    headers: {
      ...opts.headers,
      Authorization: "Bearer " + sessionStorage.studio,
    },
  });
  if (!res.ok)
    throw Error(
      res.status === 401
        ? "Open Studio again with the local launcher."
        : (await res.json().catch(() => ({}))).detail ||
            "Request failed " + res.status,
    );
  return res;
}
function add(parent, tag, text) {
  const node = document.createElement(tag);
  node.textContent = text;
  el(parent)?.append(node);
  return node;
}
function button(parent, title, fn) {
  const b = add(parent, "button", title);
  b.type = "button";
  b.onclick = async () => {
    b.disabled = true;
    try {
      await fn();
    } catch (e) {
      say(e.message);
    } finally {
      b.disabled = false;
    }
  };
  return b;
}
function pause() {
  cancelAnimationFrame(frame);
  frame = null;
  el("play").textContent = "Play";
}
function clear() {
  editor?.dispose();
  editor = null;
  dirty = false;
  el("downloads").hidden = false;
  performance.clearResourceTimings();
  el("form").inert = false;

  for (const url of paletteUrls) URL.revokeObjectURL(url);
  paletteUrls = [];
  ++revision;
  el("palettes").replaceChildren();
  el("placeholder").textContent = "Artwork preview";
  pause();
  sim?.dispose();
  sim = null;
  canvas.getContext("2d").clearRect(0, 0, 960, 680);
  for (const id of [
    "actions",
    "images",
    "colors",
    "details",
    "downloads",
    "review",
    "versions",
  ])
    el(id).replaceChildren();
  urls.forEach((u) => URL.revokeObjectURL(u));
  urls = [];
  el("player").hidden = true;
  el("placeholder").hidden = false;
}
function paint(n) {
  if (!sim) return;
  sim.seek(n);
  editor?.draw();
  seek.value = n;
  el("count").textContent = n + " / " + seek.max;
}
seek.oninput = () => {
  pause();
  paint(+seek.value);
};
el("play").onclick = () => {
  if (frame) return pause();
  if (seek.value === seek.max) paint(0);
  el("play").textContent = "Pause";
  const advance = () => {
    if (!sim) return;
    paint(
      Math.min(
        +seek.max,
        +seek.value + Math.max(1, Math.ceil(+seek.max / 600)),
      ),
    );
    if (seek.value !== seek.max) frame = requestAnimationFrame(advance);
    else pause();
  };
  advance();
};
function showConfig(j) {
  const cfg = JSON.parse(j.config);
  for (const f of form.elements)
    if (f.name) f.value = cfg[f.name] ?? f.defaultValue ?? "";
  // Versions from before this choice existed used color regions.
  form.elements.namedItem("interpretation").value =
    cfg.interpretation ?? "regions";
  form.elements.namedItem("artwork").value =
    cfg.artwork == null ? "" : cfg.artwork + 1;
  el("name").value = j.name;
  el("name").readOnly = true;
  el("upload").value = "";
  marked.fill(cfg);
  pictureChanged();
  el("submit").textContent =
    cfg.overrides || cfg.object_revisions
      ? "Reconvert with global settings only"
      : "Convert new version";
}
function lock(value) {
  busy = value;
  for (const id of [
    "new",
    "list",
    "inspector",
    "workbench",
    "form",
    "actions",
    "downloads",
  ])
    el(id).inert = value || (id === "form" && dirty);
}
async function saveEdit(payload) {
  if (busy || (!dirty && !payload.edits)) return;
  lock(true);
  const key = current.id;
  try {
    const row = await (
      await api("/" + key + (payload.edits ? "/objects" : "/edit"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      })
    ).json();
    redo.set(key, row.id);
    await openJob(row, true, true);
    await poll();
  } catch (e) {
    say(e.message);
  } finally {
    lock(false);
  }
}
// Decisions and prepared versions. Each one is a new version of this artwork.
async function derive(kind, body, expected) {
  if (busy) return;
  if (dirty) return say("Save or discard your draft first.");
  lock(true);
  const key = current.id;
  try {
    const row = await (
      await api("/" + key + "/" + kind, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...body, expected }),
      })
    ).json();
    redo.set(key, row.id);
    await openJob(row, true, true);
    await poll();
  } catch (e) {
    say(e.message);
  } finally {
    lock(false);
  }
}
// Fill the form for a larger version. The owner still starts the conversion.
function enlarge(larger) {
  const set = (name, value) => (form.elements.namedItem(name).value = value);
  set("width_mm", larger.width_mm);
  const hoop = hoopFor(larger.fits);
  if (hoop) {
    set("hoop_width", hoop[0]);
    set("hoop_height", hoop[1]);
  }
  form.scrollIntoView({ block: "start" });
  say(
    "Width set to " +
      larger.width_mm +
      " mm" +
      (hoop
        ? " and hoop to " + hoop.join(" × ") + " mm"
        : ". No listed machine field is large enough") +
      ". Check the settings, then convert a new version.",
  );
}
async function compare(rows, seq) {
  const versions = await Promise.all(
    rows.map(async (row) => {
      const [report, picture] = await Promise.all([
        api("/" + row.id + "/validation.json").then((v) => v.json()),
        api("/" + row.id + "/realistic.png").then((v) => v.arrayBuffer()),
      ]);
      const saved = (JSON.parse(row.config).object_revisions || []).length;
      return {
        id: row.id,
        report,
        picture,
        current: row.id === current?.id,
        label: modeOf(saved, JSON.parse(row.config).change?.kind),
      };
    }),
  );
  if (seq !== revision) return;
  for (const v of versions) {
    v.url = URL.createObjectURL(new Blob([v.picture], { type: "image/png" }));
    urls.push(v.url);
  }
  compareVersions(el("versions"), versions, (id) => {
    const row = historyRows.find((r) => r.id === id);
    if (row) openJob(row).catch((e) => say(e.message));
  });
  el("versions").scrollIntoView({ block: "start" });
}
async function openJob(j, select = true, internal = false) {
  if (
    !j ||
    (busy && !internal) ||
    (!internal && dirty && !confirm("Discard unsaved region changes?"))
  )
    return;

  clear();
  const seq = revision;
  current = j;
  if (select) showConfig(j);
  el("heading").textContent = j.name + " · " + j.id.slice(0, 6);
  say(j.status + " · " + j.stage.replaceAll("_", " "));
  const base = "/" + j.id + "/";
  for (const [states, action] of [
    [["queued", "running"], "cancel"],
    [["cancelled", "failed"], "retry"],
  ]) {
    if (states.includes(j.status))
      button("actions", action === "retry" ? "Retry" : "Cancel", async () => {
        const row = await (await api(base + action, { method: "POST" })).json();
        if (current?.id === j.id) await openJob(row);
        signature = "";
        await refresh();
      });
  }
  if (["failed", "done"].includes(j.status)) {
    button("actions", "Compare palettes", async () => {
      const palettes = await (await api(base + "palettes")).json();
      if (seq !== revision) return;
      for (const url of paletteUrls) URL.revokeObjectURL(url);
      paletteUrls = [];
      el("palettes").replaceChildren();
      add(
        "palettes",
        "p",
        "These previews can merge small details or counters. Compare the source before choosing a new color limit.",
      );
      for (const item of palettes) {
        const img = document.createElement("img");
        img.alt = item.max_colors + " color limit";
        img.src = URL.createObjectURL(
          new Blob(
            [Uint8Array.from(atob(item.preview), (c) => c.charCodeAt(0))],
            { type: "image/png" },
          ),
        );
        paletteUrls.push(img.src);
        el("palettes").append(img);
        add(
          "palettes",
          "p",
          item.colors +
            " colors · " +
            item.regions +
            " regions · " +
            item.encoding.index_bytes +
            " index bytes · mean color difference ΔE " +
            item.mean_delta_e.toFixed(1) +
            " · 95th percentile " +
            item.p95_delta_e.toFixed(1) +
            (item.fidelity_gate
              ? " · Inspect details"
              : " · Color loss or complexity needs review"),
        );
        button("palettes", "Set limit to " + item.max_colors, async () => {
          form.elements.namedItem("max_colors").value = item.max_colors;
          say("Color limit changed. Convert a new version to check it.");
        });
      }
    });
  }
  if (!j.result) {
    if (["failed", "cancelled"].includes(j.status)) {
      const info = await (await api(base + "diagnostics")).json();
      if (seq !== revision) return;
      if (info.stopped) {
        say(info.stopped.title);
        add("details", "h3", info.stopped.title);
        add("details", "p", info.stopped.advice);
      }
      if (j.status === "cancelled") return;
      const last = info.events.findLast((e) => e.exception),
        exit = info.events.findLast((e) => e.kind === "exit");
      const stage = info.events.findLast((e) => e.kind === "stage");
      add(
        "details",
        "p",
        "Last stage · " +
          (stage?.stage || "startup") +
          " · Worker exit " +
          (exit?.code ?? "unknown") +
          " · " +
          (last?.exception || j.stage) +
          (info.stopped?.peak_memory_mb
            ? " · Peak memory " + info.stopped.peak_memory_mb + " MB"
            : ""),
      );
      button("actions", "Download diagnostics", () => {
        const a = document.createElement("a");
        a.download = "worker-" + j.id + ".json";
        a.href = URL.createObjectURL(
          new Blob([JSON.stringify(info, null, 2)], {
            type: "application/json",
          }),
        );
        a.click();
        setTimeout(() => URL.revokeObjectURL(a.href), 3000);
      });
      const response = await api(base + "source");
      const data = await response.arrayBuffer();
      if (seq !== revision) return;
      const im = document.createElement("img");
      im.alt = "Source";
      im.src = URL.createObjectURL(
        new Blob([data], {
          type: new Uint8Array(data)[0] === 137 ? "image/png" : "image/jpeg",
        }),
      );
      urls.push(im.src);
      el("images").append(im);
      el("placeholder").textContent = "No stitches were published";
      if (j.stage.toUpperCase().includes("RESOURCE"))
        add(
          "details",
          "p",
          "Too many components or artwork details. Inspect palette alternatives for missing colors or counters before reconverting.",
        );
    }
    return;
  }
  const result = JSON.parse(j.result);
  const get = async (n) => (await api(base + n)).json();
  const [r, s] = await Promise.all([
    get("validation.json"),
    get("simulation_scene.json"),
  ]);
  if (seq !== revision) return;
  say(
    r.quality +
      " · Strict DST " +
      r.machine +
      " · " +
      r.stitches +
      " stitches · " +
      result.seconds.toFixed(2) +
      " s · Digital check only. Verify hoop, threads and sew-out." +
      (r.reason ? " · " + r.reason : ""),
  );
  el("placeholder").hidden = true;
  el("player").hidden = false;
  sim = new Playback(canvas, s, {
    top: true,
    under: true,
    coverage: false,
    mode: "Thread",
    jumps: false,
  });
  seek.max = s.events.length;
  paint(s.events.length);
  el("play").disabled = !s.events.length;
  for (const b of s.blocks) {
    const t = add("colors", "span", b.stitches + " stitches");
    const chip = document.createElement("canvas");
    chip.width = chip.height = 14;
    const c = chip.getContext("2d");
    c.fillStyle = "rgb(" + (b.rgb || [100, 100, 100]).join(",") + ")";
    c.fillRect(0, 0, 14, 14);
    chip.title = c.fillStyle;
    t.prepend(chip);
  }
  for (const name of [
    "design.stai",
    "design.dst",
    "thread_chart.csv",
    "validation.json",
    "editing.json",
  ])
    if (result.files[name])
      button("downloads", name, async () => {
        const a = document.createElement("a");
        a.download = j.id.slice(0, 8) + "-" + name;
        const blob = await (await api(base + name)).blob();
        if (seq !== revision || dirty || busy) return;
        a.href = URL.createObjectURL(blob);
        a.click();
        setTimeout(() => URL.revokeObjectURL(a.href), 3000);
      });
  if (r.interpretation) {
    const a = r.interpretation.audit,
      share = (v) => (100 * (v ?? 0)).toFixed(1) + "%";
    add(
      "details",
      "p",
      "Read as objects and layers · " +
        r.interpretation.size_mm.join(" × ") +
        " mm. Compared with the source: " +
        share(a.missing_share) +
        " missing, " +
        share(a.extra_share) +
        " outside the drawing, " +
        share(a.wrong_color_share) +
        " in another color, " +
        (a.openings_in_picture?.kept ?? a.openings_kept) +
        " of " +
        (a.openings_in_picture?.found ?? a.openings) +
        " open spaces kept.",
    );
    for (const w of r.warnings) add("details", "p", w);
  }
  const d = r.diagnostics;
  add(
    "details",
    "p",
    d.preprocessing +
      " · " +
      d.grid +
      " · " +
      d.adjustments +
      " adjusted points · " +
      (d.trims?.length ?? 0) +
      " cuts",
  );
  if (d.trims?.length) {
    const cuts = add("details", "details", "");
    cuts.appendChild(document.createElement("summary")).textContent =
      "Where the thread is cut";
    for (const t of d.trims)
      cuts.appendChild(document.createElement("p")).textContent =
        t.at.map((v) => v.toFixed(2)).join(", ") + " mm · " + t.reason;
  }
  for (const [i, q] of r.regions.entries()) {
    const a = add("details", "details", "");
    a.open = i === 0;
    const summary = document.createElement("summary");
    summary.textContent =
      "Region " + (i + 1) + " · " + q.strategy + " · " + q.status;
    a.append(summary);
    for (const msg of [
      q.reason,
      (q.features?.holes || 0) + " protected holes",
      ...q.issues.map((x) => x.message),
      ...(q.partition?.cells || []).map(
        (x) =>
          x.id +
          " · " +
          x.candidate +
          " candidate · " +
          x.area.toFixed(2) +
          " mm²",
      ),
      q.coverage != null
        ? "Modeled coverage " +
          (100 * q.coverage).toFixed(2) +
          "% · residual " +
          q.residual.toFixed(3) +
          " mm²"
        : "Coverage unavailable",
    ]) {
      let p = document.createElement("p");
      p.textContent = msg;
      a.append(p);
    }
  }
  const shown = [
    "normalized",
    "processed",
    "segmented",
    "technical",
    "realistic",
  ];
  if (result.files["direction.png"]) shown.push("direction");
  await Promise.all(
    shown.map(async (name) => {
      const f = add("images", "figure", ""),
        im = document.createElement("img");
      im.alt = name;
      f.append(
        im,
        document.createTextNode(
          {
            normalized: "Source",
            direction:
              "direction: the picture on the left, the thread on the right",
          }[name] || name,
        ),
      );
      const b = await (await api(base + name + ".png")).arrayBuffer();
      if (seq !== revision) return;
      im.src = URL.createObjectURL(new Blob([b], { type: "image/png" }));
      urls.push(im.src);
    }),
  );
  if (seq !== revision || !result.files["editing.json"]) return;
  const data = await get("editing.json");
  if (seq !== revision) return;
  const images = Object.fromEntries(
    [...el("images").querySelectorAll("img")].map((i) => [i.alt, i]),
  );
  await Promise.all(Object.values(images).map((i) => i.decode()));
  let parentPreview;
  if (data.parent) {
    try {
      const bytes = await (
        await api("/" + data.parent + "/realistic.png")
      ).arrayBuffer();
      if (seq !== revision) return;
      parentPreview = URL.createObjectURL(
        new Blob([bytes], { type: "image/png" }),
      );
      urls.push(parentPreview);
    } catch {
      if (seq === revision)
        add("details", "p", "Parent comparison unavailable.");
    }
  }
  if (seq !== revision) return;
  const child =
    redo.get(j.id) ??
    historyRows.find(
      (row) => row.status === "done" && JSON.parse(row.config).parent === j.id,
    )?.id;
  editor = mount({
    data,
    job: j,
    report: r,
    sim,
    images,
    parentPreview,
    child,
    save: saveEdit,
    navigate: (id, from) => {
      if (busy) return;
      if (from) redo.set(id, from);
      const next = historyRows.find((row) => row.id === id);
      if (next) openJob(next).catch((e) => say(e.message));
    },
    onDirty: (value) => {
      dirty = value;
      el("downloads").hidden = value;
      el("form").inert = value || busy;
    },
  });
  if (!result.files["review.json"]) return;
  const [review, approval] = await Promise.all([
    get("review.json"),
    get("approval"),
  ]);
  if (seq !== revision) return;
  const mark = (rows, active) =>
    editor.mark(
      rows.map((v) => ({
        at: v.at_mm,
        size: Math.max(...v.size_mm),
        tone: CAUSES[v.cause][0],
        active: v === active,
      })),
    );
  const located = review.limits.features.filter((v) => v.at_mm);
  const panel = mountReview(el("review"), {
    review,
    threads: Object.keys(data.threads),
    approval,
    machines: r.machines || [],
    kind: JSON.parse(j.config).change?.kind,
    actions: {
      propose: (item) =>
        derive(
          "proposals/" + encodeURIComponent(item.key),
          { accepted: true },
          data.native,
        ),
      candidate: (body) => derive("candidates", body, data.native),
      decide: (answers) => derive("places", { answers }, data.native),
      place: (p) => {
        const xs = p.outline.map((q) => q[0]),
          ys = p.outline.map((q) => q[1]);
        editor.mark([
          {
            at: p.at_mm,
            size: Math.max(
              Math.max(...xs) - Math.min(...xs),
              Math.max(...ys) - Math.min(...ys),
            ),
            tone: "#1c5fd1",
            active: true,
          },
        ]);
        editor.center(p.at_mm);
        el("map").scrollIntoView({ block: "nearest" });
      },
      enlarge,
      overlay: (on) => mark(on ? located : []),
      show: (item) => {
        if (!item.at_mm) return;
        mark(located, item);
        editor.center(item.at_mm);
        el("map").scrollIntoView({ block: "nearest" });
      },
      approve: async (approved) => {
        if (busy) return;
        if (dirty) return say("Save or discard your draft first.");
        try {
          const answer = await (
            await api(base + "approval", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ approved, expected: data.native }),
            })
          ).json();
          if (seq === revision) panel.paint(answer);
        } catch (e) {
          say(e.message);
        }
      },
    },
  });
  // Different sizes and saved changes of the same artwork, newest first.
  const family = historyRows
    .filter(
      (row) =>
        row.project === j.project &&
        row.status === "done" &&
        JSON.parse(row.result).files["review.json"],
    )
    .slice(0, 6);
  if (family.length > 1)
    button("actions", "Compare " + family.length + " versions", () =>
      compare(family, seq),
    );
}
let requested = new URLSearchParams(location.search).get("job");
async function refresh() {
  const request = ++generation;
  const rows = await (await api("")).json(),
    key = JSON.stringify(rows.map((j) => [j.id, j.status, j.stage]));
  if (request !== generation || key === signature) return;
  historyRows = rows;
  signature = key;
  el("empty").hidden = !!rows.length;
  el("list").replaceChildren();
  for (const j of rows) {
    const b = button("list", j.name + " · " + j.id.slice(0, 6), () =>
      openJob(j),
    );
    b.append(document.createElement("br"));
    const t = document.createElement("small");
    t.textContent =
      j.status + " · " + new Date(j.created * 1000).toLocaleString();
    b.append(t);
  }
  if (requested) {
    const row = rows.find((j) => j.id === requested);
    requested = null;
    if (row) return openJob(row);
    say("Version not found. Choose one from the project history.");
  }
  const updated = rows.find((j) => j.id === current?.id);
  if (
    updated &&
    (updated.status !== current.status || updated.stage !== current.stage)
  )
    await openJob(updated, false, true);
}
el("new").onclick = () => {
  if (busy || (dirty && !confirm("Discard unsaved region changes?"))) return;
  clear();
  current = null;
  form.reset();
  marked.fill();
  pictureChanged();
  el("name").readOnly = false;
  el("heading").textContent = "New design";
  el("submit").textContent = "Convert logo";
  say("Choose artwork for a new project.");
};
form.onsubmit = async (e) => {
  e.preventDefault();
  if (busy || dirty) return;
  if (
    current &&
    (JSON.parse(current.config).overrides ||
      JSON.parse(current.config).object_revisions) &&
    !confirm(
      "This creates a global version without your region or object edits. They remain in history. Continue?",
    )
  )
    return;
  lock(true);
  el("submit").disabled = true;
  try {
    const j = current;
    let file = el("upload").files[0];
    if (!file && j) file = await (await api("/" + j.id + "/source")).blob();
    if (!file || file.size > 10485760)
      throw Error("Choose a PNG or JPEG up to 10 MiB.");
    const config = {};
    for (const f of form.elements)
      if (f.name)
        config[f.name] =
          f.name === "underlays"
            ? [f.value]
            : f.type === "number" || f.name === "size"
              ? Number(f.value)
              : f.value;
    // The page counts artworks from 1. An empty field means there is only one.
    if (el("form").elements.namedItem("artwork").value === "")
      delete config.artwork;
    else config.artwork -= 1;
    if (marked.open())
      throw Error("Finish the open area first, or take back its corners.");
    Object.assign(config, marked.read());
    const meta = JSON.stringify({
      name: el("name").value,
      config,
      project: j?.project,
    }).replace(
      /[^\x20-\x7e]/g,
      (x) => "\\u" + x.charCodeAt(0).toString(16).padStart(4, "0"),
    );
    const row = await (
      await api("", {
        method: "POST",
        body: file,
        headers: { "X-Design": meta },
      })
    ).json();
    await openJob(row, true, true);
    await poll();
  } catch (e) {
    say(e.message);
  } finally {
    lock(false);
    el("submit").disabled = false;
  }
};
let timer;
async function poll() {
  try {
    await refresh();
  } catch (e) {
    say(e.message);
  }
  clearTimeout(timer);
  timer = setTimeout(
    poll,
    current &&
      !current.result &&
      ["running", "queued", "cancelling"].includes(current.status)
      ? 700
      : 5000,
  );
}
poll();
