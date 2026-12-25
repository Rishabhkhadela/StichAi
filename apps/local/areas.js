// Colors and areas of the picture that a person names. The reading obeys them.
const KINDS = { artwork: "Artwork: sew it", cloth: "Cloth: leave it bare" };
const MOST = 64,
  CORNERS = 400,
  SVG = "http://www.w3.org/2000/svg";
const hex = (c) => "#" + c.map((v) => v.toString(16).padStart(2, "0")).join("");
const rgb = (t) => [1, 3, 5].map((i) => parseInt(t.slice(i, i + 2), 16));
const get = (id) => document.getElementById(id);

/** Position of a click in pixels of the picture. */
export function corner(x, y, box, size) {
  const at = (v, from, all, px) =>
    Math.round(Math.min(1, Math.max(0, (v - from) / all)) * px * 10) / 10;
  return [
    at(x, box.left, box.width, size[0]),
    at(y, box.top, box.height, size[1]),
  ];
}

export function mountAreas() {
  const picture = get("areaPicture"),
    layer = get("areaLayer"),
    kind = get("areaKind");
  let areas = [],
    draft = [];
  const size = () => [picture.naturalWidth, picture.naturalHeight];
  function shape(tag, name, values) {
    const node = document.createElementNS(SVG, tag);
    node.setAttribute("class", name);
    for (const [k, v] of Object.entries(values)) node.setAttribute(k, v);
    layer.append(node);
  }
  function draw() {
    const [w, h] = size();
    layer.setAttribute("viewBox", "0 0 " + (w || 1) + " " + (h || 1));
    layer.replaceChildren();
    for (const a of areas)
      shape("polygon", a.kind, { points: a.points.join(" ") });
    if (draft.length) {
      shape("polyline", "draft " + kind.value, { points: draft.join(" ") });
      for (const [cx, cy] of draft)
        shape("circle", "", { cx, cy, r: Math.max(1.5, Math.max(w, h) / 160) });
    }
    get("areaAdd").disabled = draft.length < 3 || areas.length >= MOST;
    get("areaBack").disabled = !draft.length;
    get("areaCount").textContent = areas.length ? " · " + areas.length : "";
    get("areaList").replaceChildren(
      ...areas.map((a, i) => {
        const row = document.createElement("div"),
          remove = document.createElement("button");
        row.className = "bar";
        row.append("Area " + (i + 1) + " · " + KINDS[a.kind], remove);
        remove.type = "button";
        remove.textContent = "Remove";
        remove.setAttribute("aria-label", "Remove area " + (i + 1));
        remove.onclick = () => {
          areas = areas.filter((_, k) => k !== i);
          draw();
        };
        return row;
      }),
    );
  }
  layer.addEventListener("click", (e) => {
    const box = layer.getBoundingClientRect();
    if (!size()[0] || !box.width || !box.height || draft.length >= CORNERS)
      return;
    draft.push(corner(e.clientX, e.clientY, box, size()));
    draw();
  });
  kind.addEventListener("change", draw);
  picture.addEventListener("load", draw);
  get("areaAdd").addEventListener("click", () => {
    areas = [...areas, { kind: kind.value, points: draft }];
    draft = [];
    draw();
  });
  get("areaBack").addEventListener("click", () => {
    draft.pop();
    draw();
  });
  for (const name of ["ground", "around"])
    get(name + "Named").addEventListener("change", (e) => {
      get(name + "Color").disabled = !e.target.checked;
    });
  function fill(cfg) {
    areas = cfg?.areas || [];
    draft = [];
    for (const [name, key] of [
      ["ground", "cloth_rgb"],
      ["around", "surroundings_rgb"],
    ]) {
      const value = cfg?.[key];
      get(name + "Named").checked = !!value;
      get(name + "Color").disabled = !value;
      get(name + "Color").value = hex(value || [255, 255, 255]);
    }
    draw();
  }
  fill();
  return {
    fill,
    show(url) {
      if (url) picture.src = url;
      else picture.removeAttribute("src");
      picture.hidden = !url;
      draft = [];
      draw();
    },
    /** A corner list that nobody closed yet. */
    open: () => draft.length > 0,
    /** Settings that a person really made. Unused ones stay out of the version. */
    read() {
      const out = {};
      if (get("groundNamed").checked)
        out.cloth_rgb = rgb(get("groundColor").value);
      if (get("aroundNamed").checked)
        out.surroundings_rgb = rgb(get("aroundColor").value);
      if (areas.length) out.areas = areas;
      return out;
    },
  };
}
