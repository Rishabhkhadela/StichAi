"""Branched centerline graphs for linework, stems and letter strokes.

The older skeleton helpers accept one unbranched chain and reject everything else.
Ornamental artwork is mostly branches and loops, so this module keeps the complete
graph: endpoints, junctions, closed loops, local width and any removed thinning spur.
"""

import heapq
import math
from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np
from shapely import STRtree, points

from .imaging import components, distance, rim, window_max
from .recent import Recent


@dataclass(frozen=True)
class Stroke:
    """One uninterrupted centerline between two graph nodes."""

    a: int
    b: int
    points: tuple[tuple[float, float], ...]
    widths: tuple[float, ...]

    @property
    def length(self):
        return math.fsum(map(math.dist, self.points, self.points[1:]))

    @property
    def closed(self):
        return self.a == self.b

    @property
    def width(self):
        return float(np.median(self.widths))


@dataclass(frozen=True)
class StrokeGraph:
    nodes: tuple[tuple[float, float], ...]
    strokes: tuple[Stroke, ...]
    spurs: tuple[dict, ...] = ()
    merged_junctions: int = 0
    notes: tuple[str, ...] = field(default=())
    bridges: tuple[dict, ...] = ()

    def incident(self):
        table = defaultdict(list)
        for i, s in enumerate(self.strokes):
            table[s.a].append(i)
            table[s.b].append(i)
        return table

    def degrees(self):
        return {k: len(v) for k, v in self.incident().items()}

    def groups(self):
        """Connected stroke index lists, largest total length first."""
        table = self.incident()
        seen = set()
        out = []
        for i in range(len(self.strokes)):
            if i in seen:
                continue
            stack, found = [i], []
            seen.add(i)
            while stack:
                j = stack.pop()
                found.append(j)
                for node in (self.strokes[j].a, self.strokes[j].b):
                    for k in table[node]:
                        if k not in seen:
                            seen.add(k)
                            stack.append(k)
            out.append(sorted(found))
        return sorted(
            out, key=lambda g: (-sum(self.strokes[i].length for i in g), g[0])
        )

    @property
    def length(self):
        return math.fsum(s.length for s in self.strokes)


def _tables():
    """Removal rule of each Zhang-Suen phase for all 256 neighborhoods."""
    code = np.arange(256)
    p = [(code >> k & 1).astype(bool) for k in range(8)]
    count = sum(v.astype(int) for v in p)
    turns = sum((~a & b).astype(int) for a, b in zip(p, p[1:] + p[:1]))
    base = (count >= 2) & (count <= 6) & (turns == 1)
    n, e, south, w = p[0], p[2], p[4], p[6]
    return (
        base & ~(n & e & south) & ~(e & south & w),
        base & ~(n & e & w) & ~(n & south & w),
    )


_REMOVE = _tables()


def thin(mask, *, max_iterations=1000):
    """Zhang-Suen thinning that only revisits pixels whose neighborhood changed.

    The result equals the full-image method in `geometry_analysis`. A pixel keeps its
    earlier verdict for a phase until a neighbor is removed, so nothing else is read.
    """
    mask = np.asarray(mask, dtype=bool)
    wide = mask.shape[1] + 2
    grid = np.pad(mask, 1).view(np.uint8)
    field = grid.ravel()
    # Clockwise from north, matching the bit order of the tables.
    around = -wide, 1 - wide, 1, 1 + wide, wide, wide - 1, -1, -1 - wide
    start = rim(grid.view(bool))
    # The last list that held a pixel, and its place there. It finds repeated pixels.
    seat = np.zeros(len(field), dtype=np.int32)

    def beside(gone):
        """Every remaining pixel next to a removed one, each of them once."""
        near = np.concatenate([gone + step for step in around])
        near = near[field[near] > 0]
        place = np.arange(len(near), dtype=np.int32)
        seat[near] = place
        return near[seat[near] == place]

    recent = [None, None]
    for iteration in range(1, max_iterations + 1):
        changed = False
        for phase in (0, 1):
            if recent[0] is None:
                active = start[field[start] > 0]
                if recent[1] is not None:
                    active = np.union1d(active, beside(recent[1]))
            else:
                active = beside(np.concatenate(recent))
            code = field[active + around[0]].copy()
            for bit in range(1, 8):
                code |= field[active + around[bit]] << bit
            gone = active[_REMOVE[phase][code]]
            field[gone] = 0
            changed |= bool(len(gone))
            recent = [recent[1], gone]
        if not changed:
            break
    else:
        return grid.view(bool)[1:-1, 1:-1], max_iterations, False
    return grid.view(bool)[1:-1, 1:-1], iteration, True


def restore(skeleton, mask, radius):
    """Bring back lines that thinning ate from their free end.

    Zhang-Suen thinning can shorten a slanted line of even width by most of its length.
    Where the middle of a line lies far from the skeleton for its width, the way from
    the far tip runs back along that middle. Nothing else changes.
    """
    line = np.argwhere(skeleton)
    if not len(line):
        return skeleton, 0
    high = np.pad(radius, 1)
    crest = mask.copy()
    for near in (high[:-2, 1:-1], high[2:, 1:-1], high[1:-1, :-2], high[1:-1, 2:]):
        crest &= radius >= near
    spots = np.argwhere(crest)
    if not len(spots):
        return skeleton, 0
    room = radius[spots[:, 0], spots[:, 1]]
    # Within two pixels of the skeleton nothing is too far away, and most spots are.
    beside = window_max(skeleton, 2)
    lone = np.flatnonzero(~beside[spots[:, 0], spots[:, 1]])
    if not len(lone):
        return skeleton, 0
    far = np.zeros(len(spots))
    far[lone] = STRtree(points(line)).query_nearest(
        points(spots[lone]), return_distance=True, all_matches=False
    )[1]
    if not (far > 2.5 * room + 3).any():
        return skeleton, 0
    # Compare every piece with its own middle. A neighbor may lie closer.
    labels, _ = components(mask)
    whose, own = labels[spots[:, 0], spots[:, 1]], labels[line[:, 0], line[:, 1]]
    out, count = skeleton, 0
    for k in np.unique(whose[far > 2.5 * room + 3]).tolist():
        mine, middle = spots[whose == k], line[own == k]
        if not len(middle):
            continue
        near, away = STRtree(points(middle)).query_nearest(
            points(mine), return_distance=True, all_matches=False
        )
        away = away[np.argsort(near[0])]
        base = middle[near[1][np.argsort(near[0])]]
        # The corners of a broad shape lie away from its middle as well.
        broad = np.maximum(radius[base[:, 0], base[:, 1]], 1)
        allowed = 3 + np.maximum(2.5 * room[whose == k], 1.6 * broad)
        while (away > allowed).any() and count < 500:
            tip = int(np.where(away > allowed, away, 0).argmax())
            path = _way_back(tuple(mine[tip].tolist()), out, mask, radius)
            if out is skeleton:
                out = skeleton.copy()
            way = np.array(path)
            out[way[:, 0], way[:, 1]] = True
            count += 1
            left = np.flatnonzero(away > allowed)
            gap = np.hypot(*(mine[left][:, None] - way[None]).transpose(2, 0, 1))
            away[left] = np.minimum(away[left], gap.min(axis=1))
    return out, count


def _way_back(tip, skeleton, mask, radius):
    """Cheapest way through a line to its skeleton. The middle of the line is cheap."""
    h, w = mask.shape
    best, last = {tip: 0.0}, {tip: None}
    queue = [(0.0, tip)]
    while queue:
        cost, p = heapq.heappop(queue)
        if cost > best[p]:
            continue
        if skeleton[p]:
            path = []
            while p is not None:
                path.append(p)
                p = last[p]
            return path
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                y, x = p[0] + dy, p[1] + dx
                if not (dy or dx) or not (0 <= y < h and 0 <= x < w):
                    continue
                if not mask[y, x]:
                    continue
                step = cost + math.hypot(dy, dx) / float(max(radius[y, x], 0.5)) ** 2
                if step < best.get((y, x), math.inf) - 1e-12:
                    best[y, x], last[y, x] = step, p
                    heapq.heappush(queue, (step, (y, x)))
    return None


def _links(pixels):
    """Eight-neighbour links without the diagonal shortcut across a corner."""
    out = {}
    for y, x in pixels:
        found = []
        up, down = (y - 1, x) in pixels, (y + 1, x) in pixels
        left, right = (y, x - 1) in pixels, (y, x + 1) in pixels
        if up:
            found.append((y - 1, x))
        if left:
            found.append((y, x - 1))
        if right:
            found.append((y, x + 1))
        if down:
            found.append((y + 1, x))
        for dy, dx, side, end in (
            (-1, -1, left, up),
            (-1, 1, right, up),
            (1, -1, left, down),
            (1, 1, right, down),
        ):
            if not side and not end and (y + dy, x + dx) in pixels:
                found.append((y + dy, x + dx))
        out[y, x] = found
    return out


def _trace(skeleton):
    pixels = set(map(tuple, np.argwhere(skeleton).tolist()))
    link = _links(pixels)
    special = {p for p in pixels if len(link[p]) != 2}
    # Neighbouring junction pixels are one crossing, not several.
    owner = {}
    groups = []
    for p in sorted(special):
        if p in owner:
            continue
        stack, members = [p], []
        owner[p] = len(groups)
        while stack:
            q = stack.pop()
            members.append(q)
            if len(link[q]) < 3:
                continue
            for r in link[q]:
                if r in special and r not in owner and len(link[r]) >= 3:
                    owner[r] = len(groups)
                    stack.append(r)
        groups.append(sorted(members))
    chains = []
    used = set()
    for index, members in enumerate(groups):
        for p in members:
            for q in link[p]:
                if owner.get(q) == index or (p, q) in used:
                    continue
                chain = [p, q]
                used.add((p, q))
                while chain[-1] not in owner:
                    here, before = chain[-1], chain[-2]
                    nxt = next((r for r in link[here] if r != before), None)
                    if nxt is None:
                        break
                    chain.append(nxt)
                end = chain[-1]
                used.add((end, chain[-2]))
                chains.append((index, owner.get(end, index), chain))
    visited = set(owner)
    for _, _, chain in chains:
        visited.update(chain)
    # Closed loops without any junction still need an entry.
    for p in sorted(pixels - visited):
        if p in visited:
            continue
        loop = [p]
        visited.add(p)
        while True:
            nxt = next((r for r in link[loop[-1]] if r not in visited), None)
            if nxt is None:
                break
            loop.append(nxt)
            visited.add(nxt)
        if len(loop) < 4:
            continue
        groups.append([p])
        chains.append((len(groups) - 1, len(groups) - 1, [*loop, p]))
    centers = [
        (
            sum(x for _, x in members) / len(members) + 0.5,
            sum(y for y, _ in members) / len(members) + 0.5,
        )
        for members in groups
    ]
    return centers, chains


_WINDOWS = Recent(200)


def _window(n, sigma):
    """Neighbors of each of `n` points, their weights and the sum of these."""
    radius = max(1, math.ceil(3 * sigma))
    offsets = np.arange(-radius, radius + 1)
    index = np.arange(n)[:, None] + offsets[None]
    room = np.minimum(np.arange(n), np.arange(n)[::-1])[:, None]
    weight = np.exp(-0.5 * (offsets[None] / sigma) ** 2) * (np.abs(offsets) <= room)
    return np.clip(index, 0, n - 1), weight[..., None], weight.sum(axis=1)[:, None]


def smooth(points, sigma, *, closed=False, anchors=True):
    """Arc-length Gaussian smoothing of a dense chain. Endpoints stay fixed.

    Pixel chains have unit steps, so index distance is a good arc-length proxy.
    Near a fixed end the window shrinks symmetrically. That avoids pulling a spiral
    tip inward or bending the first stitch away from its junction.
    """
    p = np.asarray(points, dtype=float)
    n = len(p)
    if n < 5 or sigma <= 0:
        return p
    radius = max(1, math.ceil(3 * sigma))
    offsets = np.arange(-radius, radius + 1)
    if closed:
        ring = p[:-1]
        m = len(ring)
        weight = np.exp(-0.5 * (offsets / sigma) ** 2)
        index = (np.arange(m)[:, None] + offsets[None]) % m
        out = (ring[index] * weight[None, :, None]).sum(axis=1) / weight.sum()
        return np.vstack([out, out[:1]])
    window = _window(n, sigma) if n > 300 else None
    index, weight, total = window or _WINDOWS.get((n, sigma), lambda: _window(n, sigma))
    out = (p[index] * weight).sum(axis=1) / total
    if anchors:
        out[0], out[-1] = p[0], p[-1]
    return out


def _sample(image, points):
    """Bilinear lookup at pixel-edge coordinates."""
    h, w = image.shape
    x = np.clip(points[:, 0] - 0.5, 0, w - 1.001)
    y = np.clip(points[:, 1] - 0.5, 0, h - 1.001)
    i, j = np.floor(y).astype(int), np.floor(x).astype(int)
    v, u = y - i, x - j
    return (
        image[i, j] * (1 - u) * (1 - v)
        + image[i, j + 1] * u * (1 - v)
        + image[i + 1, j] * (1 - u) * v
        + image[i + 1, j + 1] * u * v
    )


def recenter(points, density, reach, *, closed=False):
    """Shift each interior point to the ink centroid across the stroke.

    Thinning only finds a pixel. The anti-aliased density profile across the line
    carries the remaining sub-pixel offset. The shift is limited to `reach`.
    """
    p = np.asarray(points, dtype=float)
    if len(p) < 5 or reach <= 0:
        return p
    if closed:
        ring = p[:-1]
        tangent = np.roll(ring, -2, axis=0) - np.roll(ring, 2, axis=0)
    else:
        tangent = np.empty_like(p)
        tangent[2:-2] = p[4:] - p[:-4]
        tangent[:2] = p[2] - p[0]
        tangent[-2:] = p[-1] - p[-3]
        ring = p
    norm = np.hypot(*tangent.T)
    norm[norm == 0] = 1
    normal = np.stack([-tangent[:, 1], tangent[:, 0]], axis=1) / norm[:, None]
    steps = np.linspace(-reach, reach, 9)
    weights = np.stack([_sample(density, ring + s * normal) for s in steps], axis=1)
    weights = np.maximum(weights - weights.min(axis=1, keepdims=True), 0)
    total = weights.sum(axis=1)
    shift = np.where(
        total > 1e-6, (weights * steps).sum(axis=1) / np.maximum(total, 1e-6), 0
    )
    moved = ring + np.clip(shift, -reach, reach)[:, None] * normal
    if closed:
        return np.vstack([moved, moved[:1]])
    moved[0], moved[-1] = p[0], p[-1]
    return moved


# A thin shape is traced twice in a row, without and with its shades of gray.
_MIDDLES = Recent(2)


def _middle(mask, minimum_pixels):
    """Thinned mask as chains of pixels, with the distance to the edge."""
    labels, counts = components(mask)
    specks = [int(v) for v in counts[1:] if v < minimum_pixels]
    if specks:
        keep = counts >= minimum_pixels
        keep[0] = False
        mask = keep[labels]
    skeleton, _, converged = thin(np.pad(mask, 2))
    if not converged:
        raise ValueError("thinning did not converge")
    radius = distance(mask)
    skeleton, _ = restore(skeleton[2:-2, 2:-2], mask, radius)
    return specks, radius, *_trace(skeleton)


def build(
    mask,
    *,
    density=None,
    smoothing=2.0,
    minimum_pixels=6,
    max_strokes=6000,
    bridge=0.0,
    support=0.12,
):
    """Thin a mask and return its full stroke graph in pixel-edge coordinates.

    A spur is discarded only when its tip lies inside the inscribed disc at its own
    junction. Such a spur is produced by thinning a thick stroke and carries no
    artwork beyond that disc. Everything else survives, however short.

    `bridge` is the longest interruption, in pixels, that may be closed. It needs
    continuous faint ink of at least `support` along the way. Every closure is listed.
    """
    mask = np.asarray(mask, dtype=bool)
    specks, radius, centers, chains = _MIDDLES.get(
        (mask.shape, np.packbits(mask).tobytes(), minimum_pixels),
        lambda: _middle(mask, minimum_pixels),
    )
    # The steps below move the centers.
    centers = list(centers)
    h, w = radius.shape

    def disc(point):
        x, y = point
        return float(radius[min(int(y), h - 1), min(int(x), w - 1)])

    if len(chains) > max_strokes:
        raise ValueError("stroke graph budget")
    edges = []
    for a, b, chain in chains:
        pts = [(x + 0.5, y + 0.5) for y, x in chain]
        # Chain ends meet at the shared junction center.
        pts[0], pts[-1] = centers[a], centers[b]
        widths = [max(1.0, 2 * float(radius[y, x]) - 1) for y, x in chain]
        edges.append([a, b, pts, widths])
    edges, spurs = _prune(edges, centers, disc)
    edges, merged = _merge_close(edges, centers, disc)
    bridges = []
    if bridge > 0 and density is not None:
        edges, bridges = _bridge(edges, centers, density, bridge, support)
    edges = _join_through(edges)
    order = {}
    nodes = []
    strokes = []
    use = _degree(edges)
    for a, b, pts, widths in edges:
        closed = a == b
        line = smooth(pts, smoothing, closed=closed)
        if density is not None:
            reach = max(1.0, min(3.0, float(np.median(widths)) / 2))
            line = recenter(line, density, reach, closed=closed)
            line = smooth(line, smoothing, closed=closed)
        for k in (a, b):
            if k not in order:
                order[k] = len(nodes)
                nodes.append(centers[k])
        if closed:
            # A free loop may move its entry. A shared junction may not.
            if use[a] == 2:
                nodes[order[a]] = tuple(line[0].tolist())
            line[0] = line[-1] = nodes[order[a]]
        strokes.append(
            Stroke(order[a], order[b], tuple(map(tuple, line.tolist())), tuple(widths))
        )
    strokes = tuple(s for s in strokes if s.length > 1e-6)
    notes = ()
    if specks:
        notes = (f"{len(specks)} specks below {minimum_pixels} px excluded",)
    return StrokeGraph(
        tuple(nodes), strokes, tuple(spurs), merged, notes, tuple(bridges)
    )


def link_ends(graph, covered, reach, *, cone=28.0, corners=False):
    """Join free ends that continue each other below something drawn on top.

    A gap counts only when `covered` holds along all of it, so bare ground is never
    bridged. Both ends must point at each other. Every joint is listed in `bridges`.
    With `corners`, two ends may also meet in the corner that both of them point at.
    """
    degree = graph.degrees()
    tips = []
    for i, s in enumerate(graph.strokes):
        if s.closed:
            continue
        for front in (True, False):
            node = s.a if front else s.b
            if degree[node] != 1:
                continue
            p = np.array(s.points if front else s.points[::-1])
            d = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])
            near = p[(d >= 1.0) & (d <= max(14.0, 0.3 * reach))]
            if len(near) < 3:
                continue
            v = p[0] - near[-1]
            half = near[len(near) // 2] - near[-1]
            # An arc keeps turning. Lead its end on by half of the last turn.
            bend = math.atan2(v[1], v[0]) - math.atan2(half[1], half[0])
            bend = (bend + math.pi) % (2 * math.pi) - math.pi
            turn = math.atan2(v[1], v[0]) + max(-0.35, min(0.35, bend))
            tips.append((i, node, p[0], np.array([math.cos(turn), math.sin(turn)])))
    found = []
    limit = math.cos(math.radians(cone))
    for m, (i, a, p, u) in enumerate(tips):
        for n in range(m + 1, len(tips)):
            j, b, q, v = tips[n]
            gap = q - p
            size = float(np.hypot(*gap))
            if not 0.5 < size <= reach or (
                i == j and graph.strokes[i].length < 3 * size
            ):
                continue
            ahead, back = float(u @ gap) / size, float(v @ -gap) / size
            if min(ahead, back) < limit:
                way = _corner(p, u, q, v, reach) if corners else None
                if way is None:
                    continue
                x = np.clip(way[:, 0].astype(int), 0, covered.shape[1] - 1)
                y = np.clip(way[:, 1].astype(int), 0, covered.shape[0] - 1)
                if covered[y, x].mean() >= 0.97:
                    found.append((4 * size, m, n, way, size))
                continue
            way = _hermite(p, u, q, -v, size)
            x = np.clip(way[:, 0].astype(int), 0, covered.shape[1] - 1)
            y = np.clip(way[:, 1].astype(int), 0, covered.shape[0] - 1)
            if covered[y, x].mean() < 0.97:
                continue
            cost = size * (1 + 4 * (2 - ahead - back))
            found.append((cost, m, n, way, size))
    used, extra, listed = set(), [], []
    for _, m, n, way, size in sorted(found, key=lambda f: f[:3]):
        if m in used or n in used:
            continue
        used.update((m, n))
        a, b = tips[m][1], tips[n][1]
        wide = [
            graph.strokes[t[0]].widths[0 if graph.strokes[t[0]].a == t[1] else -1]
            for t in (tips[m], tips[n])
        ]
        extra.append([a, b, list(map(tuple, way.tolist())), [min(wide)] * len(way)])
        listed.append(dict(start=graph.nodes[a], end=graph.nodes[b], gap=size, ink=1.0))
    if not extra:
        return graph
    edges = [[s.a, s.b, list(s.points), list(s.widths)] for s in graph.strokes]
    edges = _join_through(edges + extra)
    strokes = tuple(Stroke(a, b, tuple(p), tuple(w)) for a, b, p, w in edges)
    return StrokeGraph(
        graph.nodes,
        strokes,
        graph.spurs,
        graph.merged_junctions,
        graph.notes,
        (*graph.bridges, *listed),
    )


def _corner(p, u, q, v, reach):
    """Way from p along u to the corner with the line through q along v, or None."""
    turn = float(u[0] * v[1] - u[1] * v[0])
    if abs(turn) < math.sin(math.radians(45)):
        return None
    gap = q - p
    s = float(gap[0] * v[1] - gap[1] * v[0]) / turn
    t = float(gap[0] * u[1] - gap[1] * u[0]) / turn
    if not (0 < s <= reach and 0 < t <= reach):
        return None
    spot = p + s * u
    a = p + np.linspace(0, 1, max(3, int(s)))[:, None] * (spot - p)
    b = spot + np.linspace(0, 1, max(3, int(t)))[1:, None] * (q - spot)
    return np.concatenate([a, b])


def _hermite(p, u, q, v, size):
    t = np.linspace(0, 1, max(3, math.ceil(size) + 1))[:, None]
    return (
        (2 * t**3 - 3 * t**2 + 1) * p
        + (t**3 - 2 * t**2 + t) * size * u
        + (3 * t**2 - 2 * t**3) * q
        + (t**3 - t**2) * size * v
    )


def _degree(edges):
    degree = defaultdict(int)
    for a, b, *_ in edges:
        degree[a] += 1
        degree[b] += 1
    return degree


def _prune(edges, centers, disc):
    spurs = []
    while True:
        degree = _degree(edges)
        kept = []
        for edge in edges:
            a, b = edge[:2]
            tip = a if degree[a] == 1 else b if degree[b] == 1 else None
            root = b if tip == a else a
            if tip is not None and a != b and degree[root] >= 3:
                r = disc(centers[root])
                if math.dist(centers[tip], centers[root]) <= r + 1.0:
                    spurs.append(dict(tip=centers[tip], junction=centers[root], disc=r))
                    degree[tip] -= 1
                    degree[root] -= 1
                    continue
            kept.append(edge)
        done = len(kept) == len(edges)
        edges = _join_through(kept)
        if done:
            return edges, spurs


def _join_through(edges):
    """Splice the two strokes left at every node of degree two."""
    live = dict(enumerate(edges))
    incident = defaultdict(list)
    for i, (a, b, *_) in live.items():
        incident[a].append(i)
        incident[b].append(i)
    for node in sorted(incident):
        pair = incident[node]
        if len(pair) != 2 or pair[0] == pair[1]:
            continue
        i, j = pair
        a, b, p, w = live[i]
        c, d, q, v = live.pop(j)
        if a == node:
            a, b, p, w = b, a, p[::-1], w[::-1]
        if d == node:
            c, d, q, v = d, c, q[::-1], v[::-1]
        live[i] = [a, d, list(p) + list(q[1:]), list(w) + list(v[1:])]
        incident[node] = []
        incident[d] = [i if k == j else k for k in incident[d]]
    return [live[i] for i in sorted(live)]


def _merge_close(edges, centers, disc):
    """Contract the short bridges thinning leaves inside one crossing.

    Two junctions closer than the local line width are one crossing to the eye. The
    merged node moves by at most half that width.
    """
    merged = 0
    lengths = [math.fsum(map(math.dist, e[2], e[2][1:])) for e in edges]
    while True:
        degree = _degree(edges)
        order = []
        for i, (a, b, *_) in enumerate(edges):
            if a != b and min(degree[a], degree[b]) >= 3:
                r = max(disc(centers[a]), disc(centers[b]))
                if lengths[i] <= 2.0 * r:
                    order.append((lengths[i], i))
        touched = set()
        chosen = {}
        for _, i in sorted(order):
            a, b = edges[i][:2]
            if a in touched or b in touched:
                continue
            touched.update((a, b))
            chosen[b] = a
            centers[a] = tuple((u + v) / 2 for u, v in zip(centers[a], centers[b]))
            edges[i] = None
            merged += 1
        if not chosen:
            return edges, merged
        kept, sizes = [], []
        for edge, size in zip(edges, lengths):
            if edge is None:
                continue
            a, b, pts, w = edge
            a, b = chosen.get(a, a), chosen.get(b, b)
            pts = list(pts)
            pts[0], pts[-1] = centers[a], centers[b]
            if a == b and size <= 4.0 * disc(centers[a]):
                continue
            kept.append([a, b, pts, w])
            sizes.append(size)
        edges, lengths = kept, sizes


def _bridge(edges, centers, density, reach, support):
    """Close short interruptions that still show continuous faint ink."""
    found = []
    if not edges:
        # Dots alone have no line that could be interrupted.
        return edges, found
    for _ in range(12):
        degree = _degree(edges)
        cloud = np.array([p for e in edges for p in e[2]])
        sizes = [len(e[2]) for e in edges]
        owner = np.repeat(np.arange(len(edges)), sizes)
        index = np.concatenate([np.arange(n) for n in sizes])
        proposals = []
        for i, (a, b, pts, _) in enumerate(edges):
            for node, line in ((a, pts), (b, pts[::-1])):
                if a == b or degree[node] != 1 or len(line) < 3:
                    continue
                hit = _nearest_ahead(
                    line, i, node == a, cloud, owner, index, density, reach, support
                )
                if hit:
                    proposals.append((*hit, node))
        touched = set()
        for size, k, way, level, node in sorted(proposals, key=lambda p: (p[0], p[4])):
            i, at = int(owner[k]), int(index[k])
            a, b, pts, w = edges[i]
            # Each pass edits a stroke once, so recorded positions stay valid.
            if i in touched or node in touched or degree[node] != 1:
                continue
            own = next(j for j, e in enumerate(edges) if node in e[:2])
            if own in touched:
                continue
            touched.update((i, own, node))
            if at in (0, len(pts) - 1):
                target = a if at == 0 else b
            else:
                target = len(centers)
                centers.append(tuple(pts[at]))
                edges[i] = [a, target, pts[: at + 1], w[: at + 1]]
                edges.append([target, b, pts[at:], w[at:]])
            line = [tuple(p) for p in way.tolist()]
            line[0], line[-1] = centers[node], centers[target]
            edges.append([node, target, line, [1.0] * len(line)])
            degree[node] += 1
            degree[target] += 1
            found.append(
                dict(start=centers[node], end=centers[target], gap=size, ink=level)
            )
        if not touched:
            break
        edges = _join_through(edges)
    return edges, found


def _nearest_ahead(line, i, forward, cloud, owner, index, density, reach, support):
    tip = np.array(line[0])
    out = tip - np.array(line[min(len(line) - 1, 6)])
    size = np.hypot(*out)
    if size < 1e-9:
        return None
    near = np.nonzero(np.abs(cloud - tip).max(axis=1) <= reach)[0]
    gap = cloud[near] - tip
    far = np.hypot(*gap.T)
    ahead = (gap @ out) / size
    ok = (far <= reach) & (far > 0.5) & (ahead >= 0.45 * far)
    # Ignore the tip's own neighbourhood on the same stroke.
    along = index[near] if forward else len(line) - 1 - index[near]
    ok &= ~((owner[near] == i) & (along < 2 * reach))
    for k in np.nonzero(ok)[0][np.argsort(far[ok], kind="stable")][:4]:
        n = max(3, int(np.ceil(far[k])) + 1)
        way = tip + np.linspace(0, 1, n)[:, None] * gap[k]
        level = float(_sample(density, way).min())
        if level >= support:
            return float(far[k]), int(near[k]), way, level
    return None
