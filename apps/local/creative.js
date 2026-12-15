import { approved, status } from "./workflow.js";
const el = (id) => document.getElementById(id),
  page = el("page"),
  params = new URLSearchParams(location.search),
  view = params.get("view"),
  p = params.get("id");
if (location.hash) {
  sessionStorage.studio = location.hash.slice(1);
  history.replaceState(null, "", location.pathname + location.search);
}
const escapeText = (v) =>
  String(v ?? "").replace(
    /[&<>"']/g,
    (m) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        m
      ],
  );
const url = (id) => "/?view=gallery&id=" + encodeURIComponent(id);
const api = "/api/creative",
  base = api + "/" + encodeURIComponent(p);
const editor = (j) => "/index.html?job=" + j.id;
async function request(path, body, raw = false) {
  const headers = { authorization: "Bearer " + sessionStorage.studio };
  const opts = { headers };
  if (body !== undefined) {
    opts.method = "POST";
    if (body instanceof File) opts.body = body;
    else {
      headers["content-type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
  }
  const res = await fetch(path, opts);
  if (!res.ok) {
    const d = (await res.json().catch(() => ({}))).detail;
    throw Error(
      typeof d === "string"
        ? d
        : {
            401: "Reopen Studio from the local launcher.",
            422: "Check the required fields and size limits.",
            413: "Choose a PNG or JPEG under 10 MiB.",
            429: "Studio is busy. Wait a moment and retry.",
          }[res.status] ||
            "Unable to open this item. Check Studio and reopen the dashboard.",
    );
  }
  return raw ? res.blob() : res.json();
}
function warn(e) {
  el("alert").textContent = e.message;
  window.scrollTo(0, 0);
}
function action(id, fn) {
  el(id).onclick = async (e) => {
    const b = e.currentTarget;
    b.disabled = true;
    try {
      await fn();
    } catch (e) {
      warn(e);
    } finally {
      b.disabled = false;
    }
  };
}
function title(t) {
  el("title").textContent = t;
  document.querySelectorAll("nav a").forEach((a) => {
    if (a.textContent === t) a.classList.add("active");
  });
}
const modes = [
  "Describe your imagination",
  "Upload a reference",
  "Import existing artwork",
];
function choose() {
  title("Create design");
  page.innerHTML =
    '<h1>Where shall we begin?</h1><p>Choose a starting point. You can explore several versions before approving one.</p><div class="grid">' +
    modes
      .map(
        (m, i) =>
          '<a class="card" href="/?view=ideas&mode=' +
          ["describe", "reference", "direct"][i] +
          '"><span class="tag">0' +
          (i + 1) +
          "</span><h2>" +
          m +
          "</h2><p>" +
          [
            "Capture a new idea and its mood in a brief.",
            "Bring your own sketch or a visual reference.",
            "Use an existing logo or finished design.",
          ][i] +
          "</p>Continue →</a>",
      )
      .join("") +
    "</div>";
}
function brief(provider, presets) {
  title("AI Design Studio");
  const mode = params.get("mode") || "describe",
    describe = mode === "describe";
  page.innerHTML =
    '<label class="tag">01 &nbsp; / &nbsp; CREATIVE BRIEF</label><h1>' +
    modes[["describe", "reference", "direct"].indexOf(mode)] +
    "</h1><p>" +
    (provider
      ? escapeText(provider.status) + " / Model · " + escapeText(provider.model)
      : "Sketch generation is unavailable on this device. Save your idea and add reference artwork in the next step.") +
    '</p><section><form id="brief"><label>Project name<input name="name" maxlength="78" placeholder="Garden study" required></label><label>Your idea<textarea name="description" maxlength="2000" placeholder="A pair of poppies, open leaves and a winding stem for a linen pocket" ' +
    (describe ? "required" : "") +
    '></textarea></label><label>Creative direction<select name="direction"><option value="embroidery">Optimize for embroidery</option><option value="artistic">Artistic freedom</option></select></label><div class="grid"><label>Category<select name="category">' +
    [
      "Floral",
      "Traditional",
      "Bridal",
      "Ornamental",
      "Character",
      "Monogram",
      "Abstract",
      "Border",
      "Logo",
      "Custom",
    ]
      .map((k) => "<option>" + k + "</option>")
      .join("") +
    '</select></label><label>Detail<select name="detail"><option>Balanced</option><option>Bold</option><option>Fine</option></select></label><label>Sketch preset<select name="preset">' +
    presets.map((v) => "<option>" + escapeText(v) + "</option>").join("") +
    '</select></label></div><div class="grid">' +
    [
      ["subject", "Subject"],
      ["outline", "Outline preference"],
      ["composition", "Composition"],
      ["symmetry", "Symmetry"],
      ["background", "Background"],
      ["style", "Visual style"],
      ["colors", "Preferred colors"],
      ["application", "Intended use"],
    ]
      .map(
        ([k, l]) =>
          "<label>" + l + '<input maxlength="150" name="' + k + '"></label>',
      )
      .join("") +
    '</div><div class="grid"><label>Width in mm · optional<input name="width_mm" type="number" min="1" max="300" step="any"></label><label>Height in mm · optional<input name="height_mm" type="number" min="1" max="300" step="any"></label><label>Embroidery constraints<input name="constraints" maxlength="500" placeholder="Keep counters open"></label></div><button class="primary">Save brief & continue →</button></form></section>';
  el("brief").onsubmit = async (e) => {
    e.preventDefault();
    const f = e.currentTarget,
      b = f.querySelector("button"),
      data = Object.fromEntries(new FormData(f));
    b.disabled = true;
    for (const k of ["width_mm", "height_mm"])
      data[k] = Number(data[k]) || null;
    try {
      location.assign(url((await request(api, { mode, ...data })).id));
    } catch (e) {
      warn(e);
      b.disabled = false;
    }
  };
}
function jobsList(rows) {
  return (
    "<section>" +
    (rows
      .map(
        (j) =>
          '<a class="job" href="' +
          editor(j) +
          '"><b>' +
          escapeText(j.name) +
          "</b> &nbsp; · &nbsp; " +
          escapeText(status(j)) +
          " &nbsp; → <br><small>" +
          new Date(j.created * 1000).toLocaleString() +
          " · " +
          j.id.slice(0, 6) +
          "</small></a>",
      )
      .join("") || "<p>No versions here yet.</p>") +
    "</section>"
  );
}
function dashboard({ projects, provider }, jobs) {
  const library = view === "library",
    active = projects.filter((r) => !r.archived),
    exports = jobs.filter((j) => status(j) === "Export validated");
  if (view === "exports") {
    title("Export history");
    page.innerHTML =
      "<h1>Validated exports</h1><p>Open a version to download its machine file and validation report. Physical sew-out pending.</p>" +
      jobsList(exports);
    return;
  }
  if (view === "settings") {
    title("Settings");
    page.innerHTML =
      "<section><h2>Workspace settings</h2><p>Single local workspace · saved on this computer</p><p>Sketch provider · " +
      escapeText(provider?.model || "Unavailable") +
      '</p><p>Model settings are managed at startup. Embroidery settings are saved with each version.</p><label>Dashboard list size<select id="size"><option>3</option><option>6</option><option>12</option></select></label></section>';
    el("size").value = localStorage.recent || 3;
    el("size").onchange = () => (localStorage.recent = el("size").value);
    return;
  }
  title(library ? "My designs" : "Dashboard");
  const count = Number(localStorage.recent || 3);
  page.innerHTML =
    (library
      ? "<h1>Your projects</h1>"
      : el("hero").innerHTML +
        '<div class="grid">' +
        [
          [
            active.reduce((v, r) => v + r.sketches, 0),
            "Saved sketches",
            "library",
          ],
          [
            active.filter((r) => r.action === "approve").length,
            "Approved artwork",
            "library",
          ],
          [
            new Set(jobs.map((j) => j.project)).size,
            "Embroidery projects",
            "editor",
          ],
          [exports.length, "Validated exports", "exports"],
        ]
          .map(
            ([n, t, v]) =>
              '<a class="card" href="' +
              (v === "editor" ? "/index.html" : "/?view=" + v) +
              '"><span class="stat">' +
              n +
              "</span>" +
              t +
              " →</a>",
          )
          .join("") +
        "</div><h2>Continue a project</h2>") +
    '<div class="grid">' +
    ((library ? projects : active.slice(0, count))
      .map(
        (r) =>
          '<section class="card">' +
          (r.archived
            ? '<button id="restore' + r.id + '">Restore</button>'
            : '<a href="' +
              url(r.id) +
              '"><span class="tag">' +
              (r.action === "approve"
                ? "APPROVED"
                : r.sketches
                  ? "IN REVIEW"
                  : "DRAFT") +
              "</span><h3>" +
              escapeText(r.details.name) +
              " →</h3></a>") +
          "<small>" +
          escapeText(r.archived ? r.details.name : r.details.category) +
          " · " +
          r.sketches +
          " saved</small></section>",
      )
      .join("") ||
      '<section>Start your first design with a <a href="/?view=ideas"><b>creative brief →</b></a></section>') +
    "</div>" +
    (!library
      ? '<div class="split"><div><h2>Conversion status</h2>' +
        jobsList(jobs.slice(0, count)) +
        "</div><div><h2>Recent exports</h2>" +
        jobsList(exports.slice(0, count)) +
        "</div></div>"
      : "");
  if (library)
    for (const r of projects.filter((r) => r.archived))
      action("restore" + r.id, async () => {
        await request(api + "/" + r.id + "/manage/restore", {});
        location.reload();
      });
}
async function gallery(provider, jobs) {
  title("My designs");
  const { brief: b, concepts, decisions, generation } = await request(base),
    d = decisions[0],
    gen = generation[0],
    selected =
      concepts.find((r) => r.id === (params.get("art") || d?.concept)) ||
      concepts[0],
    ok = approved(selected, d);
  const art = base + "/art/" + selected?.id,
    related = jobs.filter((j) => j.project === selected?.id);
  const active = ["running", "queued", "cancelling"].includes(gen?.state);
  const ready = provider && ["ready", "unverified"].includes(provider.status);
  const last = gen ? JSON.parse(gen.request) : null;
  const generatePanel = `
    <section class="generation"><div class="bar"><h2>Generate sketches</h2>
    <span class="tag">${escapeText(provider?.status || "offline")}</span></div>
    <p>${provider ? escapeText(provider.model + " / " + (provider.resource || provider.status)) : "No sketch model configured. Import a reference below or connect a provider and restart Studio."}</p>
    ${gen ? `<p role="status">Last request · ${escapeText(gen.state)} ${escapeText(gen.error)} ${gen.state === "failed" ? "Check the connection, image size and GPU resources, then retry. Saved versions remain available." : ""}</p>` : ""}
    ${
      active
        ? '<button id="cancel">Cancel generation</button>'
        : `
    <label>Imagine your design<textarea id="prompt" maxlength="2000">${escapeText(last?.prompt || b.description)}</textarea></label>
    ${provider?.negative ? '<label>Avoid (optional)<input id="negative" maxlength="300"></label>' : ""}
    <div class="grid"><label>Concepts<select id="count">${Array.from({ length: provider?.max_concepts || 4 }, (_, i) => "<option>" + (i + 1) + "</option>").join("")}</select></label>
    ${
      selected
        ? `<label>Reference<select id="reference" ${provider?.reference ? "" : "disabled"}><option value="">Text only</option><option value="${selected.id}">Refine displayed version</option></select></label>
    <label>Change strength<input id="strength" type="range" min="20" max="90" value="55" disabled></label>`
        : ""
    }</div>
    ${selected ? "<p>" + (provider?.reference ? "Image-to-image may change the whole design. Higher strength allows more change." : "Image-to-image refinement unavailable with this provider.") + "</p>" : ""}
    ${provider?.remote ? `<label><input type="checkbox" id="consent"> Send expanded prompt, settings and any selected reference to ${escapeText(provider.destination)} for processing. Confirm that the operator may receive this material.</label>` : ""}
    <button id="generate" class="primary" ${ready ? "" : "disabled"}>${gen ? "Regenerate sketches" : "Generate sketches"}</button>
    ${!ready ? '<button id="retry">Refresh availability</button>' : ""}`
    }
    </section>`;
  page.innerHTML =
    '<span class="tag">02 &nbsp; / &nbsp; SKETCH GALLERY</span><h1>' +
    escapeText(b.name) +
    "</h1><p>" +
    escapeText(b.description) +
    "</p><details><summary>Project details & options</summary><p>" +
    Object.entries(b)
      .filter(([, v]) => v)
      .map(([k, v]) => escapeText(k + " · " + v))
      .join("<br>") +
    '</p><div class="bar"><button id="rename">Rename</button><button id="duplicate">Duplicate</button><button id="archive">Archive</button></div></details>' +
    (b.mode === "describe" ? generatePanel : "") +
    '<section class="handoff"><h2>Bring sketches from a GPU notebook</h2><p>Import a private StitchAI result ZIP from Kaggle or Colab. Studio checks the files and hashes. The notebook supplies model details. Review each image before digitizing.</p><label>Result ZIP (up to 16 MiB)<input id="batch" type="file" accept=".zip,application/zip"></label><button id="importBatch">Import notebook results</button></section>' +
    '<div id="comparison"></div><div class="split"><section id="artwork"></section><section id="review"></section></div><section><h3>' +
    (b.mode === "direct" ? "Import artwork" : "Add a reference or sketch") +
    '</h3><p>Each upload is saved separately. A new version resets approval.</p><label>PNG or JPEG · up to 10 MiB<input id="file" type="file" accept="image/png,image/jpeg"></label><button class="primary" id="save">Save artwork</button></section>' +
    (b.mode === "describe" ? "" : generatePanel);
  if (el("retry")) action("retry", () => location.reload());
  if (el("reference"))
    el("reference").onchange = () => {
      el("strength").disabled = !el("reference").value;
    };
  for (const op of ["rename", "duplicate", "archive"])
    action(op, async () => {
      const name =
        op === "archive"
          ? confirm("Archive this project? You can restore it in My designs.")
          : prompt("Project name", b.name);
      if (!name) return;
      const row = await request(
        base + "/manage/" + op + "?name=" + encodeURIComponent(name),
        {},
      );
      location.assign(op === "archive" ? "/?view=library" : url(row.id));
    });
  action("importBatch", async () => {
    const file = el("batch").files[0];
    if (!file || file.size > 16 * 1024 ** 2)
      throw Error("Choose a StitchAI ZIP up to 16 MiB.");
    const result = await request(base + "/notebook", file);
    location.assign(url(p) + "&art=" + result.ids[0]);
  });
  action("save", async () => {
    const file = el("file").files[0];
    if (!file || file.size > 10485760)
      throw Error("Choose an image under 10 MiB.");
    await request(base + "/art", file);
    location.assign(url(p));
  });
  if (active) {
    action("cancel", async () => {
      await request(base + "/cancel/" + gen.id, {});
      location.reload();
    });
    async function progress() {
      const current = (await request(base)).generation[0];
      if (current?.state !== gen.state) location.assign(url(p));
      else setTimeout(() => progress().catch(warn), 2500);
    }
    setTimeout(() => progress().catch(warn), 2500);
  } else if (ready)
    action("generate", async () => {
      await request(base + "/generate", {
        prompt: el("prompt").value,
        count: Number(el("count").value),
        negative: el("negative")?.value || "",
        reference: el("reference")?.value || null,
        strength: Number(el("strength")?.value || 55) / 100,
        consent: !!el("consent")?.checked,
      });
      location.assign(url(p));
    });
  if (!selected) {
    el("artwork").innerHTML =
      "<h2>Your gallery is ready</h2><p>Save a sketch below to inspect it here.</p>";
    el("review").innerHTML =
      "<h2>Before digitizing</h2><p>Compare versions, choose the artwork and approve it. Studio will check the design before you start conversion.</p>";
    return;
  }
  const metadata = JSON.parse(selected.provenance);
  el("artwork").innerHTML =
    '<div class="bar"><b>' +
    escapeText(metadata.kind) +
    " · " +
    selected.id.slice(0, 6) +
    "</b><small>" +
    new Date(selected.created * 1000).toLocaleString() +
    '</small></div><img class="preview" id="full" alt="Selected artwork"><div class="bar"><button id="zoom">Full size</button><a class="btn" id="download">Download</a></div><button id="restoreVersion">Restore as new version</button><dialog id="zoomed"><div class="bar"><button id="close">Close</button><button id="smaller">Zoom out</button><button id="bigger">Zoom in</button><button id="backdrop">Toggle background</button></div><div id="pan"><img id="large" draggable="false" alt="Original pixels"></div></dialog><h2>Saved versions</h2><p>Choose up to four versions for comparison.</p><button id="compare">Compare versions</button><div class="grid">' +
    concepts
      .map(
        (r, i) =>
          '<div><label><input type="checkbox" name="compare" value="' +
          i +
          '" ' +
          (i < 2 ? "checked" : "") +
          '> Compare</label><a class="card ' +
          (r.id === selected.id ? "selected" : "") +
          '" href="' +
          url(p) +
          "&art=" +
          r.id +
          '"><img class="thumb" id="v' +
          i +
          '" alt="Artwork ' +
          (concepts.length - i) +
          '">Version ' +
          (concepts.length - i) +
          "</a></div>",
      )
      .join("") +
    "</div><details><summary>Source & provenance</summary><p>" +
    escapeText(JSON.stringify(metadata)) +
    "</p><small>SHA-256 · " +
    selected.hash +
    "</small></details>";
  function summary(r) {
    return `<p>${r.pixels.join(" × ")} px · ${r.colors} colors · ${escapeText(r.palette?.join(", "))}<br>
      ${r.regions ?? "Unknown"} regions · ${r.holes ?? "unknown"} counters · ${r.narrow ?? "unknown"} narrow<br>
      Smallest component span ${r.min_component_mm ?? "unknown"} mm · ${r.complexity || "unknown"} complexity
      </p>${r.notes.map((n) => '<p class="notice">' + escapeText(n) + "</p>").join("")}`;
  }
  action("compare", async () => {
    const list = [...document.querySelectorAll("input[name=compare]:checked")];
    if (list.length < 2 || list.length > 4)
      throw Error("Select two to four versions.");
    const box = el("comparison");
    box.innerHTML =
      "<h2>Compare concepts</h2><p>" +
      escapeText(b.description) +
      '</p><p>Preliminary estimates only. Approve one version to continue.</p><div class="grid"></div>';
    box.scrollIntoView();
    for (const item of list) {
      const r = concepts[item.value],
        m = JSON.parse(r.provenance),
        path = base + "/art/" + r.id;
      const data = await request(path + "/assessment");
      const card = document.createElement("section");
      card.innerHTML = `<h3>Version ${concepts.length - Number(item.value)}</h3><img class="preview" alt="Comparison artwork">
      <small>${escapeText([m.kind, m.model, m.revision, m.prompt].filter(Boolean).join(" · "))}</small>
      ${summary(data)}<a class="btn" href="${url(p)}&art=${r.id}">Choose this version</a>`;
      card.querySelector("img").src = URL.createObjectURL(
        await request(path, undefined, true),
      );
      box.lastElementChild.append(card);
    }
  });
  const report = ok ? JSON.parse(d.assessment) : null;
  el("review").innerHTML =
    '<span class="tag">' +
    (ok
      ? "ARTWORK APPROVED"
      : d?.action === "reject" && d.concept === selected.id
        ? "REJECTED"
        : "AWAITING APPROVAL") +
    "</span><h2>" +
    (ok ? "Stitchability check" : "Review this artwork") +
    "</h2>" +
    (ok
      ? "<p>" +
        report.pixels.join(" × ") +
        " px · " +
        report.width_mm +
        " × " +
        report.height_mm +
        " mm · 100 mm hoop</p><p>" +
        escapeText(report.colors) +
        " colors · " +
        (report.transparent ? "transparent" : "opaque") +
        "<br>" +
        (report.regions ?? "Unknown") +
        " connected regions · " +
        (report.holes ?? "unknown") +
        " counters · " +
        (report.narrow ?? "unknown") +
        " narrow</p>" +
        report.notes
          .map((t) => '<p class="notice">' + escapeText(t) + "</p>")
          .join("") +
        '<p>Preliminary check only. Machine eligibility follows conversion.</p><button class="primary" id="convert">Digitize in Studio →</button>'
      : '<p>Approval applies to this exact version. You can inspect the design before starting conversion.</p><button class="primary" id="approve">Approve artwork</button>') +
    ' <button id="reject">Reject</button><div id="insight"></div><h2>Deterministic edits</h2><label>Adjustment<select id="operation"><option value="rotate">Rotate 90° clockwise</option><option value="scale">Scale to 10–100%</option><option value="crop">Crop all edges by 1–40%</option><option value="palette">Reduce to 2–16 colors</option><option value="clean">Remove all near-white pixels</option><option value="threshold">Black and white threshold (0-100)</option><option value="outline">Extract outlines (0-100)</option></select></label><label id="valueLabel" hidden>Amount<input id="value" type="number" value="10"></label><button id="revise">Save new version</button><p>Original artwork stays in the gallery. Review any changed details before approval.</p>' +
    (related.length ? jobsList(related) : "");
  request(art + "/assessment")
    .then((r) => {
      el("insight").innerHTML =
        "<h3>Artwork analysis</h3>" +
        summary(r) +
        "<p>Advisory only. Measurements use a maximum 512 px detail scan.</p>" +
        (r.notes.length && el("prompt")
          ? '<button id="apply">Add suggestions to prompt</button><button id="dismiss">Dismiss</button>'
          : "");
      if (el("apply")) {
        action("apply", () => {
          el("prompt").value = (
            el("prompt").value +
            " " +
            r.notes.join(" ")
          ).slice(0, 2000);
          el("prompt").focus();
        });
        action("dismiss", () => (el("insight").hidden = true));
      }
    })
    .catch(warn);
  for (const name of ok ? ["reject"] : ["approve", "reject"])
    action(name, async () => {
      await request(art + "/decide", { action: name, hash: selected.hash });
      location.reload();
    });
  if (ok)
    action("convert", async () =>
      location.assign(editor(await request(art + "/digitize", {}))),
    );
  el("operation").onchange = () =>
    (el("valueLabel").hidden = ["rotate", "clean"].includes(
      el("operation").value,
    ));
  action("revise", async () => {
    await request(art + "/revise", {
      operation: el("operation").value,
      value: Number(el("value").value),
    });
    location.assign(url(p));
  });
  action("restoreVersion", async () => {
    const item = await request(art + "/restore", {});
    location.assign(url(p) + "&art=" + item.id);
  });
  const pan = el("pan"),
    large = el("large");
  let scale = 1;
  function magnify(factor) {
    scale = Math.max(0.125, Math.min(8, scale * factor));
    large.width = Math.round(large.naturalWidth * scale);
  }
  action("zoom", () => {
    el("zoomed").showModal();
    scale = 1;
    magnify(1);
  });
  action("smaller", () => magnify(0.5));
  action("bigger", () => magnify(2));
  action("backdrop", () => pan.classList.toggle("dark"));
  pan.onpointerdown = (e) => pan.setPointerCapture(e.pointerId);
  pan.onpointermove = (e) => {
    if (pan.hasPointerCapture(e.pointerId))
      pan.scrollBy(-e.movementX, -e.movementY);
  };

  action("close", () => el("zoomed").close());
  const approve = el("approve");
  if (approve) approve.disabled = true;
  const visible = new IntersectionObserver((entries) => {
    for (const entry of entries)
      if (entry.isIntersecting) {
        visible.unobserve(entry.target);
        const index = Number(entry.target.id.slice(1));
        request(base + "/art/" + concepts[index].id, undefined, true)
          .then((blob) => (entry.target.src = URL.createObjectURL(blob)))
          .catch(warn);
      }
  });
  for (const [i, r] of concepts.entries()) {
    if (r.id !== selected.id) {
      visible.observe(el("v" + i));
      continue;
    }
    const blob = await request(base + "/art/" + r.id, undefined, true),
      src = URL.createObjectURL(blob);
    el("v" + i).src = src;
    if (r.id === selected.id) {
      el("full").src = el("large").src = el("download").href = src;
      await el("full").decode();
      if (approve) approve.disabled = false;
      el("download").download =
        r.id + (blob.type === "image/png" ? ".png" : ".jpg");
    }
  }
}
async function init() {
  const data = await request(api);
  if (view === "new") return choose();
  if (view === "ideas") return brief(data.provider, data.presets);
  const jobs = await request("/api/jobs");
  if (view === "gallery") return gallery(data.provider, jobs);
  dashboard(data, jobs);
}
init().catch(warn);
