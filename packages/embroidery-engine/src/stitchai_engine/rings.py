"""Rings around one center, read together instead of arc by arc.

Unrolled around the shared center, every ring is a straight band. The median along a
band ignores whatever crosses it, so one color and one radius follow for the complete
ring. A ring is continued only where the picture shows thread, never across bare cloth.

Work happens on source pixels. Nothing here depends on a particular design.
"""

import math
from dataclasses import dataclass

import numpy as np

from . import imaging

ANGLES = 720
STEP = 0.25
# Widest empty belt between two rings of one system, in source pixels.
EMPTY = 6.0


@dataclass(frozen=True)
class Band:
    """One ring. `line` is a single drawn line, otherwise a filled area."""

    slot: int
    inner: float
    outer: float
    line: bool
    present: np.ndarray

    @property
    def radius(self):
        return (self.inner + self.outer) / 2

    @property
    def closed(self):
        return bool(self.present.all())


@dataclass(frozen=True)
class Family:
    center: tuple[float, float]
    bands: tuple[Band, ...]
    # Real radius over even radius, per angle. Drawn circles are never quite round.
    stretch: np.ndarray
    # Black lines over the rings, by radius step and angle. Joins may hide below them.
    black: np.ndarray

    @property
    def reach(self):
        return max(b.outer for b in self.bands) * float(self.stretch.max())


def find_centers(strength, *, smallest=5, limit=6):
    """Points that many edges face from many sides, strongest first."""
    v = imaging.gaussian(strength, 0.8)
    gy, gx = np.gradient(v)
    size = np.hypot(gx, gy)
    ys, xs = np.nonzero(size > 0.05)
    if len(ys) < 60:
        return []
    h, w = v.shape
    ux, uy = gx[ys, xs] / size[ys, xs], gy[ys, xs] / size[ys, xs]
    side = (np.degrees(np.arctan2(uy, ux)) % 180 // 15).astype(int)
    votes = np.zeros((12, h, w), dtype=np.float32)
    for r in np.arange(smallest, 0.55 * max(h, w)):
        for way in (1, -1):
            x = np.round(xs + way * r * ux).astype(int)
            y = np.round(ys + way * r * uy).astype(int)
            ok = (x >= 0) & (y >= 0) & (x < w) & (y < h)
            # A short circle has few pixels. Weigh every radius alike.
            np.add.at(votes, (side[ok], y[ok], x[ok]), 1.0 / r)
    calm = np.stack([imaging.gaussian(p, 1.2) for p in votes])
    # A straight edge votes from one side only. A circle votes from all of them.
    even = np.sort(calm, axis=0)[2:6].mean(axis=0)
    out = []
    top = float(even.max())
    while len(out) < limit:
        y, x = np.unravel_index(int(even.argmax()), even.shape)
        if even[y, x] < 0.25 * top or even[y, x] <= 0:
            break
        out.append((float(x), float(y)))
        even[max(0, y - 6) : y + 7, max(0, x - 6) : x + 7] = 0
    return out


def unroll(values, center, reach, angles=ANGLES, stretch=1.0):
    """Samples (radius, angle, ...) of an image around `center`, in pixel centers."""
    r = np.arange(0, reach, STEP)[:, None] * stretch
    t = np.radians(np.arange(angles) * 360 / angles)[None]
    x, y = center[0] + r * np.cos(t), center[1] + r * np.sin(t)
    h, w = values.shape[:2]
    ok = (x >= 0) & (y >= 0) & (x <= w - 1) & (y <= h - 1)
    x, y = np.clip(x, 0, w - 1.001), np.clip(y, 0, h - 1.001)
    if values.ndim == 2:
        return imaging.bilinear(values, x, y), ok
    return (
        np.stack(
            [imaging.bilinear(values[..., k], x, y) for k in range(values.shape[2])],
            axis=-1,
        ),
        ok,
    )


def _sharpness(tone, center, reach, angles=120, step=0.5, *, long=False):
    """How strongly the median changes from ring to ring around `center`."""
    r = np.arange(0, reach, step)[:, None]
    t = np.radians(np.arange(angles) * 360 / angles)[None]
    x, y = center[0] + r * np.cos(t), center[1] + r * np.sin(t)
    h, w = tone.shape
    ok = (x >= 0) & (y >= 0) & (x <= w - 1) & (y <= h - 1)
    rows = imaging.bilinear(tone, np.clip(x, 0, w - 1.001), np.clip(y, 0, h - 1.001))
    middle = np.median(np.where(ok, rows, 0), axis=1)
    change = np.abs(np.diff(middle))
    # Outer rings are longer, so an error there costs more.
    return float((change * r[1:, 0]).sum() / reach if long else change.sum())


def refine(tone, center, reach, *, coarse=True):
    """Shift the center until the rings are straightest."""
    best = _sharpness(tone, center, reach, long=not coarse), center
    # Rings repeat, so a slightly wrong center can look good. Search all of them.
    for step, size in ((1.0, 5), (0.25, 3)) if coarse else ((0.25, 4),):
        home = best[1]
        for dy in range(-size, size + 1):
            for dx in range(-size, size + 1):
                spot = home[0] + dx * step, home[1] + dy * step
                value = _sharpness(tone, spot, reach, long=not coarse)
                if value > best[0] + 1e-6:
                    best = value, spot
    return best[1]


def read(absorbance, owner, black, hues, pixel_mm, *, line_mm=1.15):
    """Ring families of a colored picture.

    `owner` holds the thread slot of every source pixel, or -1 for bare cloth. `hues`
    maps each colored slot to its hue. Black is left to the line network.
    """
    absorbance = np.asarray(absorbance, dtype=np.float32)
    tone = absorbance.max(axis=2)
    families = []
    for spot in find_centers(tone):
        if any(math.dist(spot, f.center) < min(8, f.reach / 2) for f in families):
            continue
        family = _family(absorbance, tone, owner, black, hues, spot, line_mm / pixel_mm)
        if family and not any(math.dist(family.center, f.center) < 4 for f in families):
            families.append(family)
    return families


def _family(absorbance, tone, owner, black, hues, spot, line):
    h, w = tone.shape
    room = min(max(h, w) * 0.6, 160)
    best = None
    # Other drawings around a small ring system pull its center away when they are
    # looked at too. Keep the center whose own rings show the most structure.
    for reach in (0, 15, 30, 45):
        center = refine(tone, spot, reach) if reach else spot
        rows, ok = unroll(absorbance, center, room, 180)
        slots = _slots(owner, center, room, 180)
        middle, stop = _profile(rows, ok & (slots != black), slots == black)
        value = float(np.abs(np.diff(middle[:stop].max(axis=1))).sum())
        if best is None or value > best[0] + 1e-6:
            best = value, center, slots, middle, stop
    _, center, slots, middle, stop = best
    if stop * STEP < 6:
        return None
    center = refine(tone, center, stop * STEP, coarse=False)
    stretch = _roundness(absorbance, owner, black, center, stop * STEP, room)
    rows, ok = unroll(absorbance, center, room, stretch=stretch)
    slots = _slots(owner, center, room, stretch=stretch)
    slots = _tinted(rows, slots, black, hues)
    middle, stop = _profile(rows, ok & (slots != black), slots == black)
    bands = _bands(middle[:stop], hues, line)
    out = []
    for slot, a, b, thin in bands:
        present = _present(slots, slot, a, b, black, hues)
        if present.mean() >= 0.3:
            out.append(Band(slot, a * STEP, b * STEP, thin, present))
    changes = sum(p.slot != q.slot or p.line or q.line for p, q in zip(out, out[1:]))
    if len(out) < 3 or changes < 2:
        return None
    # A grid or a bundle of curves also repeats, but only from some sides.
    full = [b for b in out if b.present.mean() >= 0.7]
    if len(full) < 3 or len(full) < 0.6 * len(out):
        return None
    if black >= 0:
        slots = np.where(_shadowed(rows, middle, slots == black, line), black, slots)
    return Family(center, tuple(out), stretch, slots == black)


def _shadowed(rows, middle, dark, line):
    """Where a black line crosses a bright ring and looks like a darker shade of it."""
    tint = imaging._tint(rows)[1]
    usual = imaging._tint(middle[None])[1][0]
    # Blur mixes a ring with its neighbors, so compare with the darkest one nearby.
    k = int(1.25 / STEP)
    pad = np.pad(middle, ((k, k), (0, 0)), mode="edge")
    high = np.stack([pad[i : i + len(middle)] for i in range(2 * k + 1)]).max(axis=0)
    more = rows - high[:, None]
    out = tint < 0.72 * usual[:, None]
    out &= (more.mean(axis=2) > 0.12) & (more.min(axis=2) > -0.12)
    out &= middle.max(axis=1)[:, None] > 0.3
    # A crossing line is narrow. A wide dark stretch is the ring itself.
    for i in np.flatnonzero(out.any(axis=1)):
        limit = 2.4 * line / max(i * STEP, 1.0) * ANGLES / (2 * math.pi)
        for p, q in _circular(out[i] | dark[i]):
            if q - p > max(limit, 6):
                out[i][np.arange(p, q) % ANGLES] = False
    # Lines that reach the center meet there. Blur hides their last few pixels.
    k = int(4.5 / STEP)
    if middle[k].max() > 0.3 and (middle[k : 2 * k].max(axis=1) > 0.3).all():
        spoke = (out | dark)[k : 2 * k].mean(axis=0) > 0.6
        out[:k] = spoke
        dark[:k] = False
    return out


def _tinted(rows, slots, black, hues):
    """A dark ring with a clear hue is a colored thread, not a black line.

    Beside a bright area a thin dark ring looks nearly black in single pixels. All of
    its pixels together still show the hue.
    """
    dark = slots == black
    keys = list(hues)
    out = slots.copy()
    for i in np.flatnonzero(dark.mean(axis=1) >= 0.5):
        middle = np.median(rows[i][dark[i]], axis=0)
        hue, tint = imaging._tint(middle[None])
        if tint[0] < 1.6 * imaging.NEUTRAL:
            continue
        off = [abs((hues[k] - float(hue[0]) + 180) % 360 - 180) for k in keys]
        near = np.abs(rows[i] - middle).max(axis=1) < 0.2
        out[i][dark[i] & near] = keys[int(np.argmin(off))]
    return out


def _roundness(absorbance, owner, black, center, reach, room):
    """Smooth radial stretch that makes the rings of one center straight bands."""
    n = 72
    turn = np.arange(ANGLES) * 2 * np.pi / ANGLES
    terms = [np.ones(ANGLES)]
    for k in (1, 2, 3):
        terms += [np.cos(k * turn), np.sin(k * turn)]
    terms = np.stack(terms, axis=1)
    stretch = np.ones(ANGLES)
    tries = np.linspace(-0.06, 0.06, 25)
    for _ in range(4):
        size = min(room, reach * 1.12 + 2)
        rows, ok = unroll(absorbance, center, size, stretch=stretch)
        seen = ok & (_slots(owner, center, size, stretch=stretch) != black)
        w = seen.reshape(len(rows), n, -1)
        part = rows.reshape(len(rows), n, -1, 3)
        weight = w.sum(axis=2)
        mean = (part * w[..., None]).sum(axis=2) / np.maximum(weight, 1)[..., None]
        known = weight >= 3
        middle = np.stack(
            [
                np.median(m[k], axis=0) if k.sum() >= 0.3 * n else np.full(3, np.nan)
                for m, k in zip(mean, known)
            ]
        )
        r = np.arange(len(rows), dtype=float)
        use = ~np.isnan(middle[:, 0]) & (r * STEP >= 4)
        if use.sum() < 12:
            return stretch
        errors = np.full((n, len(tries)), np.inf)
        for a in range(n):
            for b, e in enumerate(tries):
                at = np.minimum(r[use] * (1 + e), len(rows) - 1.001)
                i = at.astype(int)
                f = (at - i)[:, None]
                good = known[i, a] & known[i + 1, a]
                if good.sum() < 0.5 * use.sum():
                    continue
                look = mean[i, a] * (1 - f) + mean[i + 1, a] * f
                miss = np.abs(look - middle[use]).max(axis=1)
                errors[a, b] = np.minimum(miss[good], 0.3).mean()
        best = errors.min(axis=1)
        fine = np.isfinite(best) & (best < 0.12)
        if fine.sum() < 0.4 * n:
            return stretch
        # Flat minima say little. Weigh a sector by how sharp its answer is.
        gain = np.median(np.where(np.isfinite(errors), errors, 1), axis=1) - best
        at = (np.arange(n) * ANGLES // n) + ANGLES // n // 2
        weigh = np.sqrt(np.maximum(gain, 0) * fine)
        shift = tries[errors.argmin(axis=1)]
        base = np.vstack([terms[at] * weigh[:, None], 0.02 * np.eye(terms.shape[1])])
        fit = np.linalg.lstsq(
            base, np.r_[shift * weigh, np.zeros(terms.shape[1])], rcond=None
        )[0]
        step = np.clip(terms @ fit, -0.06, 0.06)
        stretch = np.clip(stretch * (1 + step), 0.92, 1.08)
        if np.abs(step).max() < 0.003:
            break
    return stretch


def _profile(rows, seen, covered=None):
    """Median color per radius, and the radius where the rings end."""
    middle = np.zeros((len(rows), 3), dtype=np.float32)
    share = np.full(len(rows), np.nan)
    count = seen.sum(axis=1)
    for i in np.flatnonzero(count >= 0.3 * rows.shape[1]):
        middle[i] = np.median(rows[i][seen[i]], axis=0)
        near = np.abs(rows[i] - middle[i]).max(axis=1) < 0.16
        share[i] = (near & seen[i]).sum() / count[i]
    # Black over the center, or a black ring, hides other rings. It ends nothing.
    if covered is not None:
        share[np.isnan(share) & (covered.mean(axis=1) >= 0.6)] = 1
    known = np.flatnonzero(~np.isnan(share))
    if not len(known):
        return middle, 0
    share[: known[0]] = 1
    share = np.nan_to_num(share, nan=0)
    calm = np.convolve(share, np.ones(9) / 9, mode="same")
    low = np.flatnonzero(calm[known[0] + 4 :] < 0.5)
    stop = known[0] + 4 + int(low[0]) if len(low) else len(rows)
    # Rings of one drawing follow each other. Past a wide empty belt is another one.
    drawn = np.flatnonzero(middle[:stop].max(axis=1) > 0.16)
    if not len(drawn):
        return middle, 0
    wide = np.flatnonzero(np.diff(drawn) > EMPTY / STEP)
    # A small hub inside a bare center comes before the first ring.
    wide = wide[drawn[wide] >= 6 / STEP]
    last = drawn[wide[0]] if len(wide) else drawn[-1]
    return middle, min(stop, int(last) + 2)


def _slots(owner, center, room, angles=ANGLES, stretch=1.0):
    r = np.arange(0, room, STEP)[:, None] * stretch
    t = np.radians(np.arange(angles) * 360 / angles)[None]
    x = np.round(center[0] + r * np.cos(t)).astype(int)
    y = np.round(center[1] + r * np.sin(t)).astype(int)
    h, w = owner.shape
    ok = (x >= 0) & (y >= 0) & (x < w) & (y < h)
    return np.where(ok, owner[np.clip(y, 0, h - 1), np.clip(x, 0, w - 1)], -1)


def _bands(middle, hues, line):
    """Split a radial color profile into rings. Bounds are radius steps."""
    depth = middle.max(axis=1)
    hue, tint = imaging._tint(middle[None])
    hue, tint = hue[0], tint[0]
    keys = list(hues)
    off = np.abs((np.array([hues[k] for k in keys]) - hue[:, None] + 180) % 360 - 180)
    slot = np.where(
        (depth > 0.16) & (tint > imaging.NEUTRAL),
        np.array(keys)[off.argmin(axis=1)],
        -1,
    )
    # A dip between two rings is pale cloth, even when blur leaves some color in it.
    peaks, dips = _extremes(depth, 0.035)
    cut = np.zeros(len(depth), dtype=bool)
    cut[dips] = True
    runs, start = [], 0
    for i in range(1, len(depth) + 1):
        if i == len(depth) or slot[i] != slot[start] or cut[i]:
            if slot[start] >= 0:
                runs.append([int(slot[start]), start, i])
            start = i
    runs = _absorb(runs, hues)
    out = []
    for s, a, b in runs:
        size = (b - a) * STEP
        open_ = _gap(cut, slot, a, b)
        if open_ and size <= 2.4 * line:
            inside = [p for p in peaks if a <= p < b]
            top = (
                max(inside, key=lambda p: depth[p])
                if inside
                else a + int(depth[a:b].argmax())
            )
            # The picture itself blurs a line by about a pixel.
            wide = _width(depth, top, a, b)
            wide = math.sqrt(max(wide**2 - (1.2 / STEP) ** 2, (1 / STEP) ** 2))
            if wide * STEP <= 1.1 * line:
                # A side that touches another color keeps touching it.
                left = top + 0.5 - wide / 2 if _bare(cut, slot, a) else a
                right = top + 0.5 + wide / 2 if _bare(cut, slot, b) else b
                out.append((s, float(left), float(right), True))
                continue
        if size >= 1.0:
            out.append((s, float(a), float(b), size <= 0.8 * line))
    for k in range(1, len(out) - 1):
        s, a, b, _ = out[k]
        # A narrow ring inside one color is a line drawn on that color.
        if out[k - 1][0] == out[k + 1][0] != s and (b - a) * STEP <= 1.1 * line:
            out[k] = s, a, b, True
    return _whole(out, depth)


def _whole(bands, depth):
    """One area where a line of another color, or only a shade, seems to divide it."""
    out = []
    for band in bands:
        s, a, b, thin = band
        if not thin:
            for k in range(len(out) - 1, max(-1, len(out) - 3), -1):
                last = out[k]
                between = out[k + 1 :]
                if last[0] == s and not last[3] and all(v[3] for v in between):
                    way = depth[int(last[2]) - 1 : int(a) + 1]
                    if len(way) and way.min() > 0.75 * depth[int(a) : int(b)].max():
                        out[k] = (s, last[1], b, False)
                        break
            else:
                out.append(band)
        else:
            out.append(band)
    return out


def _bare(cut, slot, i):
    """True when pale cloth lies at step `i` of a radial profile."""
    if i <= 0 or i >= len(slot):
        return True
    near = slice(max(0, i - 3), i + 4)
    return bool(cut[near].any() or (slot[near] < 0).any())


def _gap(cut, slot, a, b):
    """True when cloth shows on both sides of a run, or on one side of a thin one."""
    left, right = _bare(cut, slot, a), _bare(cut, slot, b)
    return (left and right) or ((left or right) and b - a <= 2.4 / STEP)


def _absorb(runs, hues):
    """A very thin color between two others is only their blend."""
    k = 0
    while k < len(runs):
        s, a, b = runs[k]
        left = runs[k - 1] if k and runs[k - 1][2] == a else None
        right = runs[k + 1] if k + 1 < len(runs) and runs[k + 1][1] == b else None
        thin = (b - a) * STEP < 1.3
        if thin and left and right and left[0] != right[0]:
            half = (a + b) // 2
            left[2] = right[1] = half
            del runs[k]
            k = max(0, k - 1)
            continue
        if (b - a) * STEP < 0.8 and (left or right):
            other = left or right
            if other is left:
                left[2] = b
            else:
                right[1] = a
            del runs[k]
            k = max(0, k - 1)
            continue
        k += 1
    return runs


def _extremes(v, height):
    """Peaks and dips that stand out by at least `height` from their neighbors."""
    peaks, dips = [], []
    rising, top, low = True, 0, 0
    for i in range(len(v)):
        if rising:
            if v[i] > v[top]:
                top = i
            elif v[top] - v[i] > height:
                peaks.append(top)
                rising, low = False, i
        else:
            if v[i] < v[low]:
                low = i
            elif v[i] - v[low] > height:
                dips.append(low)
                rising, top = True, i
    return peaks, dips


def _width(depth, top, a, b):
    """Width at half height above the paler side, in steps."""
    base = min(depth[max(0, a - 1)], depth[min(len(depth) - 1, b)])
    half = (depth[top] + base) / 2
    i, j = top, top
    while i > a and depth[i - 1] >= half:
        i -= 1
    while j < b - 1 and depth[j + 1] >= half:
        j += 1
    return float(j - i + 1)


def _present(slots, slot, a, b, black, hues):
    """Angles where this ring is drawn, or passes something drawn on it."""
    mid = int((a + b) / 2)
    rows = slots[max(0, mid - 1) : mid + 2]
    own = (rows == slot).any(axis=0)
    # Close hues waver on a thin line, so a neighbor in hue counts as well.
    for k, hue in hues.items():
        if abs((hue - hues[slot] + 180) % 360 - 180) < 40:
            own |= (rows == k).any(axis=0)
    drawn = (rows >= 0).any(axis=0)
    cover = drawn & ~own
    radius = max(1.0, mid * STEP)
    per_px = ANGLES / (2 * math.pi * radius)
    # Another drawing may cross for a while. It must have the ring on both sides.
    out = own.copy()
    for p, q in _circular(~own):
        run = np.arange(p, q) % ANGLES
        if (q - p) * 360 / ANGLES <= 75 and cover[run].mean() >= 0.6:
            out[run] = True
    for p, q in _circular(~out):
        if (q - p) / per_px <= 2.0:
            out[np.arange(p, q) % ANGLES] = True
    for p, q in _circular(out):
        if (q - p) / per_px < 6 and q - p < ANGLES:
            out[np.arange(p, q) % ANGLES] = False
    return out


def _circular(flags):
    """Runs of True on a circle as (start, stop), where stop may pass the end."""
    n = len(flags)
    if flags.all():
        return [(0, n)]
    if not flags.any():
        return []
    first = int(np.flatnonzero(~flags)[0])
    turned = np.roll(flags, -first)
    edge = np.diff(np.concatenate([[0], turned.astype(np.int8), [0]]))
    return [
        (int(p) + first, int(q) + first)
        for p, q in zip(np.flatnonzero(edge == 1), np.flatnonzero(edge == -1))
    ]


def spokes(family, inner, outer):
    """Angles where black covers the way between two radii, best first."""
    a, b = int(inner / STEP), int(math.ceil(outer / STEP)) + 1
    full = family.black[a:b].mean(axis=0) >= 0.93
    out = []
    for p, q in _circular(full):
        if q - p >= ANGLES:
            continue
        wide = (q - p) * 2 * math.pi * outer / ANGLES
        if wide >= 1.5:
            out.append((-wide, ((p + q - 1) // 2) % ANGLES))
    return [k for _, k in sorted(out)]


def clear(owner, families, black, hues, up, line):
    """Take the pixels of the rings out of an enlarged owner map.

    Anything else that is drawn there stays, such as a shape that covers a ring.
    """
    out = owner.copy()
    h, w = owner.shape
    names = np.array(sorted(hues))
    tones = np.array([hues[k] for k in names])
    size = max(int(names.max()), int(owner.max()), black) + 1
    near = np.zeros((size, size), dtype=bool)
    for k, a in zip(names, tones):
        near[k, names] = np.abs((tones - a + 180) % 360 - 180) <= 45
    for f in families:
        x, y = (f.center[0] + 0.5) * up, (f.center[1] + 0.5) * up
        far = (f.reach + 2) * up
        x0, x1 = max(0, int(x - far)), min(w, int(x + far) + 1)
        y0, y1 = max(0, int(y - far)), min(h, int(y + far) + 1)
        yy, xx = np.mgrid[y0:y1, x0:x1] + 0.5
        r = np.hypot(xx - x, yy - y) / up
        t = np.round(np.degrees(np.arctan2(yy - y, xx - x)) * ANGLES / 360).astype(int)
        r = r / f.stretch[t % ANGLES]
        part = out[y0:y1, x0:x1]
        ink = (part >= 0) & (part != black)
        gone = np.zeros(part.shape, dtype=bool)
        for b in f.bands:
            here = (r > b.inner - 1.5) & (r < b.outer + 1.5) & b.present[t % ANGLES]
            gone |= here & ink & near[b.slot][np.maximum(part, 0)]
        part[gone] = -1
        if black >= 0:
            # Black lines on the rings count. A dark colored ring or center does not.
            i = np.minimum((r / STEP).astype(int), len(f.black) - 1)
            dark = f.black[i, t % ANGLES]
            within = r < max(b.outer for b in f.bands) + 1
            part[within & dark & (part < 0)] = black
            for b in f.bands:
                here = (r > b.inner - 1) & (r < b.outer + 1) & b.present[t % ANGLES]
                part[here & ~dark & (part == black)] = -1
        # Blends at the edge of a ring leave crumbs behind.
        rest = (part >= 0) & (part != black)
        labels, counts = imaging.components(rest)
        edge = np.bincount(
            labels.ravel(), imaging.dilate(gone, 1.5).ravel(), len(counts)
        )
        crumb = (counts < 3 * line**2) & (edge > 0)
        crumb[0] = False
        part[crumb[labels]] = -1
    return out


def arcs(band, extra=()):
    """Runs of one ring as (first, last) angle steps, split at the `extra` angles.

    A complete ring without extra angles is one run over the whole circle.
    """
    if band.closed:
        cuts = sorted({int(k) % ANGLES for k in extra})
        if not cuts:
            return [(0, ANGLES)]
        return [(a, b) for a, b in zip(cuts, [*cuts[1:], cuts[0] + ANGLES])]
    out = []
    for a, b in _circular(band.present):
        inner = sorted(k for e in extra for k in (e, e + ANGLES) if a < k < b - 1)
        stops = [a, *inner, b - 1]
        out += list(zip(stops, stops[1:]))
    return out
