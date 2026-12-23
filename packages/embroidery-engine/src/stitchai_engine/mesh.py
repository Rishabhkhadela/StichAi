"""Open grids: a lattice of bars read from the regular cells between them.

The cells are the reliable part of a small picture. Their centers give two step
vectors. A bar then runs half way between two rows of cells. It is kept only where the
picture shows thread there, so a missing bar is never invented. A bar may pass below
another thread for a short, declared distance.
"""

import math
from dataclasses import dataclass

import numpy as np

from . import imaging


@dataclass(frozen=True)
class Mesh:
    """Two step vectors, one origin and the index of every full cell."""

    u: np.ndarray
    v: np.ndarray
    origin: np.ndarray
    index: dict
    residual: float

    @property
    def pitch(self):
        """Distance between neighboring bars, the smaller of the two directions."""
        area = abs(self.u[0] * self.v[1] - self.u[1] * self.v[0])
        return area / max(np.hypot(*self.u), np.hypot(*self.v))


@dataclass(frozen=True)
class Cells:
    labels: np.ndarray
    ids: np.ndarray
    centers: np.ndarray
    areas: np.ndarray
    full: np.ndarray


def find_cells(bare, mask, *, largest):
    """Small compact openings that are bounded mostly by `mask`."""
    labels, counts = imaging.components(bare, diagonal=False)
    edge = np.unique(
        np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]])
    )
    ok = (counts >= 24) & (counts <= largest)
    ok[0] = False
    ok[edge] = False
    ids = np.flatnonzero(ok)
    if len(ids) < 6:
        return None
    n = len(counts)
    room = imaging.distance(ok[labels], limit=int(math.sqrt(largest)) + 2)
    deep = np.zeros(n)
    np.maximum.at(deep, labels.ravel(), room.ravel())
    # Which color surrounds an opening: look at the pixels just outside it.
    ring = np.zeros(n)
    own = np.zeros(n)
    for dy, dx in ((0, 1), (1, 0), (0, -1), (-1, 0)):
        near = np.roll(labels, (dy, dx), axis=(0, 1))
        rim = (labels == 0) & (near > 0)
        ring += np.bincount(near[rim], minlength=n)
        own += np.bincount(near[rim & mask], minlength=n)
    compact = counts / np.maximum(np.pi * deep**2, 1)
    ids = ids[(own[ids] >= 0.5 * ring[ids]) & (compact[ids] <= 3.0)]
    if len(ids) < 6:
        return None
    yy, xx = np.nonzero(ok[labels])
    at = labels[yy, xx]
    x = np.bincount(at, xx + 0.5, n)[ids] / counts[ids]
    y = np.bincount(at, yy + 0.5, n)[ids] / counts[ids]
    areas = counts[ids].astype(float)
    usual = float(np.quantile(areas[compact[ids] <= 2.0], 0.65))
    full = (compact[ids] <= 2.0) & (areas > 0.6 * usual) & (areas < 1.6 * usual)
    return Cells(labels, ids, np.stack([x, y], axis=1), areas, full)


def fit(cells):
    """Meshes for all groups of evenly spaced cells, or an empty list."""
    c = cells.centers[cells.full]
    if len(c) < 6:
        return []
    gap = c[None] - c[:, None]
    far = np.hypot(gap[..., 0], gap[..., 1])
    np.fill_diagonal(far, np.inf)
    near = np.median(far.min(axis=1))
    i, j = np.nonzero((far > 0.75 * near) & (far < 1.35 * near))
    steps = gap[i, j]
    steps = steps[(steps[:, 1] > 0) | ((steps[:, 1] == 0) & (steps[:, 0] > 0))]
    if len(steps) < 6:
        return []
    turn = np.degrees(np.arctan2(steps[:, 1], steps[:, 0])) % 180

    def close(angle, tolerance):
        return np.abs((turn - angle + 90) % 180 - 90) < tolerance

    def usual(angle):
        part = steps[close(angle, 14)]
        way = np.array([math.cos(math.radians(angle)), math.sin(math.radians(angle))])
        part = np.where((part @ way)[:, None] < 0, -part, part)
        return np.median(part, axis=0)

    votes = np.array([close(a, 10).sum() for a in range(180)])
    first = int(votes.argmax())
    away = np.abs((np.arange(180) - first + 90) % 180 - 90) >= 40
    second = int(np.where(away, votes, -1).argmax())
    if votes[second] < 0.3 * votes[first] or votes[[first, second]].sum() < 0.6 * len(
        c
    ):
        return []
    u, v = usual(first), usual(second)
    left, groups = set(range(len(c))), []
    while left:
        # Walk from cell to cell, so a slow bend does not break the count.
        seed = min(
            left,
            key=lambda k: (
                -sum(
                    (np.hypot(*(c[k] + w - c[list(left)]).T) < 0.3 * near).any()
                    for w in (u, v, -u, -v)
                ),
                k,
            ),
        )
        index, queue = {seed: (0, 0)}, [seed]
        while queue:
            a = queue.pop()
            for w, (p, q) in ((u, (1, 0)), (-u, (-1, 0)), (v, (0, 1)), (-v, (0, -1))):
                off = np.hypot(*(c - (c[a] + w)).T)
                b = int(off.argmin())
                if off[b] < 0.3 * near and b in left and b not in index:
                    index[b] = (index[a][0] + p, index[a][1] + q)
                    queue.append(b)
        left -= set(index)
        groups.append(index)
    meshes = []
    for index in _merge(groups, c, u, v, near):
        if len(index) < 3:
            continue
        keys = list(index)
        steps_ = np.array([index[k] for k in keys], dtype=float)
        spots = c[keys]
        su, sv = u, v
        if len(keys) >= 10 and np.linalg.matrix_rank(steps_ - steps_.mean(axis=0)) == 2:
            m = np.column_stack([steps_, np.ones(len(keys))])
            sol, *_ = np.linalg.lstsq(m, spots, rcond=None)
            su, sv, origin = sol
        else:
            origin = (spots - steps_ @ np.stack([u, v])).mean(axis=0)
        off = spots - origin - steps_ @ np.stack([su, sv])
        residual = float(np.sqrt((off**2).sum(axis=1).mean())) / near
        if residual <= 0.16:
            meshes.append(Mesh(su, sv, origin, index, residual))
    return meshes


def _merge(groups, c, u, v, near):
    """Join groups of cells that stay in step across something drawn on top."""
    groups = sorted((dict(g) for g in groups), key=lambda g: (-len(g), min(g)))
    m = np.linalg.inv(np.stack([u, v]))
    i = 0
    while i < len(groups):
        home, joined = groups[i], False
        for k in range(len(groups)):
            if k == i or len(home) < 3:
                continue
            other = groups[k]
            a, b = list(home), list(other)
            gap = c[b][None] - c[a][:, None]
            far = np.hypot(gap[..., 0], gap[..., 1])
            order = np.argsort(far, axis=None, kind="stable")[: 3 * min(len(b), 4)]
            order = [t for t in order.tolist() if far.flat[t] < 3.7 * near]
            if not order:
                continue
            shifts, errors = [], []
            for t in order:
                x, y = divmod(t, len(b))
                step = gap[x, y] @ m
                whole = np.round(step)
                errors.append(float(np.hypot(*((step - whole) @ np.stack([u, v])))))
                p, q = home[a[x]], other[b[y]]
                shifts.append(
                    (int(whole[0]) + p[0] - q[0], int(whole[1]) + p[1] - q[1])
                )
            shift = max(set(shifts), key=lambda s: (shifts.count(s), s))
            # One matching cell can be chance. Several in step are one grid.
            need = 0.13 if len(b) < 3 else 0.2
            if shifts.count(shift) < 0.8 * len(shifts) or np.mean(errors) > need * near:
                continue
            fresh = {k_: (p + shift[0], q + shift[1]) for k_, (p, q) in other.items()}
            if set(fresh.values()) & set(home.values()):
                continue
            home.update(fresh)
            del groups[k]
            joined = True
            break
        if joined:
            i = 0
            groups.sort(key=lambda g: (-len(g), min(g)))
        else:
            i += 1
    return groups


def bars(mesh, region, thread, drawn, *, hidden, reach, share=0.6):
    """Bar pieces as (family, index, start, end) with start and end along the bar.

    `region` holds the visible grid. A bar runs inside it, may pass `hidden` samples
    below other thread, and ends `reach` samples inside the thread around the grid.
    """
    h, w = region.shape
    ys, xs = np.nonzero(region)
    corners = np.array(
        [(x, y) for x in (xs.min(), xs.max()) for y in (ys.min(), ys.max())], float
    )
    m = np.linalg.inv(np.stack([mesh.u, mesh.v]))
    grid = (corners - mesh.origin) @ m
    lo, hi = np.floor(grid.min(axis=0)) - 1, np.ceil(grid.max(axis=0)) + 1
    out = []
    for family, (across, along) in enumerate(((mesh.u, mesh.v), (mesh.v, mesh.u))):
        size = float(np.hypot(*along))
        for n in range(int(lo[family]), int(hi[family]) + 1):
            t = np.arange(lo[1 - family] * size, hi[1 - family] * size, 1.0) / size
            p = mesh.origin + (n + 0.5) * across + t[:, None] * along
            x, y = p[:, 0].astype(int), p[:, 1].astype(int)
            ok = (x >= 0) & (y >= 0) & (x < w) & (y < h)
            x, y = np.clip(x, 0, w - 1), np.clip(y, 0, h - 1)
            inside = ok & region[y, x]
            covered = ok & drawn[y, x]
            if not inside.any():
                continue
            runs = _runs(inside)
            joined = [runs[0]]
            for a, b in runs[1:]:
                last = joined[-1]
                if a - last[1] <= hidden and covered[last[1] : a].all():
                    joined[-1] = (last[0], b)
                else:
                    joined.append((a, b))
            on = _near(thread, x, y) & ok
            for a, b in joined:
                seen = inside[a:b]
                if on[a:b][seen].mean() < share or seen.sum() < 0.35 * mesh.pitch:
                    continue
                while a > 0 and a > joined[0][0] - reach and covered[a - 1]:
                    a -= 1
                    if inside[a]:
                        break
                stop = b + reach
                while b < min(len(t), stop) and covered[b]:
                    b += 1
                a = max(a, _start(joined, a, b) - reach)
                out.append((family, n, float(t[a]), float(t[b - 1])))
    return out


def _start(joined, a, b):
    """First visible sample of the joined run that this bar piece belongs to."""
    return next((p for p, q in joined if p < b and q > a), a)


def _near(mask, x, y):
    """The picture may be off by one sample across the bar."""
    h, w = mask.shape
    hit = np.zeros(len(x), dtype=bool)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            hit |= mask[np.clip(y + dy, 0, h - 1), np.clip(x + dx, 0, w - 1)]
    return hit


def _runs(flags):
    edge = np.diff(np.concatenate([[0], flags.astype(np.int8), [0]]))
    return list(zip(np.flatnonzero(edge == 1), np.flatnonzero(edge == -1)))


def network(mesh, pieces):
    """Nodes and edges of all bars, split wherever two bars cross.

    Returns (points by node, [(node a, node b)]).
    """
    rows = {0: {}, 1: {}}
    for family, n, a, b in pieces:
        rows[family].setdefault(n, []).append((a, b))
    nodes, edges = {}, []

    def node(key, p):
        if key not in nodes:
            nodes[key] = (len(nodes), tuple(map(float, p)))
        return nodes[key][0]

    for family, (across, along) in enumerate(((mesh.u, mesh.v), (mesh.v, mesh.u))):
        for n, spans in sorted(rows[family].items()):
            for a, b in spans:
                stops = []
                for m, others in sorted(rows[1 - family].items()):
                    if a - 1e-9 <= m + 0.5 <= b + 1e-9 and any(
                        p - 1e-9 <= n + 0.5 <= q + 1e-9 for p, q in others
                    ):
                        stops.append((m + 0.5, (n, m) if family == 0 else (m, n)))
                ends = [(a, ("a", family, n, a)), (b, ("b", family, n, b))]
                # A stub shorter than a quarter cell adds a knot, not a line.
                if stops and stops[0][0] - a < 0.25:
                    ends = ends[1:]
                if stops and b - stops[-1][0] < 0.25:
                    ends = ends[:-1]
                line = sorted([*stops, *ends])
                spots = [
                    node(k, mesh.origin + (n + 0.5) * across + t * along)
                    for t, k in line
                ]
                edges += [(p, q) for p, q in zip(spots, spots[1:]) if p != q]
    points = dict(nodes.values())
    return points, edges
