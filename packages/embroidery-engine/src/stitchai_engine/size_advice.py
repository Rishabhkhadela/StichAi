"""How much of the visible detail each sewing size can hold, from one conversion.

Every sewn object, every meaningful mark below one stitch and every opening of the
picture has a smallest size at which thread can show it. That follows from the thread
and stitch limits alone. So one conversion answers for the other sizes. It stays an
estimate until the design is converted at that size.

A larger design gives thread more room. It adds nothing to the picture. Marks that the
picture does not show clearly are therefore never counted as won.
"""

import math

import numpy as np

from . import imaging, linework, mark_meaning
from .design_modes import fitting
from .interpret import InterpretConfig
from .object_graph import GraphError
from .source_audit import BAND, _lab, _median3, scene

SIZES = (50, 75, 100, 125, 150, 200)
# The smallest size worth sewing, and the size that is advised.
PRACTICAL, ADVISED = 0.95, 0.985
# A larger size has to show at least this much more to be advised.
WORTH = 0.005
# An opening narrower than one thread closes. A clear one is twice as wide.
OPEN, CLEAR = 0.4, 0.8
# Color distance up to which an opening shows the cloth.
CLOTH = 14.0
# No size below this one was ever tried.
LEAST = 50
# Up to this size of a picture point its edge stays hidden below the thread.
POINT_MM = 0.25
# Separate shapes that one design may hold. More of them are refused, never dropped.
SHAPES = InterpretConfig.max_objects
# Memory of one conversion in MiB: a base, and shares for 1000 stitches, 1000 shapes and
# a million picture points. Fitted to 145 real conversions of 30 pictures, half of them
# are off by less than 50 MiB. One job may use JOB_MIB.
MEMORY, JOB_MIB = (280, 2.1, 65, 109), 768


def needs(shape, dots=False):
    """The factor by which this shape has to grow before one stitch can show it.

    Below 1 the shape could also be sewn that much smaller.
    """
    _, _, long, short = linework.bar(shape)
    wide = max(1e-6, min(short, 1.15 * linework._inscribed(shape)))
    line = max((linework.THREAD + linework.ROOM) / long, linework.NARROW / wide)
    if dots:
        # A single stitch draws a dot that is no longer than the stitch itself.
        dot = max(math.sqrt(linework.SEED / shape.area), linework.STITCH / long)
        return min(line, dot)
    return line


def _openings(v, largest):
    """(width in mm, still open) of every clear opening that shows the cloth.

    An opening counts when it is large enough at `largest`, the largest useful factor.
    So the set is the same for every size.
    """
    bare = ~v.ink & ~v.outside
    labels, counts = imaging.components(bare, diagonal=False)
    edge = np.unique(
        np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]])
    )
    s = labels.ravel()
    cloth = np.empty(v.rgb.shape[:2], dtype=bool)
    calm, paper = _median3(v.rgb), np.broadcast_to(v.paper, v.rgb.shape)
    for y in range(0, len(calm), BAND):
        # A large picture in Lab would need more memory than all else together.
        part = slice(y, y + BAND)
        cloth[part] = (
            np.linalg.norm(_lab(calm[part]) - _lab(paper[part]), axis=2) < CLOTH
        )
    del calm, paper
    cloth = np.kron(cloth, np.ones((v.k, v.k), dtype=bool))
    like = np.bincount(s, weights=cloth.ravel(), minlength=len(counts))
    covered = np.bincount(s, weights=v.sewn.ravel(), minlength=len(counts))
    room = np.zeros(len(counts))
    np.maximum.at(room, s, imaging.distance(bare, limit=40).ravel())
    width = 2 * room * v.unit
    good = (counts * (v.unit * largest) ** 2 >= 1) & (width * largest >= CLEAR)
    good &= like >= 0.6 * counts
    good[edge] = good[0] = False
    return [
        (float(width[j]), bool(covered[j] <= 0.5 * counts[j]))
        for j in np.flatnonzero(good)
    ]


def _stitches(document):
    """Stitches that grow with the area, with the length, and not at all."""
    by = dict(area=0, length=0, fixed=0)
    kind = {}
    for p in document["plans"]:
        name = p["object"]["technique"]
        kind[p["region"]] = (
            "area" if "fill" in name else "fixed" if name == "bean" else "length"
        )
    for c in document["commands"]:
        if c["op"] == "STITCH":
            by[kind.get(c["region"], "length")] += 1
    return by


def details(graph, rows):
    """(factor, sewn now) of each detail, and how many marks are left out of it."""
    dots = any(o.label == "small dot" for o in graph.objects)
    out, unclear, noise = [], 0, 0
    for o in graph.active:
        if o.kind != "mark":
            shape = linework.visible(o)
            if shape is not None and shape.area:
                out.append((needs(shape, dots), True))
    named = {o.id: o for o in graph.objects}
    for r in rows:
        if r["sewn"]:
            continue
        if r["meant"]:
            out.append((needs(linework.visible(named[r["object"]]), dots), False))
        elif r["meaning"] == "uncertain":
            unclear += 1
        else:
            noise += 1
    return out, unclear, noise


def _class(row, most):
    """What is known about a size, and why. Nothing here is a promise."""
    if not row["machines"] or row["fits_selected_hoop"] is False:
        return "unsupported", ["it is larger than the machine field"]
    if not row["estimated"]:
        return "converted", []
    if row["shapes"] > most:
        return "simplify", [
            f"about {row['shapes']} separate shapes, one design holds {most}"
        ]
    why = []
    if row["shapes"] > 0.9 * most:
        why.append(f"about {row['shapes']} of at most {most} separate shapes")
    if row["memory_mib"] > JOB_MIB:
        why.append("the conversion may need more time or memory than one job may use")
    return "estimated", why


def advise(raw, graph, document, *, sizes=SIZES, hoop=None, seen=None, rows=None):
    """One row per width, and the smallest practical and the advised width.

    `hoop` is (width, height) of the selected machine field. Sizes beyond it are listed
    as not fitting and never advised.
    """
    if hoop is not None and (len(hoop) != 2 or min(hoop) <= 0):
        raise GraphError("a hoop has a width and a height")
    if all(abs(size / graph.width_mm - 1) > 0.02 for size in sizes):
        # The converted size is the only measured one, so it always has a row.
        sizes = sorted((*sizes, round(graph.width_mm, 1)))
    v = seen or scene(raw, graph, document)
    if rows is None:
        rows = mark_meaning.classify(raw, graph, document, v)
    parts, unclear, noise = details(graph, rows)
    # Every mark that grows beyond one stitch becomes a shape, whatever it means.
    dots = any(o.label == "small dot" for o in graph.objects)
    named = {o.id: o for o in graph.objects}
    grown = [linework.visible(named[r["object"]]) for r in rows if not r["sewn"]]
    small = np.array([needs(g, dots) for g in grown if g is not None and g.area])
    x0, y0, x1, y1 = graph.source["crop_px"]
    points = (x1 - x0) * (y1 - y0) / 1e6
    holes = _openings(v, max(sizes) / graph.width_mm)
    # An opening that closed although it was wide enough has another cause than size.
    other = sum(not kept and width >= OPEN for width, kept in holes)
    holes = [q for q in holes if q[1] or q[0] < OPEN]
    thread = _stitches(document)
    ops = [c["op"] for c in document["commands"]]
    cuts, stops = ops.count("TRIM"), ops.count("COLOR_CHANGE")
    now = sum(sewn for _, sewn in parts)
    need = np.array([f for f, _ in parts] or [0.0])
    done = np.array([sewn for _, sewn in parts] or [True])
    width = np.array([w for w, _ in holes])

    def share(f):
        """(details, openings) shown at factor `f`."""
        # What is sewn now stays when the design grows, whatever the simple rule says.
        shown = (need <= f) | (done & (f >= 1))
        return int(shown.sum()), int((width * f >= OPEN).sum())

    total = max(1, len(parts)), len(holes)
    out = []
    for size in sizes:
        f = size / graph.width_mm
        shown, opened = share(f)
        w, h = size, graph.height_mm * f
        fits = [q for q in fitting(w, h) if q["fits"]]
        inside = hoop is None or (
            (w <= hoop[0] and h <= hoop[1]) or (h <= hoop[0] and w <= hoop[1])
        )
        stitches = round(thread["area"] * f**2 + thread["length"] * f + thread["fixed"])
        sewn = int(((need <= f) & done | done & (f >= 1)).sum())
        shapes = sewn + int((small <= f).sum()) if abs(f - 1) > 0.02 else now
        base, per_stitch, per_shape, per_point = MEMORY
        out.append(
            dict(
                width_mm=size,
                height_mm=round(h, 1),
                estimated=abs(f - 1) > 0.02,
                details_share=round(shown / total[0], 4),
                details_not_sewn=total[0] - shown,
                openings=total[1],
                openings_open=opened,
                unclear_marks=unclear,
                fits_selected_hoop=inside if hoop is not None else None,
                machines=[q["machine"] for q in fits],
                shapes=shapes,
                stitches=stitches,
                memory_mib=round(
                    base
                    + per_stitch * stitches / 1000
                    + per_shape * shapes / 1000
                    + per_point * points
                ),
                color_changes=stops,
                cuts=max(0, round(cuts * shown / max(1, now))),
                picture_point_mm=round(v.mm * f, 3),
                coarse_picture=v.mm * f > POINT_MM,
            )
        )
    for row in out:
        row["class"], row["reasons"] = _class(row, SHAPES)
    best = _choose(out, share, graph, total, hoop)
    notes = [
        "Only the size you convert is measured. The other sizes are estimates from "
        "the thread and stitch limits."
    ]
    if any(r["class"] == "simplify" for r in out):
        notes.append(
            "Where one design cannot hold all shapes, use a smaller size or divide the "
            "artwork. Nothing is left out without your decision"
        )
    if other:
        notes.append(f"{other} openings are closed for another reason than the size")
    if unclear:
        notes.append(f"{unclear} marks are unclear in the picture and not counted")
    if any(r["coarse_picture"] for r in out):
        notes.append(
            "Where the picture is marked as coarse, a larger size shows its points. "
            "It cannot add detail that the picture does not have"
        )
    return dict(
        sizes=out,
        details=total[0],
        openings=total[1],
        openings_closed_for_another_reason=other,
        noise_marks=noise,
        largest_useful_width_mm=round(graph.width_mm * POINT_MM / v.mm),
        notes=notes,
        **best,
    )


def _choose(rows, share, graph, total, hoop):
    """Smallest width with enough detail, and the width from which little is won."""
    ready = [r for r in rows if r["class"] in ("converted", "estimated")]
    # A size that may not finish is only named when there is no other one.
    ready = [r for r in ready if not r["reasons"]] or ready
    if not ready:
        return dict(minimum_width_mm=None, advised_width_mm=None, why="no size fits")
    top = max(r["width_mm"] for r in ready)

    def whole(size):
        a, b = share(size / graph.width_mm)
        return (a + b) / (total[0] + total[1])

    steps = [s for s in range(min(LEAST, int(top)), int(top) + 1, 5)]
    if top not in steps:
        steps.append(top)
    practical = next((s for s in steps if whole(s) >= PRACTICAL), None)
    advised = next(
        (
            s
            for s in steps
            if whole(s) >= ADVISED or practical and whole(top) - whole(s) < WORTH
        ),
        None,
    )
    why = f"{100 * whole(advised or top):.1f}% of the details and openings can be shown"
    if practical is None:
        why = (
            f"at most {100 * whole(top):.1f}% of the details and openings can be shown "
            "in this field. Divide the design, simplify it, or accept the loss"
        )
    return dict(
        minimum_width_mm=practical,
        advised_width_mm=max(advised, practical) if advised and practical else None,
        largest_width_mm=top,
        why=why,
    )
