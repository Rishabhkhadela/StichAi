"""Branched satin from a stroke graph, sewn as one continuous path per component.

A letter or a vine is a network of columns. Each column is walked outward along its
center first and covered with satin on the way back. The walk is the foundation and
also the hidden route to every side branch. A side branch is finished before its
parent returns, so the parent covers the joint.

All needle points are chosen on the 0.1 mm machine lattice inside the artwork.
"""

import math
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, replace

import numpy as np
from shapely import (
    box,
    covers,
    distance,
    get_coordinates,
    get_num_coordinates,
    get_parts,
    get_type_id,
    intersection,
    intersects_xy,
    is_empty,
    linestrings,
    prepare,
    total_bounds,
)
from shapely import points as as_points
from shapely.geometry import LineString, Point, Polygon

from .linework import GRID, LineConfig, imprint, place
from .recent import Recent
from .travel import Travel


@dataclass(frozen=True)
class ColumnConfig:
    spacing: float = 0.4
    minimum: float = 0.5
    maximum: float = 7.0
    split_above: float = 6.0
    narrowest: float = 1.0
    walk: float = 2.2
    joint_overlap: float = 0.5
    through_angle: float = 48.0
    corner: float = 62.0
    short_stitch: float = 0.24
    max_stitches: int = 60000

    def __post_init__(self):
        if not all(
            type(v) in (int, float) and math.isfinite(v) and v > 0
            for v in asdict(self).values()
        ):
            raise ValueError("positive finite column settings required")
        if not (
            0.3 <= self.spacing <= 0.8
            and 0.3 <= self.minimum <= self.narrowest < self.split_above <= self.maximum
            and self.maximum <= 12
            and self.minimum <= self.walk <= 4
            and self.short_stitch < self.spacing
        ):
            raise ValueError("invalid column settings")


@dataclass(frozen=True)
class Ribbon:
    """One stroke in millimeters with its local half width."""

    a: int
    b: int
    points: np.ndarray
    radii: np.ndarray


@dataclass(frozen=True)
class Rosette:
    """A lobed or round blob sewn with radial satin, such as a small flower."""

    center: tuple[float, float]
    radius: float
    lobes: int
    outline: np.ndarray


RAYS = 144


def _walls(polygon):
    """All boundary segments as (start points, steps)."""
    rings = [polygon.exterior, *polygon.interiors]
    points = [np.array(r.coords) for r in rings]
    return (
        np.concatenate([p[:-1] for p in points]),
        np.concatenate([np.diff(p, axis=0) for p in points]),
    )


def _rays(walls, center, limit, count=RAYS):
    """Free distance from `center` to the outline, in evenly spaced directions."""
    angle = np.arange(count) * 2 * np.pi / count
    way = np.stack([np.cos(angle), np.sin(angle)], axis=1)
    start, step = walls
    gap = start - np.asarray(center, dtype=float)
    # Walls that lie completely out of reach cannot stop a ray.
    size = np.hypot(*step.T)
    near = np.hypot(*gap.T) <= limit + size
    gap, step = gap[near], step[near]
    if not len(gap):
        return np.full(count, float(limit)), way
    side = way[:, :1] * step[None, :, 1] - way[:, 1:] * step[None, :, 0]
    with np.errstate(divide="ignore", invalid="ignore"):
        far = (gap[:, 0] * step[:, 1] - gap[:, 1] * step[:, 0])[None] / side
        spot = (gap[None, :, 0] * way[:, 1:] - gap[None, :, 1] * way[:, :1]) / side
        hit = (far > 1e-9) & (spot >= 0) & (spot <= 1)
    return np.minimum(np.where(hit, far, np.inf).min(axis=1), limit), way


def find_rosettes(ribbons, polygon, cfg):
    """Blobs whose outline is evenly lobed around one center. No shape is assumed.

    A leaf cluster fails because its arms are long. A plain stroke fails because its
    outline has only two far ends.
    """
    everything = np.concatenate([v.radii for v in ribbons])
    typical = float(np.median(everything))
    found, tried = [], []
    polygon = polygon.simplify(0.04)
    prepare(polygon)
    walls = _walls(polygon)
    spots = [
        (float(v.radii[i]), tuple(map(float, v.points[i])))
        for v in ribbons
        for i in _peaks(v.radii)
        if v.radii[i] >= max(1.2, 0.95 * typical)
    ]
    for radius, center in sorted(spots, reverse=True):
        if any(math.dist(center, f.center) < 1.6 * f.radius for f in found):
            continue
        if any(math.dist(center, c) < 0.5 * radius for c in tried):
            continue
        tried.append(center)
        rosette = _rosette(polygon, walls, center, radius)
        if rosette is not None and all(
            math.dist(rosette.center, f.center) > f.radius for f in found
        ):
            found.append(rosette)
        if len(found) >= 200:
            break
    return found


def _peaks(radii):
    r = np.asarray(radii)
    k = 6
    pad = np.pad(r, k, mode="edge")
    top = np.max([pad[i : i + len(r)] for i in range(2 * k + 1)], axis=0)
    return np.nonzero(r >= top - 1e-9)[0].tolist()


def _rosette(polygon, walls, center, radius):
    limit = 3.2 * radius
    size, way = _rays(walls, center, limit, 36)
    middle = np.median(size)
    # Most places are plain strokes. A coarse look rejects them early.
    if size.min() < 0.25 * middle or (size > 1.6 * middle).mean() > 0.2 or middle < 1:
        return None
    for _ in range(4):
        size, way = _rays(walls, center, limit)
        if size.min() <= 0:
            return None
        cap = np.minimum(size, 1.45 * np.median(size))
        shift = (way * (cap**2)[:, None]).mean(axis=0) / (cap.mean())
        if np.hypot(*shift) < 0.02:
            break
        moved = (center[0] + shift[0], center[1] + shift[1])
        if not polygon.covers(Point(moved)):
            return None
        center = moved
    middle = float(np.median(size))
    far = size > 1.32 * middle
    # One stem may leave the blob. More exits mean a junction of leaves or strokes.
    edges = int((far & ~np.roll(far, 1)).sum())
    if far.mean() > 0.12 or edges > 1 or size.min() < 0.45 * middle or middle < 1.2:
        return None
    cap = np.minimum(size, 1.25 * middle)
    soft = _soft(cap, 2.0, closed=True)
    peaks = [
        i
        for i in range(RAYS)
        if soft[i] >= np.roll(soft, 1)[i] and soft[i] > np.roll(soft, -1)[i]
    ]
    lobes = []
    for n, i in enumerate(peaks):
        j = peaks[(n + 1) % len(peaks)]
        span = (j - i) % RAYS or RAYS
        valley = min(soft[(i + k) % RAYS] for k in range(span + 1))
        if min(soft[i], soft[j]) - valley >= 0.05 * middle:
            lobes.append(i)
    round_ = not lobes and soft.max() / soft.min() < 1.22
    if not round_ and not 4 <= len(lobes) <= 10:
        return None
    if lobes:
        gaps = np.diff([*lobes, lobes[0] + RAYS])
        if gaps.max() > 2.6 * RAYS / len(lobes):
            return None
    outline = np.asarray(center) + way * cap[:, None]
    return Rosette(tuple(map(float, center)), middle, len(lobes), outline)


def _attach(ribbons, rosettes):
    """Cut strokes at each rosette rim and lead them to its center."""
    fresh = 1 + max(max(v.a, v.b) for v in ribbons)
    centers = {}
    for k, flower in enumerate(rosettes):
        rim = Polygon(flower.outline).buffer(0)
        node = fresh + k
        centers[node] = flower
        kept = []
        for v in ribbons:
            inside = covers(rim, as_points(v.points))
            if not inside.any():
                kept.append(v)
                continue
            outside = np.nonzero(~inside)[0]
            runs = np.split(outside, np.nonzero(np.diff(outside) > 1)[0] + 1)
            for run in runs:
                if not len(run):
                    continue
                a, b = int(run[0]), int(run[-1])
                p, r = v.points[a : b + 1], v.radii[a : b + 1]
                start, end = v.a, v.b
                length = np.hypot(*np.diff(p, axis=0).T).sum() if len(p) > 1 else 0
                enters, leaves = a > 0, b < len(v.points) - 1
                # Petal tips poking past the capped rim are not strokes.
                if length < 0.35 * flower.radius and not (enters and leaves):
                    other = v.b if enters else v.a
                    used = sum(other in (w.a, w.b) for w in ribbons)
                    if used == 1:
                        continue
                if enters:
                    p = np.vstack([flower.center, p])
                    r = np.concatenate([[r[0]], r])
                    start = node
                if leaves:
                    p = np.vstack([p, flower.center])
                    r = np.concatenate([r, [r[-1]]])
                    end = node
                if len(p) > 1:
                    kept.append(Ribbon(start, end, p, r))
        ribbons = kept
    return ribbons, centers


@dataclass
class Column:
    points: np.ndarray
    radii: np.ndarray
    closed: bool
    nodes: list
    ends: tuple

    @property
    def length(self):
        return float(np.hypot(*np.diff(self.points, axis=0).T).sum())


def _resample(p, r, step=0.1):
    d = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])
    n = max(2, math.ceil(d[-1] / step))
    s = np.linspace(0, d[-1], n + 1)
    q = np.stack([np.interp(s, d, p[:, 0]), np.interp(s, d, p[:, 1])], axis=1)
    return q, np.interp(s, d, r)


def _soft(values, sigma, *, closed=False):
    """Edge-aware Gaussian mean along the first axis. Window shrinks near ends."""
    v = np.asarray(values, dtype=float)
    n = len(v)
    k = max(1, int(math.ceil(3 * sigma)))
    if n < 3:
        return v
    off = np.arange(-k, k + 1)
    index = np.arange(n)[:, None] + off[None]
    w = np.broadcast_to(np.exp(-0.5 * (off / sigma) ** 2), index.shape).copy()
    if closed:
        index %= n
    else:
        room = np.minimum(np.arange(n), n - 1 - np.arange(n))[:, None]
        w *= np.abs(off)[None] <= np.maximum(room, 1)
        w *= (index >= 0) & (index < n)
        index = np.clip(index, 0, n - 1)
    w /= w.sum(axis=1, keepdims=True)
    return (v[index] * (w[..., None] if v.ndim == 2 else w)).sum(axis=1)


def _outward(ribbon, at_start):
    """Direction leaving a joint, measured beyond the distorted joint itself."""
    p = ribbon.points if at_start else ribbon.points[::-1]
    r = ribbon.radii if at_start else ribbon.radii[::-1]
    d = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])
    near = min(float(r[0]), 0.4 * d[-1])
    far = min(near + max(1.0, 1.5 * float(np.median(r))), d[-1])
    a = np.array([np.interp(near, d, p[:, k]) for k in (0, 1)])
    b = np.array([np.interp(far, d, p[:, k]) for k in (0, 1)])
    v = b - a
    n = np.hypot(*v)
    return v / n if n > 1e-9 else np.array([1.0, 0.0])


def split_corners(ribbons, cfg):
    """Turn a sharp bend into a joint. Satin cannot rotate inside its own width."""
    out = []
    fresh = 1 + max(max(r.a, r.b) for r in ribbons)
    for ribbon in ribbons:
        p, r = _resample(ribbon.points, ribbon.radii)
        n = len(p)
        reach = np.clip((r / 0.1).astype(int), 5, 25)
        turn = np.zeros(n)
        for i in range(n):
            k = min(int(reach[i]), i, n - 1 - i)
            if k < 5:
                continue
            u, v = p[i] - p[i - k], p[i + k] - p[i]
            den = np.hypot(*u) * np.hypot(*v)
            if den > 0:
                turn[i] = math.degrees(math.acos(np.clip(u @ v / den, -1, 1)))
        cuts = []
        for i in np.argsort(-turn, kind="stable").tolist():
            if turn[i] < cfg.corner:
                break
            if all(abs(i - j) > 1.5 * reach[i] for j in cuts):
                cuts.append(i)
        start, node = 0, ribbon.a
        for i in sorted(cuts):
            out.append(Ribbon(node, fresh, p[start : i + 1], r[start : i + 1]))
            start, node = i, fresh
            fresh += 1
        out.append(Ribbon(node, ribbon.b, p[start:], r[start:]))
    return [v for v in out if len(v.points) > 1]


def join(ribbons, cfg):
    """Pair strokes that continue through a joint into longer columns."""
    at = defaultdict(list)
    for i, v in enumerate(ribbons):
        at[v.a].append((i, True))
        at[v.b].append((i, False))
    partner = {}
    for node, ends in sorted(at.items()):
        # A star of petals has no through stroke. Each petal stays its own column.
        if not 2 <= len(ends) <= 4:
            continue
        options = []
        for x in range(len(ends)):
            for y in range(x + 1, len(ends)):
                i, j = ends[x], ends[y]
                if i[0] == j[0]:
                    continue
                u = _outward(ribbons[i[0]], i[1])
                v = _outward(ribbons[j[0]], j[1])
                bend = 180 - math.degrees(math.acos(np.clip(u @ v, -1, 1)))
                a, b = (float(np.median(ribbons[k[0]].radii)) for k in (i, j))
                ratio = max(a, b) / max(1e-6, min(a, b))
                if bend <= cfg.through_angle and ratio <= 2.2:
                    options.append((bend + 12 * (ratio - 1), i, j))
        for _, i, j in sorted(options):
            if i not in partner and j not in partner:
                partner[i], partner[j] = j, i
    columns = []
    used = set()
    for i in range(len(ribbons)):
        if i in used:
            continue
        # Walk back to one end of the chain, then collect it forward.
        here, entry = i, True
        seen = {i}
        closed = ribbons[i].a == ribbons[i].b and (i, True) not in partner
        while (here, entry) in partner:
            nxt, side = partner[here, entry]
            if nxt in seen:
                closed = nxt == i or closed
                break
            seen.add(nxt)
            here, entry = nxt, not side
        chain = [(here, entry)]
        used.add(here)
        while True:
            i2, side = chain[-1]
            nxt = partner.get((i2, not side))
            if nxt is None or nxt[0] in used:
                break
            chain.append(nxt)
            used.add(nxt[0])
        points, radii, nodes = [], [], []
        for k, (index, forward) in enumerate(chain):
            v = ribbons[index]
            p, r = _resample(v.points, v.radii)
            a, b = v.a, v.b
            if not forward:
                p, r, a, b = p[::-1], r[::-1], b, a
            if k == 0:
                nodes.append((0, a))
                points.append(p)
                radii.append(r)
            else:
                points.append(p[1:])
                radii.append(r[1:])
            nodes.append((sum(map(len, points)) - 1, b))
        columns.append(
            Column(
                np.concatenate(points),
                np.concatenate(radii),
                closed or nodes[0][1] == nodes[-1][1] and len(chain) > 1,
                nodes,
                (nodes[0][1], nodes[-1][1]),
            )
        )
    return columns


def _snap(p, guard):
    """Nearest lattice point inside the artwork, or None."""
    x, y = p[0] * GRID, p[1] * GRID
    options = sorted(
        ((math.hypot(i - x, j - y), i, j))
        for i in (math.floor(x), math.ceil(x))
        for j in (math.floor(y), math.ceil(y))
    )
    for _, i, j in options:
        # For a single point this is the same test as `covers`.
        if intersects_xy(guard, i / GRID, j / GRID):
            return i / GRID, j / GRID
    return None


def divide(path, guard, *, target=2.0, minimum=0.5):
    """Even lattice steps along a polyline, or None when it cannot be sewn."""
    p = np.asarray(path, dtype=float)
    d = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])
    if d[-1] < minimum:
        return None
    n = max(2, math.ceil(d[-1] / 0.1))
    s = np.linspace(0, d[-1], n + 1)
    dense = np.stack([np.interp(s, d, p[:, k]) for k in (0, 1)], axis=1)
    cfg = LineConfig(target=target, minimum=minimum, maximum=3.2, deviation=0.1)
    first, last = _snap(dense[0], guard), _snap(dense[-1], guard)
    if first is None or last is None:
        return None
    dense[0], dense[-1] = first, last
    try:
        chain, _, _ = place(dense, np.zeros(len(dense)), cfg, guard)
    except ValueError:
        return None
    return [tuple((np.round(dense[i] * GRID) / GRID).tolist()) for i in chain]


def _across_shape(polygon, rays, size=48):
    """Rays inside a shape. A very detailed shape is first cut to the place of each."""
    if get_num_coordinates(polygon) < 3000:
        return intersection(polygon, rays)
    out = []
    for i in range(0, len(rays), size):
        part = rays[i : i + size]
        x0, y0, x1, y1 = total_bounds(part)
        near = polygon.intersection(box(x0 - 1, y0 - 1, x1 + 1, y1 + 1))
        out.append(intersection(near, part))
    return np.concatenate(out)


class _Sections:
    """Cross sections of one column with rails kept inside the artwork."""

    def __init__(self, column, polygon, cfg, start, stop):
        p, r = column.points, column.radii
        self.column = column
        typical = max(0.3, float(np.median(r)))
        sigma = max(4.0, 6.0 * typical)
        q = _soft(p, max(2.0, 2.5 * typical), closed=column.closed)
        if not column.closed:
            q[0], q[-1] = p[0], p[-1]
        t = np.gradient(q, axis=0)
        t /= np.maximum(np.hypot(*t.T), 1e-9)[:, None]
        t = _soft(t, sigma, closed=column.closed)
        t /= np.maximum(np.hypot(*t.T), 1e-9)[:, None]
        n = np.stack([-t[:, 1], t[:, 0]], axis=1)
        ds = np.maximum(np.hypot(*np.gradient(q, axis=0).T), 1e-6)
        heading = np.unwrap(np.arctan2(t[:, 1], t[:, 0]))
        bend = np.gradient(heading) / ds
        level = _soft(r, max(3.0, 5.0 * typical), closed=column.closed)
        reach = np.minimum(1.35 * np.maximum(level, r) + 0.15, cfg.maximum)
        rays = linestrings(
            np.stack([q - reach[:, None] * n, q + reach[:, None] * n], axis=1)
        )
        cut = _across_shape(polygon, rays)
        left, right = np.zeros(len(q)), np.zeros(len(q))
        # The first piece of each ray that holds the center.
        pieces, ray = get_parts(cut, return_index=True)
        good = (get_type_id(pieces) == 1) & ~is_empty(pieces)
        good[good] = distance(pieces[good], as_points(q[ray[good]])) <= 1e-6
        ray, pieces = ray[good], pieces[good]
        ray, first = np.unique(ray, return_index=True)
        ends, of = get_coordinates(pieces[first], return_index=True)
        if len(ends):
            # Row by row this is the plain dot product of two short vectors.
            off = np.matmul((ends - q[ray[of]])[:, None], n[ray[of]][:, :, None])
            begin = np.flatnonzero(np.diff(of, prepend=-1))
            low = np.minimum.reduceat(off[:, 0, 0], begin)
            high = np.maximum.reduceat(off[:, 0, 0], begin)
            right[ray], left[ray] = np.maximum(0.0, -low), np.maximum(0.0, high)
        # An offset curve folds once its distance exceeds the bend radius.
        tight = 0.85 / np.maximum(np.abs(bend), 1e-6)
        left = np.where(bend > 0, np.minimum(left, tight), left)
        right = np.where(bend < 0, np.minimum(right, tight), right)
        for name, raw in (("left", left), ("right", right)):
            soft = _soft(raw, 3.0, closed=column.closed)
            setattr(self, name, np.minimum(soft, raw))
        self.q, self.n, self.t, self.ds, self.bend = q, n, t, ds, bend
        self.start, self.stop = start, stop

    def width(self):
        return self.left + self.right


def _stations(sec, lo, hi, cfg):
    """Fractional indices so that the outer rail keeps the requested spacing."""
    index = np.arange(lo, hi + 1)
    outer = np.where(sec.bend > 0, sec.right, sec.left)[index]
    stretch = 1 + outer * np.abs(sec.bend[index])
    rate = sec.ds[index] * stretch / (cfg.spacing / 2)
    total = np.concatenate([[0], np.cumsum((rate[1:] + rate[:-1]) / 2)])
    count = max(1, int(round(total[-1])))
    return np.interp(np.linspace(0, total[-1], count + 1), total, index)


class _Sewer:
    """Collects one continuous path. Walk segments are placed lazily."""

    def __init__(self, polygon, cfg):
        self.guard = polygon
        self.cfg = cfg
        self.needles = []
        self.kinds = []
        self.pending = []
        self.gaps = []
        self.router = None
        self.detours = 0
        self.throws = 0
        self.line = LineConfig(
            target=cfg.walk, minimum=cfg.minimum, maximum=3.2, deviation=0.1
        )

    @property
    def here(self):
        return self.needles[-1] if self.needles else None

    def walk(self, points):
        for p in points:
            p = (float(p[0]), float(p[1]))
            if not self.pending or math.dist(self.pending[-1], p) > 1e-6:
                self.pending.append(p)

    def flush(self):
        """Turn pending center travel into contained running stitches."""
        path, self.pending = self.pending, []
        if len(path) < 2:
            if path and not self.needles:
                self._start(path[0])
            return
        if self.here is not None and math.dist(self.here, path[0]) > 1e-9:
            path = [self.here, *path]
        p = np.asarray(path)
        d = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])
        if d[-1] < self.cfg.minimum:
            return
        n = max(2, math.ceil(d[-1] / 0.1))
        s = np.linspace(0, d[-1], n + 1)
        dense = np.stack([np.interp(s, d, p[:, 0]), np.interp(s, d, p[:, 1])], axis=1)
        if self.here is None:
            first = _snap(dense[0], self.guard)
            if first is None:
                raise ValueError("no entry point inside the artwork")
            dense[0] = first
        try:
            chain, _, _ = place(dense, np.zeros(len(dense)), self.line, self.guard)
        except ValueError:
            if self.detour(path[-1]):
                return
            # Satin covers this walk, so it may leave the center line at a corner. It
            # still may not leave the shape.
            loose = replace(self.line, corridor=0.5)
            try:
                chain, _, _ = place(dense, np.zeros(len(dense)), loose, self.guard)
            except ValueError:
                self.gaps.append(("walk", tuple(path[0]), tuple(path[-1])))
                return
        spots = [tuple((np.round(dense[i] * GRID) / GRID).tolist()) for i in chain]
        if self.here is None:
            self._start(spots[0])
        for spot in spots[1:]:
            self.stitch(spot, "walk")

    def detour(self, target):
        """Reach a point through the inside of the shape when a walk is blocked."""
        here = self.here
        goal = _snap(target, self.guard)
        if here is None or goal is None:
            return False
        if math.dist(here, goal) < self.cfg.minimum:
            return True
        if self.router is None:
            self.router = Travel(self.guard)
        path = self.router.path(here, goal)
        if path is None:
            return False
        for spot in path[1:]:
            self.stitch(spot, "walk")
        self.detours += 1
        return self.here == goal

    def _start(self, p):
        spot = _snap(p, self.guard)
        if spot is None:
            raise ValueError("no entry point inside the artwork")
        self.needles.append(spot)

    def stitch(self, p, kind, *, inside=False):
        """Append one validated stitch. Returns False when it is not permitted.

        `inside` says that the caller has just tested this very stitch.
        """
        here = self.here
        if here is None:
            self.needles.append(p)
            return True
        size = math.dist(here, p)
        if not self.cfg.minimum - 1e-9 <= size <= self.cfg.maximum + 1e-9:
            return False
        if not inside and not self.guard.covers(LineString((here, p))):
            return False
        if len(self.needles) > self.cfg.max_stitches:
            raise ValueError("stitch budget")
        self.needles.append(p)
        self.kinds.append(kind)
        return True

    def satin(self, sec, lo, hi, backward):
        """Zigzag between the rails of sections lo..hi. Returns stations sewn."""
        cfg = self.cfg
        width = sec.width()
        usable = np.nonzero(width[lo : hi + 1] >= 0.85 * cfg.narrowest)[0]
        if len(usable) < 3:
            return 0
        lo, hi = lo + int(usable[0]), lo + int(usable[-1])
        stations = _stations(sec, lo, hi, cfg)
        if backward:
            stations = stations[::-1]
        index = np.arange(len(sec.q))
        look = {
            k: np.interp(stations, index, v)
            for k, v in (
                ("x", sec.q[:, 0]),
                ("y", sec.q[:, 1]),
                ("u", sec.n[:, 0]),
                ("v", sec.n[:, 1]),
                ("l", sec.left),
                ("r", sec.right),
                ("b", sec.bend),
            )
        }
        # Enter from the center line toward the farther rail.
        side = 1
        if self.pending or self.here is not None:
            here = self.pending[-1] if self.pending else self.here
            away = (here[0] - look["x"][0]) * look["u"][0]
            away += (here[1] - look["y"][0]) * look["v"][0]
            side = -1 if away > 0 else 1
        self.flush()
        sewn = missed = 0
        inner_turn = 0
        for i in range(len(stations)):
            reach = look["l"][i] if side > 0 else look["r"][i]
            wide = look["l"][i] + look["r"][i]
            inside = (look["b"][i] > 0) == (side > 0)
            if inside and abs(look["b"][i]) > 1e-6:
                gap = cfg.spacing * (1 - reach * abs(look["b"][i]))
                gap /= 1 + (wide - reach) * abs(look["b"][i])
                if gap < cfg.short_stitch:
                    inner_turn += 1
                    if inner_turn % 2:
                        # Alternate short stitches keep the inner rail from
                        # collecting every penetration of a tight curve.
                        reach = max(reach - 0.35 * wide, -0.15 * wide)
            done = False
            for pull in (0.0, 0.07, 0.15, 0.25, 0.4, 0.6):
                d = side * (reach - pull)
                p = (
                    look["x"][i] + d * look["u"][i],
                    look["y"][i] + d * look["v"][i],
                )
                spot = _snap(p, self.guard)
                if spot is None or spot == self.here:
                    continue
                if self._across(spot):
                    done = True
                    break
            sewn += done
            missed = 0 if done else missed + 1
            if missed == 3:
                # The needle is cut off from this column. Walk inside and resume.
                self.detour((look["x"][i], look["y"][i]))
            side = -side
        return sewn

    def radial(self, flower):
        """Satin spokes around a center, with staggered inner landings."""
        cfg = self.cfg
        self.walk([flower.center])
        self.flush()
        c = np.asarray(flower.center)
        ring = np.vstack([flower.outline, flower.outline[:1]])
        d = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(ring, axis=0).T))])
        count = max(12, round(d[-1] / cfg.spacing))
        # Neighboring spokes start at different depths, so the center stays soft.
        depth = (0.14, 0.52, 0.32, 0.62)
        sewn = 0
        for i in range(count + 1):
            for half in (0.0, 0.5):
                at = (i + half) / count * d[-1]
                if at > d[-1]:
                    break
                rim = np.array([np.interp(at, d, ring[:, k]) for k in (0, 1)])
                level = 1.0 if half == 0 else depth[i % 4]
                for pull in (0.0, 0.05, 0.1, 0.18, 0.3):
                    f = level - pull if level == 1.0 else level + pull
                    spot = _snap(c + f * (rim - c), self.guard)
                    if spot and spot != self.here and self._across(spot):
                        sewn += 1
                        break
        self.walk([self.here, flower.center])
        self.flush()
        return sewn

    def _across(self, spot):
        """One satin throw. Wide throws receive staggered intermediate landings."""
        here = self.here
        if here is None:
            return self.stitch(spot, "satin")
        size = math.dist(here, spot)
        if size <= self.cfg.split_above:
            return self.stitch(spot, "satin")
        parts = math.ceil(size / 4.0)
        # Equal steps of the golden section never line up, so no groove appears.
        # Every second throw runs the other way. Both count from the same rail.
        phase = 0.6 * ((self.throws * 0.381966) % 1.0) - 0.3
        phase = phase if self.throws % 2 else -phase
        self.throws += 1
        middle = []
        for k in range(1, parts):
            f = (k + phase) / parts
            m = tuple(a + f * (b - a) for a, b in zip(here, spot))
            q = _snap(m, self.guard)
            if q is None:
                return False
            middle.append(q)
        trail = [here, *middle, spot]
        if any(
            not self.cfg.minimum <= math.dist(a, b) <= self.cfg.maximum
            or not self.guard.covers(LineString((a, b)))
            for a, b in zip(trail, trail[1:])
        ):
            return False
        for q in trail[1:]:
            self.stitch(q, "satin", inside=True)
        return True


def _hosts(columns):
    """At a sharp corner two columns end. One of them must fill the outer corner."""
    ends = defaultdict(list)
    for c, col in enumerate(columns):
        for i, node in col.nodes:
            ends[node].append((c, col.closed or 0 < i < len(col.points) - 1))
    out = defaultdict(set)
    for node, members in ends.items():
        if len(members) == 2 and members[0][0] != members[1][0]:
            if not any(through for _, through in members):
                c = max((m[0] for m in members), key=lambda c: (columns[c].length, -c))
                out[c].add(node)
    return out


def _extend(column, polygon, cfg, degree, corners=()):
    """Reach the artwork edge at free tips. Thinning stops one radius short.

    A node in `corners` stays where it is. The column then passes over it, and the
    column that turns off there starts below this one.
    """
    if column.closed:
        return column
    p, r = column.points, column.radii
    nodes = list(column.nodes)
    for front in (True, False):
        node = column.ends[0] if front else column.ends[1]
        if degree[node] != 1 and node not in corners:
            continue
        line = p if front else p[::-1]
        radius = r if front else r[::-1]
        k = min(len(line) - 1, max(4, int(10 * float(np.median(radius)))))
        v = line[0] - line[k]
        size = np.hypot(*v)
        if size < 1e-6:
            continue
        v = v / size
        limit = 1.6 * float(radius[: k + 1].max()) + 0.4
        ray = polygon.intersection(LineString((line[0], line[0] + limit * v)))
        part = next(
            (
                g
                for g in getattr(ray, "geoms", [ray])
                if g.geom_type == "LineString" and g.distance(Point(line[0])) < 1e-6
            ),
            None,
        )
        # Stop slightly inside so a lattice landing still fits.
        room = (part.length if part is not None else 0) - 0.08
        n = int(room / 0.1)
        if n < 1:
            continue
        tip = line[0] + np.outer(np.arange(n, 0, -1) * 0.1, v)
        # The artwork edge limits the rails. A square end keeps its full width.
        full = np.full(n, float(radius[: k + 1].max()))
        if front:
            p, r = np.vstack([tip, p]), np.concatenate([full, r])
            nodes = [(i + n, k2) for i, k2 in nodes]
            if node not in corners:
                nodes[0] = (0, nodes[0][1])
        else:
            p, r = np.vstack([p, tip[::-1]]), np.concatenate([r, full])
            if node not in corners:
                nodes[-1] = (len(p) - 1, nodes[-1][1])
    return Column(p, r, False, nodes, column.ends)


def _assemble(ribbons, polygon, cfg):
    """Columns with their final ends, and how many strokes meet at each node."""
    ribbons = split_corners(ribbons, cfg)
    degree = Counter(k for v in ribbons for k in (v.a, v.b))
    columns = join(ribbons, cfg)
    corners = _hosts(columns)
    columns = [
        _extend(col, polygon, cfg, degree, corners.get(c, ()))
        for c, col in enumerate(columns)
    ]
    return columns, degree


class _Layout:
    """Columns of one component, how they meet, and the column that comes first."""

    def __init__(self, ribbons, polygon, cfg):
        self.flowers = find_rosettes(ribbons, polygon, cfg)
        ribbons, self.centers = _attach(ribbons, self.flowers)
        self.columns, self.degree = [], {}
        if not ribbons:
            return
        self.columns, self.degree = _assemble(ribbons, polygon, cfg)
        if len(self.columns) > 1500:
            raise ValueError("column budget")
        # Which columns pass through each node, and which only end there.
        self.passing = defaultdict(list)
        for c, col in enumerate(self.columns):
            for i, node in col.nodes:
                self.passing[node].append((c, i))
        # Side strokes that end on a column make it a good root.
        rank = []
        for c, col in enumerate(self.columns):
            hosts = sum(
                1
                for i, node in col.nodes
                if self.through(c, i)
                for d, j in self.passing[node]
                if d != c and not self.through(d, j)
            )
            rank.append((hosts * 3 + col.length * 0.1, c))
        self.root = max(rank, key=lambda v: (v[0], -v[1]))[1]

    def through(self, c, i):
        col = self.columns[c]
        return col.closed or 0 < i < len(col.points) - 1


_LAYOUTS = Recent(3)


def _layout(ribbons, polygon, cfg):
    """(layout, sections) of a shape. They do not depend on the row distance or start."""
    key = (
        polygon.wkb,
        replace(cfg, spacing=ColumnConfig.spacing),
        tuple((v.a, v.b, v.points.tobytes(), v.radii.tobytes()) for v in ribbons),
    )

    def make():
        plan = _Layout(ribbons, polygon, cfg)
        return plan, _cross(plan, polygon, cfg) if plan.columns else []

    return _LAYOUTS.get(key, make)


def _cross(plan, polygon, cfg):
    """Cross sections of every column, shortened where another column covers it."""
    columns, centers = plan.columns, plan.centers
    out = []
    for col in columns:
        last = len(col.points) - 1
        trim = [0, last]
        if not col.closed:
            for side, (i, node) in ((0, col.nodes[0]), (1, col.nodes[-1])):
                hosts = [
                    float(columns[d].radii[j])
                    for d, j in plan.passing[node]
                    if plan.through(d, j)
                ]
                if i not in (0, last):
                    cut = 0
                elif node in centers:
                    cut = int(0.75 * centers[node].radius / 0.1)
                elif hosts:
                    # Start under the host's edge. The host covers this overlap.
                    cut = int(max(0.0, max(hosts) - cfg.joint_overlap) / 0.1)
                elif plan.degree[node] >= 5:
                    cut = int(0.35 * float(col.radii[i]) / 0.1)
                else:
                    cut = 0
                cut = min(cut, last // 3)
                trim[side] = cut if side == 0 else last - cut
        out.append(_Sections(col, polygon, cfg, *trim))
    return out


def other_start(ribbons, polygon, cfg=None):
    """The far end of the first column, or None when only one start exists."""
    plan, _ = _layout(ribbons, polygon, cfg or ColumnConfig())
    if not plan.columns or plan.columns[plan.root].closed:
        return None
    return tuple(map(float, plan.columns[plan.root].points[-1]))


def digitize(ribbons, polygon, cfg=None, *, near=None):
    """Sew one connected stroke component. Returns (needles, kinds, report)."""
    cfg = cfg or ColumnConfig()
    if polygon.geom_type != "Polygon" or not polygon.is_valid or polygon.is_empty:
        raise ValueError("one valid polygon required")
    if not ribbons:
        raise ValueError("no strokes")
    prepare(polygon)
    plan, sections = _layout(ribbons, polygon, cfg)
    flowers, centers = plan.flowers, plan.centers
    if not plan.columns:
        return _lone_rosette(flowers[0], polygon, cfg)
    columns, root = plan.columns, plan.root
    passing, through = plan.passing, plan.through
    sewer = _Sewer(polygon, cfg)
    done, opened = set(), set()
    satin_columns = 0
    thin = []

    def visit(c, at):
        """Sew a column from `at` and come back to `at`."""
        nonlocal satin_columns
        done.add(c)
        col, sec = columns[c], sections[c]
        last = len(col.points) - 1
        if col.closed:
            legs = [(at, last, True), (0, at, True)] if at else [(0, last, True)]
        else:
            legs = [(at, last, False), (at, 0, False)]
            # The longer leg first keeps the joint away from a short stub.
            legs = [v for v in legs if v[0] != v[1]]
            legs.sort(key=lambda v: -abs(v[1] - v[0]))
        stops = defaultdict(list)
        for i, node in col.nodes:
            stops[i].append(node)

        def pause(i):
            for node in stops.get(i, ()):
                if node in centers and node not in opened:
                    opened.add(node)
                    sewer.radial(centers[node])
                for d, j in sorted(
                    passing[node],
                    key=lambda v: (through(*v), len(columns[v[0]].points)),
                ):
                    if d not in done:
                        visit(d, j)
                        sewer.walk([col.points[i]])

        if col.closed:
            order = [i for a, b, _ in legs for i in range(a, b + 1)]
            for i in order:
                sewer.walk([col.points[i]])
                pause(i)
            wide = 0
            for a, b, _ in reversed(legs):
                wide += sewer.satin(sec, a, b, True)
            satin_columns += wide > 0
            if not wide:
                sewer.walk(col.points[order[::-1]])
                sewer.flush()
                thin.append(c)
            return
        for start, stop, _ in legs:
            step = 1 if stop > start else -1
            for i in range(start, stop + step, step):
                sewer.walk([col.points[i]])
                pause(i)
            lo, hi = min(start, stop), max(start, stop)
            lo, hi = max(lo, sec.start), min(hi, sec.stop)
            wide = np.nonzero(sec.width()[lo : hi + 1] >= 0.85 * cfg.narrowest)[0]
            if len(wide) >= 5:
                # The narrow tip gets a return walk. Satin resumes where it fits.
                edge = lo + int(wide[-1 if step > 0 else 0])
                sewer.flush()
                if abs(stop - edge) * 0.1 >= cfg.minimum:
                    sewer.walk(col.points[stop:edge:-step])
                if sewer.satin(sec, lo, hi, step > 0):
                    satin_columns += 1
                    sewer.walk([col.points[start]])
                    continue
            thin.append(c)
            sewer.flush()
            sewer.walk(col.points[np.arange(stop, start - step, -step)])
            sewer.flush()

    import sys

    depth = sys.getrecursionlimit()
    sys.setrecursionlimit(max(depth, 4 * len(columns) + 400))
    try:
        begin = 0
        if near is not None:
            ends = columns[root].points[[0, -1]]
            begin = int(np.argmin(np.hypot(*(ends - np.asarray(near)).T)))
        visit(
            root,
            0 if columns[root].closed or begin == 0 else len(columns[root].points) - 1,
        )
    finally:
        sys.setrecursionlimit(depth)
    sewer.pending = []
    unreached = [c for c in range(len(columns)) if c not in done]
    if len(sewer.needles) < 3:
        raise ValueError("strokes are too small for satin or running stitches")
    report = _report(
        columns, sections, sewer, polygon, cfg, satin_columns, thin, unreached
    )
    report["rosettes"] = [
        dict(center_mm=f.center, radius_mm=f.radius, lobes=f.lobes) for f in flowers
    ]
    return sewer.needles, sewer.kinds, report


def _lone_rosette(flower, polygon, cfg):
    sewer = _Sewer(polygon, cfg)
    sewer.radial(flower)
    if len(sewer.needles) < 3:
        raise ValueError("rosette is too small")
    report = _report([], [], sewer, polygon, cfg, 0, [], [])
    report["rosettes"] = [
        dict(center_mm=flower.center, radius_mm=flower.radius, lobes=flower.lobes)
    ]
    return sewer.needles, sewer.kinds, report


def _report(columns, sections, sewer, polygon, cfg, satin_columns, thin, unreached):
    needles, kinds = sewer.needles, sewer.kinds
    if not kinds:
        raise ValueError("no stitch fits inside this shape")
    legs = [(a, b) for a, b in zip(needles, needles[1:])]
    lines = linestrings(legs)
    outside = int((~covers(polygon, lines)).sum())
    if outside:
        raise ValueError(f"{outside} stitches leave the artwork")
    thread = imprint(needles)
    footprint = thread.intersection(polygon)
    missing = polygon.difference(thread).buffer(-0.02).buffer(0.02)
    patches = sorted(
        (
            dict(area_mm2=g.area, at_mm=tuple(g.representative_point().coords[0]))
            for g in getattr(missing, "geoms", [missing])
            if g.area > 0.15
        ),
        key=lambda v: -v["area_mm2"],
    )
    sizes = [math.dist(a, b) for a, b in legs]
    cells = Counter((math.floor(x * 2), math.floor(y * 2)) for x, y in needles)
    turns = [
        math.degrees(
            float(np.abs(np.diff(np.unwrap(np.arctan2(s.t[:, 1], s.t[:, 0])))).max())
        )
        for s in sections
        if len(s.t) > 2
    ]
    widths = np.concatenate(
        [s.width()[s.start : s.stop + 1] for s in sections] or [np.zeros(1)]
    )
    return dict(
        settings=asdict(cfg),
        columns=len(columns),
        satin_legs=satin_columns,
        running_columns=len(set(thin)),
        unreached_columns=len(unreached),
        stitches=len(kinds),
        satin_stitches=kinds.count("satin"),
        walk_stitches=kinds.count("walk"),
        area_ratio=footprint.area / polygon.area,
        overflow_area_mm2=max(0.0, thread.area - footprint.area),
        uncovered_area_mm2=max(0.0, polygon.area - footprint.area),
        uncovered_patches=patches[:40],
        minimum_stitch_mm=min(sizes),
        maximum_stitch_mm=max(sizes),
        width_mm=(
            float(widths.min()),
            float(np.median(widths)),
            float(widths.max()),
        ),
        maximum_section_turn_deg=max(turns, default=0.0),
        split_throws=sum(s > cfg.split_above for s in sizes),
        peak_landings_per_half_mm=max(cells.values()),
        skipped_walks=len(sewer.gaps),
        rerouted_walks=sewer.detours,
        outside=outside,
        internal_jumps=0,
    )


def rails(ribbons, polygon, cfg=None):
    """Diagnostic cross sections, exactly as used for sewing."""
    cfg = cfg or ColumnConfig()
    prepare(polygon)
    ribbons, _ = _attach(ribbons, find_rosettes(ribbons, polygon, cfg))
    if not ribbons:
        return []
    out = []
    for col in _assemble(ribbons, polygon, cfg)[0]:
        sec = _Sections(col, polygon, cfg, 0, len(col.points) - 1)
        out.append(
            dict(
                center=sec.q,
                left=sec.q + sec.left[:, None] * sec.n,
                right=sec.q - sec.right[:, None] * sec.n,
            )
        )
    return out
