"""How closely the final stitches follow the picture, in millimeters.

Every number is read from source pixels and final needle positions. Nothing here reads
the interpreter's masks. A small deviation does not prove physical quality: thread
pull, cloth and tension are not part of a digital comparison.
"""

import math
from collections import Counter

import numpy as np
from shapely.geometry import shape

from . import imaging, stroke_graph
from .source_audit import audit, scene

THIN = 1.3


def _quantiles(values):
    if not len(values):
        return None
    v = np.asarray(values, dtype=float)
    return dict(
        median_mm=round(float(np.median(v)), 3),
        p95_mm=round(float(np.quantile(v, 0.95)), 3),
        largest_mm=round(float(v.max()), 3),
        samples=len(v),
    )


def _legs(document):
    here, out = None, []
    for c in document["commands"]:
        if c["op"] == "STITCH" and here is not None:
            out.append((*here, *c["point"]))
        if c["point"]:
            here = c["point"]
    return np.array(out, dtype=float).reshape(-1, 4)


def _to_legs(points, legs, reach=1.5):
    """Distance from each point to the nearest stitch, capped at `reach`."""
    out = np.full(len(points), reach)
    if not len(legs) or not len(points):
        return out
    cell = 2.0
    table = {}
    low = np.floor((np.minimum(legs[:, :2], legs[:, 2:]) - reach) / cell).astype(int)
    high = np.floor((np.maximum(legs[:, :2], legs[:, 2:]) + reach) / cell).astype(int)
    for i, ((a, b), (c, d)) in enumerate(zip(low.tolist(), high.tolist())):
        for x in range(a, c + 1):
            for y in range(b, d + 1):
                table.setdefault((x, y), []).append(i)
    home = np.floor(points / cell).astype(int)
    order = np.lexsort(home.T)
    edges = np.flatnonzero(np.any(np.diff(home[order], axis=0), axis=1)) + 1
    for group in np.split(order, edges):
        near = table.get(tuple(home[group[0]].tolist()))
        if not near:
            continue
        e = legs[near]
        a, d = e[:, :2], e[:, 2:] - e[:, :2]
        size = np.maximum((d**2).sum(axis=1), 1e-12)
        for part in np.array_split(group, max(1, len(group) // 256)):
            p = points[part][:, None] - a[None]
            t = np.clip((p * d[None]).sum(axis=2) / size[None], 0, 1)
            gap = np.hypot(*(p - t[..., None] * d[None]).transpose(2, 0, 1))
            out[part] = np.minimum(out[part], gap.min(axis=1))
    return out


def _centerlines(v, legs):
    """Distance from the middle of each thin source line to the needle path."""
    room = imaging.distance(v.ink) * v.unit
    skeleton, _, _ = stroke_graph.thin(np.pad(v.ink, 1))
    skeleton, _ = stroke_graph.restore(skeleton[1:-1, 1:-1], v.ink, room / v.unit)
    skeleton = skeleton & (2 * room <= THIN)
    ys, xs = np.nonzero(skeleton)
    if len(ys) < 20:
        return None
    x, y = v.place(xs + 0.5, ys + 0.5)
    points = np.stack([x, y], axis=1)
    # Two passes on both sides of a line have their middle on the line. Allow half of
    # the drawn width beyond one thread before a distance counts as an error.
    spare = np.maximum(0, room[ys, xs] - 0.2)
    gap = np.maximum(0, _to_legs(points, legs) - spare)
    out = _quantiles(gap)
    out["line_length_mm"] = round(len(ys) * v.unit, 1)
    out["within_0.2_mm"] = round(float((gap <= 0.2).mean()), 4)
    return out


def _boundary(v):
    """Distance between the outlines of broad source areas and of the sewn thread."""
    # Shine on thread leaves pale specks. They are not openings with an outline.
    ink, _ = imaging.fill_small_holes(v.ink, int(1.0 / v.unit**2))
    broad = imaging.opening(ink, 0.5 * THIN / v.unit)
    near = imaging.dilate(broad, 1.5 / v.unit)
    pad = np.pad(ink, 1)
    inner = pad[2:, 1:-1] & pad[:-2, 1:-1] & pad[1:-1, 2:] & pad[1:-1, :-2]
    edge = ink & ~inner & imaging.dilate(broad, 1.5) & ~v.outside
    if edge.sum() < 20:
        return None
    # Needle holes leave tiny teeth along satin. They are not a moved outline.
    solid = imaging.closing(v.sewn & near, 0.2 / v.unit)
    reach = int(math.ceil(1.5 / v.unit))
    out = imaging.distance(~solid, limit=reach) - imaging.distance(solid, limit=reach)
    gap = np.abs(out[edge]) * v.unit
    gap = np.maximum(0, gap - 0.5 * v.unit)
    return _quantiles(gap)


def _overlap(graph, document):
    """Area that different objects sew twice, beyond the declared tucks."""
    from shapely import STRtree

    byid = {o.id: o for o in graph.objects}
    plans = [
        (p["object"]["id"], shape(p["compensated"]))
        for p in document["plans"]
        if p["layers"]
    ]
    solid = [
        (k, g) for k, g in plans if byid[k].kind not in ("line_drawing", "lattice")
    ]
    if not solid:
        return dict(shared_mm2=0.0, share=0.0)
    tree = STRtree([g for _, g in solid])
    shared = 0.0
    for i, (_, g) in enumerate(solid):
        for j in tree.query(g).tolist():
            if j > i:
                shared += g.intersection(solid[j][1]).area
    total = math.fsum(g.area for _, g in solid)
    return dict(shared_mm2=round(shared, 2), share=round(shared / max(total, 1e-9), 4))


def _direction(v, legs, document, clear=0.45):
    """Angle between visible thread relief and the rows sewn on it.

    Only broad row fills count. On a narrow satin column the picture shows the ridge
    along the column, which says nothing about single threads.
    """
    from shapely import contains_xy, union_all

    rows = [
        shape(p["compensated"]).buffer(-0.6)
        for p in document["plans"]
        if p["layers"] and p["strategy"] == "tatami"
    ]
    if not rows:
        return None
    strength = np.abs(v.rgb - v.paper).max(axis=2) / 255
    fine = strength - imaging.gaussian(strength, 2.0)
    way, sure = imaging.orientation(fine, sigma=0.6, spread=2.0)
    level = np.sqrt(imaging.gaussian(fine**2, 2.0))
    ink = v.ink[v.k // 2 :: v.k, v.k // 2 :: v.k][: way.shape[0], : way.shape[1]]
    deep = imaging.distance(ink) > 2.0
    good = deep & (sure[: ink.shape[0], : ink.shape[1]] > clear)
    good &= level[: ink.shape[0], : ink.shape[1]] > 0.012
    ys, xs = np.nonzero(good)
    if len(ys) < 50 or not len(legs):
        return None
    middle = (legs[:, :2] + legs[:, 2:]) / 2
    x, y = v.place((xs + 0.5) * v.k, (ys + 0.5) * v.k)
    points = np.stack([x, y], axis=1)
    inside = contains_xy(union_all(rows), x, y)
    points, ys, xs = points[inside], ys[inside], xs[inside]
    if len(points) < 50:
        return None
    if len(points) > 6000:
        points = points[:: len(points) // 6000 + 1]
        ys, xs = (q[:: len(q) // 6000 + 1] for q in (ys, xs))
    n = min(len(points), len(ys))
    turn = np.empty(n)
    size = np.hypot(*(legs[:, 2:] - legs[:, :2]).T)
    long = size > 0.8
    middle, d = middle[long], (legs[:, 2:] - legs[:, :2])[long]
    if not len(middle):
        return None
    for part in np.array_split(np.arange(n), max(1, n // 200)):
        gap = ((points[part][:, None] - middle[None]) ** 2).sum(axis=2)
        e = d[gap.argmin(axis=1)]
        u = way[ys[part], xs[part]]
        cross = np.abs(e[:, 0] * -u[:, 1] - e[:, 1] * u[:, 0])
        dot = np.abs(e[:, 0] * u[:, 0] - e[:, 1] * u[:, 1])
        turn[part] = np.degrees(np.arctan2(cross, dot))
    return dict(
        samples=int(n),
        median_deg=round(float(np.median(turn)), 1),
        within_25_deg=round(float((turn <= 25).mean()), 3),
    )


def measure(raw, graph, document):
    """All fidelity numbers for one finished document, plus the source audit."""
    v = scene(raw, graph, document)
    found = audit(raw, graph, document, v)
    legs = _legs(document)
    sizes = np.hypot(*(legs[:, 2:] - legs[:, :2]).T) if len(legs) else np.zeros(1)
    plans = document["plans"]
    active = [o for o in graph.objects if o.review != "excluded"]
    return dict(
        method="source-fidelity-1",
        objects=dict(
            listed=len(graph.objects),
            sewn=sum(bool(p["layers"]) for p in plans),
            omitted_for_review=sum(
                not p["layers"] and p["object"]["kind"] == "mark" for p in plans
            ),
            refused=sum(
                not p["layers"] and p["object"]["kind"] != "mark" for p in plans
            ),
            left_out=len(graph.objects) - len(active),
        ),
        families=dict(
            sorted(
                Counter(p["object"]["technique"] for p in plans if p["layers"]).items()
            )
        ),
        openings=dict(
            found=found["openings"],
            kept=found["openings_kept"],
            in_picture=found["openings_in_picture"],
            open_area_kept=found["open_area_kept"],
        ),
        centerline=_centerlines(v, legs),
        boundary=_boundary(v),
        missing_share=found["missing_share"],
        extra_share=found["extra_share"],
        wrong_color_share=found["wrong_color_share"],
        wrong_color_share_with_edges=found["wrong_color_share_with_edges"],
        lost_marks=len(found["lost_marks"]),
        overlap=_overlap(graph, document),
        direction=_direction(v, legs, document),
        stitch_mm=dict(
            shortest=round(float(sizes.min()), 3), longest=round(float(sizes.max()), 3)
        ),
        not_measured="thread pull, cloth and tension. Modeled only, not sewn",
    ), found
