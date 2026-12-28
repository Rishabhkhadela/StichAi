"""Turn an object graph into native STAI plans. Every stitch is validated here."""

import math
from collections import Counter
from dataclasses import asdict, fields, replace
from hashlib import sha256

import numpy as np
from shapely import STRtree
from shapely.geometry import (
    LineString,
    MultiLineString,
    MultiPoint,
    Point,
    mapping,
    shape,
)

from . import column_satin, curved_fill, direction_fill, hidden_ways, linework
from .layered import Settings, StitchLayer
from .object_graph import Stroke
from .object_order import HIDDEN
from .stitch_models import StitchCommand, StitchPath, StitchPathStatistics, StitchPoint
from .travel import Travel

TARGET = 0.95
LINES = ("double_running", "running", "bean")
# Below this area in square millimeters more row directions are tried.
SMALL = 12.0
# Below this area a plain mark is a handful of stitches.
DOT = 6.0
# The run below the edge of an object with `close_edge`: how far inside it lies, and the
# radius of the narrow tips that it leaves out. The first one that is enough is taken.
EDGES = ((0.15, 0.05), (0.12, 0.1), (0.1, 0.1))
FILLED = ("satin", "radial_satin", "directional_fill")
# Rounds in which the order search learns which hidden ways exist.
ROUNDS = 3
# How often one exact segment may repeat within a declared technique.
REPEATS = dict(running=2, double_running=2, bean=6, satin=3, tatami=3)


def region_id(o):
    return f"region-{o.id}"


def color_id(color):
    return f"color-{color}"


def _path(o, needles, stitch_type, source):
    region, color = region_id(o), color_id(o.color)
    points = [StitchPoint(float(x), float(y)) for x, y in needles]
    sizes = sorted(math.dist(a, b) for a, b in zip(needles, needles[1:]))
    middle = len(sizes) // 2
    median = (
        sizes[middle] if len(sizes) % 2 else (sizes[middle - 1] + sizes[middle]) / 2
    )
    bins = Counter(str(math.floor(s)) for s in sizes)
    stats = StitchPathStatistics(
        needle_position_count=len(points),
        stitch_movement_count=len(sizes),
        total_stitched_length_mm=math.fsum(sizes),
        minimum_stitch_length_mm=sizes[0],
        maximum_stitch_length_mm=sizes[-1],
        mean_stitch_length_mm=math.fsum(sizes) / len(sizes),
        median_stitch_length_mm=median,
        length_distribution=tuple(sorted(bins.items(), key=lambda v: int(v[0]))),
        short_stitch_count=sum(s < 0.5 - 1e-9 for s in sizes),
        long_stitch_count=sum(s > 7 + 1e-9 for s in sizes),
        zero_length_movement_count=0,
        maximum_geometry_deviation_mm=0.0,
        closed=needles[0] == needles[-1],
        entry_point=points[0],
        exit_point=points[-1],
    )
    return StitchPath(
        path_id=f"stitchpath-{o.id}",
        stitch_type=stitch_type,
        source_region_id=region,
        color_id=color,
        provenance=source,
        source_polyline_mm=(tuple(needles[0]), tuple(needles[-1])),
        # The order of stitches carries hidden travel. It must not be reversed.
        closed=False,
        needle_positions=tuple(points),
        commands=tuple(StitchCommand("STITCH", p, region, color) for p in points[1:]),
        statistics=stats,
    )


def _whole(polygon):
    """Largest part of a corridor. Several parts mean several drawings."""
    if polygon.geom_type == "Polygon":
        return polygon
    raise ValueError("line corridor has separate parts")


def _ribbons(o):
    return [
        column_satin.Ribbon(
            s.a, s.b, np.array(s.points, dtype=float), np.array(s.widths) / 2
        )
        for s in o.strokes
    ]


def _lines(o):
    return [
        linework.Line(s.a, s.b, s.points, float(np.median(s.widths))) for s in o.strokes
    ]


def _attempt(o, technique, near, spacing, turn=0.0):
    """Return (needles, kinds, permitted polygon, stitch type, strategy, report)."""
    if technique in LINES:
        cfg = linework.LineConfig(technique=technique, spread=o.intent.spread_mm)
        needles, guard, _, report = linework.digitize(_lines(o), cfg, near=near)
        return needles, None, _whole(guard), technique, "running", report
    polygon = o.polygon
    if polygon is None:
        raise ValueError("no filled area for this technique")
    if technique in ("satin", "radial_satin"):
        cfg = column_satin.ColumnConfig(spacing=spacing)
        needles, kinds, report = column_satin.digitize(
            _ribbons(o), polygon, cfg, near=near
        )
        return needles, kinds, polygon, "satin", "satin", report
    if technique == "directional_fill":
        cfg = direction_fill.FillConfig(
            angle=(o.intent.angle_deg or 0.0) + turn,
            pitch=spacing,
            foundation=o.intent.foundation,
        )
        frame = None
        if o.intent.guide:
            guide = curved_fill.Guide(o.intent.guide)
            frame = curved_fill.Frame(polygon, guide, spacing)
            cfg = replace(cfg, length=round(frame.length, 2))
        needles, kinds, report = direction_fill.digitize(
            polygon, cfg, near=near, frame=frame
        )
        if frame:
            report["rows_follow_a_guide"] = dict(
                points=[list(p) for p in guide.points],
                shortest_scale=round(frame.shrink, 3),
                longest_scale=round(frame.grow, 3),
            )
        return needles, kinds, polygon, "tatami", "tatami", report
    raise ValueError("no stitches requested")


class _Below:
    """Stitches placed before the visible ones, joined by travel inside the shape."""

    def __init__(self, polygon):
        self.polygon = polygon
        self.router = Travel(polygon)
        self.points = []
        self.made = []

    def _append(self, points):
        for p in points:
            if self.points and p == self.points[-1]:
                continue
            if self.points:
                size = math.dist(self.points[-1], p)
                leg = LineString((self.points[-1], p))
                if not 0.5 - 1e-9 <= size <= 7 or not self.polygon.covers(leg):
                    return False
            self.points.append(p)
        return True

    def reach(self, goal):
        """Travel in lattice steps. Undone completely when it cannot arrive."""
        if not self.points or self.points[-1] == goal:
            return True
        mark = len(self.points)
        steps = self.router.path(self.points[-1], goal)
        if steps and self._append(steps[1:]) and self.points[-1] == goal:
            return True
        del self.points[mark:]
        return False

    def add(self, points):
        mark = len(self.points)
        if self.reach(points[0]) and self._append(points):
            self.made.append(len(self.points) - mark)
            return True
        del self.points[mark:]
        return False

    def add_outline(self, insets, tip=0.2, shortest=2.5):
        """A run beside the outline, as close to the edge as it can be sewn."""
        for inset in insets:
            # Opening removes hairpin tips that a run could not turn around in.
            inner = self.polygon.buffer(-inset - tip, quad_segs=4)
            inner = inner.buffer(tip, quad_segs=4)
            for g in getattr(inner, "geoms", [inner]):
                if g.is_empty:
                    continue
                for ring in (g.exterior, *g.interiors):
                    if ring.length > shortest:
                        outline = list(ring.simplify(0.04).coords)
                        steps = column_satin.divide(outline, self.polygon)
                        if steps:
                            self.add(steps)
            if self.made:
                break

    def before(self, needles, kinds):
        """The whole path, or None when nothing was placed or it cannot join."""
        if not self.points or not self.reach(needles[0]):
            return None
        path = [*self.points, *needles[1:]]
        return path, ["walk"] * (len(self.points) - 1) + list(kinds)


def _repair(needles, kinds, polygon, spacing, edge=None):
    """Sew bare spots and the edge first, below the visible stitches.

    The visible path is kept point for point. `edge` is one of `EDGES`.
    """
    thread = linework.imprint(needles)
    bare = polygon.difference(thread)
    spots = bare.buffer(-0.06).buffer(0.3, quad_segs=2).intersection(polygon)
    parts = [
        g
        for g in getattr(spots, "geoms", [spots])
        if g.geom_type == "Polygon" and g.area > 0.3
    ]
    parts = sorted(parts, key=lambda g: -g.area)[:60]
    below = _Below(polygon)
    if edge:
        below.add_outline(edge[:1], edge[1], 2.0)
    else:
        below.add_outline((0.25, 0.4))
    here = below.points[-1] if below.points else needles[0]
    while parts:
        g = min(parts, key=lambda g: g.distance(Point(here)))
        parts.remove(g)
        cfg = direction_fill.FillConfig(pitch=spacing, angle=_long_axis(g))
        try:
            rows, *_ = direction_fill.digitize(g.simplify(0.02), cfg, near=here)
        except ValueError:
            continue
        if below.add(rows):
            here = below.points[-1]
    return below.before(needles, kinds)


def _calmer(o, technique, near, pitch, turn, fabric):
    """The same technique a little wider, where many stitches would end on one spot.

    A few hundredths of a millimeter move the landings of neighbors apart. Returns
    (spacing, attempt, repaired), or None if that does not help.
    """
    for wider in (0.02, 0.05):
        wide = round(pitch + wider, 2)
        try:
            got, repaired = _attempt(o, technique, near, wide, turn), False
            if 0.6 <= got[5]["area_ratio"] < TARGET + 0.004:
                got, repaired = _repaired(o, got, wide)
            if fabric:
                *path, under = _foundation(*got[:3], got[4], fabric)
                got = (*path, *got[2:5], dict(got[5], fabric_foundation=under))
            got = (*got, _checked(o, *got[:5]))
        except ValueError:
            continue
        if got[5]["area_ratio"] >= TARGET and not got[6][2]:
            return wide, got, repaired
    return None


def _repaired(o, got, pitch):
    """The attempt with the best repair, if one covers more. Returns (it, changed)."""
    best = got
    for edge in EDGES if o.intent.close_edge else (None,):
        fixed = _repair(got[0], got[1], got[2], pitch, edge)
        if fixed:
            report = _measure(fixed[0], got[2], got[5])
            if report["area_ratio"] > best[5]["area_ratio"]:
                best = (*fixed, *got[2:5], report)
        if best[5]["area_ratio"] >= TARGET:
            break
    return best, best is not got


def _foundation(needles, kinds, polygon, strategy, fabric):
    """Fabric foundation: an edge run, and rows across the fill for loose cloth."""
    if strategy == "satin" and not fabric["rows"]:
        # Every satin column already starts with a run along its center.
        return needles, kinds, "center run"
    below = _Below(polygon)
    below.add_outline((fabric["inset_mm"], 0.4, 0.3))
    name = "edge run" if below.made else None
    if fabric["rows"]:
        count = len(below.made)
        legs = np.diff(np.array(needles, dtype=float), axis=0)
        size = np.hypot(*legs.T)
        turn = np.arctan2(legs[:, 1], legs[:, 0])
        # Doubling the angle makes opposite rows count as one direction.
        along = 0.5 * math.atan2(
            (size * np.sin(2 * turn)).sum(), (size * np.cos(2 * turn)).sum()
        )
        for row in _across(polygon, along + math.pi / 2, fabric):
            below.add(row)
        if len(below.made) > count:
            name = "edge run and cross rows" if name else "cross rows"
    got = below.before(needles, kinds) if name else None
    if got:
        return *got, name
    return needles, kinds, "center run" if strategy == "satin" else None


def _across(polygon, angle, fabric):
    """Widely spaced rows, alternating in direction, inside the inset shape."""
    inner = polygon.buffer(-fabric["inset_mm"])
    if inner.is_empty:
        return
    u = np.array([math.cos(angle), math.sin(angle)])
    v = np.array([-u[1], u[0]])
    ring = np.array(inner.envelope.exterior.coords)
    lo, hi = (ring @ v).min(), (ring @ v).max()
    a, b = (ring @ u).min() - 1, (ring @ u).max() + 1
    flip = False
    level = lo + 0.5 * ((hi - lo) % fabric["pitch_mm"] or fabric["pitch_mm"])
    while level < hi:
        chord = LineString((a * u + level * v, b * u + level * v)).intersection(inner)
        spans = [
            sorted(g.coords, key=lambda p: float(np.dot(p, u)))
            for g in getattr(chord, "geoms", [chord])
            if g.geom_type == "LineString" and g.length > 1
        ]
        for span in sorted(spans, key=lambda s: float(np.dot(s[0], u)), reverse=flip):
            p, q = np.array(span[0]), np.array(span[-1])
            if flip:
                p, q = q, p
            n = max(1, math.ceil(math.dist(p, q) / fabric["length_mm"]))
            row = [
                tuple(float(c) for c in np.round((p + (q - p) * k / n) * 10) / 10)
                for k in range(n + 1)
            ]
            yield [w for k, w in enumerate(row) if not k or w != row[k - 1]]
        flip = not flip
        level += fabric["pitch_mm"]


def _long_axis(g):
    p = list(g.minimum_rotated_rectangle.exterior.coords)
    a, b = max(zip(p[:2], p[1:3]), key=lambda e: math.dist(*e))
    return math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))


def _measure(needles, polygon, report):
    """Coverage of the final path. The generator's own estimate is replaced."""
    thread = linework.imprint(needles)
    inside = thread.intersection(polygon).area
    bare = polygon.difference(thread).buffer(-0.02).buffer(0.02)
    sizes = [math.dist(a, b) for a, b in zip(needles, needles[1:])]
    return dict(
        report,
        stitches=len(sizes),
        area_ratio=inside / polygon.area,
        overflow_area_mm2=max(0.0, thread.area - inside),
        uncovered_area_mm2=polygon.area - inside,
        uncovered_patches=sorted(
            (
                dict(area_mm2=g.area, at_mm=tuple(g.representative_point().coords[0]))
                for g in getattr(bare, "geoms", [bare])
                if g.area > 0.15
            ),
            key=lambda v: -v["area_mm2"],
        )[:40],
        minimum_stitch_mm=min(sizes),
        maximum_stitch_mm=max(sizes),
    )


def _is_dot(o):
    """A small mark, where a few stitches decide."""
    return o.polygon is not None and o.polygon.area < DOT


def _bar(o, turn, inset):
    """The same mark with its satin turned: one short bar across the whole mark."""
    t = math.radians(turn)
    u = np.array([math.cos(t), math.sin(t)])
    n = np.array([-u[1], u[0]])
    ring = np.array(o.polygon.exterior.coords)
    along, across = ring @ u, ring @ n
    ends = along.min() + inset, along.max() - inset
    middle = n * (across.min() + across.max()) / 2
    points = tuple(
        tuple(np.round(middle + u * v, 4).tolist()) for v in np.linspace(*ends, 5)
    )
    wide = round(float(np.ptp(across)), 4)
    return replace(o, strokes=(Stroke(0, 1, points, (wide,) * 5),))


def _dot(o, near, fabric):
    """On a mark this small four or five stitches decide. Try every direction.

    The target stays the same. Returns nothing when no direction reaches it.
    """
    ring = np.array(o.polygon.exterior.coords)
    around = [int(f * len(ring)) for f in (0, 0.5, 0.25, 0.75)]
    starts = [near, *(tuple(ring[k].tolist()) for k in around)]
    kinds = ("satin", 0.15), ("satin", 0.3), ("directional_fill", 0)
    step = 15
    if o.intent.close_edge:
        # The closer edge does what many more directions did before.
        starts, step = starts[:2], 30
    ways, between = [
        [
            (first + turn, *kind, pitch)
            for turn in range(0, 180, step)
            for kind in kinds
            for pitch in pitches
        ]
        for first, pitches in ((0, (0.4, 0.34, 0.3)), (7.5, (0.44, 0.4, 0.37)))
    ]
    most = 0.0
    for count, start in enumerate(starts):
        # Another start adds a few hundredths at most. What is farther off stays so.
        if count and most < TARGET - (0.05 if count == 1 else 0.02):
            break
        close = []
        for turn, technique, inset, pitch in ways:
            line = technique == "satin"
            one, rows = (_bar(o, turn, inset), 0.0) if line else (o, float(turn))
            try:
                got = _attempt(one, technique, start, pitch, rows)
                if got[5]["area_ratio"] < 0.6:
                    continue
                got, _ = _repaired(o, got, pitch)
                most = max(most, got[5]["area_ratio"])
                if got[5]["area_ratio"] >= TARGET - 0.05:
                    close.append((turn, technique, inset, pitch))
                if got[5]["area_ratio"] < TARGET:
                    continue
                if fabric:
                    *path, under = _foundation(*got[:3], got[4], fabric)
                    report = dict(got[5], fabric_foundation=under)
                    got = (*path, *got[2:5], report)
                got = (*got, _checked(one, *got[:5]))
            except ValueError:
                continue
            if not got[6][2]:
                return technique, float(turn), pitch, got
        # Another start changes little. Only a near miss is worth a second look, and
        # the directions in between: once in full, then with rows alone.
        ways = close + [way for way in between if way not in close]
        between = [way for way in between if way[1] == "directional_fill"]
    return None


def plan_object(o, *, near=None, fabric=None):
    """Digitize one object. Fallbacks and refusals are always recorded."""
    if o.intent.guide:
        return _guided(o, near, fabric)
    return _planned(o, near, fabric)


def holds(o, plan):
    """Whether the technique of an older plan still sews this changed object completely.

    One quick try. It answers for a proposal, the real plan is made later.
    """
    used = [t for t in plan["object"]["attempts"] if t.get("full")]
    if not used or o.intent.guide:
        return False
    way = next(
        (t for t in used if t["technique"] == plan["object"]["technique"]), used[-1]
    )
    technique, pitch = way["technique"], way["spacing_mm"]
    try:
        got = _attempt(o, technique, None, pitch, way["turned_deg"])
        if technique in LINES:
            full = got[5]["missing_length_mm"] < 0.5
        else:
            if 0.6 <= got[5]["area_ratio"] < TARGET + 0.004:
                got, _ = _repaired(o, got, pitch)
            full = got[5]["area_ratio"] >= TARGET
        # Refuses what no machine could sew.
        return full and not _checked(o, *got[:5])[2]
    except ValueError:
        return False


def _guided(o, near, fabric):
    """Rows along the chosen line. If they cannot be sewn, straight rows wait for review."""
    why, good = [], None
    # Rows a little closer together are better than extra thread below the edge.
    for closer in (0.0, 0.02, 0.04, 0.06):
        pitch = round(max(0.3, o.intent.spacing_mm - closer), 2)
        alone = replace(o.intent, alternatives=(), spacing_mm=pitch)
        plan = _planned(replace(o, intent=alone), near, fabric)
        tries = plan["object"]["attempts"]
        why += tries
        codes = {i["code"] for i in plan["issues"]}
        if not plan["layers"] or codes - {"needs_confirmation"}:
            continue
        good = good or plan
        if not any(t.get("repaired") for t in tries if t.get("full")):
            good = plan
            break
    if good:
        good["object"]["attempts"] = why
        return good
    plan = _planned(replace(o, intent=replace(o.intent, guide=())), near, fabric)
    plan["issues"].append(
        dict(
            code="guide_not_sewn",
            message="rows along the chosen line are not safe here, straight rows are shown",
        )
    )
    plan["status"] = "review"
    plan["object"]["attempts"] = [*why, *plan["object"]["attempts"]]
    return plan


def _planned(o, near, fabric):
    tries = []
    if o.kind == "mark":
        need = o.minimum_design_width_mm
        size = f" It needs a design at least {need:g} mm wide." if need else ""
        return _refused(o, [dict(error="smaller than one stitch." + size)])
    best = None
    spacing = o.intent.spacing_mm
    order = []
    for technique in dict.fromkeys([o.intent.technique, *o.intent.alternatives]):
        order.append((technique, spacing, 0.0))
        if technique not in LINES and spacing > 0.34:
            # Tighter rows rescue a near miss on small pieces.
            order += [(technique, 0.34, 0.0), (technique, 0.3, 0.0)]
        if technique == "directional_fill" and not o.intent.guide:
            order += [(technique, 0.34, 90.0), (technique, 0.34, 45.0)]
            if o.polygon is not None and o.polygon.area < SMALL:
                # On a few square millimeters the ends of the rows decide.
                turns = (
                    (30, 60, 120, 150) if o.intent.close_edge else range(15, 180, 15)
                )
                order += [
                    (technique, pitch, float(turn))
                    for turn in turns
                    for pitch in (0.4, 0.3)
                ]
    seen = {}
    for technique, pitch, turn in order:
        line = technique in LINES
        if (pitch, turn) != (spacing, 0.0) and not 0.88 <= seen.get(
            technique, 0
        ) < TARGET:
            continue
        try:
            got = _attempt(o, technique, near, pitch, turn)
            repaired = False
            if not line and 0.6 <= got[5]["area_ratio"] < TARGET + 0.004:
                got, repaired = _repaired(o, got, pitch)
            if fabric and not line:
                *path, under = _foundation(*got[:3], got[4], fabric)
                report = dict(got[5], fabric_foundation=under)
                got = (*path, *got[2:5], report)
            got = (*got, _checked(o, *got[:5]))
        except ValueError as error:
            tries.append(dict(technique=technique, error=str(error)))
            continue
        if got[6][2] and not line and got[5]["area_ratio"] >= TARGET:
            calm = _calmer(o, technique, near, pitch, turn, fabric)
            if calm:
                pitch, got, repaired = calm
        report = got[5]
        ratio = report.get("area_ratio", 1.0)
        full = report["missing_length_mm"] < 0.5 if line else ratio >= TARGET
        seen[technique] = 0 if line else max(ratio, seen.get(technique, 0))
        tries.append(
            dict(
                technique=technique,
                spacing_mm=pitch,
                turned_deg=turn,
                ratio=round(ratio, 5),
                full=full,
                repaired=repaired,
            )
        )
        # A line where satin was wanted is honest but thinner than the artwork.
        wanted = not line or o.intent.technique in LINES
        # Many landings on one spot ask for another look at the other techniques.
        score = (
            full and wanted and not got[6][2],
            full and wanted,
            0.5 if line else ratio,
        )
        if best is None or score > best[0]:
            best = (score, technique, got, full, pitch)
        if score[0]:
            break
    if best is not None and not best[3] and best[1] not in LINES and _is_dot(o):
        found = _dot(o, near, fabric)
        if found:
            technique, turn, pitch, got = found
            ratio = got[5]["area_ratio"]
            best = ((True, True, ratio), technique, got, True, pitch)
            tries.append(
                dict(
                    technique=technique,
                    spacing_mm=pitch,
                    turned_deg=turn,
                    ratio=round(ratio, 5),
                    full=True,
                    repaired=True,
                )
            )
    if best is None:
        return _refused(o, tries)
    _, technique, got, full, spacing = best
    needles, kinds, polygon, stitch_type, strategy, report, checked = got
    issues = []
    line = technique in LINES
    if not full:
        issues.append(
            dict(
                code="line_detail_missing" if line else "coverage_below_target",
                message=(
                    f"{report['missing_length_mm']:.2f} mm of line not reached"
                    if line
                    else f"thread covers {report['area_ratio']:.1%} of this object"
                ),
            )
        )
    elif line and o.intent.technique not in LINES:
        issues.append(
            dict(
                code="simplified_to_line",
                message="too narrow for satin here, so only its center line is sewn",
            )
        )
    if o.review == "needs_confirmation":
        issues.append(
            dict(
                code="needs_confirmation", message="; ".join(o.reasons) or "unconfirmed"
            )
        )
    return _build(
        o,
        needles,
        kinds,
        polygon,
        stitch_type,
        strategy,
        report,
        issues,
        tries,
        technique,
        spacing,
        checked,
    )


def _record(layer):
    """The same record as `asdict`, without copying every single number."""

    def point(p):
        return dict(x_mm=p.x_mm, y_mm=p.y_mm)

    paths = []
    for path in layer.paths:
        row = {f.name: getattr(path, f.name) for f in fields(path)}
        row["needle_positions"] = tuple(map(point, path.needle_positions))
        row["commands"] = tuple(
            dict(
                command_type=c.command_type,
                point=None if c.point is None else point(c.point),
                source_region_id=c.source_region_id,
                color_id=c.color_id,
            )
            for c in path.commands
        )
        row["statistics"] = asdict(path.statistics)
        paths.append(row)
    return {f.name: getattr(layer, f.name) for f in fields(layer)} | dict(
        paths=tuple(paths)
    )


def _build(
    o,
    needles,
    kinds,
    polygon,
    stitch_type,
    strategy,
    report,
    issues,
    tries,
    technique,
    spacing,
    checked,
):
    layer, stats, errors = checked
    if errors:
        issues = [*issues, dict(code="density", message=errors[0])]
    if strategy == "running":
        coverage = dict(area_ratio=report["footprint_ratio"])
    else:
        coverage = dict(
            area_ratio=report["area_ratio"],
            uncovered_area_mm2=report["uncovered_area_mm2"],
            overflow_area_mm2=report["overflow_area_mm2"],
        )
    walk = None if kinds is None else kinds.count("walk")
    return dict(
        status="review" if issues else "supported",
        region=region_id(o),
        color=color_id(o.color),
        strategy=strategy,
        profile=asdict(Settings()),
        experimental=False,
        original=mapping(polygon),
        compensated=mapping(polygon),
        insets=[],
        original_paths=[],
        layers=[_record(layer)],
        selection="object-graph",
        strategies=["NONE"],
        coverage=dict(top=coverage),
        statistics=stats,
        footprint=None,
        issues=issues,
        compensation_vectors=[],
        neighbor_check="declared",
        object=dict(
            id=o.id,
            label=o.label,
            kind=o.kind,
            technique=technique,
            spacing_mm=spacing,
            embedded_foundation_stitches=walk,
            attempts=tries,
            report={k: v for k, v in report.items() if k != "settings"},
            settings=report["settings"],
        ),
    )


def _checked(o, needles, kinds, polygon, stitch_type, strategy):
    """Independent stitch checks. A hard error disqualifies the technique."""
    from .layered_validation import validate

    path = _path(o, needles, stitch_type, "object-graph")
    layer = StitchLayer(
        order=0,
        strategy=strategy,
        role="TOP_STITCH",
        paths=(path,),
        permitted_geometry=mapping(polygon),
    )
    stats, errors = validate(
        polygon,
        polygon,
        [layer],
        Settings(),
        region_id(o),
        color_id(o.color),
        None,
        None,
        repeats=REPEATS[stitch_type],
    )
    soft = [e for e in errors if e == "penetration concentration advisory"]
    if len(soft) != len(errors):
        raise ValueError(
            "stitch check failed: " + ", ".join(sorted(set(errors) - set(soft)))
        )
    return layer, stats, soft


def _from(o, plan, near, fabric):
    """The plan of a line drawing that begins at its end closest to `near`.

    `plan` is its first plan, made without a wish for the start.
    """
    tried = [t["technique"] for t in plan["object"]["attempts"]]
    if set(tried) <= set(LINES) and linework.same_start(_lines(o), near):
        return plan
    moved = plan_object(o, near=near, fabric=fabric)
    return moved if moved["status"] == plan["status"] else plan


def _refused(o, tries):
    polygon = o.polygon
    if polygon is None:
        s = o.strokes[0]
        polygon = LineString(s.points).buffer(0.2)
    return dict(
        status="unsupported",
        region=region_id(o),
        color=color_id(o.color),
        strategy="none",
        profile=asdict(Settings()),
        experimental=False,
        original=mapping(polygon),
        compensated=mapping(polygon),
        insets=[],
        original_paths=[],
        layers=[],
        selection="object-graph",
        strategies=["NONE"],
        coverage={},
        statistics={},
        footprint=None,
        issues=[
            dict(
                code="not_sewable_at_this_size",
                message=tries[0]["error"] if tries else "no technique available",
            )
        ],
        compensation_vectors=[],
        neighbor_check="declared",
        object=dict(
            id=o.id, label=o.label, kind=o.kind, technique="none", attempts=tries
        ),
    )


def sequence_hint(graph):
    """Color blocks from bottom to top, nearest object next inside each block."""
    depth = graph.depths()
    below = {o.id: set() for o in graph.active}
    for r in graph.relations:
        if r.kind == "above" and r.a in below and r.b in below:
            below[r.a].add(r.b)

    def middle(o):
        if o.geometry is not None:
            x0, y0, x1, y1 = shape(o.geometry).bounds
            return (x0 + x1) / 2, (y0 + y1) / 2
        p = o.strokes[0].points[0]
        return p[0], p[1]

    spots = {o.id: middle(o) for o in graph.active}
    left = {o.id: o for o in graph.active}
    above = {k: [] for k in below}
    for k, lower in below.items():
        for v in lower:
            above[v].append(k)
    waits = {k: len(lower) for k, lower in below.items()}
    out, here, color = [], None, None
    while left:
        ready = [o for k, o in left.items() if not waits[k]]
        same = [o for o in ready if o.color == color]
        if not same:
            # Prefer the color that can finish the most objects now.
            weight = Counter(o.color for o in ready)
            blocked = Counter(o.color for o in left.values())
            color = min(
                weight,
                key=lambda c: (
                    blocked[c] - weight[c],
                    min(depth[o.id] for o in ready if o.color == c),
                    c,
                ),
            )
            same = [o for o in ready if o.color == color]
        level = min(depth[o.id] for o in same)
        pool = [o for o in same if depth[o.id] == level] or same
        o = min(
            pool,
            key=lambda o: (
                math.dist(spots[o.id], here) if here else sum(spots[o.id]),
                o.id,
            ),
        )
        out.append(o)
        here = spots[o.id]
        del left[o.id]
        for k in above[o.id]:
            waits[k] -= 1
    return out


def color_blocks(graph, sewn):
    """One block per thread when no layer relation forbids it, else no constraint."""
    present = []
    for o in graph.active:
        if region_id(o) in sewn and o.color not in present:
            present.append(o.color)
    wish = [c for c in graph.metrics.get("color_order", []) if c in present]
    rank = {c: i for i, c in enumerate(wish + [c for c in present if c not in wish])}
    owner = {o.id: o.color for o in graph.active if region_id(o) in sewn}
    needs = {c: set() for c in present}
    for r in graph.relations:
        if r.kind == "above" and r.a in owner and r.b in owner:
            if owner[r.a] != owner[r.b]:
                needs[owner[r.a]].add(owner[r.b])
    out, left = [], dict(needs)
    while left:
        ready = [c for c, below in left.items() if not below & left.keys()]
        if not ready:
            return [], {}
        c = min(ready, key=rank.get)
        out.append(color_id(c))
        del left[c]
    return out, {color_id(c): set(map(color_id, v)) for c, v in needs.items()}


def _last(plan):
    q = plan["layers"][0]["paths"][-1]["needle_positions"][-1]
    return q["x_mm"], q["y_mm"]


def _ways(o, plan, fabric=None, limit=4):
    """The same object sewn from other ends, when that moves its last stitch."""

    out = [plan]
    ring = np.array(shape(plan["original"]).exterior.simplify(0.3).coords)
    if math.hypot(*np.ptp(ring, axis=0)) < 3:
        # No two ends inside such a small mark are far enough apart, see below.
        return out
    starts = _spread(ring, 6)
    if plan["strategy"] == "satin":
        # A satin path begins at one of two ends. The given plan uses the first.
        far = column_satin.other_start(_ribbons(o), o.polygon)
        starts = [] if far is None else [far]
    for near in starts:
        other = plan_object(o, near=tuple(map(float, near)), fabric=fabric)
        if other["status"] != plan["status"] or not other["layers"]:
            continue
        if min(math.dist(_last(other), _last(p)) for p in out) > 4:
            out.append(other)
        if len(out) >= limit:
            break
    return out


# Up to this many objects count as a small design.
FEW = 40
# Neighbors of a far object that are planned from their other ends as well.
NEAR = 6


def _worth_rejoining(moves, objects):
    """Objects that are worth planning again from other ends.

    In a small design that is quick, so every longer move gets the chance. Objects of a
    large design can be farther apart than any marker carries. No other end helps then,
    and planning every end of a large object takes seconds.
    """
    from .object_order import FAR, LONG

    if len(objects) <= FEW:
        return list(dict.fromkeys(k for a, b, _ in moves for k in (a, b)))
    out = {}
    for a, b, move in moves:
        # Per axis, two shapes are at least this far apart.
        gap = _outline(objects[a]).distance(_outline(objects[b])) / math.sqrt(2)
        if any(gap <= limit < move for limit in (LONG, FAR)):
            out[a] = None
    if not reachable(objects.values(), LONG):
        return list(out)
    for _, b, move in moves:
        if move <= LONG:
            continue
        # Another neighbor of the same thread may lead there from its other end.
        goal = _outline(objects[b])
        near = sorted(
            (_outline(o).distance(goal), k)
            for k, o in objects.items()
            if k != b and o.color == objects[b].color and o.polygon is not None
        )
        out |= dict.fromkeys(k for gap, k in near[:NEAR] if gap <= LONG)
    return list(out)


def reachable(objects, limit):
    """False when no order can sew every thread at once with moves up to `limit`.

    Some thread then has two groups of parts that lie farther apart, in millimeters
    per axis. True only means that this simple bound does not exclude it.
    """
    groups = {}
    for o in objects:
        if o.review != "excluded" and o.intent.technique != "none":
            groups.setdefault(o.color, []).append(_outline(o))
    for shapes in groups.values():
        # Moves are limited per axis. No path is shorter than the gap between boxes.
        x0, y0, x1, y1 = np.array([g.bounds for g in shapes]).T
        gap = np.maximum(x0[:, None] - x1, y0[:, None] - y1)
        near = np.maximum(gap, gap.T) <= limit
        seen = near[0]
        while (more := near[seen].any(axis=0) | seen).sum() > seen.sum():
            seen = more
        if not seen.all():
            return False
    return True


def _outline(o):
    if o.polygon is not None:
        return o.polygon
    return MultiLineString([s.points for s in o.strokes])


def _gates(objects):
    """Line ends that lie inside a solid object of the same thread, by object.

    A line tour ends where it began. When that is inside the satin sewn next, the
    needle simply goes on. No cut is needed and the satin covers the way.
    """
    solid = [
        (o, o.polygon.buffer(-0.35))
        for o in objects
        if o.polygon is not None and o.intent.technique in FILLED
    ]
    tree = STRtree([inner for _, inner in solid])
    out = {}
    for o in objects:
        if o.intent.technique != "double_running":
            continue
        spots = sorted({p for s in o.strokes for p in (s.points[0], s.points[-1])})
        # Only the few solid objects around these ends can hold one of them.
        near = tree.query(MultiPoint(spots), predicate="intersects")
        for other, inner in (solid[k] for k in sorted(near.tolist())):
            if other.color != o.color:
                continue
            found = [p for p in spots if inner.covers(Point(p))]
            if found:
                found = [tuple(p) for p in _spread(found, 6).tolist()]
                out.setdefault(o.id, []).extend(found)
                out.setdefault(other.id, []).extend(found)
    return out


def _entries(o, plan, gates=(), limit=14):
    """Places where this object may be entered, with the matching exit."""
    path = [
        (p["x_mm"], p["y_mm"])
        for p in plan["layers"][0]["paths"][0]["needle_positions"]
    ]
    if plan["strategy"] == "running":
        # A closed line tour may begin at any end of a line and returns there.
        spots = {p for s in o.strokes for p in (s.points[0], s.points[-1])}
        spots = np.array(sorted(spots))
        if plan["object"]["technique"] != "double_running":
            return np.array([path[0]]), np.array([path[-1]])
        spots = _spread(spots, 3 * limit)
        if gates:
            spots = np.vstack([np.array(gates), spots])
        return spots, spots
    ring = np.array(shape(plan["original"]).exterior.simplify(0.3).coords)
    spots = np.vstack([[path[0]], *([gates] if gates else []), _spread(ring, limit)])
    return spots, np.repeat(np.array([path[-1]]), len(spots), axis=0)


def _spread(points, limit):
    """Well separated subset, farthest point first. Deterministic."""
    points = np.asarray(points, dtype=float)
    if len(points) <= limit:
        return points
    chosen = [0]
    gap = np.hypot(*(points - points[0]).T)
    while len(chosen) < limit:
        k = int(gap.argmax())
        chosen.append(k)
        gap = np.minimum(gap, np.hypot(*(points - points[k]).T))
    return points[chosen]


def _enter(o, plan, entry, *, exact=False):
    """Begin a filled object at `entry` with travel that its own stitches cover."""
    path = [
        (p["x_mm"], p["y_mm"])
        for p in plan["layers"][0]["paths"][0]["needle_positions"]
    ]
    polygon = shape(plan["original"])
    if math.dist(path[0], entry) < 4 and not exact:
        return plan
    inner = polygon.buffer(-0.3)
    if inner.is_empty:
        return plan
    from shapely.ops import nearest_points

    spot = column_satin._snap(nearest_points(inner, Point(entry))[0].coords[0], polygon)
    if spot is None or math.dist(spot, path[0]) < 0.5:
        return plan
    if exact and math.dist(spot, entry) > 1e-6:
        return plan
    walk = Travel(polygon).path(spot, path[0])
    if not walk:
        return plan
    needles = [*walk, *path[1:]]
    try:
        checked = _checked(
            o,
            needles,
            None,
            polygon,
            plan["layers"][0]["paths"][0]["stitch_type"],
            plan["strategy"],
        )
    except ValueError:
        return plan
    layer, stats, soft = checked
    if soft and not any(i["code"] == "density" for i in plan["issues"]):
        return plan
    info = dict(plan["object"])
    info["entry_travel_stitches"] = len(walk) - 1
    if info["embedded_foundation_stitches"] is not None:
        info["embedded_foundation_stitches"] += len(walk) - 1
    return dict(plan, layers=[_record(layer)], statistics=stats, object=info)


def _with_hidden_ways(cover, stops, blocks, search, known, most, progress):
    """The order with the fewest cuts when hidden ways count as none.

    The search only guesses which ways exist. After the first round the guesses that it
    used are tried, and the second round knows better. `most` long moves are allowed, as
    many as the plain order has. If a new order needs more, the search begins once more
    at the plain order, `known`.
    """
    stop, best = {s.key: s for s in stops}, None
    for begin in (known, {}):
        earlier = dict(begin)
        for _ in range(ROUNDS):
            progress("hiding ways")
            got = search(stops, blocks, ties=cover.ties, earlier=earlier)
            cuts, wrong = _untied(cover, stop, got, progress)
            value = got[2]["moves_over_three_jumps"], cuts, got[2]["total_move_mm"]
            if best is None or value < best[0]:
                best = value, got
            if not wrong:
                break
        if best[0][0] <= most:
            break
    return best[1]


def _untied(cover, stop, got, progress):
    """(cuts that stay, guesses that were wrong) of one order."""
    order, slots = got[0], got[2]["slots"]
    cuts = wrong = 0
    for a, i, b, k in zip(order, slots, order[1:], slots[1:]):
        if stop[a].color != stop[b].color:
            continue
        start, goal = stop[a].exits[i], stop[b].entries[k]
        move = float(np.abs(start - goal).max())
        if move < 1e-9:
            continue
        progress("hiding ways")
        tied = move <= HIDDEN and cover.tied(a, i, b)
        if tied and cover.way(a, b, start.tolist(), goal.tolist()):
            continue
        cuts += 1
        if tied:
            cover.shut.add((a, i, b))
            wrong += 1
    return cuts, wrong


def _hide(cover, objects, plans, a, b, entry, fabric, inset=hidden_ways.INSET):
    """The plan of `b` that begins where `a` ends, along a way that later thread hides."""
    o, plan, start = objects[b], plans[b], _last(plans[a])
    if plan["object"]["technique"] == "double_running":
        plan = _from(o, plan, entry, fabric)
    path = [
        (p["x_mm"], p["y_mm"])
        for p in plan["layers"][0]["paths"][0]["needle_positions"]
    ]
    if math.dist(start, path[0]) < 1e-9:
        return plan
    if max(abs(p - q) for p, q in zip(start, path[0])) > HIDDEN:
        return None
    way = cover.way(a, b, start, path[0], inset)
    if not way:
        return None
    polygon = shape(plan["original"])
    try:
        whole = hidden_ways.corridor(way, polygon)
        kind = plan["layers"][0]["paths"][0]["stitch_type"]
        layer, stats, soft = _checked(
            o, [*way, *path[1:]], None, whole, kind, plan["strategy"]
        )
    except ValueError:
        return None
    if soft and not any(i["code"] == "density" for i in plan["issues"]):
        return None
    if (
        plan["strategy"] != "running"
        and hidden_ways.covered(whole, [*way, *path[1:]]) < TARGET + 0.001
    ):
        return None  # No machine file could be written. The cut stays.
    info = dict(plan["object"])
    info["hidden_way"] = dict(
        after=a,
        stitches=len(way) - 1,
        length_mm=round(LineString(way).length, 2),
    )
    if info["embedded_foundation_stitches"] is not None:
        info["embedded_foundation_stitches"] += len(way) - 1
    region = mapping(whole)
    return dict(
        plan,
        original=region,
        compensated=region,
        layers=[_record(layer)],
        statistics=stats,
        object=info,
    )


def _seen(objects, plans, order, hidden):
    """Objects with a way of which the finished stitches leave something to see."""
    steps, names = [], [k for k in order if k in hidden]
    number = {k: n + 1 for n, k in enumerate(names)}
    threads = {
        c: n + 1 for n, c in enumerate(sorted({o.color for o in objects.values()}))
    }
    for k in order:
        thread = threads[objects[k].color]
        path = [
            (p["x_mm"], p["y_mm"])
            for p in plans[k]["layers"][0]["paths"][0]["needle_positions"]
        ]
        count = plans[k]["object"].get("hidden_way", {}).get("stitches", 0)
        if k in number and count:
            steps.append((path[: count + 1], thread, number[k]))
            path = path[count:]
        steps.append((path, thread, 0))
    boxes = np.array([shape(plans[k]["original"]).bounds for k in order])
    drawn = {}
    for k in order:
        if objects[k].polygon is not None:
            drawn.setdefault(threads[objects[k].color], []).append(objects[k].polygon)
    seen = hidden_ways.showing(
        steps, (*boxes[:, :2].min(axis=0), *boxes[:, 2:].max(axis=0)), drawn
    )
    return [k for k in names if seen[number[k]] > hidden_ways.SHOWS]


def digitize(graph, *, settings=None, progress=lambda *_: None, known=None, first=None):
    """Return (native document, travel report). Every active object is listed in it.

    `known` holds {id: (object, first plan)} from `interpret`. A plan is used again only
    for exactly the same object without a fabric. `first` receives the first plan of
    every object, before the order of the objects changes where it begins.
    """
    from .object_order import LONG, Stop, arrange, block_orders, openers, rank
    from .stai import make_document

    objects = {o.id: o for o in graph.active}
    fabric = graph.metrics.get("fabric")
    plans = {}
    for o in graph.active:
        # A caller may stop the work here. Nothing is published before the end.
        progress("sewing " + o.id)
        same, plan = (known or {}).get(o.id, (None, None))
        if fabric or same != o:
            plan = plan_object(o, fabric=fabric)
        plans[o.id] = plan
    if first is not None:
        first.update(plans)
    sewn = {k for k, p in plans.items() if p["layers"]}
    below = {k: set() for k in sewn}
    pairs = set()
    for r in graph.relations:
        if r.kind == "above" and r.a in sewn and r.b in sewn:
            below[r.a].add(r.b)
            pairs.add((region_id(objects[r.b]), region_id(objects[r.a])))
    constraints = dict(regions=[list(p) for p in sorted(pairs)]) if pairs else {}
    blocks, needs = color_blocks(graph, {region_id(objects[k]) for k in sewn})
    order = [o.id for o in sequence_hint(graph) if o.id in sewn]
    travel = None
    if blocks:
        ways = {k: [plans[k]] for k in order}
        gates = _gates([objects[k] for k in order])
        slots = {}

        def stop(k):
            """Every way to sew the object, with every place to enter it."""
            places = [_entries(objects[k], p, gates.get(k, ())) for p in ways[k]]
            slots[k] = [w for w, (a, _) in enumerate(places) for _ in a]
            return Stop(
                k,
                color_id(objects[k].color),
                np.concatenate([a for a, _ in places]),
                np.concatenate([b for _, b in places]),
                set(below[k]),
            )

        stops = [stop(k) for k in order]
        base = list(order)
        earlier = {}
        order, entries, travel = arrange(stops, blocks, earlier=earlier)
        tried = set()
        # An order that was chosen for one machine stays, see `machine_visits`.
        free = not graph.metrics.get("keep_order")
        while free and (travel["long_moves"] or travel["opens_far"]):
            # A cut marker cannot carry these moves. Sew the objects before them
            # from another end, and swap threads that no layer relation orders.
            fresh = [
                k
                for k in _worth_rejoining(travel["long_moves"], objects)
                if k not in tried and plans[k]["strategy"] != "running"
            ]
            # A better order can leave one long move between two other objects.
            again = fresh and travel["moves_over_three_jumps"]
            if tried and not (again and reachable(objects.values(), LONG)):
                break
            for k in fresh:
                progress("rejoining " + k)
                ways[k] = _ways(objects[k], plans[k], fabric)
            tried |= {None, *fresh}
            stops = [stop(k) for k in base]
            memo = {}
            tries = min(48, max(4, 1000 // len(stops)))
            for trial in openers(stops, blocks, needs) if travel["opens_far"] else ():
                # Only another first thread can shorten the way to the first stitch.
                progress("ordering threads")
                got = arrange(stops, trial, rounds=3, memo=memo, earlier=earlier)
                if not got[2]["opens_far"]:
                    order, entries, travel = got
                    blocks = trial
                    break
            for trial in block_orders(blocks, needs, tries):
                progress("ordering threads")
                got = arrange(stops, trial, rounds=3, memo=memo, earlier=earlier)
                if rank(got[2]) < rank(travel):
                    order, entries, travel = got
                    blocks = trial
                if not travel["moves_over_two_jumps"]:
                    break
        cover = None
        if graph.metrics.get("hidden_ways"):
            progress("hiding ways")
            threads = {color_id(c): v for c, v in graph.colors.items()}
            cover = hidden_ways.Cover(objects, plans, blocks, threads)

            most = travel["moves_over_three_jumps"]
            order, entries, travel = _with_hidden_ways(
                cover, stops, blocks, arrange, earlier, most, progress
            )
        before = None
        hidden = {}
        for k, entry, place in zip(order, entries, travel["slots"]):
            progress("joining " + k)
            plans[k] = ways[k][slots[k][place]] if len(ways[k]) > 1 else plans[k]
            if cover and before and objects[before].color == objects[k].color:
                found = _hide(cover, objects, plans, before, k, entry, fabric)
                if found:
                    hidden[k] = before, entry, plans[k]
                    plans[k] = found
                    before = k
                    continue
            if plans[k]["strategy"] == "running":
                if plans[k]["object"]["technique"] == "double_running":
                    plans[k] = _from(objects[k], plans[k], entry, fabric)
            else:
                here = _last(plans[before]) if before else None
                if (
                    before
                    and objects[before].color == objects[k].color
                    and math.dist(here, entry) < 0.2
                ):
                    # The line before ends here, inside this object. Sew straight on.
                    plans[k] = _enter(objects[k], plans[k], here, exact=True)
                else:
                    plans[k] = _enter(objects[k], plans[k], entry)
            before = k
        for inset in (hidden_ways.WIDER, None) if hidden else ():
            # What shows is tried once more with more room, and then cut as before.
            for k in _seen(objects, plans, order, hidden):
                a, entry, plain = hidden.pop(k)
                plans[k] = plain
                found = inset and _hide(
                    cover, objects, plans, a, k, entry, fabric, inset
                )
                if found:
                    plans[k], hidden[k] = found, (a, entry, plain)
        travel = {k: v for k, v in travel.items() if k not in ("slots", "opens_far")}
        constraints["color_order"] = blocks
        constraints["region_order"] = [region_id(objects[k]) for k in order]
    left = [k for k in plans if k not in sewn]
    listed = [plans[k] for k in [*order, *left]]
    colors = {p["color"] for p in listed}
    threads = {
        color_id(k): tuple(v) for k, v in graph.colors.items() if color_id(k) in colors
    }
    options = dict(search="contour-7", candidates=4, include_review=True, partial=True)
    options.update(settings or {})
    artwork = None
    if graph.source.get("sha256"):
        artwork = dict(reference="source", sha256=graph.source["sha256"])
    document = make_document(graph.name, listed, options, constraints, threads, artwork)
    # Kept outside the signed document. It is a planning estimate, not evidence.
    return document, travel


def hold_for_review(document, code, message):
    """Same stitches, but no plan counts as ready. Exports then refuse the file."""
    from .stai import canonical, make_document

    plans = [
        dict(
            p, status="review", issues=[*p["issues"], dict(code=code, message=message)]
        )
        if p["status"] == "supported"
        else p
        for p in document["plans"]
    ]
    if document["status"] == "supported" and document["settings"]["include_review"]:
        # Every plan was ready and is listed now. The commands stay, and `verify`
        # builds the whole document once more before anything of it is published.
        payload = {k: v for k, v in document.items() if k != "sha256"}
        reasons = [p["region"] for p in plans]
        payload.update(plans=plans, status="review", reasons=reasons)
        payload["sha256"] = sha256(canonical(payload)).hexdigest()
        return payload
    return make_document(
        document["name"],
        plans,
        document["settings"],
        document["constraints"],
        {k: tuple(v) for k, v in document["threads"].items()},
        document.get("artwork"),
    )


__all__ = [
    "digitize",
    "hold_for_review",
    "plan_object",
    "sequence_hint",
    "region_id",
    "color_id",
]
