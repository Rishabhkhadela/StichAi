"""Real-world artwork challenge: many pictures, several sizes, everything measured.

    complex_challenge.py run OUT [--sizes 50,100,150,200] [--ids a,b] [--jobs 3]
                                 [--optimized 100] [--production 100]
    complex_challenge.py one CASE WIDTH_MM OUT [--mode optimized] [--smallest MM2]
                                 [--ground R,G,B] [--around R,G,B] [--answers FILE]
    complex_challenge.py reserved RECORD.json PERMISSION.json MANIFEST.json OUT

`run` accepts only the open development set. `reserved` is the one run of a set that
nobody has looked at. It starts only when nothing changed since RECORD was frozen by
`object_protocol.py`, and when PERMISSION, written by the owner, names this manifest and
this commit. Its sizes and modes are fixed here, and the folder has to be new.

A design whose only open question is a mark below one stitch is also exported with
these marks left out. Such files lie in `marks_left_out` and need the owner's approval.
Files that wait for a person to confirm the reading of pale parts lie in `if_confirmed`.
Where a machine setting cannot carry a movement, a sewing order with more stops of the
same thread is searched. Its files lie in `more_stops` and are an offer as well.
Nothing here is evidence of a physical sew-out.

`--ground` names the color of the picture that is bare cloth, and `--around` the color of
the wall or table beside a photographed cloth. Such a run is reported apart, because a
person decided something that the engine did not see. `--answers` does the same with a
JSON file such as {"place-01": "cloth", "place-02": "artwork"} for the disputed places.
"""

import argparse
import copy
import json
import math
import pickle
import shutil
import subprocess
import sys
import time
import traceback
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

import numpy as np
import object_evaluate
import object_protocol
import opening_review
import psutil
from object_benchmark import export, sha, travel, write
from PIL import Image, ImageDraw
from stitchai_engine import (
    design_modes,
    disputed,
    fidelity,
    imaging,
    machine_visits,
    mark_meaning,
    object_digitizer,
    object_order,
    size_advice,
    size_limits,
    source_direction,
    stai,
)
from stitchai_engine.dst_reader import decode
from stitchai_engine.interpret import (
    InterpretConfig,
    TooManyShapes,
    prepared_picture,
)
from stitchai_engine.object_conversion import convert, decisions, differences
from stitchai_engine.object_graph import apply_edits
from stitchai_engine.source_audit import _lab, _median3, audit, scene
from stitchai_engine.stai import canonical, parse, stored, verify

MANIFEST = Path("datasets/complex_artwork/development.json")
SIZES = (50, 100, 150, 200)
# The product stops a conversion after this time. Longer runs are kept for diagnosis.
LIMIT_S = 180
# Conversion, second run without tiny marks, exports, measures and drawings together.
KILL_S = 900
# Longer side of every drawing. Larger designs get more pixels for the same thread.
VIEW_PX = 1600
VIEW_LARGE_PX = 2400
FIELDS = (
    (100, 100),
    (130, 180),
    (180, 130),
    (200, 200),
    (200, 300),
    (360, 200),
    (200, 360),
    (410, 393),
    (393, 410),
)
FAMILY = {
    "satin": "#1c5fd1",
    "radial_satin": "#1c5fd1",
    "directional_fill": "#0a8f3c",
    "double_running": "#d1263c",
    "single_running": "#ff7a00",
    "running": "#ff7a00",
}


def cases(manifest=MANIFEST):
    return json.loads(Path(manifest).read_text(encoding="utf-8"))["cases"]


# Sets whose one permitted run is over. They count as development since then.
USED = {"6717cd686589fa49388892ab68d697494d07b34e5618c32d471f5d14011872bb"}


def opened(manifest, folder):
    """The development sets are open. Any other needs the record of a permitted run."""
    if Path(manifest).resolve() == MANIFEST.resolve():
        return True
    if object_protocol.digest(Path(manifest).read_bytes()) in USED:
        return True
    begun = folder / "started.json"
    if not begun.is_file():
        return False
    saved = json.loads(begun.read_text(encoding="utf-8"))
    return saved["manifest_sha256"] == object_protocol.digest(
        Path(manifest).read_bytes()
    )


def field(width, height):
    """Smallest sewing field in the list that holds the design with a small margin."""
    for w, h in FIELDS:
        if width + 2 <= w and height + 2 <= h:
            return [w, h]
    return None


def reason_of(error):
    """Kind of failure behind an exception."""
    text = f"{type(error).__name__}: {error}"
    for part, kind in (
        ("more than", "too many separate shapes"),
        ("budget", "resource limit"),
        ("MemoryError", "out of memory"),
        ("allocate", "out of memory"),
        ("large enough", "too small to sew"),
        ("no artwork", "no artwork found"),
    ):
        if part in text:
            return kind
    return "program error"


class Frame:
    """The cropped picture as the common drawing surface of every view."""

    def __init__(self, graph, size):
        x0, y0, x1, y1 = graph.source["crop_px"]
        large = max(graph.width_mm, graph.height_mm) > 125
        self.f = (VIEW_LARGE_PX if large else VIEW_PX) / max(x1 - x0, y1 - y0)
        self.size = (round((x1 - x0) * self.f), round((y1 - y0) * self.f))
        self.mm = graph.metrics["mm_per_source_pixel"]
        cx, cy = graph.metrics["center_source_px"]
        self.dx, self.dy = cx - x0, cy - y0

    def at(self, p):
        return (p[0] / self.mm + self.dx) * self.f, (self.dy - p[1] / self.mm) * self.f

    def sheet(self, ground="#f6f3ec", mode="RGB"):
        im = Image.new(mode, self.size, ground)
        return im, ImageDraw.Draw(im)

    def shape(self, pen, polygon, fill, hole):
        pen.polygon([self.at(p) for p in polygon.exterior.coords], fill=fill)
        for ring in polygon.interiors:
            pen.polygon([self.at(p) for p in ring.coords], fill=hole)

    def legs(self, pen, legs):
        wide = max(1, round(0.4 / self.mm * self.f))
        for a, b, rgb in legs:
            ends = [self.at(a), self.at(b)]
            pen.line(ends, fill=tuple(int(0.78 * v) for v in rgb), width=wide)
            if wide > 2:
                pen.line(ends, fill=tuple(rgb), width=wide - 2)


def planned(doc):
    here = None
    for c in doc["commands"]:
        if c["op"] == "STITCH" and here:
            yield here, c["point"], doc["threads"][c["color"]]
        here = c["point"] or here


def thread_order(doc):
    out = []
    for c in doc["commands"]:
        if c["op"] == "STITCH" and (not out or out[-1] != c["color"]):
            out.append(c["color"])
    return out


def sewn_from_file(data, doc):
    """Stitches read back from the bytes of a DST, with the threads of the chart."""
    order, k, here = thread_order(doc), 0, (0.0, 0.0)
    decoded = decode(data)
    for (op, *_), p in zip(decoded["rows"], decoded["points"][1:], strict=True):
        spot = (p[0] / 10, p[1] / 10)
        if op == "COLOR_CHANGE":
            k += 1
        elif op == "STITCH":
            yield here, spot, doc["threads"][order[min(k, len(order) - 1)]]
        here = spot


def decoded_facts(data, hoop):
    """Checks on the decoded movements alone."""
    d = decode(data)
    p = np.array(d["points"], dtype=float) / 10
    step = np.diff(p, axis=0)
    sew = np.array([op == "STITCH" for op, *_ in d["rows"]])
    size = np.hypot(*step[sew].T) if sew.any() else np.zeros(1)
    move = np.abs(step).max(axis=1)
    wide, high = np.ptp(p[:, 0]), np.ptp(p[:, 1])
    return dict(
        records=len(d["rows"]),
        shortest_stitch_mm=round(float(size.min()), 2),
        longest_stitch_mm=round(float(size.max()), 2),
        largest_record_mm=round(float(move.max()), 2),
        invalid_movements=int((move > 12.1 + 1e-9).sum()),
        extent_mm=[round(float(wide), 1), round(float(high), 1)],
        outside_hoop=bool(wide > hoop[0] or high > hoop[1]),
    )


def decorative_openings(v, listed=False):
    """Enclosed areas of at least 1 mm² that really show the ground color.

    The fixed measure in `source_audit` also counts worn or pale paint. This one asks
    for the ground's own color and for room of 0.8 mm, so that thread can leave it open.
    """
    bare = ~v.ink & ~v.outside
    labels, counts = imaging.components(bare, diagonal=False, limit=400000)
    rim = np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]])
    calm = _median3(v.rgb)
    gap = np.linalg.norm(
        _lab(calm) - _lab(np.broadcast_to(v.paper, v.rgb.shape)), axis=2
    )
    ground = np.kron(gap < 14, np.ones((v.k, v.k), dtype=bool))
    size = labels.ravel()
    like = np.bincount(size, weights=ground.ravel(), minlength=len(counts))
    closed = np.bincount(size, weights=v.sewn.ravel(), minlength=len(counts))
    room = np.zeros(len(counts))
    np.maximum.at(room, size, imaging.distance(bare, limit=40).ravel())
    good = (counts * v.unit**2 >= 1) & (like >= 0.6 * counts) & (room * v.unit >= 0.4)
    good[np.unique(rim)] = good[0] = False
    if listed:
        # The same spots one by one, for `opening_review`.
        ys, xs = np.divmod(np.arange(labels.size), labels.shape[1])
        x = np.bincount(size, weights=xs, minlength=len(counts)) / np.maximum(counts, 1)
        y = np.bincount(size, weights=ys, minlength=len(counts)) / np.maximum(counts, 1)
        rows = []
        for k in np.flatnonzero(good).tolist():
            at = v.place(x[k] + 0.5, y[k] + 0.5)
            rows.append(
                dict(
                    at_mm=[round(float(q), 2) for q in at],
                    area_mm2=round(float(counts[k]) * v.unit**2, 2),
                    room_mm=round(2 * float(room[k]) * v.unit, 2),
                    kept=bool(closed[k] <= 0.5 * counts[k]),
                )
            )
        return rows
    return dict(
        found=int(good.sum()), kept=int((good & (closed <= 0.5 * counts)).sum())
    )


def color_shift(v, graph, limit=20.0, calm=8.0):
    """A stricter look at color than the fixed measure. It has no limit of its own.

    The fixed measure calls a color wrong from a distance of 30 on, so olive sewn in
    gold passes. Here a distance of 20 counts, but only where the picture itself is
    even: a blurred edge or a hairline has no color that a thread could match.
    """
    lab = _lab(_median3(v.rgb)).astype(np.float32)
    even = np.linalg.norm(lab - imaging.gaussian(lab, 1.0), axis=2) < calm
    even &= ~imaging.dilate(~(v.ink | v.outside)[:: v.k, :: v.k], 1.0)
    # One sample in every picture pixel is enough.
    owner = v.owner[v.k // 2 :: v.k, v.k // 2 :: v.k]
    ys, xs = np.nonzero(even & (owner > 0))
    if len(ys) < 50:
        return dict(even_mm2=0.0, share=None)
    tones = np.array([graph.colors[n] for n in v.names], dtype=np.float32)
    gap = lab[ys, xs] - _lab(tones[None])[0][owner[ys, xs] - 1]
    far = np.linalg.norm(gap, axis=1) > limit
    return dict(even_mm2=round(len(ys) * v.mm**2, 1), share=round(float(far.mean()), 5))


def losses(v, graph, doc):
    """Where the missing thread would have been, in square millimeters by cause."""
    plans = {p["object"]["id"]: p for p in doc["plans"]}
    layer = Image.new("L", v.size, 0)
    pen = ImageDraw.Draw(layer)
    names = ["not recognized", "too small to sew", "satin", "rows", "line", "edge"]

    def paint(o, value, grow):
        g = o.polygon.buffer(grow) if o.polygon is not None else None
        for q in getattr(g, "geoms", [g]) if g is not None else ():
            pen.polygon([v.pixel(*p) for p in q.exterior.coords], fill=value)

    rank = []
    for o in graph.objects:
        p = plans.get(o.id)
        if o.kind == "mark":
            rank.append((2, o, 1, 0.5))
        elif p is None or not p["layers"] or p["status"] != "supported":
            used = p["object"]["technique"] if p else "none"
            wanted = used if used in FAMILY else o.intent.technique
            kind = 3 if wanted == "directional_fill" else 2 if "satin" in wanted else 4
            rank.append((1, o, kind, 0.3))
        else:
            rank.append((0, o, 5, 0.3))
    for _, o, value, grow in sorted(rank, key=lambda r: r[0]):
        paint(o, value, grow)
    where = np.asarray(layer)[v.masks["missing"]]
    share = np.bincount(where, minlength=6) * v.unit**2
    return {n: round(float(a), 2) for n, a in zip(names, share, strict=True)}


def extra_at_edges(v):
    """Share of the thread on bare ground that lies within 1.5 pixels of the drawing."""
    extra = v.masks["extra"]
    if not extra.any():
        return 0.0
    near = imaging.distance(~v.ink, limit=8 * v.k) <= 1.5 * v.k + math.ceil(
        0.25 / v.unit
    )
    return round(float(near[extra].mean()), 3)


# The engine names pale parts from this share of the picture on.
PALE = 0.003


def causes(row):
    """Every open problem of one run as (kind, detail), the largest first."""
    out = []
    a = row["fidelity"]
    if a["missing_share"] > 0.02:
        for name, area in sorted(row["missing_mm2"].items(), key=lambda v: -v[1]):
            if area > 0.15 * sum(row["missing_mm2"].values()):
                out.append((KIND[name], f"{area:.0f} mm² without thread"))
    if a["extra_share"] > 0.02:
        text = f"{a['extra_share']:.1%} thread on bare ground"
        if row.get("extra_at_edges", 0) > 0.8 and row["mm_per_pixel"] > 0.25:
            # One picture pixel is wider than the tolerance of the comparison.
            text += f", one picture pixel is {row['mm_per_pixel']:.2f} mm"
            out.append(("insufficient source resolution", text))
        else:
            out.append(("color reading", text + ", mostly lines of low contrast"))
    if (a["wrong_color_share"] or 0) > 0.02:
        out.append(("color separation", f"{a['wrong_color_share']:.1%} wrong color"))
    if row.get("pale_parts_share", 0) >= PALE:
        text = f"{row['pale_parts_share']:.1%} of the picture hardly differs from the"
        out.append(("color too close to the ground", text + " ground and is not sewn"))
    if a["lost_marks"]:
        out.append(("segmentation", f"{a['lost_marks']} marks not recognized"))
    for text, n in Counter(
        i["message"].split(" covers ")[0] if "covers" in i["message"] else i["message"]
        for i in row.pop("open_issues")
        if i["code"] != "source_difference"
    ).most_common(4):
        kind = "satin or fill construction" if text == "thread" else "object detail"
        out.append(
            (kind, f"{n} × {'coverage below target' if text == 'thread' else text}")
        )
    # A design can cover every object and still differ from the picture as a whole.
    for text in row.get("still_open") or (row["reasons"] if not out else ()):
        if "does not match its color" in text:
            out.append(("color separation", text))
        elif "advisory" in text:
            out.append(("excessive density", text))
    files = row.get("files") or {}
    for key, f in files.items():
        if "blocked" in f:
            out.append(("controller limit", f"{key}: {f['blocked']}"))
    return ranked(row, [list(v) for v in out])


def ranked(row, found):
    """Causes with the largest share of the picture first, controller limits last."""
    f = row["fidelity"]
    size = {
        "insufficient source resolution": f["extra_share"],
        "color reading": f["extra_share"],
        "color separation": f["wrong_color_share"] or 0,
        "color too close to the ground": row.get("pale_parts_share", 0),
        "controller limit": -1,
    }
    for kind in KIND.values():
        size[kind] = f["missing_share"]
    return sorted(found, key=lambda v: -size.get(v[0], 0))


KIND = {
    "not recognized": "segmentation",
    "too small to sew": "physically unsewable detail",
    "satin": "satin construction",
    "rows": "fill routing",
    "line": "line routing",
    "edge": "fine detail at edges",
}


def save(im, path):
    im.save(path.with_suffix(".webp"), quality=84, method=4)


def views(raw, cfg, graph, doc, v, files, out):
    """Every layer of the visual review in one common frame."""
    fr = Frame(graph, v.size)
    v.im.resize(fr.size, Image.Resampling.LANCZOS).save(
        out / "original.jpg", quality=88
    )
    ready = prepared_picture(raw, cfg)
    if ready:
        ready = ready.resize(fr.size, Image.Resampling.LANCZOS)
        save(ready, out / "prepared")
    plans = {p["object"]["id"]: p for p in doc["plans"]}
    objects, pen = fr.sheet()
    families, brush = fr.sheet()
    marks, cross = fr.sheet((0, 0, 0, 0), "RGBA")
    rng = np.random.default_rng(1)
    byid = {o.id: o for o in graph.objects}
    for key in graph.order():
        o = byid[key]
        if o.polygon is None:
            continue
        tone = tuple(int(c) for c in rng.integers(50, 225, 3))
        fr.shape(pen, o.polygon, tone, "#f6f3ec")
        p = plans.get(o.id)
        used = p["object"]["technique"] if p and p["layers"] else "none"
        fr.shape(brush, o.polygon, FAMILY.get(used, "#9a9a9a"), "#f6f3ec")
        if used == "none" or p["status"] != "supported":
            x, y = fr.at(o.polygon.representative_point().coords[0])
            r = 6 + 0.5 * math.sqrt(o.polygon.area) / fr.mm * fr.f
            color = "#8a2be2" if o.kind == "mark" else "#e00000"
            cross.ellipse([x - r, y - r, x + r, y + r], outline=color, width=3)
    save(objects, out / "objects")
    save(families, out / "families")
    save(marks, out / "overlay_unsupported")
    plan, pen = fr.sheet()
    fr.legs(pen, planned(doc))
    save(plan, out / "stitches")
    if files:
        data, source = files
        back, pen = fr.sheet()
        fr.legs(pen, sewn_from_file(data, source))
        save(back, out / "decoded")
    for name, tone in (
        ("missing", (224, 0, 140)),
        ("wrong", (255, 122, 0)),
        ("extra", (28, 95, 209)),
    ):
        mask = np.asarray(v.masks[name], dtype=np.uint8) * 230
        alpha = Image.fromarray(mask).resize(fr.size, Image.Resampling.BOX)
        layer = Image.new("RGBA", fr.size, (*tone, 0))
        layer.putalpha(alpha)
        save(layer, out / f"overlay_{name}")


def as_studio(raw, done, mode, hoop):
    """The changed version that the Studio makes of a finished conversion.

    The same offers go through the same functions as there, and nothing is taken back
    afterwards. Returns (offers, titles of those used, graph, document).
    """
    from stitchai_api import editing

    graph, doc = done.graph, done.document
    seen = scene(raw, graph, doc)
    limits = size_limits.analyse(raw, graph, doc, done.audit, seen=seen)
    rows = mark_meaning.classify(None, graph, doc, seen, dots=True)
    offered = design_modes.proposals(graph, limits, seen, doc, rows)
    review = design_modes.review(
        graph, doc, done.audit, limits, offered, seen=seen, hoop=hoop, rows=rows
    )
    review = json.loads(canonical(review))
    offers = [p for p in review["proposals"] if not p.get("separate")]
    offers += review["economies"] if mode == "production" else []
    try:
        titles, groups = getattr(editing, mode)(review, graph)
    except editing.Problem:
        # There is nothing to change.
        return offers, [], graph, doc
    for edits in editing.steps(groups):
        graph = apply_edits(graph, edits)
    return offers, titles, *again(graph, [])


def again_without_marks(graph, doc):
    """Digitize once more with tiny marks left out."""
    return again(graph, [dict(op="accept_omissions")])


def again(graph, edits):
    """The graph with these edits and its stitches. Unchanged objects are reused."""
    plans = {}
    for o, plan in PLANS:
        plans.setdefault(o.id, []).append((o, plan))
    real = object_digitizer.plan_object

    def reuse(o, *, near=None, fabric=None):
        # An edit keeps the name of an object. Its older plan no longer fits it.
        for drawn, plan in plans.get(o.id, ()) if near is fabric is None else ():
            if drawn == o:
                return copy.deepcopy(plan)
        return real(o, near=near, fabric=fabric)

    object_digitizer.plan_object = reuse
    try:
        changed = apply_edits(graph, edits) if edits else graph
        return changed, object_digitizer.digitize(changed)[0]
    finally:
        object_digitizer.plan_object = real


def if_confirmed(raw, graph, doc, hoop, out):
    """What a person would get who agrees with the pale parts as they were read.

    Nothing is confirmed here. The files lie in a folder of their own and wait for that
    decision.
    """
    edits = [dict(op="confirm_ground")]
    if any(o.kind == "mark" for o in graph.active):
        edits.append(dict(op="accept_omissions"))
    changed, other = again(graph, edits)
    problems = differences(audit(raw, changed, other))
    plans = [p for p in other["plans"] if p["object"]["kind"] != "mark"]
    if problems or not all(p["layers"] and _complete(p) for p in plans):
        return dict(eligible=[], still_open=problems)
    folder = out / "if_confirmed"
    folder.mkdir()
    (folder / "design.stai").write_bytes(stored(other))
    files = exported(other, hoop, folder)
    good = [k for k, f in files.items() if "blocked" not in f]
    return dict(
        eligible=good,
        basis="waits for a person to confirm",
        files=files,
        more_stops=more_stops(raw, changed, other, hoop, files, folder),
    )


def exported(doc, hoop, folder):
    """Every file that this document allows, each read back by the decoder."""
    files = export(doc, hoop, folder, folder)
    for k, f in files.items():
        if "blocked" not in f:
            name = folder if k == "strict" else folder / "experimental" / k
            f.update(decoded_facts((name / "design.dst").read_bytes(), hoop))
    return files


# The settings whose longest movement a sewing order with more stops can respect.
SHORTEST_REACH = ("brother-pr1050x-j5", "brother-pr1050x-j8")
# This search takes as long as a conversion. It is only made for the artwork as drawn.
SEARCH_STOPS = True


def more_stops(raw, graph, doc, hoop, files, out):
    """The same stitches in an order with more thread stops, for a blocked setting."""
    found = {}
    if not SEARCH_STOPS:
        return found
    first = {}
    for o, plan in PLANS:
        first.setdefault(o.id, []).append((o, plan))
    first = {
        o.id: copy.deepcopy(next((p for q, p in first.get(o.id, ()) if q == o), None))
        for o in graph.active
    }
    for profile in SHORTEST_REACH:
        if "blocked" not in files.get(profile, {}):
            continue
        far = machine_visits.long_moves(doc, profile)
        if not far:
            continue
        start = time.perf_counter()
        got = machine_visits.visits(graph, doc, profile, first=first)
        row = dict(moves_too_long=len(far), longest_mm=max(m["mm"] for m in far))
        if got:
            edits, changed, other, facts = got
            folder = out / "more_stops" / profile
            folder.mkdir(parents=True)
            (folder / "design.stai").write_bytes(stored(other))
            write(folder / "edits.json", edits)
            row.update(
                facts,
                differences=differences(audit(raw, changed, other)),
                files=exported(other, hoop, folder),
            )
            row["eligible"] = [k for k, f in row["files"].items() if "blocked" not in f]
        row["seconds"] = round(time.perf_counter() - start, 1)
        found[profile] = row
    return found


def details(case, graph, doc, seen, hoop):
    """Facts beside the fixed measures: what is small, disputed, and helped by size."""
    rows = mark_meaning.classify(None, graph, doc, seen, dots=True)
    marks = [r for r in rows if not r["sewn"]]
    places = disputed.regions(seen, graph)
    return dict(
        openings_reviewed=opening_review.reviewed(
            case, decorative_openings(seen, listed=True), graph.width_mm
        ),
        marks_meaning=mark_meaning.counts(marks),
        disputed_places=dict(
            count=sum(p.get("places", 1) for p in places),
            area_mm2=round(sum(p["area_mm2"] for p in places), 1),
            faint_mm2=round(
                sum(p["area_mm2"] for p in places if p["kind"] == "faint"), 1
            ),
        ),
        sizes=size_advice.advise(None, graph, doc, seen=seen, rows=rows, hoop=hoop),
    )


def answered(raw, graph, doc, answers):
    """Edits for the places that a person decided. The others stay open."""
    places = {p["id"]: p for p in disputed.regions(scene(raw, graph, doc), graph)}
    if set(answers) - set(places):
        raise ValueError("an answer names a place that does not exist")
    return [
        dict(
            op="decide_region",
            outline=places[k]["outline"],
            decision=v,
            objects=places[k]["objects"] if v == "cloth" else [],
        )
        for k, v in sorted(answers.items())
    ]


# First plan of every object, before the sequence changes where it is entered.
PLANS = []


def remember():
    """Keep what was already worked out. The second run then only does what differs."""
    real = object_digitizer.plan_object
    search, ways, known = object_order.arrange, object_digitizer._ways, {}

    def arrange(stops, blocks, *, earlier=None, memo=None, **options):
        # The search is a pure function of these values.
        key = sha(pickle.dumps((stops, blocks, options, earlier)))
        if key not in known:
            got = search(stops, blocks, earlier=earlier, memo=memo, **options)
            known[key] = pickle.dumps((got, earlier))
        got, after = pickle.loads(known[key])
        if earlier is not None:
            earlier.update(after)
        return got

    def rejoined(o, plan, fabric):
        key = sha(pickle.dumps((o, plan, fabric)))
        if key not in known:
            known[key] = pickle.dumps(ways(o, plan, fabric))
        return pickle.loads(known[key])

    def keep(o, *, near=None, fabric=None):
        p = real(o, near=near, fabric=fabric)
        if near is fabric is None:
            PLANS.append((o, copy.deepcopy(p)))
        return p

    object_digitizer.plan_object = design_modes.plan_object = keep
    object_order.arrange, object_digitizer._ways = arrange, rejoined


# Mode of a run in which a person named the cloth color.
NAMED = "cloth named"


def one(
    key,
    width,
    out,
    mode="fidelity",
    smallest=None,
    manifest=MANIFEST,
    ground=None,
    around=None,
    answers=None,
):
    global SEARCH_STOPS
    SEARCH_STOPS = mode == "fidelity"
    if not opened(manifest, out.parent):
        raise SystemExit("this set is locked")
    case = next(c for c in cases(manifest) if c["id"] == key)
    raw = Path(case["file"]).read_bytes()
    if sha(raw) != case["sha256"]:
        raise ValueError("the artwork file has changed")
    out.mkdir(parents=True)
    x0, y0, x1, y1 = case["crop"]
    cfg = InterpretConfig(width_mm=width, crop=(x0, y0, x1, y1))
    if smallest:
        cfg = replace(cfg, smallest_area=smallest)
    if ground or around:
        cfg, mode = replace(cfg, ground=ground, around=around), NAMED
    row = dict(
        id=key,
        input_sha256=case["sha256"],
        category=case.get("category"),
        complexity=case.get("class"),
        width_mm=width,
        mode=mode,
        smallest_area_mm2=cfg.smallest_area,
        named_ground=ground,
        named_surroundings=around,
        technical="failed",
        native="none",
        strict_dst="none",
        physical="UNVERIFIED",
    )
    stage = ["reading artwork"]

    def progress(text):
        name = text.split(" object")[0]
        stage[0] = (
            name.split("-")[0] if name.startswith(("sewing", "joining")) else name
        )
        (out / "stage.txt").write_text(stage[0], encoding="utf-8")

    progress(stage[0])
    remember()
    start, busy = time.perf_counter(), time.process_time()

    def memory():
        return round(getattr(psutil.Process().memory_info(), "peak_wset", 0) / 2**20)

    try:
        done = convert(raw, cfg, name=case.get("title") or key, progress=progress)
    except Exception as error:
        row.update(
            stage=stage[0],
            seconds=round(time.perf_counter() - start, 1),
            cpu_seconds=round(time.process_time() - busy, 1),
            peak_memory_mb=memory(),
            error=f"{type(error).__name__}: {error}"[:300],
            causes=[[reason_of(error), str(error)[:200]]],
        )
        if isinstance(error, TooManyShapes):
            row["proposed_smallest_area_mm2"] = error.smallest_area
        (out / "error.txt").write_text(traceback.format_exc(), encoding="utf-8")
        write(out / "row.json", row)
        return row
    if answers:
        # Decided first, as a person would do. The other changes start from there.
        progress("deciding places")
        row["answers"] = answers
        edits = answered(raw, done.graph, done.document, answers)
        graph, doc = again(done.graph, edits)
        found = audit(raw, graph, doc)
        problems = differences(found)
        ready = doc["status"] == "supported" and not problems
        done = replace(
            done,
            graph=graph,
            document=doc,
            audit=found,
            quality="SUPPORTED" if ready else "REVIEW",
            reasons=problems,
        )
    graph, doc, quality = done.graph, done.document, done.quality
    if mode in ("optimized", "production"):
        progress("optimizing")
        hoop = field(graph.width_mm, graph.height_mm)
        offers, used, graph, doc = as_studio(raw, done, mode, hoop)
        found = audit(raw, graph, doc)
        problems = differences(found)
        clean = doc["status"] == "supported" and not problems
        asked = decisions(graph, found)
        quality = "SUPPORTED" if clean and not asked else "REVIEW"
        done = replace(done, reasons=problems)
        row["changes"] = [
            dict(
                title=p["title"],
                reason=p["reason"],
                visible_change=p["visible_change"],
                details=len(p["details"]),
                applied=p["title"] in used,
            )
            for p in offers
        ]
    seconds, used = time.perf_counter() - start, time.process_time() - busy
    problem = native = None
    if not doc["commands"]:
        # Complete plans are worth nothing if no sewing order came out of them.
        problem = "sewing order", "; ".join(doc["reasons"]) or "no stitches"
    else:
        try:
            native = stored(doc)
        except ValueError:
            text = f"document of {len(canonical(doc)) / 2**20:.1f} MB, allowed are "
            problem = "resource limit", text + f"{stai.WHOLE / 2**20:.0f} MB"
    if problem:
        row.update(
            stage="after the conversion",
            seconds=round(seconds, 1),
            cpu_seconds=round(used, 1),
            peak_memory_mb=memory(),
            error=problem[1][:300],
            causes=[[problem[0], problem[1][:200]]],
        )
        write(out / "row.json", row)
        return row
    progress("measuring after the conversion")
    verify(parse(native))
    (out / "design.stai").write_bytes(native)
    write(out / "object_graph.json", graph.to_dict())
    seen = scene(raw, graph, doc)
    found = audit(raw, graph, doc, seen)
    write(out / "source_audit.json", found)
    measures = fidelity.measure(raw, graph, doc)[0]
    hoop = field(graph.width_mm, graph.height_mm)
    sewable = [p for p in doc["plans"] if p["object"]["kind"] != "mark"]
    full = [p for p in sewable if p["layers"] and _complete(p)]
    row.update(
        # A changed version is a second job in the product. Here both run in a row, so
        # that this time says nothing about the limit of one job.
        technical="complete"
        if seconds <= LIMIT_S or mode in ("optimized", "production")
        else "over the time limit",
        seconds=round(seconds, 1),
        cpu_seconds=round(used, 1),
        peak_memory_mb=memory(),
        size_mm=[round(graph.width_mm, 1), round(graph.height_mm, 1)],
        hoop_mm=hoop,
        mm_per_pixel=round(graph.metrics["mm_per_source_pixel"], 4),
        color_reading=graph.metrics["color_reading"],
        prepared=graph.metrics.get("prepared"),
        quality=quality,
        reasons=done.reasons,
        notes=list(graph.notes),
        native_sha256=sha(native),
        threads=len(graph.colors),
        objects=dict(
            Counter(o.kind for o in graph.objects),
            sewable=len(sewable),
            complete=len(full),
            too_small=len(doc["plans"]) - len(sewable),
        ),
        fidelity=measures,
        decorative_openings=decorative_openings(seen),
        color_shift=color_shift(seen, graph),
        **details(key, graph, doc, seen, hoop),
        # Parts that hardly differ from the ground. The fixed measures do not see them.
        # Left out without anybody asking for it. A named color is a decision.
        photo_edge=around is None
        and "around_rgb" in (graph.metrics.get("prepared") or {}),
        pale_parts_share=(graph.metrics.get("prepared") or {}).get(
            "pale_inside_share", 0.0
        ),
        extra_at_edges=extra_at_edges(seen),
        missing_mm2=losses(seen, graph, doc),
        # Measured apart from the fixed limits, which stay as they are.
        semantic=found.get("semantic"),
        direction=source_direction.compare(doc, seen),
        peak_landings=peak_landings(doc),
        travel=travel(doc),
        needed_width_mm=max(
            (o.minimum_design_width_mm or 0 for o in graph.active), default=0
        ),
        open_issues=[i for p in sewable for i in p["issues"]],
    )
    row["native"] = "complete" if len(full) == len(sewable) else "partial"
    ready, folder, drawn = None, out, graph
    if quality == "SUPPORTED":
        ready, row["basis"] = doc, "as drawn"
        if row["pale_parts_share"] >= PALE:
            row["basis"] = "pale parts left as cloth, needs approval"
        if row["photo_edge"]:
            row["basis"] = "photo edge left out, needs approval"
        if mode in ("optimized", "production"):
            # Proposed changes are not approved artwork.
            folder, row["basis"] = out / "proposal", "proposed changes, needs approval"
            folder.mkdir()
    elif any(o.kind == "mark" for o in graph.active):
        changed, other = again_without_marks(graph, doc)
        problems = differences(audit(raw, changed, other))
        if other["status"] == "supported" and not problems:
            folder = out / "marks_left_out"
            folder.mkdir()
            (folder / "design.stai").write_bytes(stored(other))
            ready, drawn = other, changed
            row["basis"] = "small marks left out, needs approval"
            if row["pale_parts_share"] >= PALE:
                row["basis"] = "small marks and pale parts left out, needs approval"
            if row["photo_edge"]:
                row["basis"] = row["basis"].replace(" left", " and photo edge left")
        else:
            row["still_open"] = problems
    if answers and ready:
        row["basis"] = f"{len(answers)} places decided; {row['basis']}"
    if ready is None and hoop:
        row["if_confirmed"] = if_confirmed(raw, graph, doc, hoop, out)
    data = None
    if ready and hoop:
        files = export(ready, hoop, folder, folder)
        names = {"strict": folder / "design.dst"}
        names |= {k: folder / "experimental" / k / "design.dst" for k in files}
        names["strict"] = folder / "design.dst"
        for k, f in files.items():
            if "blocked" not in f:
                data = names[k].read_bytes()
                f.update(decoded_facts(data, hoop))
        row["files"] = files
        row["more_stops"] = more_stops(raw, drawn, ready, hoop, files, folder)
        good = [k for k, f in files.items() if "blocked" not in f]
        row["strict_dst"] = "exported" if "strict" in good else "blocked"
        row["experimental"] = [k for k in good if k != "strict"]
        row["violations"] = sum(
            f["decoded_outside"] + f["invalid_movements"] + f["outside_hoop"]
            for f in files.values()
            if "blocked" not in f
        )
        row["readers_agree"] = all(
            f["interop"] == "matched" for f in files.values() if "blocked" not in f
        )
    row["causes"] = causes(row)
    views(raw, cfg, graph, doc, seen, data and (data, ready), out)
    write(out / "row.json", row)
    return row


def _complete(plan):
    return all(i["code"] == "source_difference" for i in plan["issues"])


def peak_landings(doc):
    counts = Counter(
        tuple(math.floor(v / 0.5) for v in c["point"])
        for c in doc["commands"]
        if c["op"] == "STITCH"
    )
    return max(counts.values(), default=0)


def line(row):
    name = f"{row['id']}-{row['width_mm']:g}"
    if row.get("mode", "fidelity") != "fidelity":
        name += " " + row["mode"]
    if row["technical"] == "failed":
        return f"{name} FAILED {row['seconds']} s {row['causes'][0]}"
    f = row["fidelity"]
    return (
        f"{name} {row['technical']} {row['seconds']} s "
        f"(cpu {row['cpu_seconds']} s) {row['peak_memory_mb']} MB native {row['native']} "
        f"{row['objects']['complete']}/{row['objects']['sewable']} "
        f"missing {f['missing_share']:.1%} extra {f['extra_share']:.1%} "
        f"wrong {f['wrong_color_share'] or 0:.1%} lost {f['lost_marks']} "
        f"openings {row['decorative_openings']} strict {row['strict_dst']} "
        f"{row.get('experimental')} {row.get('basis', '')} | {row['causes'][:3]}"
    )


def attempt(key, width, folder, mode="fidelity", smallest=None, manifest=MANIFEST):
    """One run in a process of its own, so that its time and memory are its own."""
    saved = folder / "row.json"
    if not saved.exists():
        command = [sys.executable, __file__, "one", key, str(width), str(folder)]
        command += ["--mode", mode, "--manifest", str(manifest)]
        command += ["--smallest", str(smallest)] if smallest else []
        start = time.perf_counter()
        problem = None
        try:
            subprocess.run(command, capture_output=True, timeout=KILL_S, check=True)
        except subprocess.TimeoutExpired:
            problem = "time limit", "stopped after the time limit"
        except subprocess.CalledProcessError as error:
            text = (error.stderr or b"").decode("utf-8", "replace")
            problem = "worker failure", text[-600:]
        if problem:
            stage = folder / "stage.txt"
            text = stage.read_text(encoding="utf-8") if stage.exists() else "start"
            row = dict(
                id=key,
                width_mm=width,
                mode=mode,
                technical="failed",
                native="none",
                strict_dst="none",
                stage=text,
                seconds=round(time.perf_counter() - start, 1),
                error=problem[1],
                causes=[[problem[0], text]],
            )
            folder.mkdir(parents=True, exist_ok=True)
            write(saved, row)
    return json.loads(saved.read_text(encoding="utf-8"))


def _finished(folder):
    """The result of a simplified run that went through all of its proposals."""
    saved = folder / "row.json"
    row = json.loads(saved.read_text(encoding="utf-8")) if saved.exists() else {}
    return row if "proposals_tried_mm2" in row else None


def run(out, sizes, ids, jobs, optimized, manifest=MANIFEST, production=()):
    """Every design at every size. A crowded picture is also run as a simplified one."""
    names = [c["id"] for c in cases(manifest) if not ids or c["id"] in ids]
    todo = [(key, w) for w in sizes for key in names]

    def job(item):
        key, width = item
        folder = out / f"{key}-{width:g}"
        rows = [attempt(key, width, folder, manifest=manifest)]
        area = rows[0].get("proposed_smallest_area_mm2")
        if area:
            other, tried = folder.with_name(folder.name + "-simplified"), []
            row = _finished(other)
            if row:
                rows.append(row)
                return rows
            while area and len(tried) < 4:
                # Division of touching shapes can show that more has to go.
                if tried:
                    shutil.rmtree(other)
                tried.append(area)
                row = attempt(key, width, other, "simplified", area, manifest)
                area = row.get("proposed_smallest_area_mm2")
            row["proposals_tried_mm2"] = tried
            write(other / "row.json", row)
            rows.append(row)
        elif width in optimized and rows[0]["technical"] != "failed":
            other = folder.with_name(folder.name + "-optimized")
            rows.append(attempt(key, width, other, "optimized", None, manifest))
        if width in production and rows[0]["technical"] != "failed":
            other = folder.with_name(folder.name + "-production")
            rows.append(attempt(key, width, other, "production", None, manifest))
        return rows

    with ThreadPoolExecutor(jobs) as pool:
        for rows in pool.map(job, todo):
            for row in rows:
                print(line(row), flush=True)


def reserved(record, permission, manifest, out):
    """Run a locked set once. The time is measured first, with nothing else running."""
    basis = object_evaluate.permitted(record, permission, manifest)
    out.mkdir(parents=True)
    write(
        out / "started.json",
        dict(
            basis,
            set="reserved",
            manifest_sha256=object_protocol.digest(Path(manifest).read_bytes()),
            inputs={c["id"]: c["sha256"] for c in cases(manifest)},
            sizes_mm=list(SIZES),
            seconds_per_case=LIMIT_S,
        ),
    )
    run(out, [100], set(), 1, [100], manifest)
    run(out, [w for w in SIZES if w != 100], set(), 2, [], manifest)


def numbers(text):
    return [float(v) for v in text.split(",") if v]


def tone(text):
    return tuple(int(v) for v in text.split(","))


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("command", choices=("run", "one", "reserved"))
    p.add_argument("rest", nargs="+")
    p.add_argument("--sizes", type=numbers, default=list(SIZES))
    p.add_argument("--optimized", type=numbers, default=[], help="sizes in millimeters")
    p.add_argument(
        "--production", type=numbers, default=[], help="sizes in millimeters"
    )
    p.add_argument("--ids", default="")
    p.add_argument("--jobs", type=int, default=3)
    p.add_argument("--mode", default="fidelity")
    p.add_argument("--smallest", type=float)
    p.add_argument("--ground", type=tone, help="color of bare cloth as R,G,B")
    p.add_argument("--around", type=tone, help="color beside the cloth as R,G,B")
    p.add_argument("--answers", type=Path, help="JSON file with decided places")
    p.add_argument("--manifest", default=str(MANIFEST))
    a = p.parse_args()
    if a.command == "one":
        key, width, out = a.rest
        said = json.loads(a.answers.read_text(encoding="utf-8")) if a.answers else None
        more = (a.mode, a.smallest, a.manifest, a.ground, a.around, said)
        print(line(one(key, float(width), Path(out), *more)))
    elif a.command == "reserved":
        record, permission, manifest, out = a.rest
        reserved(record, permission, manifest, Path(out))
    else:
        ids = set(filter(None, a.ids.split(",")))
        run(Path(a.rest[0]), a.sizes, ids, a.jobs, a.optimized, production=a.production)


if __name__ == "__main__":
    main()
