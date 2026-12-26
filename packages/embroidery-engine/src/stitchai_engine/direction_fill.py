"""Row fill at any angle, sewn as one continuous path inside one polygon.

Rows are cut into cells wherever the outline splits or merges. Travel between cells
stays inside the same polygon and is sewn, so a hole is never crossed and no jump is
needed. Every needle point lies on the 0.1 mm machine lattice.
"""

import math
from collections import Counter
from dataclasses import asdict, dataclass

import numpy as np
from shapely import covers, intersection, linestrings, prepare
from shapely.geometry import LineString

from .column_satin import _snap
from .linework import GRID, LineConfig, imprint, place
from .travel import Travel


@dataclass(frozen=True)
class FillConfig:
    angle: float = 0.0
    pitch: float = 0.4
    length: float = 3.0
    minimum: float = 0.5
    maximum: float = 7.0
    walk: float = 2.0
    foundation: bool = False
    max_stitches: int = 60000

    def __post_init__(self):
        numbers = [v for k, v in asdict(self).items() if k != "foundation"]
        if not all(type(v) in (int, float) and math.isfinite(v) for v in numbers):
            raise ValueError("finite fill settings required")
        if not (
            0.3 <= self.pitch <= 0.8
            and 0.3 <= self.minimum
            and 2 * self.minimum <= self.length <= self.maximum
            and self.minimum <= self.walk <= 4
        ):
            raise ValueError("invalid fill settings")


def _rows(polygon, cfg):
    """Row intervals in rotated coordinates (u along the row, v across it)."""
    t = math.radians(cfg.angle)
    along = np.array([math.cos(t), math.sin(t)])
    across = np.array([-along[1], along[0]])
    ring = np.array(polygon.exterior.coords)
    v, u = ring @ across, ring @ along
    count = max(1, math.ceil((v.max() - v.min()) / cfg.pitch))
    step = (v.max() - v.min()) / count
    level = v.min() + step * (np.arange(count) + 0.5)
    a = along * (u.min() - 1) + level[:, None] * across
    b = along * (u.max() + 1) + level[:, None] * across
    out = []
    for k, g in enumerate(intersection(polygon, linestrings(np.stack([a, b], axis=1)))):
        spans = sorted(
            tuple(sorted(float(np.array(e) @ along) for e in part.coords))
            for part in getattr(g, "geoms", [g])
            if part.geom_type == "LineString" and part.length > 1e-6
        )
        out.append((float(level[k]), spans))
    return out, along, across


def cells(rows):
    """Chain intervals that continue one to one between neighboring rows."""
    done, open_ = [], []
    for k, (_, spans) in enumerate(rows):
        links = [
            [i for i, cell in enumerate(open_) if _overlap(cell[-1][1], s)]
            for s in spans
        ]
        uses = Counter(i for found in links for i in found)
        following = []
        for s, found in zip(spans, links):
            if len(found) == 1 and uses[found[0]] == 1:
                cell = open_[found[0]]
            else:
                cell = []
                done.append(cell)
            cell.append((k, s))
            following.append(cell)
        open_ = following
    return done


def _overlap(a, b):
    return min(a[1], b[1]) - max(a[0], b[0]) > 0.05


def _length(path):
    return math.fsum(map(math.dist, path, path[1:]))


class _Straight:
    """Parallel rows. `curved_fill.Frame` offers the same for rows beside a guide."""

    def __init__(self, polygon, cfg):
        self.rows, self.along, self.across = _rows(polygon, cfg)

    def spot(self, u, v):
        p = u * self.along + v * self.across
        return float(p[0]), float(p[1])

    def position(self, p):
        return np.array(p) @ self.along


def digitize(polygon, cfg=None, *, near=None, frame=None):
    """Return (needles, kinds, report) for one polygon with any number of holes."""
    cfg = cfg or FillConfig()
    if polygon.geom_type != "Polygon" or not polygon.is_valid or polygon.is_empty:
        raise ValueError("one valid polygon required")
    if polygon.area / cfg.pitch / cfg.length > cfg.max_stitches:
        raise ValueError("fill budget")
    prepare(polygon)
    frame = frame or _Straight(polygon, cfg)
    rows = frame.rows
    todo = [c for c in cells(rows) if any(s[1] - s[0] >= cfg.minimum for _, s in c)]
    if not todo:
        raise ValueError("area is narrower than one stitch")
    if len(todo) > 800:
        raise ValueError("cell budget")
    router = Travel(polygon)
    needles, kinds, gaps = [], [], []

    def spot(u, v):
        return _snap(frame.spot(u, v), polygon)

    def put(p, kind):
        if not needles:
            needles.append(p)
            return True
        here = needles[-1]
        size = math.dist(here, p)
        if not cfg.minimum - 1e-9 <= size <= cfg.maximum + 1e-9:
            return False
        if not polygon.covers(LineString((here, p))):
            return False
        needles.append(p)
        kinds.append(kind)
        if len(needles) > cfg.max_stitches:
            raise ValueError("stitch budget")
        return True

    line = LineConfig(target=cfg.walk, minimum=cfg.minimum, maximum=3.2, deviation=0.1)

    def travel(target):
        if not needles or math.dist(needles[-1], target) < 1e-9:
            return
        path = router.path(needles[-1], target)
        if path is None:
            gaps.append((needles[-1], target))
            return
        for p in path[1:]:
            put(p, "walk")

    def walk_path(path):
        p = np.array(path)
        d = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])
        if d[-1] < cfg.minimum:
            return
        s = np.linspace(0, d[-1], max(2, math.ceil(d[-1] / 0.1)) + 1)
        dense = np.stack([np.interp(s, d, p[:, k]) for k in (0, 1)], axis=1)
        try:
            chain, _, _ = place(dense, np.zeros(len(dense)), line, polygon)
        except ValueError:
            gaps.append((path[0], path[-1]))
            return
        for i in chain[1:]:
            put(tuple((np.round(dense[i] * GRID) / GRID).tolist()), "walk")

    def corners(cell):
        spans = [(k, s) for k, s in cell if s[1] - s[0] >= cfg.minimum]
        for flip in (False, True):
            k, s = spans[-1 if flip else 0]
            for side in (0, 1):
                pull = 0.1 if side == 0 else -0.1
                p = spot(s[side] + pull, rows[k][0])
                if p:
                    yield p, flip, side

    if cfg.foundation:
        _edge_walk(polygon, needles, walk_path, travel, near)
    # Where a cell can be entered does not depend on what is sewn before it.
    gates = [list(corners(cell)) for cell in todo]
    slivers = 0
    while todo:
        here = needles[-1] if needles else near
        best = None
        for i, ways in enumerate(gates):
            for p, flip, side in ways:
                d = math.dist(here, p) if here else p[0] + p[1]
                if best is None or d < best[0]:
                    best = (d, i, p, flip, side)
        if best is None:
            break
        if needles and len(todo) > 1:
            # Refine by true inside distance among the nearest few entries.
            pool = sorted(
                (math.dist(here, p), i, p, flip, side)
                for i, ways in enumerate(gates)
                for p, flip, side in ways
            )[:6]
            ranked = []
            for d, i, p, flip, side in pool:
                path = router.path(here, p)
                if path:
                    ranked.append((_length(path), i, p, flip, side))
            if ranked:
                best = min(ranked)
        _, i, entry, flip, side = best
        cell = todo.pop(i)
        gates.pop(i)
        travel(entry)
        for k, (lo, hi) in cell[::-1] if flip else cell:
            level = rows[k][0]
            if hi - lo < cfg.minimum:
                slivers += 1
                continue
            for attempt in range(2):
                start, stop = (lo, hi) if side == 0 else (hi, lo)
                way = 1 if side == 0 else -1
                for pull in (0.02, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6):
                    p = spot(start + way * pull, level)
                    if p and (p == (needles or [None])[-1] or put(p, "row")):
                        break
                else:
                    if attempt:
                        break
                    # The outline stepped away. Walk inside to the nearer row end.
                    here = frame.position(needles[-1])
                    side = 0 if abs(here - lo) <= abs(here - hi) else 1
                    p = spot(lo + 0.1 if side == 0 else hi - 0.1, level)
                    if p:
                        travel(p)
                    continue
                break
            # Landings follow one global offset pattern, so they never line up.
            phase = (k % 4) * cfg.length / 4 + (k % 2) * 0.15
            first = math.floor((min(lo, hi) - phase) / cfg.length) - 1
            last = math.ceil((max(lo, hi) - phase) / cfg.length) + 1
            marks = [phase + m * cfg.length for m in range(first, last + 1)]
            inner = [
                m
                for m in marks
                if lo + 0.6 * cfg.length / 2 < m < hi - 0.6 * cfg.length / 2
            ]
            for m in inner if way > 0 else inner[::-1]:
                p = spot(m, level)
                if p:
                    put(p, "row")
            for pull in (0.02, 0.1, 0.2, 0.3):
                p = spot(stop - way * pull, level)
                if p and put(p, "row"):
                    break
            side = 1 - side
    if len(needles) < 3:
        raise ValueError("area is too small to fill")
    return needles, kinds, _report(polygon, needles, kinds, cfg, slivers, gaps, rows)


def _edge_walk(polygon, needles, walk_path, travel, near):
    """A run inside the outline, sewn first and covered by the rows."""
    inner = polygon.buffer(-0.7)
    for part in getattr(inner, "geoms", [inner]):
        if part.is_empty or part.area < 2:
            continue
        for ring in (part.exterior, *part.interiors):
            path = list(ring.simplify(0.05).coords)
            here = needles[-1] if needles else near
            if here:
                n = min(range(len(path) - 1), key=lambda i: math.dist(here, path[i]))
                path = path[n:-1] + path[: n + 1]
            first = _snap(path[0], polygon)
            if first is None:
                continue
            if not needles:
                needles.append(first)
            travel(first)
            walk_path([needles[-1], *path[1:]])


def _report(polygon, needles, kinds, cfg, slivers, gaps, rows):
    legs = list(zip(needles, needles[1:]))
    outside = int((~covers(polygon, linestrings(legs))).sum())
    if outside:
        raise ValueError(f"{outside} stitches leave the artwork")
    thread = imprint(needles)
    missing = polygon.difference(thread).buffer(-0.02).buffer(0.02)
    patches = sorted(
        (
            dict(area_mm2=g.area, at_mm=tuple(g.representative_point().coords[0]))
            for g in getattr(missing, "geoms", [missing])
            if g.area > 0.15
        ),
        key=lambda v: -v["area_mm2"],
    )
    inside = thread.intersection(polygon).area
    sizes = [math.dist(a, b) for a, b in legs]
    landings = Counter((math.floor(x * 2), math.floor(y * 2)) for x, y in needles)
    return dict(
        settings=asdict(cfg),
        stitches=len(kinds),
        rows=len(rows),
        row_stitches=kinds.count("row"),
        walk_stitches=kinds.count("walk"),
        area_ratio=inside / polygon.area,
        overflow_area_mm2=max(0.0, thread.area - inside),
        uncovered_area_mm2=missing.area,
        uncovered_patches=patches[:40],
        minimum_stitch_mm=min(sizes),
        maximum_stitch_mm=max(sizes),
        short_rows=slivers,
        skipped_walks=len(gaps),
        peak_landings_per_half_mm=max(landings.values()),
        outside=outside,
        internal_jumps=0,
    )


def best_angle(
    polygon,
    cfg=None,
    *,
    avoid=(),
    candidates=(0, 22.5, 45, 67.5, 90, 112.5, 135, 157.5),
):
    """Fewest cells, then longest rows, away from the angles of touching fills."""
    cfg = cfg or FillConfig()
    rect = polygon.minimum_rotated_rectangle
    options = list(candidates)
    if rect.geom_type == "Polygon":
        p = list(rect.exterior.coords)
        options += [
            math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 180
            for a, b in ((p[0], p[1]), (p[1], p[2]))
        ]
    rows_of = {}
    for angle in options:
        rows, *_ = _rows(
            polygon, FillConfig(**dict(asdict(cfg), angle=angle, pitch=0.8))
        )
        spans = [s[1] - s[0] for _, line in rows for s in line]
        short = sum(1 for s in spans if s < 1.0)
        near = sum(1 for a in avoid if abs((angle - a + 90) % 180 - 90) < 20)
        rows_of[angle] = (
            len(cells(rows)) + 0.1 * short + 0.03 * len(rows) + 1.5 * near,
            angle,
        )
    return float(min(rows_of.values())[1])
