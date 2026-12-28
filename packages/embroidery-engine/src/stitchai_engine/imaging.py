"""Bounded raster measurements for object interpretation. NumPy and Pillow only.

Everything here works on continuous ink density, not on flattened palette labels.
Anti-aliased edges carry sub-pixel position. Snapping them to palette colors first
is what turned thin linework into thousands of one-pixel fragments.
"""

import math
from dataclasses import dataclass

import numpy as np
from PIL import Image
from shapely import contains_xy, get_coordinates, get_rings
from shapely.geometry import Polygon
from shapely.ops import unary_union

MAX_PIXELS = 5_760_000


class ImagingLimit(ValueError):
    """The artwork exceeds an explicit interpretation budget."""


BAND = 48
# Up to this reach in pixels, trying every step is faster than building an envelope.
WIDE = 384
# Twice the square of this number still fits 16 bits, which are faster to compare.
SMALL = 181
# Up to this radius a disc is put together from rows of marks.
DISC = 64


def gaussian(values, sigma):
    """Separable blur with edge replication. Preserves float precision."""
    if sigma <= 0:
        return np.asarray(values, dtype=np.float32)
    radius = max(1, math.ceil(3 * sigma))
    taps = np.exp(-0.5 * (np.arange(-radius, radius + 1) / sigma) ** 2)
    taps = (taps / taps.sum()).astype(np.float32)
    out = np.asarray(values, dtype=np.float32)
    for axis in (0, 1):
        pad = [(radius, radius) if k == axis else (0, 0) for k in range(out.ndim)]
        wide = np.pad(out, pad, mode="edge")
        total = np.zeros_like(out)
        n = out.shape[axis]
        # A few rows at a time stay in the processor cache. The sums are the same.
        for y in range(0, len(total), BAND):
            part = total[y : y + BAND]
            room = np.empty_like(part)
            rows = wide[y : y + BAND + (2 * radius if axis == 0 else 0)]
            for i, weight in enumerate(taps):
                seen = _along(rows, axis, i, len(part) if axis == 0 else n)
                np.multiply(seen, weight, out=room)
                part += room
        out = total
    return out


def _along(a, axis, start, count):
    """View of `count` entries along one axis. No copy."""
    return a[(slice(None),) * axis + (slice(start, start + count),)]


def window_max(values, radius):
    """Separable square maximum filter."""
    out = np.asarray(values)
    for axis in (0, 1):
        pad = [(radius, radius) if k == axis else (0, 0) for k in range(out.ndim)]
        wide = np.pad(out, pad, mode="edge")
        # Doubling. `wide` holds the maximum of `span` entries at every start.
        size, span = 2 * radius + 1, 1
        while span < size:
            step = min(span, size - span)
            n = wide.shape[axis] - step
            wide = np.maximum(_along(wide, axis, 0, n), _along(wide, axis, step, n))
            span += step
        out = wide
    return out


def window_min(values, radius):
    """Separable square minimum filter. Unsigned types cannot simply be negated."""
    values = np.asarray(values)
    if values.dtype == bool:
        return ~window_max(~values, radius)
    if np.issubdtype(values.dtype, np.unsignedinteger):
        top = np.iinfo(values.dtype).max
        return top - window_max(top - values, radius)
    return -window_max(-values, radius)


def resize(values, factor):
    """Cubic interpolation of a float field. Pixel centers stay aligned."""
    a = np.asarray(values, dtype=np.float32)
    if factor == 1:
        return a
    h, w = a.shape[:2]
    if h * w * factor * factor > MAX_PIXELS:
        raise ImagingLimit("interpretation raster budget")
    planes = a[..., None] if a.ndim == 2 else a
    out = np.stack(
        [
            np.asarray(
                Image.fromarray(planes[..., k]).resize(
                    (w * factor, h * factor), Image.Resampling.BICUBIC
                )
            )
            for k in range(planes.shape[2])
        ],
        axis=-1,
    )
    return out[..., 0] if a.ndim == 2 else out


def orientation(values, *, sigma=1.0, spread=2.5):
    """Unit direction along local lines, and how clearly one direction dominates."""
    v = gaussian(values, sigma)
    gy, gx = np.gradient(v)
    xx, yy, xy = (gaussian(p, spread) for p in (gx * gx, gy * gy, gx * gy))
    # The tensor's weak axis runs along the line.
    turn = 0.5 * np.arctan2(2 * xy, xx - yy) + np.pi / 2
    trace = xx + yy
    clear = np.sqrt((xx - yy) ** 2 + 4 * xy**2) / np.maximum(trace, 1e-9)
    return np.stack([np.cos(turn), np.sin(turn)], axis=-1), np.where(
        trace > 1e-7, clear, 0
    ).astype(np.float32)


def along_lines(values, way, reach, step=1.0):
    """Mean of a field along its own line direction, `reach` pixels to both sides.

    Thread shine and noise vary along a line. Gaps and grooves between lines do not.
    """
    v = np.asarray(values, dtype=np.float32)
    h, w = v.shape
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    count = max(1, int(round(reach / step)))
    total, weight = v.copy(), 1.0
    for sign in (-1.0, 1.0):
        x, y = xx.copy(), yy.copy()
        dx, dy = sign * way[..., 0], sign * way[..., 1]
        for k in range(1, count + 1):
            x = np.clip(x + step * dx, 0, w - 1.001)
            y = np.clip(y + step * dy, 0, h - 1.001)
            i, j = np.rint(y).astype(np.intp), np.rint(x).astype(np.intp)
            nx, ny = way[i, j, 0], way[i, j, 1]
            # Directions have no sign. Keep walking the same way.
            flip = np.where(nx * dx + ny * dy < 0, -1.0, 1.0)
            dx, dy = flip * nx, flip * ny
            taper = math.exp(-0.5 * (2 * k / (count + 1)) ** 2)
            total += taper * bilinear(v, x, y)
            weight += taper / 2
    return total / (2 * weight - 1)


def bilinear(v, x, y):
    """Lookup at pixel-center coordinates that already lie inside the field."""
    i, j = y.astype(np.intp), x.astype(np.intp)
    f, g = y - i, x - j
    w = v.shape[1]
    at, flat = i * w + j, v.ravel()
    up, left = 1 - f, 1 - g
    return (
        flat[at] * left * up
        + flat[at + 1] * g * up
        + flat[at + w] * left * f
        + flat[at + w + 1] * g * f
    )


def distance(mask, limit=None):
    """Euclidean pixel distance to the nearest background center.

    `limit` caps the search radius. Values above it are clamped, never guessed.
    """
    mask = np.asarray(mask, dtype=bool)
    cap = max(mask.shape) + 1 if limit is None else int(limit) + 1
    out = np.zeros(mask.shape, dtype=np.float32)
    # Everything outside this box is background, so the box edge is close enough.
    box = _window(mask, 0)
    if box is not None:
        out[box] = _distance(mask[box], cap)
    return out


def _distance(mask, cap):
    h, w = mask.shape
    # Rows to the nearest background above and below. The frame is background.
    rows = np.arange(h + 2, dtype=np.int32)[:, None]
    inner = np.pad(mask, 1)
    above = np.maximum.accumulate(np.where(inner, 0, rows), axis=0)
    below = np.minimum.accumulate(np.where(inner, h + 1, rows)[::-1], axis=0)[::-1]
    column = np.minimum(rows - above, below - rows)[1:-1].astype(np.float32)
    np.minimum(column, cap, out=column)
    out = np.zeros_like(column)
    peak = column.max(axis=1)
    # Every step of a row costs all its columns. In a row of thin lines, only the few
    # pixels that a longer step can still improve are worth a visit.
    work = column.sum(axis=1)
    sparse = 6 * work < np.minimum(peak, WIDE) * (w + 2)
    squared = column * column
    wide = ~sparse & (peak > WIDE)
    if wide.any():
        out[wide] = _envelope(squared[wide], cap)
    narrow = np.flatnonzero(~sparse & ~wide)
    # Rows with a similar reach go together, so that short ones finish early.
    narrow = narrow[np.argsort(peak[narrow], kind="stable")]
    for k in range(0, len(narrow), BAND):
        pick = narrow[k : k + BAND]
        near = squared[pick]
        if cap <= SMALL:
            near = near.astype(np.uint16)
        best, room = near.copy(), np.empty_like(near)
        for d in range(1, int(max(1.0, float(peak[pick].max()))) + 1):
            cost = d * d
            # No farther column can improve on a value already this small.
            if d % 4 == 1 and cost >= best.max():
                break
            seen = np.add(near, cost, out=room)
            np.minimum(best[:, d:], seen[:, :-d], out=best[:, d:])
            np.minimum(best[:, :-d], seen[:, d:], out=best[:, :-d])
        out[pick] = best
    pick = np.flatnonzero(sparse)
    for k in range(0, len(pick), 256):
        part = pick[k : k + 256]
        _sparse(squared, out, part)
    return np.sqrt(out[:, 1:-1])


def _sparse(squared, out, rows):
    """The same minimum for rows with few mask pixels, one pixel at a time."""
    w = squared.shape[1]
    r, c = np.nonzero(squared[rows])
    at = rows[r] * w + c
    near = squared.ravel()
    best = near[at]
    where, value, d = at, best, 1
    full = out.ravel()
    while len(where):
        cost = d * d
        go = value > cost
        if not go.all():
            full[where[~go]] = value[~go]
            where, value = where[go], value[go]
            if not len(where):
                break
        # A value above one ends before the frame, which is background.
        value = np.minimum(value, np.minimum(near[where - d], near[where + d]) + cost)
        d += 1


def _envelope(squared, cap):
    """Lower envelope of one parabola per column, for all rows at once.

    Felzenszwalb and Huttenlocher's exact distance transform. The cost no longer
    grows with the width of the widest solid area.
    """
    f = squared.astype(np.float64)
    h, w = f.shape
    rows = np.arange(h)
    seat = np.zeros((h, w), dtype=np.int32)
    edge = np.full((h, w + 1), np.inf)
    edge[:, 0] = -np.inf
    top = np.zeros(h, dtype=np.int64)
    for q in range(1, w):
        lift = f[:, q] + q * q
        last = seat[rows, top]
        cut = (lift - f[rows, last] - last.astype(np.float64) ** 2) / (2.0 * (q - last))
        todo = np.flatnonzero(cut <= edge[rows, top])
        while len(todo):
            top[todo] -= 1
            last = seat[todo, top[todo]].astype(np.float64)
            cut[todo] = (lift[todo] - f[todo, seat[todo, top[todo]]] - last**2) / (
                2.0 * (q - last)
            )
            todo = todo[cut[todo] <= edge[todo, top[todo]]]
        top += 1
        seat[rows, top] = q
        edge[rows, top] = cut
        edge[rows, top + 1] = np.inf
    out = np.empty_like(squared)
    top[:] = 0
    for q in range(w):
        todo = np.flatnonzero(edge[rows, top + 1] < q)
        while len(todo):
            top[todo] += 1
            todo = todo[edge[todo, top[todo] + 1] < q]
        last = seat[rows, top]
        out[:, q] = (q - last) ** 2 + f[rows, last]
    return np.minimum(out, float(cap) ** 2)


def _window(mask, margin):
    """Smallest box that holds the mask plus a margin, or None for an empty mask."""
    ys = np.flatnonzero(mask.any(axis=1))
    if not len(ys):
        return None
    xs = np.flatnonzero(mask.any(axis=0))
    h, w = mask.shape
    return (
        slice(max(0, int(ys[0]) - margin), min(h, int(ys[-1]) + margin + 1)),
        slice(max(0, int(xs[0]) - margin), min(w, int(xs[-1]) + margin + 1)),
    )


# Pixel centers this close to an outline are tested exactly.
ON_EDGE = 1e-6


def inside(polygon, x0, y0, x1, y1):
    """Whether each pixel center from column x0 to x1 and row y0 to y1 lies inside.

    Equal to `contains_xy` for every center, also for a shape of several parts. Rows are
    filled between their crossings with the outline. A center within `ON_EDGE` of the
    outline gets the exact test.
    """
    h, w = max(0, y1 - y0), max(0, x1 - x0)
    if not h or not w:
        return np.zeros((h, w), dtype=bool)
    ends = []
    for ring in get_rings(getattr(polygon, "geoms", polygon)):
        p = get_coordinates(ring) - (x0 + 0.5, y0 + 0.5)
        ends.append(np.concatenate([p[:-1], p[1:]], axis=1))
    ax, ay, bx, by = np.concatenate(ends).T
    low, high = np.minimum(ay, by), np.maximum(ay, by)
    # Every row that an edge touches. Rows that it only crosses count once per edge.
    first = np.maximum(np.ceil(low - ON_EDGE), 0).astype(np.int64)
    last = np.minimum(np.floor(high + ON_EDGE), h - 1).astype(np.int64)
    count = np.maximum(last - first + 1, 0)
    edge = np.repeat(np.arange(len(ax)), count)
    row = (
        np.arange(len(edge)) - np.repeat(np.cumsum(count) - count, count) + first[edge]
    )
    flat = high[edge] - low[edge] <= ON_EDGE
    doubt = []
    for e, r in zip(edge[flat].tolist(), row[flat].tolist()):
        a = max(0, int(np.floor(min(ax[e], bx[e]) - ON_EDGE)))
        b = min(w - 1, int(np.ceil(max(ax[e], bx[e]) + ON_EDGE)))
        doubt.append(np.arange(a, b + 1) + r * w)
    # A level edge can still lead from one side of the row to the other. Every center
    # along it was put in doubt above, so its crossing may count anywhere on it.
    tall = high[edge] > low[edge]
    edge, row, flat = edge[tall], row[tall], flat[tall]
    t = (row - ay[edge]) / (by[edge] - ay[edge])
    x = ax[edge] + np.clip(t, 0, 1) * (bx[edge] - ax[edge])
    # A shallow edge runs along its row for a while before it leaves it.
    slope = np.abs(bx[edge] - ax[edge]) / (high[edge] - low[edge])
    room = np.where(flat, 0.0, ON_EDGE * (1 + slope))
    a, b = np.ceil(x - room), np.floor(x + room)
    close = np.flatnonzero(~flat & (a <= b) & (b >= 0) & (a <= w - 1))
    for k in close.tolist():
        c = np.arange(max(0, int(a[k])), min(w - 1, int(b[k])) + 1)
        doubt.append(c + row[k] * w)
    cross = (row >= low[edge]) & (row < high[edge])
    at = np.clip(np.ceil(x[cross]), 0, w).astype(np.int64)
    turns = np.bincount(row[cross] * (w + 1) + at, minlength=h * (w + 1))
    out = (np.cumsum(turns.reshape(h, w + 1)[:, :w], axis=1) & 1).astype(bool)
    if doubt:
        k = np.unique(np.concatenate(doubt))
        r, c = np.divmod(k, w)
        out[r, c] = contains_xy(polygon, c + x0 + 0.5, r + y0 + 0.5)
    return out


_AROUND = ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1))


def rim(field):
    """Pixels of a padded mask with at least one open neighbor, as flat numbers."""
    full = field[1:-1, 1:-1].copy()
    h, w = field.shape
    for dy, dx in _AROUND:
        full &= field[1 + dy : h - 1 + dy, 1 + dx : w - 1 + dx]
    edge = field.copy()
    edge[1:-1, 1:-1] &= ~full
    return np.flatnonzero(edge)


def _disc(mask, radius):
    """Pixels within `radius` of a set one. Exactly `distance(~mask) <= radius`.

    A disc is a stack of rows. Marks grow sideways one pixel at a time, and each row of
    the disc takes them at its own width. Marks are far smaller than distances.
    """
    top = int(math.ceil(radius)) + 1
    steps = np.arange(top + 1, dtype=np.float32) ** 2
    # The same rounding and the same comparison as for a whole distance map.
    inside = np.sqrt(steps[:, None] + steps) <= radius
    widths = inside.sum(axis=1) - 1
    h, w = mask.shape
    grown, out = mask.copy(), np.zeros_like(mask)
    for k in range(min(int(widths[0]), w - 1) + 1):
        if k:
            grown[:, k:] |= mask[:, :-k]
            grown[:, :-k] |= mask[:, k:]
        last = k == min(int(widths[0]), w - 1)
        for dy in np.flatnonzero(widths >= k if last else widths == k).tolist():
            if dy == 0:
                out |= grown
            elif dy < h:
                out[dy:] |= grown[:-dy]
                out[:-dy] |= grown[dy:]
    return out


def dilate(mask, radius):
    """Exact disc dilation."""
    mask = np.asarray(mask, dtype=bool)
    if radius <= 0:
        return mask.copy()
    pad = int(math.ceil(radius)) + 1
    out = np.zeros_like(mask)
    box = _window(mask, pad)
    if box is None:
        return out
    if radius <= DISC:
        out[box] = _disc(mask[box], radius)
        return out
    # The transform treats the frame as background. Padding keeps it out of reach.
    outside = np.pad(~mask[box], pad, constant_values=True)
    out[box] = (distance(outside, limit=pad) <= radius)[pad:-pad, pad:-pad]
    return out


def erode(mask, radius):
    mask = np.asarray(mask, dtype=bool)
    out = np.zeros_like(mask)
    box = _window(mask, 0)
    if box is None:
        return out
    if 0 < radius <= DISC:
        # Everything beyond the box is background, one row of it is not enough here.
        pad = int(math.ceil(radius)) + 1
        near = _disc(np.pad(~mask[box], pad, constant_values=True), radius)
        out[box] = ~near[pad:-pad, pad:-pad]
        return out
    out[box] = distance(mask[box], limit=int(math.ceil(radius)) + 1) > radius
    return out


def opening(mask, radius):
    return dilate(erode(mask, radius), radius) & np.asarray(mask, dtype=bool)


def closing(mask, radius):
    pad = int(math.ceil(radius)) + 2
    wide = np.pad(np.asarray(mask, dtype=bool), pad)
    return erode(dilate(wide, radius), radius)[pad:-pad, pad:-pad] | mask


def components(mask, *, diagonal=True, limit=20000):
    """Run-based labels. Returns (label image, pixel counts) with 0 as background."""
    mask = np.asarray(mask, dtype=bool)
    h, w = mask.shape
    edge = np.diff(np.pad(mask, ((0, 0), (1, 1))).astype(np.int8), axis=1)
    ys, starts = np.nonzero(edge == 1)
    _, stops = np.nonzero(edge == -1)
    n = len(ys)
    if n > 400:
        return _many_components(mask, ys, starts, stops, diagonal, limit)
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    first = np.searchsorted(ys, np.arange(h + 1))
    reach = 1 if diagonal else 0
    s, e = starts.tolist(), stops.tolist()
    for y in range(1, h):
        i, stop_i = first[y - 1], first[y]
        j, stop_j = first[y], first[y + 1]
        while i < stop_i and j < stop_j:
            if s[i] < e[j] + reach and s[j] < e[i] + reach:
                a, b = find(i), find(j)
                if a != b:
                    parent[max(a, b)] = min(a, b)
            if e[i] < e[j]:
                i += 1
            else:
                j += 1
    roots = {}
    labels = np.zeros((h, w), dtype=np.int32)
    counts = [0]
    for i in range(n):
        r = find(i)
        if r not in roots:
            roots[r] = len(roots) + 1
            counts.append(0)
            if len(roots) > limit:
                raise ImagingLimit("connected component budget")
        k = roots[r]
        labels[ys[i], s[i] : e[i]] = k
        counts[k] += e[i] - s[i]
    return labels, np.array(counts)


def _many_components(mask, ys, starts, stops, diagonal, limit):
    """The same labels for many runs, found for all rows at once."""
    n, w = len(ys), mask.shape[1] + 2
    # Runs in reading order, each as a stretch on one long line.
    a, b = ys * w + starts, ys * w + stops
    reach = 1 if diagonal else 0
    # The runs of the row above that touch each run.
    low = np.searchsorted(b, a - w - reach, side="right")
    high = np.searchsorted(a, b - w + reach, side="left")
    count = np.maximum(high - low, 0)
    here = np.repeat(np.arange(n), count)
    above = (
        np.arange(len(here)) - np.repeat(np.cumsum(count) - count, count) + low[here]
    )
    parent = np.arange(n)
    while len(here):
        one, two = parent[here], parent[above]
        apart = one != two
        if not apart.any():
            break
        here, above, one, two = here[apart], above[apart], one[apart], two[apart]
        np.minimum.at(parent, np.maximum(one, two), np.minimum(one, two))
        while True:
            top = parent[parent]
            if np.array_equal(top, parent):
                break
            parent = top
    roots, label = np.unique(parent, return_inverse=True)
    if len(roots) > limit:
        raise ImagingLimit("connected component budget")
    size = stops - starts
    labels = np.zeros(mask.shape, dtype=np.int32)
    labels[mask] = np.repeat(label + 1, size)
    counts = np.bincount(label + 1, weights=size, minlength=len(roots) + 1)
    return labels, counts.astype(np.int64)


def peaks(labels, values, count):
    """Largest value inside each label."""
    out = np.zeros(count)
    # Equal number types keep NumPy on its fast path.
    index = np.asarray(labels).ravel().astype(np.intp)
    np.maximum.at(out, index, np.asarray(values).ravel().astype(float))
    return out


def drop_small(mask, minimum, *, diagonal=True):
    """Return (kept mask, list of removed component sizes). Removal is reported."""
    labels, counts = components(mask, diagonal=diagonal)
    small = counts < minimum
    small[0] = False
    return mask & ~small[labels], sorted(int(v) for v in counts[small])


def fill_small_holes(mask, maximum):
    """Close pinholes left by thread texture. Returns (mask, filled pixel count)."""
    labels, counts = components(~np.asarray(mask, dtype=bool), diagonal=False)
    small = (counts <= maximum) & (counts > 0)
    small[0] = False
    border = np.unique(
        np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]])
    )
    small[border] = False
    holes = small[labels]
    return mask | holes, int(holes.sum())


# Marching squares. Edges per cell case, as (from side, to side) with ink on the left.
# Corner bits: 1 top-left, 2 top-right, 4 bottom-right, 8 bottom-left.
_SIDES = {
    1: ((3, 0),),
    2: ((0, 1),),
    3: ((3, 1),),
    4: ((1, 2),),
    6: ((0, 2),),
    7: ((3, 2),),
    8: ((2, 3),),
    9: ((2, 0),),
    11: ((2, 1),),
    12: ((1, 3),),
    13: ((1, 0),),
    14: ((0, 3),),
}

_JOINED = np.array([_SIDES.get(k, ((0, 0),))[0] for k in range(16)])


def contours(field, level=0.5):
    """Closed iso-lines of a continuous field, in pixel-edge coordinates.

    Vertices are interpolated on the sample lattice, so straight artwork edges stay
    straight instead of becoming pixel stairs.
    """
    f = np.pad(
        np.asarray(field, dtype=np.float64), 1, constant_values=min(0.0, level - 1)
    )
    f = f - level
    f[f == 0] = 1e-9
    ink = f > 0
    case = (
        ink[:-1, :-1] * 1 + ink[:-1, 1:] * 2 + ink[1:, 1:] * 4 + ink[1:, :-1] * 8
    ).astype(np.int8)
    ys, xs = np.nonzero((case > 0) & (case < 15))
    if len(ys) > 400_000:
        raise ImagingLimit("contour budget")
    # Every cell joins two of its sides. A saddle joins all four, in two pairs.
    case = case[ys, xs]
    sides = _JOINED[case]
    cells = np.arange(len(ys))
    saddles = np.flatnonzero((case == 5) | (case == 10))
    if len(saddles):
        second = np.empty((len(saddles), 2), dtype=sides.dtype)
        for n, k in enumerate(saddles.tolist()):
            # The cell mean decides whether the two inks are joined.
            y, x = ys[k], xs[k]
            joined = f[y : y + 2, x : x + 2].mean() > 0
            if case[k] == 5:
                pairs = ((3, 2), (1, 0)) if joined else ((3, 0), (1, 2))
            else:
                pairs = ((0, 3), (2, 1)) if joined else ((0, 1), (2, 3))
            sides[k], second[n] = pairs
        cells = np.insert(cells, saddles + 1, saddles)
        sides = np.insert(sides, saddles + 1, second, axis=0)
    wide = f.shape[1] + 1
    upright = (f.shape[0] + 1) * wide

    def key(side):
        # Shared lattice edge: horizontal edges first, then the vertical ones.
        y, x = ys[cells] + (side == 2), xs[cells] + (side == 1)
        return y * wide + x + upright * (side % 2)

    first, last = key(sides[:, 0]), key(sides[:, 1])
    links = dict(zip(first.tolist(), last.tolist()))
    # Where the line crosses each of these edges.
    down = first >= upright
    y, x = np.divmod(first - upright * down, wide)
    a, b = f[y, x], f[y + down, x + ~down]
    part = a / (a - b)
    px = np.where(down, x - 0.5, x + part - 0.5)
    py = np.where(down, y + part - 0.5, y - 0.5)
    place = dict(zip(first.tolist(), zip(px.tolist(), py.tolist())))

    rings = []
    while links:
        start = next(iter(links))
        ring = [start]
        node = links.pop(start)
        while node != start:
            ring.append(node)
            node = links.pop(node)
        if len(ring) >= 3:
            rings.append([place[k] for k in ring])
    return rings


def field_polygons(field, level=0.5, *, minimum_area=0.0):
    """Nested valid polygons from a field, in pixel-edge coordinates (Y down)."""
    shells, holes = [], []
    for ring in contours(field, level):
        p = Polygon(ring)
        if not p.is_valid:
            p = p.buffer(0)
        for part in getattr(p, "geoms", [p]):
            if part.is_empty or part.area <= minimum_area:
                continue
            x, y = np.asarray(ring).T
            signed = 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))
            (shells if signed < 0 else holes).append(part)
    # Orientation separates shells from holes. Pair each hole with its tightest shell.
    result = []
    shells.sort(key=lambda p: p.area)
    owned = [[] for _ in shells]
    for hole in holes:
        probe = hole.representative_point()
        for i, shell in enumerate(shells):
            if shell.area > hole.area and shell.covers(probe):
                owned[i].append(hole)
                break
    for shell, inner in zip(shells, owned):
        g = shell.difference(unary_union(inner)) if inner else shell
        result.extend(p for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon")
    return sorted(
        (p for p in result if p.area > minimum_area), key=lambda p: (-p.area, p.bounds)
    )


@dataclass(frozen=True)
class Panel:
    """One artwork area inside a screenshot or page. A proposal, never automatic."""

    box: tuple[int, int, int, int]
    surround: tuple[int, int, int]
    fraction: float


def find_panels(image, *, minimum=0.08):
    """Locate artwork cards on a uniform surround touching the image border."""
    rgb = np.asarray(image.convert("RGB")).astype(np.int16)
    h, w = rgb.shape[:2]
    border = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
    tone = np.median(border, axis=0)
    # A pale page can be very close to a white card. A dark page never is.
    tolerance = 24 if tone.max() < 128 else 10
    like = np.abs(rgb - tone).max(axis=2) <= tolerance
    ring = np.concatenate([like[0], like[-1], like[:, 0], like[:, -1]])
    if ring.mean() < 0.85:
        return ()
    labels, _ = components(like, diagonal=False)
    touching = np.unique(
        np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]])
    )
    outside = np.isin(labels, touching[touching > 0])
    cards, counts = components(~outside, diagonal=False)
    found = []
    for k in np.nonzero(counts >= minimum * h * w)[0]:
        if not k:
            continue
        ys, xs = np.nonzero(cards == k)
        x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
        extent = counts[k] / ((x1 - x0) * (y1 - y0))
        # A real card is nearly rectangular. An isolated drawing is not a card.
        if extent < 0.9 or (x1 - x0) * (y1 - y0) > 0.98 * h * w:
            continue
        # Its rim is bare cloth or paper. A solid block of thread color is artwork.
        d = max(3, min(x1 - x0, y1 - y0) // 40)
        inner = rgb[y0 + d : y1 - d, x0 + d : x1 - d]
        rim = np.concatenate([inner[0], inner[-1], inner[:, 0], inner[:, -1]])
        base = np.median(rim, axis=0)
        # Photographed cloth is uneven, so the rim only has to be mostly calm.
        plain = (np.abs(rim - base).max(axis=1) <= 40).mean()
        if base.min() < 150 or plain < 0.6:
            continue
        if (np.abs(inner - base).max(axis=2) > 24).mean() < 0.0005:
            # Nothing is drawn on it. It is a pale shape of the artwork itself.
            continue
        found.append(
            Panel(
                (int(x0), int(y0), int(x1), int(y1)),
                tuple(int(v) for v in tone),
                float(counts[k] / (h * w)),
            )
        )
    return tuple(sorted(found, key=lambda p: (p.box[1] // 32, p.box[0])))


@dataclass(frozen=True)
class InkField:
    """Substrate-normalized absorbance, 0 for bare cloth or paper and 1 for opaque."""

    absorbance: np.ndarray
    strength: np.ndarray
    substrate_rgb: tuple[int, int, int]
    ignored: np.ndarray


def ink_field(image, *, exclude=(), block=24):
    """Remove slow illumination, corners of a rounded card, and declared overlays.

    `exclude` holds explicit (x, y, width, height) rectangles in image pixels. They
    are recorded by the caller. Nothing else inside the artwork is discarded here.
    """
    rgba = image.convert("RGBA")
    base = Image.new("RGBA", rgba.size, "white")
    base.alpha_composite(rgba)
    rgb = np.asarray(base.convert("RGB")).astype(np.float32) / 255
    h, w = rgb.shape[:2]
    ignored = np.zeros((h, w), dtype=bool)
    for x, y, bw, bh in exclude:
        if min(x, y) < 0 or min(bw, bh) <= 0 or x + bw > w or y + bh > h:
            raise ValueError("exclusion outside the artwork")
        ignored[y : y + bh, x : x + bw] = True
    # Rounded card corners are surround-colored wedges touching a corner pixel.
    dark = rgb.max(axis=2) < 0.55
    labels, counts = components(dark, diagonal=False)
    for y, x in ((0, 0), (0, w - 1), (h - 1, 0), (h - 1, w - 1)):
        k = labels[y, x]
        if k and counts[k] < 0.02 * h * w:
            ys, xs = np.nonzero(labels == k)
            if np.ptp(xs) < 0.15 * w and np.ptp(ys) < 0.15 * h:
                ignored |= dilate(labels == k, 2)
    # Bright quantile per block, then a wide blur. Cloth dominates each block.
    usable = np.where(ignored[..., None], np.nan, rgb)
    by, bx = max(1, round(h / block)), max(1, round(w / block))
    grid = np.empty((by, bx, 3), dtype=np.float32)
    for j in range(by):
        for i in range(bx):
            cell = usable[
                j * h // by : (j + 1) * h // by, i * w // bx : (i + 1) * w // bx
            ].reshape(-1, 3)
            tone = cell.sum(axis=1)
            finite = np.isfinite(tone)
            if finite.sum() < 4:
                grid[j, i] = np.nan
                continue
            cut = np.quantile(tone[finite], 0.85)
            grid[j, i] = np.nanmedian(cell[finite & (tone >= cut)], axis=0)
    overall = np.nanquantile(grid.reshape(-1, 3), 0.8, axis=0)
    weak = ~np.isfinite(grid).all(axis=2) | (
        np.nan_to_num(grid).min(axis=2) < 0.82 * overall.min()
    )
    # A block fully covered by thread says nothing about the cloth below it.
    grid[weak] = overall
    grid = gaussian(grid, 1.2)
    cloth = np.stack(
        [
            np.asarray(
                Image.fromarray(grid[..., k]).resize((w, h), Image.Resampling.BICUBIC)
            )
            for k in range(3)
        ],
        axis=-1,
    )
    absorbance = np.clip(1 - rgb / np.maximum(cloth, 0.05), 0, 1)
    absorbance[ignored] = 0
    return InkField(
        absorbance.astype(np.float32),
        absorbance.max(axis=2).astype(np.float32),
        tuple(int(round(255 * float(v))) for v in overall),
        ignored,
    )


@dataclass(frozen=True)
class Ink:
    """One thread color. `hue` is None for black, gray and other neutral threads."""

    name: str
    rgb: tuple[int, int, int]
    hue: float | None
    share: float


NEUTRAL = 0.13
# Share of black from which it draws outlines. Less than that may be deep shade.
OUTLINE = 0.08


def other_thread(absorbance, limit=0.12, floor=0.18):
    """1 where a pixel is neither ground nor ground blended with its darkest neighbor.

    Pale thread beside dark thread is weaker than half of that neighbor. A threshold on
    darkness alone therefore reads it as bare ground.
    """
    a = np.asarray(absorbance, dtype=np.float32)
    h, w = a.shape[:2]
    strength = a.max(axis=2)
    wide = np.pad(strength, 2, mode="edge")
    tone = np.pad(a, ((2, 2), (2, 2), (0, 0)), mode="edge")
    best, dark = strength.copy(), a.copy()
    for j in range(5):
        for i in range(5):
            near = _along(_along(wide, 0, j, h), 1, i, w)
            more = near > best
            best = np.where(more, near, best)
            dark[more] = tone[j : j + h, i : i + w][more]
    size = np.maximum((dark**2).sum(axis=2), 1e-6)
    part = np.clip((a * dark).sum(axis=2) / size, 0, 1)
    off = np.linalg.norm(a - part[..., None] * dark, axis=2)
    return ((off > limit) & (strength > floor)).astype(np.float32)


def _tint(absorbance):
    """Hue in degrees and relative color of an absorbance field.

    Mixing with bare cloth scales absorbance and thread relief pulls it toward gray.
    Neither changes hue, so one shaded, anti-aliased thread stays one color.
    """
    a = np.asarray(absorbance, dtype=np.float32)
    top, low = a.max(axis=-1), a.min(axis=-1)
    span = top - low
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    x = r - 0.5 * (g + b)
    y = (math.sqrt(3) / 2) * (g - b)
    # Absorbance is the complement of light. Rotate back to the familiar wheel.
    hue = (np.degrees(np.arctan2(y, x)) + 180) % 360
    return hue, np.where(top > 1e-6, span / np.maximum(top, 1e-6), 0)


def separate_inks(
    field,
    *,
    max_inks=12,
    separation=11.0,
    minimum_share=0.006,
    floor=0.3,
    reading=None,
):
    """Deterministic thread list from hue peaks, with one optional neutral thread.

    Two threads of equal hue but different lightness are not separated here. Pass an
    explicit palette to the interpreter when a design needs that distinction.
    `reading` collects how sure each hue is, for the user's palette review.
    """
    calm = gaussian(field.absorbance, 0.6)
    strength = calm.max(axis=2)
    solid = (strength >= floor) & ~field.ignored
    vectors = calm[solid]
    if len(vectors) < 16:
        return ()
    hue, tint = _tint(vectors)
    weight = vectors.max(axis=1)
    total = float(weight.sum())
    neutral = tint < NEUTRAL
    colored = ~neutral
    cloth = np.array(field.substrate_rgb) / 255

    def tone(members):
        # Read the color inside the thread, one pixel away from its edge. A thin line
        # has no inside, and blending with the cloth makes it pale, so only its
        # darkest samples count.
        # Samples below half strength are blended edges, not thread.
        place = np.zeros(solid.shape, dtype=bool)
        full = float(np.quantile(weight[members], 0.9))
        place[solid] = members & (weight >= 0.6 * full)
        inside = window_min(place, 1)[solid]
        if inside.sum() >= max(16, 0.25 * members.sum()):
            chosen = field.absorbance[solid][inside]
            level = 0
        else:
            chosen = field.absorbance[solid][members]
            level = 0.9
        depth = chosen.max(axis=1)
        chosen = chosen[depth >= np.quantile(depth, level)]
        value = np.clip(cloth * (1 - np.median(chosen, axis=0)), 0, 1)
        return tuple(int(round(255 * float(v))) for v in value)

    found = []
    mass = np.bincount(
        np.minimum(hue[colored].astype(int), 359),
        weight[colored] * np.minimum(1, tint[colored] / 0.3),
        minlength=360,
    )
    taps = np.exp(-0.5 * (np.arange(-12, 13) / 3.0) ** 2)
    soft = np.convolve(np.concatenate([mass[-12:], mass, mass[:12]]), taps, "valid")
    peaks = [
        i
        for i in range(360)
        if soft[i] >= soft[i - 1] and soft[i] > soft[(i + 1) % 360] and soft[i] > 0
    ]
    chosen = []
    for i in sorted(peaks, key=lambda i: (-soft[i], i)):
        if all(abs((i - j + 180) % 360 - 180) >= separation for j in chosen):
            chosen.append(i)
    if chosen:
        chosen = _split_hues(field, chosen, separation, reading)
        gap = np.abs((hue[:, None] - np.array(chosen)[None] + 180) % 360 - 180)
        owner = np.where(neutral, -1, gap.argmin(axis=1))
        for k, center in enumerate(chosen):
            members = owner == k
            share = float(weight[members].sum() / total) if members.any() else 0.0
            if share >= minimum_share:
                found.append((share, tone(members), float(center)))
    share = float(weight[neutral].sum() / total)
    if share >= max(0.03, minimum_share):
        found.append((share, tone(neutral), None))
    found.sort(key=lambda v: (-v[0], v[1]))
    return tuple(
        Ink("ink-%02d" % i, rgb, hue, share)
        for i, (share, rgb, hue) in enumerate(found[:max_inks])
    )


def _split_hues(field, chosen, separation, reading):
    """Split one hue peak that covers two threads lying in separate places.

    Blending fills the space between two close hues, so one wide peak may hide two
    threads. Light on a single thread shifts its hue a little and in fine texture.
    Two threads differ by more and each fills connected areas.
    """
    calm = gaussian(field.absorbance, 0.8)
    hue, tint = _tint(calm)
    sure = (calm.max(axis=2) > 0.35) & ~field.ignored & (tint > 0.25)
    own = np.abs((hue[..., None] - np.array(chosen) + 180) % 360 - 180).argmin(axis=2)
    out = []
    for k, center in enumerate(chosen):
        mine = sure & (own == k)
        off = (hue - center + 180) % 360 - 180
        x = off[mine]
        if len(x) < 60:
            out.append(center)
            continue
        a, b = np.quantile(x, [0.15, 0.85])
        for _ in range(20):
            low = np.abs(x - a) < np.abs(x - b)
            if low.all() or not low.any():
                break
            a, b = x[low].mean(), x[~low].mean()
        halves = [mine & (off < (a + b) / 2), mine & (off >= (a + b) / 2)]
        solid = [float(opening(m, 1.5).sum() / max(1, m.sum())) for m in halves]
        share = min(m.sum() for m in halves) / max(1, sure.sum())
        two = b - a >= separation and min(solid) >= 0.5 and share >= 0.02
        if reading is not None:
            reading.append(
                dict(
                    hue=round(float(center), 1),
                    spread=round(float(x.std()), 1),
                    parts=[round(float((center + v) % 360), 1) for v in (a, b)],
                    connected=[round(v, 2) for v in solid],
                    read_as="two threads" if two else "one thread",
                    # Close to the limit. The user may see two threads here.
                    unsure=bool(
                        not two
                        and b - a >= 0.7 * separation
                        and min(solid) >= 0.4
                        and share >= 0.02
                    ),
                )
            )
        out += [float((center + v) % 360) for v in (a, b)] if two else [center]
    return out


def _purity(rgb):
    a = 1 - np.asarray(rgb, dtype=np.float32) / 255
    return float((a.max() - a.min()) / max(float(a.max()), 1e-6))


def ink_layers(absorbance, inks, *, softness=5.0, blend=2.0, tint=None):
    """Split density between threads. Returns an array (inks, height, width).

    `blend` is how far, in pixels, the picture smears black into a color beside it.
    `tint` is the known result of `_tint` for this field.
    """
    hue, tint = tint or _tint(absorbance)
    plain = any(v.hue is None for v in inks)
    limit = np.full(tint.shape, NEUTRAL + 0.03, dtype=np.float32)
    colored = [v for v in inks if v.hue is not None]
    if plain and colored:
        off = np.stack(
            [np.abs((hue - v.hue + 180) % 360 - 180) for v in colored]
        ).argmin(axis=0)
        own = np.array([_purity(v.rgb) for v in colored], dtype=np.float32)[off]
        # Black beside a color blends into a dark shade of that color. Half of the
        # color's own purity marks the middle of the blend, so the edge stays put.
        # Without black nearby a dull shade is a narrow colored line: JPEG stores
        # color at half resolution, which takes purity from anything that thin.
        black = (tint < NEUTRAL) & (np.asarray(absorbance).max(axis=2) > 0.45)
        share = np.where(dilate(black, blend), 0.5, 0.3)
        limit = np.maximum(limit, share.astype(np.float32) * own)
    gray = 1 / (1 + np.exp((tint - limit) / 0.03)) if plain else 0 * tint
    if plain and colored and next(v for v in inks if v.hue is None).share >= OUTLINE:
        # Black absorbs all three colors. Every colored thread leaves one of them
        # pale, so a thin black line shows even where it crosses a bright fill.
        least = np.asarray(absorbance).min(axis=2)
        black = 1 - max(next(v for v in inks if v.hue is None).rgb) / 255
        rest = np.array([1 - max(v.rgb) / 255 for v in colored], dtype=np.float32)
        middle, clear = (0.5 * (rest + black))[off], (black - rest > 0.12)[off]
        over = 1 / (1 + np.exp((middle - least) / 0.03))
        gray = np.where(clear, np.maximum(gray, over), gray)
    score = []
    for ink in inks:
        if ink.hue is None:
            score.append(gray)
            continue
        off = np.abs((hue - ink.hue + 180) % 360 - 180)
        score.append((1 - gray) * (np.exp(-0.5 * (off / softness) ** 2) + 1e-6))
    score = np.stack(score)
    score /= score.sum(axis=0, keepdims=True)
    return score * np.asarray(absorbance).max(axis=2)[None]


@dataclass(frozen=True)
class FlatArt:
    """Artwork drawn with a few exact colors. `coverage[0]` is the bare ground."""

    palette: tuple[tuple[int, int, int], ...]
    coverage: np.ndarray
    flat_share: float
    ground_is_pale: bool
    # Pairs of a faded thin-line color and the thread it was read as.
    faded: tuple = ()


def flat_art(image, *, exclude=(), max_colors=12, step=14, minimum=0.45):
    """Recognize flat color artwork, or return None.

    In a photo of thread, two shades of one hue are light and shadow. In flat artwork
    they are two chosen colors. The test is whether solid blocks of a few exact colors
    explain most of the drawing. Edge pixels are then split between the solid colors
    beside them, so a blended edge never becomes a color of its own.
    """
    rgb = np.asarray(image.convert("RGB")).astype(np.int32)
    h, w = rgb.shape[:2]
    if min(h, w) < 4:
        return None
    ignored = np.zeros((h, w), dtype=bool)
    for x, y, bw, bh in exclude:
        ignored[y : y + bh, x : x + bw] = True
    # A solid pixel belongs to some 2 by 2 block of one color.
    corner = np.stack([rgb[:-1, :-1], rgb[1:, :-1], rgb[:-1, 1:], rgb[1:, 1:]])
    block = (corner.max(axis=0) - corner.min(axis=0)).max(axis=2) <= 6
    solid = np.zeros((h, w), dtype=bool)
    for dy in (0, 1):
        for dx in (0, 1):
            solid[dy : h - 1 + dy, dx : w - 1 + dx] |= block
    solid &= ~ignored
    if not solid.any():
        return None
    packed = rgb[..., 0] << 16 | rgb[..., 1] << 8 | rgb[..., 2]
    tones, inverse, counts = np.unique(
        packed[solid], return_inverse=True, return_counts=True
    )
    if len(tones) > 60000:
        return None
    values = np.stack([tones >> 16, tones >> 8 & 255, tones & 255], axis=1)
    centers, sizes = [], []
    member = np.full(len(tones), -1)
    for i in np.argsort(-counts, kind="stable"):
        if centers:
            gap = np.abs(np.array(centers) - values[i]).max(axis=1)
            k = int(gap.argmin())
            if gap[k] <= step:
                member[i] = k
                sizes[k] += int(counts[i])
                continue
        if len(centers) >= 256:
            return None
        member[i] = len(centers)
        centers.append(values[i])
        sizes.append(int(counts[i]))
    border = np.zeros((h, w), dtype=bool)
    border[0] = border[-1] = border[:, 0] = border[:, -1] = True
    label = np.full((h, w), -1)
    label[solid] = member[inverse]
    rim = label[border & solid]
    if len(rim) < 0.5 * border.sum():
        return None
    ground = int(np.bincount(rim).argmax())
    if (rim == ground).sum() < 0.5 * border.sum():
        return None
    names = [ground] + [
        k
        for k in sorted(range(len(centers)), key=lambda k: (-sizes[k], k))
        if k != ground and sizes[k] >= 8
    ]
    names, faded = _drop_faded(names, centers, sizes, label)
    ink = (np.abs(rgb - centers[ground]).max(axis=2) > 24) & ~ignored
    total = int(ink.sum())
    if not total:
        return None
    kept = names[: max_colors + 1]
    share = float((ink & np.isin(label, [*kept[1:], *faded])).sum()) / total
    lost = sum(sizes[k] for k in names[max_colors + 1 :])
    if share < minimum or lost > 0.01 * total:
        return None
    colors = np.array([centers[k] for k in kept], dtype=np.float32)
    slot = np.full(len(centers), -1)
    slot[kept] = np.arange(len(kept))
    owner = np.where(label >= 0, slot[label], -1)
    owner[ignored] = 0
    n = len(kept)
    cover = np.zeros((n, h, w), dtype=np.float32)
    for k in range(n):
        cover[k][owner == k] = 1
    near = np.stack([window_max((owner == k).astype(np.uint8), 2) for k in range(n)])
    ys, xs = np.nonzero(owner < 0)
    if len(ys):
        p = rgb[ys, xs].astype(np.float32)
        beside = near[:, ys, xs].astype(bool)
        # A small soft mark has no solid pixel of its own. With fewer than two solid
        # colors around it, every color stays possible, so the mark is not lost.
        beside[:, beside.sum(axis=0) < 2] = True
        best = np.full(len(ys), np.inf, dtype=np.float32)
        first = np.zeros(len(ys), dtype=np.int64)
        second = np.zeros(len(ys), dtype=np.int64)
        mix = np.zeros(len(ys), dtype=np.float32)
        for a in range(n):
            for b in range(a + 1, n):
                line = colors[b] - colors[a]
                t = np.clip((p - colors[a]) @ line / float(line @ line), 0, 1)
                off = np.linalg.norm(p - colors[a] - t[:, None] * line, axis=1)
                off = np.where(beside[a] & beside[b], off, np.inf)
                better = off < best - 1e-4
                best = np.where(better, off, best)
                first = np.where(better, a, first)
                second = np.where(better, b, second)
                mix = np.where(better, t, mix)
        cover[first, ys, xs] += 1 - mix
        cover[second, ys, xs] += mix
    return FlatArt(
        tuple(tuple(int(v) for v in c) for c in colors),
        cover,
        round(share, 4),
        bool(colors[0].min() >= 200),
        tuple(
            (tuple(map(int, centers[k])), tuple(map(int, centers[j])))
            for k, j in faded.items()
        ),
    )


def _drop_faded(names, centers, sizes, label):
    """Set aside a color that is only a thin line of another color, slightly faded.

    A line two pixels wide never reaches its full color, because the cloth beside it
    mixes in. A color that lies near another one on the way to the cloth, and that
    never fills a solid area, is that line. Every such reading is reported.
    """
    ground = np.asarray(centers[names[0]], dtype=float)
    faded = {}
    for k in names[1:]:
        for j in names[1:]:
            if j in faded or sizes[j] <= sizes[k]:
                continue
            way = centers[j] - ground
            t = float((centers[k] - ground) @ way / max(1.0, float(way @ way)))
            off = float(np.linalg.norm(centers[k] - ground - t * way))
            if not 0.7 <= t < 1 or off > 10:
                continue
            mask = label == k
            if opening(mask, 1.6).sum() < 0.1 * mask.sum():
                faded[k] = j
                break
    return [k for k in names if k not in faded], faded
