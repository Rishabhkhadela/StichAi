// Decisions about one version: details, sizes, threads, layers and approval.
// Every value comes from the published review file. Nothing is measured here.
export const CAUSES = {
  engine_limit: ["#e00000", "Large enough, but not solved by Studio"],
  picture_limit: ["#8a2be2", "Too coarse in the picture"],
  thread_limit: ["#ff7a00", "Too small for thread at this size"],
  other_family: ["#0a8f3c", "Another stitch type can sew it"],
  needs_choice: ["#1c5fd1", "Waits for your decision"],
};
export const percent = (v, digits = 1) =>
  v == null ? "\u2014" : (100 * v).toFixed(digits) + "%";

// Facts of one finished version, in the order the comparison table shows them.
export function facts(report) {
  const i = report.interpretation;
  if (!i) return null;
  const a = i.audit,
    same = a.openings_in_picture;
  return [
    ["Size", i.size_mm.map((v) => v.toFixed(1)).join(" \u00d7 ") + " mm"],
    ["State", report.quality],
    [
      "Openings kept",
      same ? same.kept + " of " + same.found : a.openings_kept + " of " + a.openings,
    ],
    ["Details not sewn as drawn", detailCount(i.details)],
    ["Without thread", percent(a.missing_share, 2)],
    ["Other color", percent(a.wrong_color_share, 2)],
    ["Outside the drawing", percent(a.extra_share, 2)],
    ["Stitches", report.stitches.toLocaleString("en")],
    ["Cuts", i.moves.cuts ?? report.diagnostics.trims?.length ?? 0],
    ["Strict DST", report.machine],
  ];
}
function detailCount(details) {
  if (!details) return "\u2014";
  return Object.values(details.counts).reduce((a, b) => a + b, 0);
}
// Saved changes make the difference between the first two modes. The third mode is
// the same reading at a larger size.
export function modeOf(changes) {
  return changes ? "optimized with your changes" : "maximum fidelity";
}
export function fitText(fits) {
  return fits
    .map(
      (f) =>
        f.machine +
        (f.fits
          ? f.turned_90_degrees
            ? ": fits when turned by 90\u00b0"
            : ": fits"
          : ": too large"),
    )
    .join(" \u00b7 ");
}
// The sewing field to select for a design size. Turned designs swap its sides.
export function hoopFor(fits) {
  const f = fits.find((v) => v.fits);
  if (!f) return null;
  const [w, h] = f.field_mm;
  return f.turned_90_degrees ? [h, w] : [w, h];
}

export function mountReview(root, { review, threads, approval, actions }) {
  root.replaceChildren();
  const make = (parent, tag, text = "", cls = "") => {
    const n = document.createElement(tag);
    if (text !== "") n.textContent = text;
    if (cls) n.className = cls;
    parent.append(n);
    return n;
  };
  const press = (parent, text, action) => {
    const b = make(parent, "button", text);
    b.type = "button";
    b.onclick = action;
    return b;
  };
  const group = (title, open = false) => {
    const d = make(root, "details", "", "panel");
    d.open = open;
    make(d, "summary", title);
    return d;
  };
  const chip = (parent, rgb) => {
    const c = make(parent, "canvas");
    c.width = c.height = 14;
    const pen = c.getContext("2d");
    pen.fillStyle = "rgb(" + rgb.join(",") + ")";
    pen.fillRect(0, 0, 14, 14);
    return c;
  };
  const spool = (id) => "T" + (threads.indexOf("color-" + id) + 1);
  // The page numbers threads. Internal color names mean nothing to the owner.
  const named = (text) => text.replace(/\bink-\d+\b/g, spool);

  make(
    root,
    "p",
    "This version: " +
      modeOf(review.changes.length) +
      ", " +
      review.size_mm.map((v) => v.toFixed(1)).join(" \u00d7 ") +
      " mm.",
  );
  // Proposed changes. Each one becomes a version of its own.
  if (review.proposals.length) {
    const box = group(
      "Optimize at this size \u00b7 " +
        review.proposals.length +
        (review.proposals.length === 1 ? " proposal" : " proposals"),
      true,
    );
    make(
      box,
      "p",
      "Each change is visible. Accept only what you want. The current version stays as it is.",
    );
    for (const p of review.proposals) {
      const card = make(box, "div", "", "decision");
      make(card, "b", named(p.title));
      make(card, "p", named(p.reason));
      make(card, "p", "What changes: " + named(p.visible_change) + ".");
      const label = make(card, "label", "", "check");
      const tick = make(label, "input");
      tick.type = "checkbox";
      label.append(" I accept this change to my artwork");
      const go = press(card, "Make a version with this change", () =>
        actions.propose(p),
      );
      go.disabled = true;
      tick.onchange = () => (go.disabled = !tick.checked);
    }
  }

  // Details that cannot be sewn as drawn.
  const rows = review.limits.features,
    details = group("Details that cannot be sewn as drawn \u00b7 " + rows.length);
  if (!rows.length) make(details, "p", "Every visible detail is sewn.");
  else {
    const label = make(details, "label", "", "check");
    const tick = make(label, "input");
    tick.type = "checkbox";
    label.append(" Mark them in the inspection view");
    tick.onchange = () => actions.overlay(tick.checked);
    for (const [cause, [tone, title]] of Object.entries(CAUSES)) {
      const mine = rows.filter((r) => r.cause === cause);
      if (!mine.length) continue;
      const part = make(details, "details");
      const head = make(part, "summary");
      make(head, "i", "\u25cf ", "dot").style.color = tone;
      head.append(title + " \u00b7 " + mine.length);
      for (const r of mine.slice(0, 40)) {
        const item = make(part, "div", "", "limit");
        make(item, "p", r.message + " " + r.advice);
        press(item, "Show", () => {
          tick.checked = true;
          actions.overlay(true);
          actions.show(r);
        });
      }
      if (mine.length > 40)
        make(part, "small", mine.length - 40 + " more are in review.json.");
    }
    make(details, "small", review.limits.limits);
  }

  // Size and hoop.
  const size = group("Enlarge \u00b7 size and hoop");
  make(
    size,
    "p",
    review.size_mm.map((v) => v.toFixed(1)).join(" \u00d7 ") +
      " mm. " +
      fitText(review.fits) +
      ".",
  );
  if (review.larger) {
    const l = review.larger;
    make(
      size,
      "p",
      "At " +
        l.width_mm +
        " \u00d7 " +
        l.height_mm +
        " mm, " +
        l.details_solved +
        " of the " +
        l.details_listed +
        " listed details are large enough for thread. " +
        fitText(l.fits) +
        ".",
    );
    make(
      size,
      "p",
      "Studio reads the picture again for this size and chooses every stitch anew. A larger design does not repair a coarse picture.",
    );
    press(size, "Prepare the larger version", () => actions.enlarge(l));
  } else make(size, "p", "A larger design would not solve a listed detail.");

  // Threads.
  const palette = group("Threads \u00b7 " + review.threads.length);
  for (const t of review.threads) {
    const line = make(palette, "div", "", "limit");
    const p = make(line, "p");
    chip(p, t.rgb);
    p.append(
      " " +
        spool(t.color) +
        " \u00b7 " +
        t.objects +
        " objects \u00b7 " +
        t.area_mm2.toFixed(0) +
        " mm\u00b2",
    );
    if (t.source_rgb) {
      p.append(" \u00b7 picture ");
      chip(p, t.source_rgb);
      p.append(" difference " + t.difference_from_picture);
    }
    if (t.closest && t.closest.difference < 22)
      make(
        line,
        "small",
        "Close to " +
          spool(t.closest.color) +
          " (difference " +
          t.closest.difference +
          "). They stay separate unless you accept a proposed change.",
      );
    if (t.may_hold_two_threads)
      make(
        line,
        "small",
        "The picture may show two close threads here. It was read as one.",
      );
  }

  // Layers.
  const layers = group("Sewing order \u00b7 " + review.order.steps.length + " blocks");
  for (const [n, s] of review.order.steps.entries()) {
    const p = make(layers, "p", n + 1 + ". ");
    const t = review.threads.find((v) => v.color === s.color);
    if (t) chip(p, t.rgb);
    p.append(" " + spool(s.color) + " \u00b7 " + s.objects.length + " objects");
  }
  for (const r of review.order.rules)
    make(
      layers,
      "small",
      spool(r.front) +
        " in front of " +
        spool(r.behind) +
        " \u00b7 " +
        { visible: "seen", inferred: "assumed", user: "your choice" }[r.evidence] +
        " \u00b7 " +
        r.places +
        (r.places === 1 ? " place" : " places"),
      "rule",
    );

  // Approval of exactly these stitches.
  const accept = group("Artwork approval", true);
  if (review.changes.length)
    make(
      accept,
      "p",
      "Changed in this version: " +
        review.changes.map((c) => c.text).join(", ") +
        ".",
    );
  const state = make(accept, "p");
  const button = press(accept, "", () => actions.approve(!approval.approved));
  const paint = (a) => {
    approval = a;
    state.textContent = a.approved
      ? "You approved this artwork on " +
        new Date(a.time * 1000).toLocaleString() +
        "."
      : "Not approved yet. Check the stitches in the playback first.";
    button.textContent = a.approved
      ? "Withdraw the approval"
      : "Approve this artwork";
  };
  paint(approval);
  make(accept, "small", approval.covers);
  return { paint };
}

// Finished versions side by side, each with its own stitch picture.
export function compareVersions(root, versions, open) {
  root.replaceChildren();
  const head = document.createElement("h2");
  head.textContent = "Versions side by side";
  const grid = document.createElement("div");
  grid.className = "versions";
  root.append(head, grid);
  for (const v of versions) {
    const card = document.createElement("figure"),
      im = document.createElement("img"),
      note = document.createElement("figcaption"),
      table = document.createElement("table");
    im.alt = "Stitches of version " + v.id.slice(0, 6);
    im.src = v.url;
    note.textContent =
      v.id.slice(0, 6) + (v.current ? " \u00b7 open" : "") + " \u00b7 " + v.label;
    for (const [name, value] of facts(v.report) || []) {
      const row = table.insertRow();
      row.insertCell().textContent = name;
      row.insertCell().textContent = value;
    }
    card.append(im, note, table);
    if (!v.current) {
      const b = document.createElement("button");
      b.type = "button";
      b.textContent = "Open";
      b.onclick = () => open(v.id);
      card.append(b);
    }
    grid.append(card);
  }
}
