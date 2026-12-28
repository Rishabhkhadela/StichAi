"""Sewn ways below later thread, where the plain plan would cut.

A cut between two parts of one thread is only needed when the way between them would
show. Where a later object covers the way completely, the needle can sew there instead.
The way becomes the beginning of the next object. Its region is declared in the plan
like every other region, and every stitch is validated in it.

Three rules keep it invisible. The way lies inside shapes that are sewn later, with room
for the width of the thread. A dark thread never goes below a much lighter one. And the
finished stitches are painted in their order: a way of which anything shows is taken out
again, and the cut comes back.
"""

import heapq
import math

import numpy as np
import shapely
from PIL import Image, ImageDraw
from shapely import STRtree, prepare, union_all
from shapely.geometry import LineString, Point

from . import imaging
from .linework import THREAD

# Between a way and the edge of the shapes that hide it: half a thread and a margin.
INSET = 0.26
# The same for a second try, when the finished stitches left something to see.
WIDER = 0.45
# Two shapes of one thread that are this close need no other cover between them.
EDGE = 0.08
# Tolerance of the outlines in the search.
ROUGH = 0.04
# Longest way in millimeters. A longer one would stiffen the cloth more than it saves.
LONGEST = 40.0
# How far a way may run over the object that was just sewn, to get below the cover. It
# is the same thread, so no other color shows. A small mark may be crossed completely.
STEP, SMALL, ACROSS = 0.7, 6.0, 2.0
# A thread that is darker than its cover by more than this in L* could show through.
DARKER = 30.0
# Room around both ends in which a way is searched.
AROUND = 3.0
# Pixels per millimeter of the grids, and what may show of one way in square mm.
FINE, SHOWS = 10, 0.06
# How many pixels the search follows from a shape, and from the end of its stitches.
BESIDE, DOOR = 4, 8
COVERS = ("satin", "tatami")


def _polygons(g):
    return [p for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon" and p.area]


def _lightness(colors):
    """L* of each thread."""
    from .source_audit import _lab

    return _lab(np.array(colors, dtype=np.float32).reshape(-1, 3))[:, 0].tolist()


class _Sheet:
    """Shapes as pixels of one grid."""

    def __init__(self, bounds):
        x0, y0, x1, y1 = bounds
        # The middle of every pixel is a place of the 0.1 mm grid.
        self.corner = np.floor(np.array([x0, y0]) * FINE) / FINE - 1.05
        self.size = math.ceil((x1 - x0 + 2) * FINE), math.ceil((y1 - y0 + 2) * FINE)

    def paint(self, polygons, part=None):
        """A picture of the shapes, or only the `part` of it as (rows, columns)."""
        size, corner = self.size, (0, 0)
        if part:
            size = [max(1, min(v.stop, n) - v.start) for v, n in zip(part[::-1], size)]
            corner = part[1].start, part[0].start
        sheet = Image.new("1", tuple(size), 0)
        pen = ImageDraw.Draw(sheet)
        # Holes go first where a shape lies inside the hole of another one.
        for g in sorted(polygons, key=lambda g: -g.area):
            pen.polygon(self._ring(g.exterior, corner), fill=1)
            for hole in g.interiors:
                pen.polygon(self._ring(hole, corner), fill=0)
        return np.asarray(sheet)

    def _ring(self, ring, corner=(0, 0)):
        p = (np.asarray(ring.coords)[:, :2] - self.corner) * FINE - 0.5 - corner
        return [tuple(v) for v in p.tolist()]


class Cover:
    """What hides the ways of every thread, for one order of the threads."""

    def __init__(self, objects, plans, blocks, colors):
        """`plans` by object, `blocks` as ordered threads, `colors` with their RGB."""
        self.objects = objects
        self.color = {k: plans[k]["color"] for k in objects}
        self.shapes, self.known, self.shut, self.last = {}, {}, set(), {}
        # The search needs no fine outlines. `INSET` holds more than the difference.
        self.bodies = {
            k: o.polygon.simplify(ROUGH)
            for k, o in objects.items()
            if o.polygon is not None
        }
        mine = {c: [] for c in blocks}
        for k, o in objects.items():
            plan = plans[k]
            if o.polygon is not None and plan["strategy"] in COVERS:
                if plan["coverage"]["top"]["area_ratio"] >= 0.95:
                    self.shapes[k] = self.bodies[k]
                    mine[plan["color"]].append(self.shapes[k])
        every = [g for v in mine.values() for g in v]
        self.rooms, self.hidden = {}, {}
        if not every:
            return
        boxes = np.array([g.bounds for g in every])
        self.sheet = _Sheet((*boxes[:, :2].min(axis=0), *boxes[:, 2:].max(axis=0)))
        pixels = {c: self.sheet.paint(v) for c, v in mine.items() if v}
        light = dict(zip(blocks, _lightness([colors[c] for c in blocks])))
        for n, c in enumerate(blocks):
            later = [
                d
                for d in blocks[n + 1 :]
                if d in pixels and light[d] - light[c] <= DARKER
            ]
            if not later:
                continue
            hidden = np.logical_or.reduce([pixels[d] for d in later])
            inner = imaging.erode(hidden, INSET * FINE)
            self.hidden[c] = hidden
            self.rooms[c] = imaging.components(inner, limit=10**6)[0]

    def _reached(self, color, body, steps, spot=None):
        """Hidden rooms that begin at this shape, or at one place on it.

        From there the way may go `steps` pixels below other thread or over the shape.
        """
        if color not in self.rooms:
            return []
        area = body if spot is None else Point(spot).buffer(steps / FINE)
        x0, y0, x1, y1 = area.bounds
        i, j = np.floor((np.array([x0, y0]) - self.sheet.corner) * FINE).astype(int)
        k, m = np.ceil((np.array([x1, y1]) - self.sheet.corner) * FINE).astype(int)
        wide = steps + 1
        part = (
            slice(max(0, j - wide), max(0, m + wide)),
            slice(max(0, i - wide), max(0, k + wide)),
        )
        labels = self.rooms[color][part]
        if not labels.any():
            return []
        own = self.sheet.paint([body], part) if body.geom_type == "Polygon" else None
        free = self.hidden[color][part]
        if own is not None:
            free = free | own
        if spot is None and own is not None:
            here = own
        else:
            here = np.zeros(labels.shape, dtype=bool)
            points = [spot] if spot is not None else body.coords
            at = np.floor((np.array(points) - self.sheet.corner) * FINE).astype(int)
            y, x = at[:, 1] - part[0].start, at[:, 0] - part[1].start
            here[y.clip(0, len(here) - 1), x.clip(0, here.shape[1] - 1)] = True
        for _ in range(steps):
            more = here.copy()
            more[1:] |= here[:-1]
            more[:-1] |= here[1:]
            more[:, 1:] |= here[:, :-1]
            more[:, :-1] |= here[:, 1:]
            here = more & free | here
        found = np.unique(labels[here])
        return found[found > 0].tolist()

    def _step(self, key):
        """How far the needle may go over this object when it is finished."""
        g = self.objects[key].polygon
        return ACROSS if g is not None and g.area < SMALL else STEP

    def ties(self, group, color):
        """For each exit of each stop: the stops that it can reach below other thread.

        A quick answer from rooms and distances. `way` finds the real one.
        """
        size = max(len(s.exits) for s in group)
        keys, n = {s.key: i for i, s in enumerate(group)}, len(group)
        rooms = int(self.rooms[color].max()) + 1 if color in self.rooms else 1
        leave = np.zeros((n * size, rooms), dtype=np.float32)
        enter = np.zeros((rooms, n), dtype=np.float32)
        out = np.zeros((n * size, n), dtype=bool)
        solid = [s.key for s in group if s.key in self.shapes]
        tree = STRtree([self.shapes[k] for k in solid])
        for i, s in enumerate(group):
            o, known = self.objects[s.key], {}
            body = self.bodies.get(s.key)
            if body is None:
                body = LineString([p for v in o.strokes for p in v.points])
            around = self._reached(color, body, BESIDE)
            enter[around, i] = 1
            small = self._step(s.key) == ACROSS
            for slot, p in enumerate(map(tuple, s.exits.tolist())):
                if p not in known:
                    # A small mark may be left on any side, a large one where it ends.
                    beside = tree.query(body if small else Point(p), "dwithin", EDGE)
                    known[p] = (
                        around if small else self._reached(color, body, DOOR, p),
                        [keys[solid[j]] for j in beside.tolist()],
                    )
                leave[i * size + slot, known[p][0]] = 1
                out[i * size + slot, known[p][1]] = True
        for at in range(0, len(leave), 1024):
            out[at : at + 1024] |= leave[at : at + 1024] @ enter > 0
        out = out.reshape(n, size, n)
        out[np.arange(n), :, np.arange(n)] = False
        for a, slot, b in self.shut:
            if a in keys and b in keys:
                out[keys[a], slot, keys[b]] = False
        self.last[color] = keys, out
        return out

    def tied(self, a, slot, b):
        """Whether the last answer of `ties` holds a way from this exit."""
        keys, out = self.last[self.color[a]]
        return bool(out[keys[a], slot, keys[b]])

    def way(self, a, b, start, goal, inset=INSET):
        """Lattice points from `start` on object `a` to `goal` on object `b`, or None."""
        key = a, b, tuple(start), tuple(goal), inset
        if key not in self.known:
            self.known[key] = self._way(a, b, start, goal, inset)
        return self.known[key]

    def _way(self, a, b, start, goal, inset):
        far = math.dist(start, goal)
        if far > LONGEST:
            return None
        color, sheet = self.color[b], self.sheet
        ends = np.array([start, goal])
        at = np.round((ends - sheet.corner) * FINE - 0.5).astype(int)
        if (at < 0).any() or (at >= sheet.size).any():
            return None  # Beyond every covering shape nothing is hidden.
        around = round(min(AROUND + 0.5 * far, 12) * FINE)
        (i, j), (k, m) = at.min(axis=0) - around, at.max(axis=0) + around + 1
        part = slice(max(0, j), m), slice(max(0, i), k)
        own, there = (
            sheet.paint([self.bodies[v]], part) if v in self.bodies else None
            for v in (a, b)
        )
        shape_ = own if own is not None else there if there is not None else None
        if color in self.hidden:
            hidden = self.hidden[color][part]
        elif shape_ is not None:
            hidden = np.zeros(shape_.shape, dtype=bool)
        else:
            return None
        # A shape of the same thread may show it, so the object itself always counts.
        covered = hidden if there is None else hidden | there
        free = imaging.erode(covered, inset * FINE)
        if there is not None:
            free |= there
        # The first and the last step cross the edge of the two objects themselves.
        at -= (part[1].start, part[0].start)
        yy, xx = np.ogrid[: free.shape[0], : free.shape[1]]
        for body, (x, y), reach in (own, at[0], self._step(a)), (there, at[1], STEP):
            disc = (xx - x) ** 2 + (yy - y) ** 2 <= (reach * FINE) ** 2
            free |= disc & (covered if body is None else covered | body)
            free[y, x] = True
        steps = _route(free, tuple(at[0].tolist()), tuple(at[1].tolist()))
        if not steps:
            return None
        points = np.round((np.array(steps) + (part[1].start, part[0].start)), 0)
        points = np.round((points + 0.5) / FINE + sheet.corner, 1)
        points = [tuple(v) for v in points.tolist()]
        points[0], points[-1] = tuple(start), tuple(goal)
        length = math.fsum(map(math.dist, points, points[1:]))
        return points if length <= min(LONGEST, 2.5 * far + 8) else None


# Steps of the route search in pixels, and the shortest and longest stitch of a way.
PITCH, SHORTEST, FARTHEST = 3, 5.0, 25.0
AWAY = [(0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)]


def _route(free, start, goal):
    """Pixels from `start` to `goal` through free ones, a stitch apart, or None."""
    labels, _ = imaging.components(free, limit=10**6)
    if labels[start[1], start[0]] != labels[goal[1], goal[0]]:
        return None
    h, w = free.shape
    if math.dist(start, goal) >= SHORTEST and _clear(free, start, goal):
        return _divided(start, goal)
    # For every direction: whether a whole step stays on free pixels.
    open_ = []
    for dx, dy in AWAY:
        ok = free.copy()
        for n in range(1, PITCH + 1):
            moved = np.zeros_like(free)
            x, y = n * dx, n * dy
            moved[max(0, -y) : h - max(0, y), max(0, -x) : w - max(0, x)] = free[
                max(0, y) : h - max(0, -y), max(0, x) : w - max(0, -x)
            ]
            ok &= moved
        open_.append(ok.tobytes())
    ways = [
        (row, PITCH * dx, PITCH * dy, PITCH * math.hypot(dx, dy))
        for row, (dx, dy) in zip(open_, AWAY)
    ]
    best, prior = {start: 0.0}, {start: None}
    queue = [(math.dist(start, goal), 0.0, start)]
    while queue:
        _, d, here = heapq.heappop(queue)
        if d > best[here]:
            continue
        x, y = here
        if math.dist(here, goal) <= 2 * PITCH and _clear(free, here, goal):
            break
        for row, dx, dy, size in ways:
            if row[y * w + x]:
                there, total = (x + dx, y + dy), d + size
                if total < best.get(there, math.inf):
                    best[there], prior[there] = total, here
                    heapq.heappush(
                        queue, (total + math.dist(there, goal), total, there)
                    )
    else:
        return None
    path = [goal]
    while here is not None:
        path.append(here)
        here = prior[here]
    return _stitches(free, path[::-1])


def _clear(free, a, b):
    """Whether every pixel on the straight line is free."""
    n = max(abs(a[0] - b[0]), abs(a[1] - b[1]), 1)
    x = np.rint(np.linspace(a[0], b[0], n + 1)).astype(int)
    y = np.rint(np.linspace(a[1], b[1], n + 1)).astype(int)
    return bool(free[y, x].all())


def _divided(a, b):
    n = max(1, math.ceil(math.dist(a, b) / FARTHEST))
    return [
        tuple(round(p + (q - p) * k / n) for p, q in zip(a, b)) for k in range(n + 1)
    ]


def _stitches(free, path):
    """The same way in few stitches of a good length, or None."""
    n = len(path)
    # The fewest stitches to every point of the path, and the point before it.
    count, before = [0] + [math.inf] * (n - 1), [None] * n
    for k in range(1, n):
        for j in range(k - 1, -1, -1):
            size = math.dist(path[j], path[k])
            if size > FARTHEST + 2 * PITCH:
                break
            if not SHORTEST <= size <= FARTHEST or count[j] + 1 >= count[k]:
                continue
            if _clear(free, path[j], path[k]):
                count[k], before[k] = count[j] + 1, j
    if before[-1] is None:
        return _aside(free, path[0], path[-1])
    out, k = [], n - 1
    while k is not None:
        out.append(path[k])
        k = before[k]
    return out[::-1]


def _aside(free, a, b):
    """Two stitches over a third place, for ends that lie too close for one."""
    h, w = free.shape
    x, y = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    for reach in (6, 8, 11):
        for turn in range(16):
            t = math.pi * turn / 8
            q = round(x + reach * math.cos(t)), round(y + reach * math.sin(t))
            if not (0 <= q[0] < w and 0 <= q[1] < h):
                continue
            if min(math.dist(a, q), math.dist(q, b)) < SHORTEST:
                continue
            if _clear(free, a, q) and _clear(free, q, b):
                return [a, q, b]
    return None


def corridor(points, polygon):
    """The declared region of an object that begins with a hidden way."""
    way = LineString(points).buffer(0.1, quad_segs=2)
    whole = union_all([polygon, way])
    if whole.geom_type != "Polygon":
        raise ValueError("the way does not meet its object")
    prepare(whole)
    return whole


def covered(whole, points):
    """Share of the region below the thread, as the machine file is judged later.

    Files hold positions of 0.1 mm. The ends of a way are not fully below its thread,
    and that can take a tiny object under the limit that every file has to pass.
    """
    p = np.round(np.asarray(points, dtype=float), 1)
    steps = np.stack([p[:-1], p[1:]], axis=1)[(p[1:] != p[:-1]).any(axis=1)]
    thread = shapely.buffer(shapely.linestrings(steps), THREAD / 2, cap_style="flat")
    return whole.intersection(union_all(thread)).area / whole.area


def showing(steps, bounds, drawn):
    """Square millimeters that each way changes in the finished picture.

    `steps` lists (points, thread, number of the way or 0) in sewing order. The same
    stitches are painted with and without the ways. A way over its own thread changes
    nothing, and neither does one inside a shape of its own color: `drawn` holds the
    shapes of the artwork by thread.
    """
    sheet = _Sheet(bounds)
    size = sheet.size
    ways, plain = (Image.new("I", size, 0) for _ in range(2))
    pens = [ImageDraw.Draw(v) for v in (ways, plain)]
    thick, most = round(THREAD * FINE), 0
    for points, thread, number in steps:
        p = (np.asarray(points, dtype=float) - sheet.corner) * FINE - 0.5
        line = [tuple(v) for v in p.tolist()]
        # A visible way keeps its number, everything else the number of its thread.
        pens[0].line(line, fill=-number if number else thread, width=thick)
        if not number:
            pens[1].line(line, fill=thread, width=thick)
        most = max(most, number)
    ways, plain = np.asarray(ways), np.asarray(plain)
    own = np.zeros(most + 1, dtype=np.int64)
    for _, thread, number in steps:
        if number:
            own[number] = thread
    seen = ways < 0
    number = -ways[seen]
    other = plain[seen] != own[number]
    for thread, shapes in drawn.items():
        if (own[number] == thread).any():
            other &= (own[number] != thread) | ~sheet.paint(shapes)[seen]
    return np.bincount(number[other], minlength=most + 1) / FINE**2
