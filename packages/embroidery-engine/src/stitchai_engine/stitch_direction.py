"""Straight rows against rows that follow a bent shape, measured on real stitches.

Curved rows are never chosen on their own. This module only says where they are safe,
how both versions compare and which one the numbers speak for. The user decides.
"""

import math
from collections import Counter
from dataclasses import replace

from . import curved_fill, linework
from .object_digitizer import TARGET, plan_object

# Smaller fills show no direction. Rows that already run within this angle of the shape
# gain nothing visible from bending.
LEAST_MM2 = 20.0
GAIN_DEG = 6.0
# Curved rows may cover this much less than straight ones as long as they reach the
# target of the engine as well.
LESS = 0.015
MORE_THREAD = 1.25


def _needles(plan):
    path = plan["layers"][0]["paths"][-1]
    return [(p["x_mm"], p["y_mm"]) for p in path["needle_positions"]]


def measure(o, plan, frame):
    """Quality of one planned fill, read from its needle points."""
    needles = _needles(plan)
    sizes = sorted(math.dist(a, b) for a, b in zip(needles, needles[1:]))
    area = o.polygon.area
    bare = o.polygon.difference(linework.imprint(needles)).buffer(-0.05).buffer(0.05)
    gaps = [g.area for g in getattr(bare, "geoms", [bare]) if g.area > 0.05]
    spots = Counter((math.floor(x * 2), math.floor(y * 2)) for x, y in needles)
    kinds = ["row"] * (len(needles) - 1)
    turned = curved_fill.alignment(o.polygon, needles, kinds, frame)
    return dict(
        status=plan["status"],
        coverage=round(plan["coverage"]["top"]["area_ratio"], 4),
        largest_gap_mm2=round(max(gaps, default=0.0), 3),
        gaps=len(gaps),
        stitches=len(sizes),
        stitches_per_mm2=round(len(sizes) / area, 3),
        thread_mm_per_mm2=round(math.fsum(sizes) / area, 3),
        shortest_mm=round(sizes[0], 2),
        median_mm=round(sizes[len(sizes) // 2], 2),
        longest_mm=round(sizes[-1], 2),
        most_needle_points_per_half_mm=max(spots.values()),
        reused_holes=len(needles) - len(set(needles)),
        # One object is one path in both versions.
        cuts_inside=0,
        degrees_off_the_shape=None if turned is None else round(turned, 1),
        issues=sorted({i["code"] for i in plan["issues"]}),
    )


def compare(o, plan=None):
    """Both versions of one fill, or the reason why there is only the straight one.

    `plan` is the finished straight plan, if the caller has it.
    """
    if o.polygon is None or o.intent.technique != "directional_fill":
        return dict(object=o.id, better="straight", why="not a fill")
    if o.polygon.area < LEAST_MM2:
        return dict(object=o.id, better="straight", why="too small to show a direction")
    try:
        guide = curved_fill.find(o.polygon)
        frame = curved_fill.Frame(o.polygon, guide, o.intent.spacing_mm)
    except curved_fill.NoGuide as error:
        return dict(object=o.id, better="straight", why=str(error))
    plan = plan or plan_object(o)
    row = dict(object=o.id, guide=[list(p) for p in guide.points])
    if not plan["layers"]:
        return dict(row, better="straight", why="the straight version has no stitches")
    bent = replace(o, intent=replace(o.intent, guide=guide.points))
    other = plan_object(bent)
    row["straight"] = measure(o, plan, frame)
    if "guide_not_sewn" in {i["code"] for i in other["issues"]}:
        return dict(row, better="straight", why="curved rows are not safe here")
    row["curved"] = measure(bent, other, frame)
    return dict(row, **_verdict(row["straight"], row["curved"]))


def _verdict(a, b):
    if b["status"] != "supported" and a["status"] == "supported":
        return dict(better="straight", why="curved rows fail a check of the engine")
    if b["coverage"] < min(TARGET, a["coverage"]) or b["coverage"] < (
        a["coverage"] - LESS - 0.03 * (a["coverage"] > 0.985)
    ):
        return dict(better="straight", why="curved rows cover less")
    most = max(4, a["most_needle_points_per_half_mm"])
    if b["most_needle_points_per_half_mm"] > most:
        return dict(
            better="straight", why="curved rows put more needle points together"
        )
    if b["largest_gap_mm2"] > max(0.3, 1.5 * a["largest_gap_mm2"]):
        return dict(better="straight", why="curved rows leave a larger gap")
    if b["thread_mm_per_mm2"] > MORE_THREAD * a["thread_mm_per_mm2"]:
        return dict(better="straight", why="curved rows need much more thread")
    off, now = a["degrees_off_the_shape"], b["degrees_off_the_shape"]
    if off is None or now is None or off - now < GAIN_DEG:
        return dict(better="straight", why="the rows already follow the shape")
    return dict(
        better="curved",
        why=f"rows follow the shape within {now:g} degrees instead of {off:g}",
    )
