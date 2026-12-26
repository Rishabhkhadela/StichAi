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
                stitches=round(
                    thread["area"] * f**2 + thread["length"] * f + thread["fixed"]
                ),
                color_changes=stops,
                cuts=max(0, round(cuts * shown / max(1, now))),
                picture_point_mm=round(v.mm * f, 3),
                coarse_picture=v.mm * f > POINT_MM,
            )
        )
    best = _choose(out, share, graph, total, hoop)
    notes = [
        "Only the size you convert is measured. The other sizes are estimates from "
        "the thread and stitch limits."
    ]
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
    ready = [r for r in rows if r["fits_selected_hoop"] is not False and r["machines"]]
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
