"""Ways to sew one artwork, built and measured alike.

``fidelity``   Maximum Fidelity. Keeps everything the picture shows at the wanted size.
               What cannot be sewn stays listed with the reason.
``optimized``  Professional Embroidery. Keeps the size and proposes small visible
               changes: drawn marks grow to one stitch, narrow openings stay open, rows
               follow a bent shape. Every kind of change is a revision of its own.
``production`` Production Optimized. Goes on from there with fewer threads and fewer
               cuts: threads that look alike share a spool, and loose specks go.
``enlarged``   reads the picture again for a larger size, so that every stitch length,
               row distance and family is chosen anew.

No mode replaces the approved artwork. A proposal is only a suggestion until the owner
accepts it, and a version with open proposals is never called complete.
"""

import copy
import math
from dataclasses import dataclass, field, replace

import numpy as np
from shapely.geometry import Point, Polygon

from . import (
    fidelity,
    imaging,
    linework,
    mark_meaning,
    sewing_time,
    size_limits,
    stitch_direction,
    thread_colors,
)
from .interpret import InterpretConfig, interpret
from .object_conversion import THREAD_COLOR, differences, hold_for_review
from .object_digitizer import color_blocks, digitize, holds, plan_object, region_id
from .object_graph import MOST_EDITS, GraphError, apply_edits
from .sequencing import SequencingConfig
from .source_audit import COLOR_LIMIT, _lab, _typical, scene, solid_tones

MODES = ("fidelity", "optimized", "enlarged")
TITLES = dict(
    fidelity="Maximum Fidelity",
    optimized="Professional Embroidery",
    production="Production Optimized",
    enlarged="Larger size",
)

# Largest sewing fields in millimeters, from the makers' own documents. Cloth and
# clamps may need more room, so an operator still checks the real hoop.
FIELDS = (
    dict(
        machine="Brother PR1050X",
        width_mm=360.0,
        height_mm=200.0,
        source="Brother PR1050X brochure: embroidery area 360 x 200 mm",
    ),
    dict(
        machine="Melco SUMMIT",
        width_mm=410.0,
        height_mm=393.0,
        source="Melco SUMMIT User Manual, PDF page 27: Maximum Sew Field 410mm x 393mm",
    ),
)
# Room between the design and the edge of the sewing field.
EDGE = 3.0
# Two threads closer than this in CIE76 are hard to tell apart when sewn.
CLOSE_THREADS = 22.0
# A merge is offered only when the comparison with the picture will accept it for sure:
# this much below its limit for one thread, and this share of the area far off at most.
SPARE = 3.0
FAR_OFF = 0.01
# So many openings are offered at once, the largest first. Each one is tried beforehand.
MOST_OPENINGS = 40
# Where the quick try fails, so many objects get a complete new plan instead.
FULL_TRIES = 8
# A design with more shapes than this takes long enough. It gets a third of both.
MANY_SHAPES = 1000
# With fewer shapes there is hardly a cut to save.
WORTH_HIDING = 12
# A drawn spot of this many square millimeters inside an opening counts as a mark.
ISLAND = 0.05
# So many shapes can be sewn in one design.
MOST_SHAPES = SequencingConfig().max_paths


@dataclass
class Candidate:
    mode: str
    graph: object
    document: dict
    travel: dict
    measures: dict
    audit: dict
    limits: dict
    differences: list
    proposals: list = field(default_factory=list)
    # Visible changes that nobody has accepted yet. Such a version is not complete.
    waiting: list = field(default_factory=list)

    @property
    def complete(self):
        return self.document["status"] == "supported" and not self.waiting


def fitting(width_mm, height_mm):
    """In which machine fields the complete design fits, turned if necessary."""
    out = []
    for f in FIELDS:
        w, h = f["width_mm"] - 2 * EDGE, f["height_mm"] - 2 * EDGE
        straight = width_mm <= w and height_mm <= h
        turned = height_mm <= w and width_mm <= h
        out.append(
            dict(
                machine=f["machine"],
                field_mm=[f["width_mm"], f["height_mm"]],
                fits=straight or turned,
                turned_90_degrees=turned and not straight,
                source=f["source"],
            )
        )
    return out


# --- proposals -----------------------------------------------------------------


LARGEST_GROWTH = linework.GROWTH


def _marks(graph, meaning=None):
    """Offers for the marks below one stitch: grow the drawn ones, leave out the rest.

    What looks like grain or a fault of the picture is never drawn larger. A mark of
    uncertain meaning is offered like a drawn one, so that a person sees it.
    """
    groups = dict(grow=([], []), specks=([], []), noise=([], []))
    kinds, waiting = {}, 0
    marks = [(o, linework.visible(o)) for o in graph.active if o.kind == "mark"]
    room = MOST_SHAPES - (len(graph.active) - len(marks))
    if room < len(marks):
        # Not all can become a shape. What is surely drawn and larger comes first.
        rows = meaning or {}
        marks.sort(
            key=lambda m: (
                not rows.get(m[0].id, dict(meant=True))["meant"],
                -m[1].area,
                m[0].id,
            )
        )
    for o, shape in marks:
        scale = linework.mark_scale(shape)
        _, _, long, short = linework.bar(shape)
        row = (meaning or {}).get(o.id)
        drawn = row is None or row["meant"] or row["meaning"] == "uncertain"
        key = "specks" if scale > LARGEST_GROWTH else "grow" if drawn else "noise"
        if key == "grow" and len(groups["grow"][0]) >= room:
            waiting += 1
            continue
        edits, notes = groups[key]
        place = len(edits)
        edits.append(dict(op="grow_mark" if key == "grow" else "exclude", object=o.id))
        note = dict(
            object=o.id,
            at_mm=[round(shape.centroid.x, 2), round(shape.centroid.y, 2)],
            from_mm=[round(long, 2), round(short, 2)],
            to_mm=[round(long * scale, 2), round(short * scale, 2)],
            edits=[place],
        )
        if row:
            note.update(meaning=row["meaning_text"], why=row["why"])
            kinds.setdefault(key, []).append(row["meaning_text"])
        notes.append(note)

    def seen_as(key):
        names = sorted(set(kinds.get(key, ())))
        if not names:
            return ""
        parts = [f"{kinds[key].count(n)} {n}" for n in names]
        return " Read as: " + ", ".join(parts) + "."

    out = []
    edits, notes = groups["grow"]
    if edits:
        most = max(n["to_mm"][0] / n["from_mm"][0] for n in notes)
        out.append(
            dict(
                key="grow_marks",
                title=f"Enlarge {len(edits)} very small marks to one stitch",
                reason=(
                    "They are smaller than one stitch. The largest change is "
                    f"{most:.1f} times. Without this they stay out."
                    + (
                        f" {waiting} more stay out, because one design holds"
                        f" {MOST_SHAPES:,} shapes."
                        if waiting
                        else ""
                    )
                    + seen_as("grow")
                ),
                visible_change=(
                    "each mark becomes a short line, up to "
                    f"{most:.1f} times as long as drawn"
                ),
                edits=edits,
                details=notes,
            )
        )
    edits, notes = groups["specks"]
    if edits:
        out.append(
            dict(
                key="leave_out_specks",
                separate=True,
                title=f"Leave out {len(edits)} specks",
                reason=(
                    f"They would have to grow more than {LARGEST_GROWTH:g} times to "
                    "hold one stitch. That would be a new detail, not the drawn one."
                    + seen_as("specks")
                ),
                visible_change="these specks are not sewn",
                edits=edits,
                details=notes,
            )
        )
    edits, notes = groups["noise"]
    if edits:
        out.append(
            dict(
                key="leave_out_noise",
                separate=True,
                title=f"Leave out {len(edits)} marks that look like grain or blur",
                reason=(
                    "They hardly stand out from the material, or the picture shows them"
                    " with a few pixels between two colors." + seen_as("noise")
                ),
                visible_change="these marks are not sewn",
                edits=edits,
                details=notes,
            )
        )
    return out


def _directions(graph, plans=None):
    """Bent fills whose rows can follow the shape. Measured on real stitches."""
    edits, notes = [], []
    for o in graph.active:
        if o.intent.guide or o.kind == "mark":
            continue
        row = stitch_direction.compare(o, (plans or {}).get(o.id))
        if row["better"] != "curved":
            continue
        spot = o.polygon.representative_point()
        notes.append(
            dict(
                object=o.id,
                at_mm=[round(spot.x, 2), round(spot.y, 2)],
                why=row["why"],
                straight=row["straight"],
                curved=row["curved"],
                edits=[len(edits)],
            )
        )
        edits.append(dict(op="set_guide", object=o.id, points=row["guide"]))
    if not edits:
        return None
    return dict(
        key="follow_shape",
        title=f"Let the rows follow {len(edits)} bent shapes",
        reason=(
            "Straight rows cut across these shapes. Rows along the shape show its "
            "course, with the same density and safe stitch lengths."
        ),
        visible_change="the thread of these shapes runs in a curve",
        edits=edits,
        details=notes,
    )


def _openings(graph, limits, seen, plans=None, floor=0.35):
    """Openings that can stay open when the stitches around them step back a little.

    With the plans of the present version, an opening is offered only when every object
    around it can still be sewn completely.
    """
    edits, notes = [], []
    objects = {o.id: o for o in graph.active}
    rows = [
        r
        for r in limits["features"]
        if r["feature"] == "opening" and r["objects"] and r["local_width_mm"] >= floor
    ]
    rows.sort(key=lambda r: (-r["size_mm"][0] * r["size_mm"][1], r["at_mm"]))
    most = MOST_OPENINGS // (3 if len(objects) > MANY_SHAPES else 1)
    looked = 0
    for row in rows:
        if len(notes) == most:
            break
        looked += 1
        width = row["local_width_mm"]
        outline = _outline(seen, row["at_mm"])
        if outline is None:
            continue
        # Rows end half a thread past their needles. Leave a visible gap besides.
        grow = max(0.0, (size_limits.GAP + linework.THREAD - width) / 2) + 0.05
        hole = outline.buffer(grow, quad_segs=4).simplify(0.03)
        if hole.geom_type != "Polygon" or hole.area > 11.5:
            continue
        ring = [[round(x, 3), round(y, 3)] for x, y in hole.exterior.coords[:-1]]
        touched = []
        for key, o in objects.items():
            if o.polygon is None or o.kind in ("lattice", "line_drawing"):
                continue
            if o.polygon.intersection(hole).area > 0.01:
                touched.append(dict(op="widen_opening", object=key, outline=ring))
        if touched:
            place = len(edits)
            edits += touched
            notes.append(
                dict(
                    at_mm=row["at_mm"],
                    objects=[e["object"] for e in touched],
                    from_mm=round(width, 2),
                    to_mm=round(width + 2 * grow, 2),
                    # Its own edits, so that one opening can be accepted alone.
                    edits=list(range(place, len(edits))),
                )
            )
    found = dict(edits=edits, details=notes)
    if plans:
        found = _sewable(graph, found, plans)
    notes = found["details"]
    if not notes:
        return None
    more = len(rows) - looked
    return dict(
        found,
        key="widen_openings",
        title=f"Keep {len(notes)} narrow openings visible",
        reason=(
            "Thread would close them. The stitches beside each one step back by up to "
            f"{max(n['to_mm'] - n['from_mm'] for n in notes) / 2:.2f} mm."
            + (f" {more} smaller ones are only listed." if more else "")
        ),
        visible_change="these openings look slightly wider than drawn",
    )


def _sewable(graph, proposal, plans):
    """The openings whose objects can all be sewn completely afterwards.

    Where an object cannot, the smaller half of its openings goes first.
    """
    good = {k for k, p in plans.items() if p["status"] == "supported"}
    tried, full = {}, FULL_TRIES // (3 if len(graph.active) > MANY_SHAPES else 1)
    while proposal["edits"]:
        trial, kept = _trial(graph, proposal)
        whole = set(kept)
        lost = {
            n
            for n, d in enumerate(proposal["details"])
            if not whole.issuperset(d["edits"])
        }
        at = {}
        for n, d in enumerate(proposal["details"]):
            for k in d["edits"]:
                at.setdefault(proposal["edits"][k]["object"], []).append(n)
        for o in () if lost else trial.active:
            if o.id not in at or o.id not in good:
                continue
            if tried.get(o.id, (None,))[0] != o:
                fits = holds(o, plans[o.id])
                if not fits and full:
                    full -= 1
                    fits = _complete(plan_object(o, fabric=graph.metrics.get("fabric")))
                tried[o.id] = o, fits
            if not tried[o.id][1]:
                lost.update(at[o.id][len(at[o.id]) // 2 :])
        if not lost:
            break
        gone = {k for n in lost for k in proposal["details"][n]["edits"]}
        proposal = _part(
            proposal, [k for k in range(len(proposal["edits"])) if k not in gone]
        )
    return proposal


def _complete(plan):
    return bool(plan["layers"]) and all(
        i["code"] == "source_difference" for i in plan["issues"]
    )


def _outline(seen, at):
    """Outline in millimeters of the bare spot of the picture around a point.

    None where something drawn lies inside it. That would lose its thread.
    """
    bare = ~seen.ink & ~seen.outside
    px, py = seen.pixel(*at)
    x, y = int(px), int(py)
    h, w = bare.shape
    if not (0 <= y < h and 0 <= x < w) or not bare[y, x]:
        return None
    r = int(6 / seen.unit)
    y0, x0 = max(0, y - r), max(0, x - r)
    part = bare[y0 : y + r + 1, x0 : x + r + 1]
    labels, _ = imaging.components(part, diagonal=False)
    mine = labels == labels[y - y0, x - x0]
    if mine[0].any() or mine[-1].any() or mine[:, 0].any() or mine[:, -1].any():
        return None
    field_ = imaging.gaussian(mine.astype(np.float32), 0.8) - 0.5
    found = imaging.field_polygons(field_, 0.0, minimum_area=1.0)
    if not found:
        return None
    spot = max(found, key=lambda g: g.area)
    if sum(Polygon(ring).area for ring in spot.interiors) * seen.unit**2 > ISLAND:
        return None
    ring = spot.exterior.coords
    return Polygon([seen.place(u + x0, v + y0) for u, v in ring]).buffer(0)


def _joined(solid, colors, keep, drop):
    """What the comparison will say when `keep` also sews the parts of `drop`.

    Returns (distance of the usual color from the spool, share of the area far off).
    """
    (a, mine), (b, other) = solid[keep], solid[drop]
    if not b:
        return 0.0, 0.0
    spool = np.array(colors[keep], dtype=np.float32)
    parts = []
    for area, seen in ((a, mine), (b, other)):
        n = round(4000 * area / (a + b))
        if n and len(seen):
            parts.append(seen[np.linspace(0, len(seen) - 1, n).astype(int)])
    error = _typical(np.concatenate(parts), spool)[1]
    far = np.linalg.norm(_lab(other) - _lab(spool[None]), axis=1) > COLOR_LIMIT
    whole = sum(area for area, _ in solid.values())
    return error, float(far.mean()) * b / whole


def another_color(colors, a, b):
    """Whether a person clearly sees two colors where these two threads lie.

    `CLOSE_THREADS` finds the pairs worth a question. It measures with CIE76, which rates
    a gray beside a pale blue, or a brown beside a dark red, as close. This is the finer
    CIEDE2000 with the limit of the visual check.
    """
    from . import perceptual

    lab = [_lab(np.array([colors[n]], dtype=np.float32)) for n in (a, b)]
    return bool(perceptual.difference(*lab)[0] >= perceptual.OTHER)


def _threads(graph, seen=None):
    """Pairs of threads that look nearly alike, the closest first.

    Merging saves one spool. A pair is offered only when every object can change its
    thread, because the rest would keep the spool on the machine. With the picture, the
    thread of the larger solid area stays, and a pair that the comparison would refuse
    is not offered. A pair of clearly different colors says so. No mode ever takes it on
    its own, see `economized`.
    """
    known = getattr(seen, "merges", None)
    if known and known[0] is graph:
        return copy.deepcopy(known[1])
    solid = solid_tones(seen) if getattr(seen, "rgb", None) is not None else None
    names = sorted({o.color for o in graph.active if o.kind != "mark"})
    lab = {n: _lab(np.array([graph.colors[n]], dtype=np.float32))[0] for n in names}
    out = []
    for i, a in enumerate(names):
        for b in names[i + 1 :]:
            gap = float(np.linalg.norm(lab[a] - lab[b]))
            if gap > CLOSE_THREADS or "-visit-" in a + b:
                continue
            sizes = {
                n: sum(
                    o.evidence.visible_area_mm2 for o in graph.active if o.color == n
                )
                for n in (a, b)
            }
            keep, drop = (a, b) if sizes[a] >= sizes[b] else (b, a)
            facts = {}
            if solid:
                if solid[drop][0] > solid[keep][0]:
                    keep, drop = drop, keep
                error, far = _joined(solid, graph.colors, keep, drop)
                if error > THREAD_COLOR - SPARE or far > FAR_OFF:
                    continue
                facts = dict(
                    solid_mm2=[round(solid[n][0], 1) for n in (drop, keep)],
                    far_off=round(far, 4),
                )
            moved = [o.id for o in graph.active if o.color == drop]
            other = another_color(graph.colors, drop, keep)
            out.append(
                dict(
                    key=f"merge_{drop}_into_{keep}",
                    threads=[drop, keep],
                    **facts,
                    difference=round(gap, 1),
                    title=f"Use thread {keep} for {drop} as well",
                    reason=(
                        f"Their difference is {gap:.0f} (CIE76). One spool and at "
                        "least one color change less."
                    ),
                    visible_change=(
                        f"{sizes[drop]:.0f} mm² change from rgb {graph.colors[drop]} "
                        f"to rgb {graph.colors[keep]}"
                        + (". This is clearly another color" if other else "")
                    ),
                    another_color=other,
                    edits=[dict(op="set_color", object=k, color=keep) for k in moved],
                    details=[dict(objects=moved, edits=list(range(len(moved))))],
                    # A thread is a design decision. It is never part of a candidate.
                    separate=True,
                )
            )
    out.sort(key=lambda p: (p["difference"], p["key"]))
    out = [p for p in out if _trial(graph, p)[1]]
    if solid:
        # Both lists of offers name the merges.
        seen.merges = graph, copy.deepcopy(out)
    return out


def _tones(graph, seen):
    """Threads that stand for two colors of the picture, each as its own offer."""
    out = []
    for row in thread_colors.separate(None, graph, seen=seen):
        out.append(
            dict(
                key=f"separate_{row['color']}",
                separate=True,
                title=f"Give {len(row['objects'])} parts of {row['color']} their own thread",
                reason=(
                    "The picture shows two colors here, "
                    f"{row['difference']:g} apart (CIE76), with nothing in between. "
                    "It needs one more spool and at least one more color change."
                ),
                visible_change=(
                    f"{row['area_mm2']:.0f} mm² change to rgb {row['rgb']}, the rest "
                    f"of this thread to rgb {row['kept_rgb']}"
                ),
                edits=[
                    dict(
                        op="separate_thread",
                        color=row["color"],
                        objects=row["objects"],
                        rgb=row["rgb"],
                        kept_rgb=row["kept_rgb"],
                    )
                ],
                details=[dict(objects=row["objects"], edits=[0])],
            )
        )
    return out


def meanings(graph, seen, rows=None):
    """{mark: what it most likely is}, or None without a picture."""
    if getattr(seen, "rgb", None) is None:
        return None
    if rows is None:
        rows = mark_meaning.classify(None, graph, seen=seen)
    return {r["object"]: r for r in rows if not r["sewn"]}


def proposals(graph, limits, seen, document=None, rows=None):
    """Reviewable changes at this size, each as its own list of edits."""
    plans = {p["object"]["id"]: p for p in (document or {}).get("plans", ())}
    found = [
        *_marks(graph, meanings(graph, seen, rows)),
        _openings(graph, limits, seen, plans),
        _directions(graph, plans),
        *(_tones(graph, seen) if getattr(seen, "rgb", None) is not None else ()),
        *_threads(graph, seen),
    ]
    return [p for p in found if p]


def economies(graph, seen, rows=None):
    """What makes a design cheaper to sew. Every one is a visible decision."""
    found = []
    if rows is None:
        rows = mark_meaning.classify(None, graph, seen=seen, dots=True)
    loose = [r for r in rows if r["sewn"] and r["meaning"] in ("grain", "noise")]
    if loose:
        found.append(
            dict(
                key="leave_out_dots",
                title=f"Leave out {len(loose)} loose dots",
                reason=(
                    "Each one costs a cut. They look like grain or blur, not like a "
                    "drawn dot."
                ),
                visible_change="these dots are not sewn",
                edits=[dict(op="exclude", object=r["object"]) for r in loose],
                details=[
                    dict(
                        object=r["object"],
                        at_mm=r["at_mm"],
                        meaning=r["meaning_text"],
                        why=r["why"],
                        edits=[k],
                    )
                    for k, r in enumerate(loose)
                ],
            )
        )
    left = [
        p
        for p in _marks(graph, meanings(graph, seen, rows))
        if p["key"] in ("leave_out_noise", "leave_out_specks")
    ]
    return found + left + _threads(graph, seen) + _ways_below(graph)


def _ways_below(graph):
    """The offer to sew on below later thread where the needle was cut so far."""
    threads = {o.color for o in graph.active}
    if graph.metrics.get("hidden_ways") or len(threads) < 2:
        return []
    if len(graph.active) < WORTH_HIDING:
        return []
    return [
        dict(
            key="hide_ways",
            title="Sew short hidden ways instead of cutting",
            reason=(
                "Where later thread covers the whole way to the next shape, the needle "
                "sews on below it. Ways of which something would show stay cut."
            ),
            visible_change=(
                "nothing on the surface, but single threads lie below later stitches"
            ),
            edits=[dict(op="hide_ways")],
            details=[],
        )
    ]


# --- candidates ----------------------------------------------------------------


def reviewed(raw, graph, revisions=(), *, mode="optimized", progress=lambda *_: None):
    """A candidate with exactly the changes the owner accepted."""
    for edits in revisions:
        graph = apply_edits(graph, edits)
    return candidate(mode, raw, graph, progress=progress)


def candidate(
    mode,
    raw,
    graph,
    *,
    offered=(),
    progress=lambda *_: None,
    known=None,
    explain=True,
    waiting=(),
):
    document, travel = digitize(graph, progress=progress, known=known)
    progress("comparing with source")
    measures, audit = fidelity.measure(raw, graph, document)
    found = differences(audit)
    if found and document["status"] == "supported":
        document = hold_for_review(document, "source_difference", "; ".join(found))
    limits = size_limits.analyse(raw, graph, document, audit) if explain else {}
    return Candidate(
        mode,
        graph,
        document,
        travel,
        measures,
        audit,
        limits,
        found,
        list(offered),
        list(waiting),
    )


def optimized(raw, base, *, rounds=3, progress=lambda *_: None):
    """Apply every size proposal of the base design, dropping those that do not work.

    Returns the candidate with one graph revision per accepted kind of change, or more
    where one revision cannot hold them all. Thread merges are offered, never applied.
    """
    plans = {}
    seen = scene(raw, base.graph, base.document)
    offered = proposals(base.graph, base.limits, seen, base.document)
    active = [p for p in offered if not p.get("separate")]
    done = None
    for _ in range(rounds):
        graph, used = base.graph, []
        for p in active:
            kept, graph = _applied(graph, p)
            if kept["edits"]:
                used.append(kept)
        if not used:
            return replace(base, mode="optimized", proposals=offered)
        # Most objects stay as they are from round to round. Each is planned once.
        for o in () if graph.metrics.get("fabric") else graph.active:
            if plans.get(o.id, (None,))[0] != o:
                progress("sewing " + o.id)
                plans[o.id] = o, plan_object(o)
        again = copy.deepcopy(plans)
        done = candidate(
            "optimized", raw, graph, progress=progress, known=again, explain=False
        )
        broken = _broken(base.document, done.document)
        spots = _newly_lost(base.audit, done.audit)
        if not broken and not spots:
            break
        active = [_beside(_without(p, broken), spots) for p in used]
        active = [p for p in active if p["edits"]]
    done.limits = size_limits.analyse(raw, done.graph, done.document, done.audit)
    kept = {p["key"]: p for p in used}
    for p in used:
        if p["key"] == "widen_openings":
            p["title"] = f"Keep {len(p['details'])} narrow openings visible"
    done.proposals = [
        kept.get(p["key"], p) for p in offered if p["key"] in kept or p.get("separate")
    ]
    done.waiting = [p["title"] for p in done.proposals if not p.get("separate")]
    return done


def production(raw, better, *, progress=lambda *_: None):
    """Fewer threads and cuts, starting from the professional version.

    Everything it changes is visible, so every change waits for the owner. The version
    keeps the changes that were waiting before as well.
    """
    seen = scene(raw, better.graph, better.document)
    used, graph = economized(better.graph, economies(better.graph, seen))
    if not used:
        return replace(better, mode="production")
    done = candidate(
        "production", raw, graph, progress=progress, offered=used, explain=True
    )
    done.waiting = [*better.waiting, *(p["title"] for p in used)]
    return done


def economized(graph, offered):
    """(changes that work together, the graph with them) from what `economies` found.

    A merge into a clearly different color is left to its own button. It would take a
    color out of the artwork, and one approval of a whole version must not hide that.
    """
    used, gone, taken, far = [], set(), {}, 0.0
    for p in offered:
        # A merge can use up a thread that another merge was meant to keep or to drop.
        # A thread that already took over another one stays as well. Otherwise small
        # differences would add up to a color that nobody was asked about.
        drop, keep = p.get("threads") or (None, None)
        if gone & {drop, keep} - {None} or drop in taken:
            continue
        if drop is not None and another_color(graph.colors, drop, keep):
            continue
        part, main = p.get("solid_mm2", (0, 0))
        more, off = taken.get(keep, 0) + part, far + p.get("far_off", 0)
        if keep in taken and more > main / 2 or off > FAR_OFF:
            continue
        kept, graph = _applied(graph, p)
        if kept["edits"]:
            used.append(kept)
            if drop is not None:
                gone.add(drop)
                taken[keep], far = more, off
    return used, graph


def usable(graph, proposal):
    """The proposal with only those edits that the graph accepts."""
    return _applied(graph, proposal)[0]


def _trial(graph, proposal):
    """(a graph with every edit that fits, their places). For looking only.

    Edits that fit are applied together. Where one does not fit, halves are tried, so
    that every other edit still gets in. The result is the same as one after another.
    """
    edits, kept = proposal["edits"], []
    ordered = _threads_have_an_order(graph)

    def split(graph, places):
        try:
            done = apply_edits(graph, [edits[n] for n in places], trial=True)
            # A blue mark on green and a green one on blue leave no order of threads.
            # Without it nothing in the design can be ordered, so one of them waits.
            if not ordered or _threads_have_an_order(done):
                return done, places
        except GraphError:
            pass
        if len(places) == 1 or "threads" in proposal:
            # Half a merge changes colors and saves no spool. It is not even tried.
            return graph, []
        middle = len(places) // 2
        graph, first = split(graph, places[:middle])
        graph, second = split(graph, places[middle:])
        return graph, first + second

    trial = graph
    for at in range(0, len(edits), MOST_EDITS):
        trial, good = split(trial, list(range(at, min(len(edits), at + MOST_EDITS))))
        kept += good
    if "threads" in proposal and len(kept) < len(edits):
        return graph, []
    return trial, kept


def _applied(graph, proposal):
    """The usable part of a proposal, and the graph with it."""
    edits, kept = proposal["edits"], _trial(graph, proposal)[1]
    # Trials leave no trace in the history: one revision for each full set of edits.
    for at in range(0, len(kept), MOST_EDITS):
        graph = apply_edits(graph, [edits[n] for n in kept[at : at + MOST_EDITS]])
    return _part(proposal, kept), graph


def _threads_have_an_order(graph):
    sewn = {region_id(o) for o in graph.active if o.kind != "mark"}
    return bool(color_blocks(graph, sewn)[0])


def _newly_lost(before, after):
    """Marks of the picture that a change took the thread from."""
    known = {tuple(v["at_mm"]) for v in before["lost_marks"]}
    return [v["at_mm"] for v in after["lost_marks"] if tuple(v["at_mm"]) not in known]


def _beside(proposal, spots, reach=1.0):
    """The proposal without the changes next to a lost mark."""
    edits, near = proposal["edits"], set()
    for d in proposal["details"]:
        rings = [edits[n]["outline"] for n in d["edits"] if "outline" in edits[n]]
        if rings:
            place, wide = Polygon(rings[0]), reach
        else:
            # A change without a place concerns a whole object, not this spot.
            if d.get("at_mm") is None:
                continue
            place, wide = Point(d["at_mm"]), reach + np.max(d.get("to_mm", 0)) / 2
        if any(place.distance(Point(s)) < wide for s in spots):
            near.update(d["edits"])
    return _part(proposal, [n for n in range(len(edits)) if n not in near])


def _part(proposal, kept):
    """The proposal with some of its edits, and the places these edits belong to."""
    at = {n: k for k, n in enumerate(kept)}
    details = [
        dict(d, edits=[at[n] for n in d["edits"] if n in at])
        for d in proposal["details"]
        if any(n in at for n in d["edits"])
    ]
    return dict(proposal, edits=[proposal["edits"][n] for n in kept], details=details)


def _broken(before, after):
    """Objects that were complete before the change and are not complete now."""
    good = {p["object"]["id"] for p in before["plans"] if p["status"] == "supported"}
    return {
        p["object"]["id"]
        for p in after["plans"]
        if p["object"]["id"] in good
        and p["layers"] is not None
        and any(i["code"] != "source_difference" for i in p["issues"])
    }


def _without(proposal, broken):
    edits = proposal["edits"]
    return _part(
        proposal, [n for n, e in enumerate(edits) if e["object"] not in broken]
    )


def enlarged_width(base, wanted=None, limit=390.0):
    """Width for the enlarged candidate: the wanted one, or what most details need."""
    if wanted:
        return float(wanted)
    needs = sorted(
        r["minimum_design_width_mm"]
        for r in base.limits["features"]
        if r["enlarging_is_enough"] and r["minimum_design_width_mm"]
    )
    if not needs:
        return None
    # The last few percent of details would double the size once more.
    width = needs[min(len(needs) - 1, math.ceil(0.9 * len(needs)) - 1)]
    return min(limit, math.ceil(width))


def build(raw, cfg=None, *, modes=MODES, wanted=None, name="Artwork", progress=None):
    """Candidates by mode. Enlarging starts again from the picture."""
    progress = progress or (lambda *_: None)
    cfg = cfg or InterpretConfig()
    base = candidate("fidelity", raw, interpret(raw, cfg, name=name), progress=progress)
    out = dict(fidelity=base)
    if "optimized" in modes or "production" in modes:
        out["optimized"] = optimized(raw, base, progress=progress)
    if "production" in modes:
        out["production"] = production(raw, out["optimized"], progress=progress)
    if "enlarged" in modes:
        width = enlarged_width(base, wanted)
        if width and width > cfg.width_mm:
            height = cfg.height_mm and cfg.height_mm * width / cfg.width_mm
            larger = replace(cfg, width_mm=width, height_mm=height)
            out["enlarged"] = candidate(
                "enlarged", raw, interpret(raw, larger, name=name), progress=progress
            )
    return out


def summary(c, *, seconds=None, peak_mb=None, exports=None):
    """One comparable row per candidate, read from finished stitches only."""
    m, d = c.measures, c.document
    ops = [v["op"] for v in d["commands"]]
    legs, last = 0.0, None
    up = 0.0
    for v in d["commands"]:
        if not v["point"]:
            continue
        here = Point(v["point"])
        if last is not None:
            size = last.distance(here)
            if v["op"] == "STITCH":
                legs += size
            elif v["op"] == "JUMP":
                up += size
        last = here
    marks = [r for r in c.limits["features"] if r["feature"] == "mark"]
    return dict(
        mode=c.mode,
        title=TITLES.get(c.mode, c.mode),
        complete=c.complete,
        waits_for_approval=list(c.waiting),
        width_mm=round(c.graph.width_mm, 1),
        height_mm=round(c.graph.height_mm, 1),
        fits=fitting(c.graph.width_mm, c.graph.height_mm),
        status=d["status"],
        differences=c.differences,
        objects=m["objects"],
        marks_not_sewn=len(marks),
        openings=m["openings"],
        centerline=m["centerline"],
        boundary=m["boundary"],
        missing_share=m["missing_share"],
        extra_share=m["extra_share"],
        wrong_color_share=m["wrong_color_share"],
        wrong_color_share_with_edges=m["wrong_color_share_with_edges"],
        overlap=m["overlap"],
        direction=m["direction"],
        families=m["families"],
        threads=len({o.color for o in c.graph.active}),
        stitches=ops.count("STITCH"),
        cuts=ops.count("TRIM"),
        jumps=ops.count("JUMP"),
        color_changes=ops.count("COLOR_CHANGE"),
        sewn_mm=round(legs, 1),
        needle_up_mm=round(up, 1),
        stitch_mm=m["stitch_mm"],
        limits=dict(c.limits["counts"]),
        proposals=[
            {k: v for k, v in p.items() if k not in ("edits", "details")}
            for p in c.proposals
        ],
        exports=exports,
        seconds=seconds,
        peak_memory_mb=peak_mb,
        not_measured=m["not_measured"],
    )


# --- review --------------------------------------------------------------------


CHANGES = {
    "grow_mark": "very small marks enlarged to one stitch",
    "add_dot": "missed dots added",
    "add_line": "missed lines added",
    "widen_opening": "edges moved back so that an opening stays visible",
    "extend_line": "lines extended",
    "join_lines": "lines joined",
    "set_outline": "outlines changed",
    "protect_opening": "openings protected",
    "add_area": "areas added",
    "add_thread": "threads added",
    "accept_omissions": "decisions to leave very small marks out",
    "exclude": "objects left out",
    "set_technique": "stitch types chosen",
    "set_angle": "row directions chosen",
    "set_guide": "fills whose rows follow the shape",
    "set_spacing": "row distances chosen",
    "set_color": "objects moved to another thread",
    "split_thread": "threads sewn in one more visit",
    "keep_order": "thread orders fixed",
    "hide_ways": "decision to sew short ways below later thread",
    "separate_thread": "threads divided by the color of the picture",
    "set_thread": "thread colors changed",
    "set_above": "layer decisions",
    "confirm_order": "layer orders confirmed",
    "confirm_ground": "decisions what is pale artwork and what is cloth",
    "decide_region": "places decided as artwork or as cloth",
    "fabric": "fabric preparations",
}


def review(graph, document, found, limits, offered, seen=None, hoop=None, rows=None):
    """What a person can check and decide before accepting this version.

    With the compared picture it also names every disputed place, what the marks that
    are not sewn most likely are, and what other sizes could show.
    """
    more = {}
    if getattr(seen, "rgb", None) is not None:
        from . import disputed, perceptual, size_advice

        if rows is None:
            rows = mark_meaning.classify(None, graph, document, seen, dots=True)
        x, y = graph.metrics["center_source_px"]
        more = dict(
            # Where a millimeter lies in the picture, to draw the places over it.
            picture=dict(
                size_px=list(graph.source["size_px"]),
                center_px=[x, y],
                mm_per_pixel=graph.metrics["mm_per_source_pixel"],
            ),
            places=disputed.regions(seen, graph),
            # What the eye sees, beside the fixed measures. It decides nothing.
            look=perceptual.assess(seen, graph),
            economies=economies(graph, seen, rows),
            marks=mark_meaning.counts([r for r in rows if not r["sewn"]]),
            sizes=size_advice.advise(
                None, graph, document, seen=seen, rows=rows, hoop=hoop
            ),
        )
    return dict(
        more,
        size_mm=[round(graph.width_mm, 1), round(graph.height_mm, 1)],
        fits=fitting(graph.width_mm, graph.height_mm),
        larger=_larger(graph, limits),
        limits=limits,
        proposals=offered,
        threads=_palette(graph, found),
        order=_layers(graph, document),
        changes=_changes(graph),
        sewing=sewing_time.measure(document),
    )


def _larger(graph, limits):
    """A larger width that helps, with the complete size and the machines it fits."""
    base = Candidate("fidelity", graph, {}, {}, {}, {}, limits, [])
    width = enlarged_width(base)
    if not width or width <= graph.width_mm:
        return None
    height = graph.height_mm * width / graph.width_mm
    rows = [r for r in limits["features"] if r["enlarging_is_enough"]]
    return dict(
        width_mm=width,
        height_mm=round(height, 1),
        fits=fitting(width, height),
        details_solved=sum(r["minimum_design_width_mm"] <= width for r in rows),
        details_listed=len(limits["features"]),
    )


def _palette(graph, found):
    """Every thread with its place in the picture and its closest neighbor."""
    active = graph.active
    names = sorted({o.color for o in active})
    lab = {n: _lab(np.array([graph.colors[n]], dtype=np.float32))[0] for n in names}
    unsure = set()
    if names:
        tone = 1 - np.array([graph.colors[n] for n in names], dtype=np.float32) / 255
        hues, _ = imaging._tint(tone)
        for v in graph.metrics.get("thread_hues", []):
            if v.get("unsure"):
                off = np.abs((hues - v["hue"] + 180) % 360 - 180)
                unsure.add(names[int(off.argmin())])
    out = []
    for n in names:
        gaps = sorted(
            (round(float(np.linalg.norm(lab[n] - lab[k])), 1), k)
            for k in names
            if k != n
        )
        seen = (found.get("threads") or {}).get(n, {})
        out.append(
            dict(
                color=n,
                rgb=list(graph.colors[n]),
                source_rgb=seen.get("source_rgb"),
                difference_from_picture=seen.get("error"),
                objects=sum(o.color == n for o in active),
                area_mm2=round(
                    sum(o.evidence.visible_area_mm2 for o in active if o.color == n), 1
                ),
                closest=dict(color=gaps[0][1], difference=gaps[0][0]) if gaps else None,
                may_hold_two_threads=n in unsure,
            )
        )
    return out


def _layers(graph, document):
    """Sewing order by thread, and which layer decisions were seen or only inferred."""
    color = {o.id: o.color for o in graph.objects}
    active = {o.id for o in graph.active}
    steps = []
    for c in document["commands"]:
        if c["op"] != "STITCH":
            continue
        key = c["region"].removeprefix("region-")
        if key not in color:
            continue
        if not steps or steps[-1]["color"] != color[key]:
            steps.append(dict(color=color[key], objects=[]))
        if key not in steps[-1]["objects"]:
            steps[-1]["objects"].append(key)
    rules = {}
    for r in graph.relations:
        if r.kind != "above" or color[r.a] == color[r.b] or not {r.a, r.b} <= active:
            continue
        pair = rules.setdefault((color[r.a], color[r.b], r.evidence), [0, r.note])
        pair[0] += 1
    return dict(
        steps=steps,
        rules=[
            dict(front=a, behind=b, evidence=e, places=n, note=note)
            for (a, b, e), (n, note) in sorted(rules.items())
        ],
    )


def _changes(graph):
    """How this version differs from what was read, in plain words."""
    counts = {}
    for e in graph.edits:
        for one in e.get("edits", [e]):
            op = one.get("op")
            counts[op] = counts.get(op, 0) + 1
    return [
        dict(op=op, count=n, text=f"{n} {CHANGES.get(op, op.replace('_', ' '))}")
        for op, n in sorted(counts.items(), key=lambda v: str(v[0]))
        if op
    ]
