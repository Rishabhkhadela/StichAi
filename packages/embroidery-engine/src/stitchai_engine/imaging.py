"""Bounded raster measurements for object interpretation. NumPy and Pillow only.

Everything here works on continuous ink density, not on flattened palette labels.
Anti-aliased edges carry sub-pixel position. Snapping them to palette colors first
is what turned thin linework into thousands of one-pixel fragments.
"""

import math
from dataclasses import dataclass

import numpy as np
from PIL import Image
from shapely.geometry import Polygon
from shapely.ops import unary_union

MAX_PIXELS = 4_194_304


class ImagingLimit(ValueError):
    """The artwork exceeds an explicit interpretation budget."""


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
        for i, weight in enumerate(taps):
            total += weight * _along(wide, axis, i, n)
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


def distance(mask, limit=None):
    """Euclidean pixel distance to the nearest background center.

    `limit` caps the search radius. Values above it are clamped, never guessed.
    """
    mask = np.asarray(mask, dtype=bool)
    h, w = mask.shape
    cap = max(h, w) + 1 if limit is None else int(limit) + 1
    column = np.empty((h + 2, w + 2), dtype=np.float32)
    column[:] = 0
    inner = np.pad(mask, 1)
    run = np.zeros(w + 2, dtype=np.float32)
    for y in range(h + 2):
        run = np.where(inner[y], run + 1, 0)
        column[y] = run
    run = np.zeros(w + 2, dtype=np.float32)
    for y in range(h + 1, -1, -1):
        run = np.where(inner[y], run + 1, 0)
        column[y] = np.minimum(column[y], run)
    squared = np.minimum(column, cap) ** 2
    reach = int(min(cap, max(1.0, float(column.max()))))
    if reach > 24:
        return np.sqrt(_envelope(squared, cap))[1:-1, 1:-1]
    best = squared.copy()
    for d in range(1, reach + 1):
        cost = d * d
        # No farther column can improve on a value already this small.
        if d % 4 == 1 and cost >= best.max():
            break
        best[:, d:] = np.minimum(best[:, d:], squared[:, :-d] + cost)
        best[:, :-d] = np.minimum(best[:, :-d], squared[:, d:] + cost)
    return np.sqrt(best[1:-1, 1:-1])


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


def dilate(mask, radius):
    """Exact disc dilation from the distance transform of the complement."""
    if radius <= 0:
        return np.asarray(mask, dtype=bool).copy()
    pad = int(math.ceil(radius)) + 1
    outside = ~np.pad(np.asarray(mask, dtype=bool), pad)
    # The transform treats the frame as background. Padding keeps it out of reach.
    near = distance(np.pad(outside, pad, constant_values=True), limit=pad)
    near = near[pad:-pad, pad:-pad]
    grown = ~outside | ((near <= radius) & outside)
    return grown[pad:-pad, pad:-pad]


def erode(mask, radius):
    return distance(mask, limit=int(math.ceil(radius)) + 1) > radius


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
    follow = {}
    for y, x, c in zip(ys.tolist(), xs.tolist(), case[ys, xs].tolist()):
        if c in (5, 10):
            # Saddle. The cell mean decides whether the two inks are joined.
            joined = f[y : y + 2, x : x + 2].mean() > 0
            if c == 5:
                pairs = ((3, 2), (1, 0)) if joined else ((3, 0), (1, 2))
            else:
                pairs = ((0, 3), (2, 1)) if joined else ((0, 1), (2, 3))
        else:
            pairs = _SIDES[c]
        for a, b in pairs:
            follow[(y, x, a)] = (y, x, b)

    def key(y, x, side):
        # Shared lattice edge: horizontal edges (0), vertical edges (1).
        if side == 0:
            return 0, y, x
        if side == 2:
            return 0, y + 1, x
        if side == 3:
            return 1, y, x
        return 1, y, x + 1

    links = {}
    for (y, x, a), (_, _, b) in follow.items():
        links[key(y, x, a)] = key(y, x, b)

    def place(k):
        kind, y, x = k
        if kind == 0:
            a, b = f[y, x], f[y, x + 1]
            return x + a / (a - b) - 0.5, y - 0.5
        a, b = f[y, x], f[y + 1, x]
        return x - 0.5, y + a / (a - b) - 0.5

    rings = []
    while links:
        start = next(iter(links))
        ring = [start]
        node = links.pop(start)
        while node != start:
            ring.append(node)
            node = links.pop(node)
        if len(ring) >= 3:
            rings.append([place(k) for k in ring])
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
    field, *, max_inks=12, separation=11.0, minimum_share=0.006, floor=0.3
):
    """Deterministic thread list from hue peaks, with one optional neutral thread.

    Two threads of equal hue but different lightness are not separated here. Pass an
    explicit palette to the interpreter when a design needs that distinction.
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


def _purity(rgb):
    a = 1 - np.asarray(rgb, dtype=np.float32) / 255
    return float((a.max() - a.min()) / max(float(a.max()), 1e-6))


def ink_layers(absorbance, inks, *, softness=5.0, blend=2.0):
    """Split density between threads. Returns an array (inks, height, width).

    `blend` is how far, in pixels, the picture smears black into a color beside it.
    """
    hue, tint = _tint(absorbance)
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
    ink = (np.abs(rgb - centers[ground]).max(axis=2) > 24) & ~ignored
    total = int(ink.sum())
    if not total:
        return None
    kept = names[: max_colors + 1]
    share = float((ink & np.isin(label, kept[1:])).sum()) / total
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
    )
