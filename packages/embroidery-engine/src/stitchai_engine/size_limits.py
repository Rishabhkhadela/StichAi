"""What cannot be sewn at this size, why, and what would help.

Every answer comes from planning the detail again with the real stitch rules: at this
size with other stitch families, and enlarged step by step. The estimate is therefore
the size at which this detail alone can be sewn. It never promises a clean result for
the complete design. Sizes are local widths, never the diagonal of a bounding box.
"""

import math
from dataclasses import replace

import numpy as np
from shapely import STRtree, affinity, make_valid
from shapely.geometry import Point

from . import imaging, linework
from .object_digitizer import plan_object
from .object_graph import Evidence, Intent, Stroke, polygon_record
from .source_audit import scene

THREAD, STITCH = linework.THREAD, linework.STITCH
# Cloth shows between two rows only when a gap of about one thread is left.
GAP = 0.4
# A detail below this many source pixels has no reliable shape in the picture.
PIXELS = 1.5
LARGEST = 12.0

CAUSES = {
    "thread_limit": "too small for thread at this size",
    "picture_limit": "too coarse in the picture",
    "other_family": "another stitch family can sew it at this size",
    "engine_limit": "large enough to sew, but this engine did not manage it",
    "needs_choice": "waits for your decision",
}


def _scaled(o, f):
    """The object enlarged around the design center."""
    strokes = tuple(
        Stroke(
            s.a,
            s.b,
            tuple((round(x * f, 4), round(y * f, 4)) for x, y in s.points),
            tuple(round(w * f, 4) for w in s.widths),
        )
        for s in o.strokes
    )
    poly = o.polygon
    record = None
    if poly is not None:
        big = affinity.scale(poly, f, f, origin=(0, 0))
        record = polygon_record(big)
    return replace(o, geometry=record, strokes=strokes, minimum_design_width_mm=None)


def candidates(o):
    """The same visible shape in every stitch family that suits its size."""
    out = []
    poly = linework.visible(o)

    def make(kind, technique, strokes, geometry, reason, spread=0.0):
        out.append(
            replace(
                o,
                kind=kind,
                label="small mark",
                geometry=geometry,
                strokes=strokes,
                evidence=Evidence(o.evidence.visible_area_mm2, basis=o.evidence.basis),
                intent=Intent(technique, spread_mm=round(spread, 3), reason=reason),
                review="automatic",
                reasons=(),
                minimum_design_width_mm=None,
            )
        )

    if poly is not None:
        p, q, long, short = linework.bar(poly)
        width = min(short, linework._inscribed(poly) * 1.15)

        def line(inset, wide):
            return (Stroke(0, 1, *linework.short_line(p, q, inset, wide)),)

        if width >= 0.7 and long >= 1.0:
            make(
                "column",
                "satin",
                line(0.2 * min(long, 1.5), short),
                polygon_record(poly),
                "short satin bar",
            )
        if width >= 0.9:
            make(
                "fill",
                "directional_fill",
                (),
                polygon_record(poly),
                "small filled mark",
            )
        # A line lies inside the visible mark, so its ends keep half a thread away.
        if linework.holds_a_stitch(poly):
            spread = max(0.0, min(0.2, (width - THREAD) / 2))
            make(
                "line_drawing",
                "double_running",
                line(THREAD / 2, width),
                None,
                "short line",
                spread,
            )
    return out


def sewable(o, simple=False):
    """The first family that sews this object completely, or None.

    With `simple` one line comes first. It takes far less work than a tiny satin bar.
    """
    trial = candidates(o) if o.kind == "mark" else [o]
    if simple:
        trial.reverse()
    for one in trial:
        if one.kind == "line_drawing" and not _long_enough(one):
            continue
        try:
            plan = plan_object(one)
        except (ValueError, ArithmeticError):
            continue
        if plan["status"] == "supported" and plan["layers"]:
            return one, plan
    return None


def _long_enough(o):
    return (
        sum(math.fsum(map(math.dist, s.points, s.points[1:])) for s in o.strokes)
        >= STITCH
    )


def smallest_scale(o, limit=LARGEST):
    """Smallest enlargement at which a real plan sews this object, or None."""
    if sewable(_scaled(o, 1.0)):
        return 1.0
    low, high = 1.0, None
    f = 1.0
    while f < limit:
        f = min(limit, f * 1.15)
        if sewable(_scaled(o, f)):
            high = f
            break
        low = f
    if high is None:
        return None
    while high / low > 1.01:
        middle = math.sqrt(low * high)
        if sewable(_scaled(o, middle)):
            high = middle
        else:
            low = middle
    return high


def _local(o):
    """Length and local width of an object in millimeters."""
    if o.kind in ("line_drawing", "lattice") and o.strokes:
        length = math.fsum(
            math.fsum(map(math.dist, s.points, s.points[1:])) for s in o.strokes
        )
        return length, float(np.median([w for s in o.strokes for w in s.widths]))
    shape = linework.visible(o)
    _, _, long, short = linework.bar(shape)
    return long, min(short, linework._inscribed(shape))


def _row(graph, **v):
    mm = graph.metrics["mm_per_source_pixel"]
    width = v["local_width_mm"]
    out = dict(
        thread_width_mm=THREAD,
        minimum_stitch_mm=STITCH,
        source_pixels_across=round(width / mm, 2),
        other_family=None,
        enlarging_is_enough=False,
        minimum_design_width_mm=None,
        manual_revision=False,
    )
    out.update(v)
    out["cause_text"] = CAUSES[out["cause"]]
    return out


def _marks(graph, limit):
    out = []
    for o in graph.active:
        if o.kind != "mark":
            continue
        length, width = _local(o)
        spot = linework.visible(o).centroid
        # A dot of a few short stitches can fit earlier. A new reading at that width
        # sews the mark only when one line fits, so nothing less is promised. That size
        # is known, and one real plan proves it. Only without it the size is searched.
        line = linework.mark_scale(linework.visible(o))
        if sewable(_scaled(o, 1.0)):
            scale = 1.0
        elif 1 < line <= limit and sewable(_scaled(o, 1.002 * line), simple=True):
            scale = line
        else:
            scale = smallest_scale(o, limit)
            if scale is not None and scale > 1:
                scale = max(scale, line)
        coarse = width < PIXELS * graph.metrics["mm_per_source_pixel"]
        need = None if scale is None else math.ceil(scale * graph.width_mm * 10) / 10
        row = _row(
            graph,
            feature="mark",
            objects=[o.id],
            color=o.color,
            at_mm=[round(spot.x, 2), round(spot.y, 2)],
            size_mm=[round(length, 3), round(width, 3)],
            local_width_mm=round(width, 3),
            cause="thread_limit",
            minimum_design_width_mm=need,
            enlarging_is_enough=need is not None and not coarse,
            manual_revision=need is None,
        )
        if scale == 1.0:
            family = sewable(o)[0].intent.technique
            row.update(
                cause="other_family",
                cause_text=CAUSES["other_family"],
                other_family=family,
                minimum_design_width_mm=None,
                enlarging_is_enough=False,
            )
            row["message"] = (
                f"This {length:.2f} × {width:.2f} mm mark can be sewn as "
                f"{family.replace('_', ' ')} at this size."
            )
            row["advice"] = "Accept the proposed stitches, or leave the mark out."
        else:
            row["message"] = (
                f"This mark is {length:.2f} × {width:.2f} mm. A stitch needs "
                f"{STITCH:g} mm and thread covers {THREAD:g} mm."
            )
            if need is None:
                row["advice"] = "Redraw it larger or leave it out."
            else:
                row["advice"] = f"It fits from a design width of {need:g} mm."
            if coarse:
                if row["source_pixels_across"] < 1:
                    row["cause"], row["cause_text"] = (
                        "picture_limit",
                        CAUSES["picture_limit"],
                    )
                row["advice"] += (
                    f" The picture shows it with only {row['source_pixels_across']:g}"
                    " pixels across, so its true shape is unknown. Use a larger"
                    " picture or redraw it."
                )
        out.append(row)
    return out


def _openings(graph, v, limit):
    """Bare spots of the picture that the sewn thread closes."""
    bare = ~v.ink & ~v.outside
    labels, counts = imaging.components(bare, diagonal=False)
    edge = set(
        np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]]).tolist()
    )
    covered = np.bincount(labels.ravel(), weights=v.sewn.ravel(), minlength=len(counts))
    room = imaging.distance(bare)
    widest = imaging.peaks(labels, room, len(counts))
    out, tiny = [], 0
    mm = graph.metrics["mm_per_source_pixel"]
    # Pixels of every spot, row by row.
    pixels = np.argsort(labels, axis=None, kind="stable")
    begin = np.searchsorted(labels.ravel()[pixels], np.arange(len(counts) + 1))
    areas = [(o.id, o.polygon) for o in graph.active if o.polygon is not None]
    lines = [
        (o.id, np.concatenate([np.array(s.points) for s in o.strokes]))
        for o in graph.active
        if o.polygon is None and o.strokes
    ]
    tree = STRtree([g for _, g in areas])
    boxes = np.array(
        [[*p.min(axis=0), *p.max(axis=0)] for _, p in lines], dtype=float
    ).reshape(-1, 4)
    for k in np.flatnonzero(counts * v.unit**2 >= 0.12).tolist():
        if not k or k in edge or covered[k] <= 0.5 * counts[k]:
            continue
        area = float(counts[k]) * v.unit**2
        width = 2 * float(widest[k]) * v.unit
        ys, xs = np.divmod(pixels[begin[k] : begin[k + 1]], labels.shape[1])
        best = int(room[ys, xs].argmax())
        x, y = v.place(xs[best] + 0.5, ys[best] + 0.5)
        spot = Point(float(x), float(y))
        close = tree.query(spot, predicate="dwithin", distance=2.0).tolist()
        near = [
            (d, areas[n][0]) for n in close if (d := areas[n][1].distance(spot)) < 2.0
        ]
        # Only lines whose box lies near can have a point near.
        here = np.array([spot.x, spot.y])
        off = np.maximum(boxes[:, :2] - here, here - boxes[:, 2:])
        for n in np.flatnonzero(off.max(axis=1) < 2.0).tolist():
            near.append((_gap(lines[n][1], spot), lines[n][0]))
        ids = [k for d, k in sorted(near)[:3] if d < 2.0]
        # Rows end half a thread beyond their needle points on both sides.
        need = GAP + THREAD
        small = width < need
        scale = need / max(width, 1e-6)
        width_needed = math.ceil(max(1.0, scale) * graph.width_mm * 10) / 10
        coarse = width < PIXELS * mm
        if small and area < 0.3 and len(out) >= 40:
            tiny += 1
            continue
        row = _row(
            graph,
            feature="opening",
            objects=ids,
            color=None,
            at_mm=[round(float(x), 2), round(float(y), 2)],
            size_mm=[round(area / max(width, 1e-6), 3), round(width, 3)],
            local_width_mm=round(width, 3),
            cause=(
                "thread_limit"
                if small
                else ("picture_limit" if coarse else "engine_limit")
            ),
            minimum_design_width_mm=width_needed if small and scale <= limit else None,
            enlarging_is_enough=small and scale <= limit and not coarse,
            manual_revision=not small,
        )
        if small:
            row["message"] = (
                f"This opening is {width:.2f} mm wide. Rows on both sides reach half "
                f"a thread into it, so less than {GAP:g} mm of cloth stays visible."
            )
            row["advice"] = f"It stays open from a design width of {width_needed:g} mm."
            if coarse:
                row["advice"] += " The picture shows it with too few pixels as well."
                if row["source_pixels_across"] < 1:
                    row["cause"], row["cause_text"] = (
                        "picture_limit",
                        CAUSES["picture_limit"],
                    )
        elif coarse:
            row["message"] = (
                f"This opening is {width:.2f} mm wide, but the picture shows it with "
                f"only {row['source_pixels_across']:g} pixels across."
            )
            row["advice"] = (
                "Its edge is unknown to the reader. Use a larger picture, or draw the "
                "opening clearly."
            )
        else:
            row["message"] = (
                f"This opening is {width:.2f} mm wide, which is enough. The stitches "
                "of the objects around it still close it."
            )
            row["advice"] = "Leave one of these objects out, or change its stitches."
        out.append(row)
    return out, tiny


def _gap(p, spot):
    return float(np.hypot(*(p - (spot.x, spot.y)).T).min())


def _refusals(graph, document, limit):
    """Objects that no stitch family sewed completely."""
    out = []
    objects = {o.id: o for o in graph.objects}
    for p in document["plans"]:
        o = objects[p["object"]["id"]]
        issues = [i for i in p["issues"] if i["code"] != "source_difference"]
        if o.kind == "mark" or o.review == "excluded":
            continue
        simplified = [i for i in issues if i["code"] == "simplified_to_line"]
        if p["status"] == "supported" and not simplified:
            continue
        if o.polygon is None and not o.strokes:
            continue
        length, width = _local(o)
        spot = (
            make_valid(o.polygon).representative_point()
            if o.polygon is not None
            else Point(o.strokes[0].points[len(o.strokes[0].points) // 2])
        )
        waiting = all(i["code"] == "needs_confirmation" for i in issues)
        scale = None if waiting else _whole_scale(o, simplified, limit)
        need = None if scale is None else math.ceil(scale * graph.width_mm * 10) / 10
        text = "; ".join(i["message"] for i in issues) or "refused"
        cause = (
            "needs_choice"
            if waiting
            else ("thread_limit" if need is not None else "engine_limit")
        )
        row = _row(
            graph,
            feature="simplified" if p["status"] == "supported" else "object",
            objects=[o.id],
            color=o.color,
            at_mm=[round(spot.x, 2), round(spot.y, 2)],
            size_mm=[round(length, 3), round(width, 3)],
            local_width_mm=round(width, 3),
            cause=cause,
            minimum_design_width_mm=need,
            enlarging_is_enough=need is not None,
            manual_revision=cause == "engine_limit",
        )
        tried = {
            t["technique"]
            for t in p["object"].get("attempts", [])
            if t.get("full") and t["technique"] != o.intent.technique
        }
        row["other_family"] = sorted(tried)[0] if tried else None
        row["message"] = text[0].upper() + text[1:] + "."
        if waiting:
            row["advice"] = "Confirm it, or leave it out."
        elif need is not None:
            row["advice"] = (
                f"The wanted stitches fit from a design width of {need:g} mm."
            )
        else:
            row["advice"] = (
                "A larger design does not solve this. Change its stitches, split it "
                "in the artwork, or leave it out."
            )
        out.append(row)
    return out


def _whole_scale(o, simplified, limit):
    """Scale at which the wanted family itself works for a complete object."""
    f = 1.0
    limit = min(limit, 4.0)
    only = replace(o, intent=replace(o.intent, alternatives=()), review="automatic")
    while f < limit:
        f = min(limit, f * 1.2)
        try:
            plan = plan_object(_scaled(only if simplified else o, f))
        except (ValueError, ArithmeticError):
            continue
        codes = {i["code"] for i in plan["issues"]} - {"needs_confirmation"}
        if plan["layers"] and not codes:
            return f
    return None


def _unread(graph, audit):
    out = []
    for m in audit["lost_marks"]:
        area = m.get("area_mm2", 0.0)
        width = math.sqrt(max(area, 0.0))
        out.append(
            _row(
                graph,
                feature="unread",
                objects=[],
                color=None,
                at_mm=m["at_mm"],
                size_mm=[round(width, 3), round(width, 3)],
                local_width_mm=round(width, 3),
                cause="engine_limit",
                manual_revision=True,
                message=f"A separate mark of {area:.2f} mm² was not recognized.",
                advice="Check this place. Use a cleaner or larger picture.",
            )
        )
    return out


def analyse(raw, graph, document, audit, *, limit=LARGEST, seen=None):
    """All details that are missing, closed, refused or simplified, with a reason."""
    v = seen or scene(raw, graph, document)
    openings, tiny = _openings(graph, v, limit)
    rows = [
        *_marks(graph, limit),
        *_refusals(graph, document, limit),
        *openings,
        *_unread(graph, audit),
    ]
    order = dict(engine_limit=0, needs_choice=1, other_family=2, thread_limit=3)
    rows.sort(key=lambda r: (order.get(r["cause"], 4), r["feature"], r["at_mm"]))
    widths = [r["minimum_design_width_mm"] for r in rows]
    helped = [w for w, r in zip(widths, rows) if w and r["enlarging_is_enough"]]
    counts = {k: sum(r["cause"] == k for r in rows) for k in CAUSES}
    return dict(
        method="size-limits-1",
        thread_width_mm=THREAD,
        minimum_stitch_mm=STITCH,
        design_width_mm=round(graph.width_mm, 2),
        design_height_mm=round(graph.height_mm, 2),
        source_pixel_mm=round(graph.metrics["mm_per_source_pixel"], 4),
        counts=counts,
        smaller_openings_not_listed=tiny,
        # Width at which every detail that size alone blocks could be sewn.
        minimum_design_width_mm=max(helped, default=None),
        blocked_at_any_size=sum(r["cause"] == "engine_limit" for r in rows),
        features=rows,
        limits=(
            "Each width is planned for that detail alone. It is not a promise for the "
            "complete design, and nothing here was sewn on a machine."
        ),
    )
