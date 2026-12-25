"""Three ways to sew one artwork, built and measured alike.

``fidelity``  keeps everything the picture shows at the wanted size. What cannot be
              sewn stays listed with the reason.
``optimized`` keeps the size and proposes small visible changes. Every kind of change
              is a revision of its own, so each can be accepted or refused.
``enlarged``  reads the picture again for a larger size, so that every stitch length,
              row distance and family is chosen anew.

No mode replaces the approved artwork. A proposal is only a suggestion until the owner
accepts it.
"""

import copy
import math
from dataclasses import dataclass, field, replace

import numpy as np
from shapely.geometry import Point, Polygon

from . import fidelity, imaging, linework, size_limits
from .interpret import InterpretConfig, interpret
from .object_conversion import differences, hold_for_review
from .object_digitizer import color_blocks, digitize, plan_object, region_id
from .object_graph import MOST_EDITS, GraphError, apply_edits
from .source_audit import _lab, scene

MODES = ("fidelity", "optimized", "enlarged")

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


# A mark that would have to grow further is no longer the drawn mark.
LARGEST_GROWTH = 3.0


def _marks(graph, leave_out=False):
    marks = [o for o in graph.active if o.kind == "mark"]
    edits, notes = [], []
    for o in marks:
        shape = linework.visible(o)
        scale = linework.mark_scale(shape)
        _, _, long, short = linework.bar(shape)
        if (scale > LARGEST_GROWTH) != leave_out:
            continue
        place = len(edits)
        edits.append(dict(op="exclude" if leave_out else "grow_mark", object=o.id))
        notes.append(
            dict(
                object=o.id,
                at_mm=[round(shape.centroid.x, 2), round(shape.centroid.y, 2)],
                from_mm=[round(long, 2), round(short, 2)],
                to_mm=[round(long * scale, 2), round(short * scale, 2)],
                edits=[place],
            )
        )
    if not edits:
        return None
    if leave_out:
        return dict(
            key="leave_out_specks",
            separate=True,
            title=f"Leave out {len(edits)} specks",
            reason=(
                f"They would have to grow more than {LARGEST_GROWTH:g} times to hold one"
                " stitch. That would be a new detail, not the drawn one."
            ),
            visible_change="these specks are not sewn",
            edits=edits,
            details=notes,
        )
    most = max(n["to_mm"][0] / n["from_mm"][0] for n in notes)
    return dict(
        key="grow_marks",
        title=f"Enlarge {len(edits)} very small marks to one stitch",
        reason=(
            "They are smaller than one stitch. The largest change is "
            f"{most:.1f} times. Without this they stay out."
        ),
        visible_change=(
            f"each mark becomes a short line, up to {most:.1f} times as long as drawn"
        ),
        edits=edits,
        details=notes,
    )


def _openings(graph, limits, seen, floor=0.35):
    """Openings that can stay open when the stitches around them step back a little."""
    edits, notes = [], []
    objects = {o.id: o for o in graph.active}
    for row in limits["features"]:
        if row["feature"] != "opening" or not row["objects"]:
            continue
        width = row["local_width_mm"]
        if width < floor:
            continue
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
    if not edits:
        return None
    return dict(
        key="widen_openings",
        title=f"Keep {len(notes)} narrow openings visible",
        reason=(
            "Thread would close them. The stitches beside each one step back by up to "
            f"{max(n['to_mm'] - n['from_mm'] for n in notes) / 2:.2f} mm."
        ),
        visible_change="these openings look slightly wider than drawn",
        edits=edits,
        details=notes,
    )


def _outline(seen, at):
    """Outline in millimeters of the bare spot of the picture around a point."""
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
    ring = max(found, key=lambda g: g.area).exterior.coords
    return Polygon([seen.place(u + x0, v + y0) for u, v in ring]).buffer(0)


def _threads(graph):
    """Pairs of threads that look nearly alike. Merging saves one color change."""
    names = sorted({o.color for o in graph.active if o.kind != "mark"})
    lab = {n: _lab(np.array([graph.colors[n]], dtype=np.float32))[0] for n in names}
    out = []
    for i, a in enumerate(names):
        for b in names[i + 1 :]:
            gap = float(np.linalg.norm(lab[a] - lab[b]))
            if gap > CLOSE_THREADS:
                continue
            sizes = {
                n: sum(
                    o.evidence.visible_area_mm2 for o in graph.active if o.color == n
                )
                for n in (a, b)
            }
            keep, drop = (a, b) if sizes[a] >= sizes[b] else (b, a)
            moved = [o.id for o in graph.active if o.color == drop]
            out.append(
                dict(
                    key=f"merge_{drop}_into_{keep}",
                    title=f"Use thread {keep} for {drop} as well",
                    reason=(
                        f"Their difference is {gap:.0f} (CIE76). One spool and at "
                        "least one color change less."
                    ),
                    visible_change=(
                        f"{sizes[drop]:.0f} mm² change from rgb {graph.colors[drop]} "
                        f"to rgb {graph.colors[keep]}"
                    ),
                    edits=[dict(op="set_color", object=k, color=keep) for k in moved],
                    details=[dict(objects=moved, edits=list(range(len(moved))))],
                    # A thread is a design decision. It is never part of a candidate.
                    separate=True,
                )
            )
    return out


def proposals(graph, limits, seen):
    """Reviewable changes at this size, each as its own list of edits."""
    found = [
        _marks(graph),
        _marks(graph, leave_out=True),
        _openings(graph, limits, seen),
        *_threads(graph),
    ]
    return [p for p in found if p]


# --- candidates ----------------------------------------------------------------


def reviewed(raw, graph, revisions=(), *, mode="optimized", progress=lambda *_: None):
    """A candidate with exactly the changes the owner accepted."""
    for edits in revisions:
        graph = apply_edits(graph, edits)
    return candidate(mode, raw, graph, progress=progress)


def candidate(
    mode, raw, graph, *, offered=(), progress=lambda *_: None, known=None, explain=True
):
    document, travel = digitize(graph, progress=progress, known=known)
    progress("comparing with source")
    measures, audit = fidelity.measure(raw, graph, document)
    found = differences(audit)
    if found and document["status"] == "supported":
        document = hold_for_review(document, "source_difference", "; ".join(found))
    limits = size_limits.analyse(raw, graph, document, audit) if explain else {}
    return Candidate(
        mode, graph, document, travel, measures, audit, limits, found, list(offered)
    )


def optimized(raw, base, *, rounds=3, progress=lambda *_: None):
    """Apply every size proposal of the base design, dropping those that do not work.

    Returns the candidate with one graph revision per accepted kind of change, or more
    where one revision cannot hold them all. Thread merges are offered, never applied.
    """
    plans = {}
    seen = scene(raw, base.graph, base.document)
    offered = proposals(base.graph, base.limits, seen)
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
    return done


def usable(graph, proposal):
    """The proposal with only those edits that the graph accepts."""
    return _applied(graph, proposal)[0]


def _applied(graph, proposal):
    """The usable part of a proposal, and the graph with it.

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
        if len(places) == 1:
            return graph, []
        middle = len(places) // 2
        graph, first = split(graph, places[:middle])
        graph, second = split(graph, places[middle:])
        return graph, first + second

    trial = graph
    for at in range(0, len(edits), MOST_EDITS):
        trial, good = split(trial, list(range(at, min(len(edits), at + MOST_EDITS))))
        kept += good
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
            place, wide = Point(d["at_mm"]), reach + np.max(d["to_mm"]) / 2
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
    if "optimized" in modes:
        out["optimized"] = optimized(raw, base, progress=progress)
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
    "widen_opening": "edges moved back so that an opening stays visible",
    "accept_omissions": "decisions to leave very small marks out",
    "exclude": "objects left out",
    "set_technique": "stitch types chosen",
    "set_angle": "row directions chosen",
    "set_spacing": "row distances chosen",
    "set_color": "objects moved to another thread",
    "set_thread": "thread colors changed",
    "set_above": "layer decisions",
    "confirm_order": "layer orders confirmed",
    "confirm_ground": "decisions what is pale artwork and what is cloth",
    "fabric": "fabric preparations",
}


def review(graph, document, found, limits, offered):
    """What a person can check and decide before accepting this version."""
    return dict(
        size_mm=[round(graph.width_mm, 1), round(graph.height_mm, 1)],
        fits=fitting(graph.width_mm, graph.height_mm),
        larger=_larger(graph, limits),
        limits=limits,
        proposals=offered,
        threads=_palette(graph, found),
        order=_layers(graph, document),
        changes=_changes(graph),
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
