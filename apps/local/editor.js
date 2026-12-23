// One version owns one canvas, one selection and one set of listeners.
const $ = (id) => document.getElementById(id);
export const hex = (rgb) =>
  "#" + rgb.map((v) => v.toString(16).padStart(2, "0")).join("");
export function inspectPoint(x, y, scale, ox, oy) {
  return [(x - ox) / scale, (oy - y) / scale];
}
export function regionAt(rows, hidden, contains) {
  return rows.findIndex((r, i) => !hidden.has(i) && contains(r, i));
}
export function guidance(report) {
  const why = (report.reason || "").toLowerCase();
  if (report.machine === "EXPORTED") return "";
  if (why.includes("hoop") || why.includes("margin"))
    return "Reduce the design size or check the selected hoop dimensions.";
  if (report.quality !== "SUPPORTED")
    return "Inspect the red regions and protected holes. For a detached detail smaller than a 0.5 mm stitch, try a larger overall width in a new version. Recheck hoop clearance. Get approval before revising artwork.";
  if (why.includes("grid") || why.includes("quantiz"))
    return "Machine rounding failed. Inspect narrow turns and hole boundaries. Try changing the size or fill angle.";
  if (report.diagnostics?.trims?.length || why.includes("logical trim"))
    return "A required cut cannot be encoded by strict DST. A jump cannot guarantee a cut. Inspect disconnected shapes and color order.";
  return "Review the validation details below before revising this design.";
}
const fields = {
  tatami: [
    "tatami_angle",
    "Direction · 0 to <180°",
    0,
    179.999999,
    ["EDGE_WALK", "TATAMI"],
  ],
  satin: [
    "satin_spacing",
    "Same-rail pitch · 0.3–0.8 mm",
    0.3,
    0.8,
    ["CENTER_WALK", "EDGE_WALK", "ZIGZAG"],
  ],
  running: ["running_length", "Target length · 0.5–4 mm", 0.5, 4, []],
};
export function mount({
  data,
  report,
  job,
  sim,
  images,
  save,
  navigate,
  child,
  parentPreview,
  onDirty,
}) {
  const controller = new AbortController(),
    listen = (n, t, fn) =>
      n.addEventListener(t, fn, { signal: controller.signal }),
    map = $("map"),
    c = map.getContext("2d"),
    T = data.transform,
    m = T.mm_per_pixel,
    [x0, y0, x1, y1] = T.source_bounds_px,
    left = (-(x0 + x1) * m) / 2,
    top = (-(y0 + y1) * m) / 2,
    width = m * T.canvas_width_px,
    height = m * T.canvas_height_px,
    rows = data.regions,
    hidden = new Set(),
    buttons = [],
    cfg = JSON.parse(job.config),
    method = $("method"),
    foundation = $("foundation"),
    amount = $("amount"),
    thread = $("thread");
  let active = Math.max(
      0,
      rows.findIndex((r) => r.region === data.change?.region),
    ),
    hover = -1,
    view = "thread",
    scale,
    ox,
    oy,
    base,
    drag,
    dirty = false,
    assign = false;
  const paths = rows.map((r) => {
    const { type, coordinates } = r.geometry,
      body = new Path2D(),
      holes = new Path2D();
    for (const rings of type === "Polygon" ? [coordinates] : coordinates)
      rings.forEach((ring, i) => {
        for (const path of i ? [body, holes] : [body]) {
          ring.forEach(([x, y], j) =>
            j ? path.lineTo(x, y) : path.moveTo(x, y),
          );
          path.closePath();
        }
      });
    return { body, holes };
  });
  const fit = () => {
    scale = base = 0.9 * Math.min(map.width / width, map.height / height);
    ox = map.width / 2 - (left + width / 2) * scale;
    oy = map.height / 2 - (top + height / 2) * scale;
    draw();
  };
  const zoom = (by, x = map.width / 2, y = map.height / 2) => {
    const next = Math.min(base * 16, Math.max(base * 0.5, scale * by));
    ox = x + ((ox - x) * next) / scale;
    oy = y + ((oy - y) * next) / scale;
    scale = next;
    draw();
  };
  function draw() {
    c.resetTransform();
    c.clearRect(0, 0, map.width, map.height);
    c.setTransform(scale, 0, 0, scale, ox, oy);
    c.save();
    if (hidden.size) {
      const shown = new Path2D();
      paths.forEach((p, i) => {
        if (!hidden.has(i)) shown.addPath(p.body);
      });
      c.clip(shown, "evenodd");
    }
    if (view === "thread") {
      const surface = $("canvas");
      c.drawImage(
        surface,
        -sim.ox / sim.scale,
        -sim.oy / sim.scale,
        surface.width / sim.scale,
        surface.height / sim.scale,
      );
    } else if (view !== "vector")
      c.drawImage(images[view], left, top, width, height);
    c.restore();
    for (const [i, p] of paths.entries()) {
      if (hidden.has(i)) continue;
      const bad = report.regions[i].status !== "supported",
        selected = i === active;
      if (view === "vector") {
        c.fillStyle = hex(data.threads[rows[i].thread]);
        c.fill(p.body, "evenodd");
      }
      if (i === hover || bad) {
        c.fillStyle = bad ? "#ee314844" : "#28dcbc44";
        c.fill(p.body, "evenodd");
      }
      c.lineJoin = "round";
      c.lineWidth = (selected ? 9 : 4) / scale;
      c.strokeStyle = "#ffffffca";
      c.stroke(p.body);
      c.lineWidth = (selected ? 5 : 2) / scale;
      c.strokeStyle = bad
        ? "#d4264c"
        : i === hover
          ? "#00bba1"
          : selected
            ? "#087662"
            : "#23394588";
      c.stroke(p.body);
      c.setLineDash([10 / scale, 6 / scale]);
      c.strokeStyle = "#f8b44b";
      c.lineWidth = 4 / scale;
      c.stroke(p.holes);
      c.setLineDash([]);
    }
    c.resetTransform();
    $("focus").textContent =
      "R" +
      (active + 1) +
      " · " +
      Math.round((100 * scale) / base) +
      "%" +
      (hidden.has(active) ? " · hidden in preview" : "");
  }
  function point(e) {
    const b = map.getBoundingClientRect();
    return [
      ((e.clientX - b.left) * map.width) / b.width,
      ((e.clientY - b.top) * map.height) / b.height,
    ];
  }
  function hit(e) {
    const [x, y] = inspectPoint(...point(e), scale, ox, oy);
    return regionAt(rows, hidden, (_, i) =>
      c.isPointInPath(paths[i].body, x, -y, "evenodd"),
    );
  }
  function highlight(i) {
    if (i === hover) return;
    buttons[hover]?.classList.remove("hover");
    hover = i;
    buttons[i]?.classList.add("hover");
    draw();
  }
  listen(map, "pointerdown", (e) => {
    map.setPointerCapture(e.pointerId);
    drag = { p: point(e), ox, oy, moved: false };
  });
  listen(map, "pointermove", (e) => {
    if (!drag) return highlight(hit(e));
    const [x, y] = point(e),
      dx = x - drag.p[0],
      dy = y - drag.p[1];
    if (Math.hypot(dx, dy) > 4) drag.moved = true;
    if (drag.moved) {
      ox = drag.ox + dx;
      oy = drag.oy + dy;
      draw();
    }
  });
  listen(map, "pointerup", (e) => {
    if (drag && !drag.moved) select(hit(e));
    drag = null;
  });
  listen(map, "pointercancel", () => (drag = null));
  listen(map, "pointerleave", () => highlight(-1));
  listen(map, "wheel", (e) => {
    e.preventDefault();
    zoom(e.deltaY < 0 ? 1.18 : 1 / 1.18, ...point(e));
  });
  listen($("fit"), "click", fit);
  listen($("smaller"), "click", () => zoom(0.8));
  listen($("larger"), "click", () => zoom(1.25));
  function setView(v) {
    view = v;
    for (const b of $("views").children)
      b.setAttribute("aria-pressed", String(b.dataset.view === view));
    draw();
  }
  for (const b of $("views").children)
    listen(b, "click", () => setView(b.dataset.view));
  const text = (node, tag, value) => {
    const n = document.createElement(tag);
    n.textContent = value;
    node.append(n);
    return n;
  };
  for (const [index, id] of Object.keys(data.threads).entries()) {
    for (const [i, r] of rows.entries()) {
      if (r.thread !== id) continue;
      const bar = text($("layers"), "div", "");
      bar.className = "bar";
      const eye = text(bar, "input", "");
      eye.type = "checkbox";
      eye.checked = true;
      eye.setAttribute("aria-label", "Show R" + (i + 1) + " in preview");
      listen(eye, "change", () => {
        if (eye.checked) hidden.delete(i);
        else hidden.add(i);
        draw();
      });
      const b = (buttons[i] = text(
        bar,
        "button",
        "R" + (i + 1) + " · " + report.regions[i].strategy,
      ));
      b.dataset.region = i;
      b.title = r.region;
      b.classList.toggle("warning", report.regions[i].status !== "supported");
      const chip = document.createElement("canvas");
      chip.width = chip.height = 16;
      const ctx = chip.getContext("2d");
      ctx.fillStyle = hex(data.threads[id]);
      ctx.fillRect(0, 0, 16, 16);
      b.prepend(chip);
      text(b, "span", "T" + (index + 1) + " · " + ctx.fillStyle);
      listen(b, "click", () => select(i));
      listen(b, "mouseenter", () => highlight(i));
      listen(b, "mouseleave", () => highlight(-1));
    }
  }
  $("threads").textContent = Object.keys(data.threads).length + " threads";
  $("threadOrder").textContent =
    (data.order.length
      ? "Order  " +
        data.order
          .map((id) => "T" + (Object.keys(data.threads).indexOf(id) + 1))
          .join(" → ")
      : "No validated order") + " · visibility is preview only";
  $("help").textContent = guidance(report);
  function controls() {
    const f = fields[method.value];
    $("parameter").hidden = amount.disabled = !f;
    if (f) {
      $("parameter").firstElementChild.textContent = f[1];
      amount.min = f[2];
      amount.max = f[3];
      amount.value = rows[active].options?.[f[0]] ?? cfg[f[0]];
    }
    foundation.replaceChildren(
      ...["NONE", ...(f?.[4] || [])].map(
        (k) => new Option(k.replaceAll("_", " "), k),
      ),
    );
    const value = rows[active].options?.foundation ?? cfg.underlays[0];
    if ([...foundation.options].some((o) => o.value === value))
      foundation.value = value;
  }
  function mark(value) {
    dirty = value;
    onDirty(value);
    $("apply").disabled = !value;
    $("discard").hidden = !value;
    $("draft").textContent = value
      ? "Unsaved draft. Previews show the saved version. Save or discard before switching regions."
      : "";
  }
  function select(i, reset = false) {
    if (i < 0 || (!reset && dirty)) return;
    active = i;
    const r = rows[i],
      q = report.regions[i];
    buttons.forEach((b, j) => {
      b.classList.toggle("active", i === j);
      b.setAttribute("aria-pressed", String(i === j));
    });
    $("regionName").textContent =
      "R" + (i + 1) + " · " + q.strategy + " / " + q.status;
    $("facts").replaceChildren();
    for (const [k, v] of [
      ["Stitches", r.stitches],
      ["Cuts", r.cuts],
      [
        "Modeled area",
        q.coverage == null ? "—" : (100 * q.coverage).toFixed(1) + "%",
      ],
      ["Holes", q.features.holes],
      ["Underlay", r.foundation.join(", ") || "None"],
      ["Direction", q.strategy === "tatami" ? r.angle + "°" : "Path"],
      [
        "Pitch / target",
        { tatami: "0.4", running: r.length, satin: r.pitch }[q.strategy]
          ? { tatami: 0.4, running: r.length, satin: r.pitch }[q.strategy] +
            " mm"
          : "—",
      ],
      ["Design DST", data.machine],
    ]) {
      const n = text($("facts"), "div", k);
      text(n, "b", v);
    }
    $("decision").textContent = [
      q.reason,
      ...q.issues.map((a) => a.message),
      q.status !== "supported"
        ? "Try automatic selection to reassess the original geometry."
        : "",
    ].join(" ");
    method.value = r.options?.strategy ?? cfg.strategy;
    controls();
    thread.value = hex(data.threads[r.thread]);
    assign = !!r.options?.thread;
    $("relation").textContent =
      "Source " +
      hex(r.source_rgb) +
      " → " +
      thread.value +
      ". Custom RGB stays a separate thread. No manufacturer match.";
    mark(false);
    draw();
  }
  listen(method, "change", controls);
  function labelThread() {
    $("relation").textContent =
      "Source " +
      hex(rows[active].source_rgb) +
      " → " +
      thread.value +
      ". Custom RGB stays a separate thread. No manufacturer match.";
  }
  listen(thread, "input", () => {
    assign = true;
    labelThread();
  });
  listen($("regionForm"), "input", () => mark(true));
  listen($("restoreColor"), "click", () => {
    assign = false;
    thread.value = hex(rows[active].source_rgb);
    labelThread();
    $("draft").textContent = "";
    mark(true);
    $("draft").textContent += " Source color will be restored.";
  });
  listen($("discard"), "click", () => select(active, true));
  listen($("regionForm"), "submit", async (e) => {
    e.preventDefault();
    if (!dirty) return;
    const options = {
      strategy: method.value,
      thread: assign ? thread.value : null,
      foundation: foundation.value,
    };
    if (fields[method.value])
      options[fields[method.value][0]] = amount.valueAsNumber;
    await save({ region: rows[active].region, options, expected: data.native });
  });
  $("undo").disabled = !data.parent;
  $("redo").disabled = !child;
  listen($("undo"), "click", () => navigate(data.parent, job.id));
  listen($("redo"), "click", () => navigate(child));
  $("edition").textContent = data.parent
    ? "Parent " +
      data.parent.slice(0, 6) +
      " → " +
      job.id.slice(0, 6) +
      " · R" +
      (active + 1) +
      " edited"
    : "Original version · " + job.id.slice(0, 6);
  $("comparison").hidden = !parentPreview;
  if (parentPreview) {
    $("prior").src = parentPreview;
    $("now").src = images.realistic.src;
  }
  $("workbench").hidden = $("inspector").hidden = false;
  fit();
  setView(view);
  select(active);
  return {
    draw,
    dispose() {
      controller.abort();
      $("workbench").hidden = $("inspector").hidden = true;
      $("layers").replaceChildren();
      $("prior").removeAttribute("src");
      $("now").removeAttribute("src");
      map.width = map.width;
    },
  };
}
