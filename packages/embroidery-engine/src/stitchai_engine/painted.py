"""Paintings, scans and photographs as a few solid thread colors.

`imaging.flat_art` needs exact colors and `imaging.separate_inks` needs one hue per
thread on pale cloth. Artwork on tinted or dark ground, with shades or with cloth
texture, fits neither. This reader finds the ground at the picture's edge, evens out its
light, and reduces the rest to colors that lie clearly apart. It returns the same record
as `flat_art`, so everything after it is shared.

Only NumPy and Pillow. Deterministic. The comparison with the picture later reads the
original pixels, so whatever is simplified here is measured there.
"""

import math
from dataclasses import dataclass

import numpy as np

from . import imaging
from .source_audit import (
    _commonest,
    _lab,
    _other_thread,
    _own_hue,
    _paper,
    _tone,
    surroundings,
    thin_edge,
)

# CIE76 distance below which two areas get one thread.
APART = 17.0
# Least difference from the ground, in one RGB channel, that the comparison looks at.
VISIBLE = 45.0
# Smaller distances than this are paper grain, thread shine or JPEG noise.
CALM = 9.0
# With less of its tone at the border of the picture, the ground is a guess.
SURE = 0.7


@dataclass(frozen=True)
class Reading:
    art: imaging.FlatArt
    notes: tuple
    metrics: dict
    # Separate areas of one color that are large enough to sew.
    # Pixels of every separate shape that is large enough to sew, in falling order.
    shapes: np.ndarray


def ground_color(rgb, ignored=None, named=None):
    """Tone of the bare ground in Lab, and the share of the border that shows it.

    The comparison with the picture uses the same tone, so both call the same area bare.
    """
    base = _lab(np.asarray(_tone(rgb, named), dtype=np.float32)[None])[0]
    h, w = rgb.shape[:2]
    d = max(2, min(h, w) // 60)
    rim = np.zeros((h, w), dtype=bool)
    rim[:d] = rim[-d:] = rim[:, :d] = rim[:, -d:] = True
    if ignored is not None and not ignored[rim].all():
        rim &= ~ignored
    near = np.linalg.norm(_lab(rgb[rim]) - base, axis=1) < 16
    return base.astype(np.float32), float(near.mean())


def _peaks(points, apart, limit, floor=0.0):
    """Greedy density peaks in Lab. Returns (centers, share of the points)."""
    cell = 4.0
    key = np.floor(points / cell).astype(np.int64)
    low = key.min(axis=0)
    key -= low
    span = key.max(axis=0) + 1
    flat = (key[:, 0] * span[1] + key[:, 1]) * span[2] + key[:, 2]
    cube = np.bincount(flat, minlength=int(np.prod(span))).reshape(span)
    # Points inside a ball of about 8 units, so that a color with many shades counts
    # as much as an even one.
    soft = cube.astype(np.float32)
    for _ in range(2):
        for axis in range(3):
            wide = np.pad(soft, [(1, 1) if k == axis else (0, 0) for k in range(3)])
            n = soft.shape[axis]
            soft = sum(imaging._along(wide, axis, k, n) for k in range(3))
    soft /= 6.0
    seats = np.argwhere(soft > 0)
    mass = soft[tuple(seats.T)]
    order = np.lexsort((*seats.T, -mass))
    seats = (seats[order] + low + 0.5) * cell
    mass = mass[order]
    chosen = []
    open_ = np.ones(len(seats), dtype=bool)
    while open_.any() and len(chosen) < limit:
        i = int(np.argmax(open_))
        if mass[i] < floor * len(points) and chosen:
            break
        chosen.append(seats[i])
        open_ &= np.linalg.norm(seats - seats[i], axis=1) >= apart
    centers = np.array(chosen)
    # Settle each center on the middle of the points near it.
    for _ in range(3):
        owner = _nearest(points, centers)
        for k in range(len(centers)):
            mine = points[owner == k]
            mine = mine[np.linalg.norm(mine - centers[k], axis=1) < 0.7 * apart]
            if len(mine):
                centers[k] = np.median(mine, axis=0)
    owner = _nearest(points, centers)
    return centers, np.bincount(owner, minlength=len(centers)) / len(points)


def _nearest(points, centers):
    out = np.empty(len(points), dtype=np.int64)
    for part in range(0, len(points), 65536):
        p = points[part : part + 65536]
        gap = ((p[:, None] - centers[None]) ** 2).sum(axis=2)
        out[part : part + 65536] = gap.argmin(axis=1)
    return out


def _smooth(lab, radius, reach, rounds):
    """Edge-preserving mean. A pixel only listens to neighbors of nearly its color."""
    out = lab.astype(np.float32)
    h, w = out.shape[:2]
    steps = [
        (j, i)
        for j in range(-radius, radius + 1)
        for i in range(-radius, radius + 1)
        if j * j + i * i <= radius * radius + 1
    ]
    for _ in range(rounds):
        wide = np.pad(out, ((radius, radius), (radius, radius), (0, 0)), mode="edge")
        total, weight = np.zeros_like(out), np.zeros((h, w), dtype=np.float32)
        for j, i in steps:
            near = wide[radius + j : radius + j + h, radius + i : radius + i + w]
            gap = ((near - out) ** 2).sum(axis=2)
            take = np.exp(-gap / (2 * reach * reach))
            total += near * take[..., None]
            weight += take
        out = total / weight[..., None]
    return out


def _even_light(lab, base, ignored):
    """Remove the slow drift of light over the ground. Returns (lab, largest drift).

    The drift is one smooth surface over the whole picture. It cannot follow a single
    area, so a white field on pale green paper stays white.
    """
    h, w = lab.shape[:2]
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    x, y = 2 * x / max(1, w - 1) - 1, 2 * y / max(1, h - 1) - 1
    terms = np.stack([np.ones_like(x), x, y, x * x, x * y, y * y], axis=-1)
    fit = np.zeros((6, 3), dtype=np.float32)
    reach = 16.0
    for _ in range(4):
        off = lab - base - terms @ fit
        like = (np.linalg.norm(off, axis=2) < reach) & ~ignored
        if like.sum() < 0.15 * h * w:
            return lab, 0.0
        some = np.flatnonzero(like)[:: max(1, int(like.sum()) // 40000)]
        t = terms.reshape(-1, 6)[some].astype(np.float64)
        v = (lab - base).reshape(-1, 3)[some].astype(np.float64)
        # A little damping keeps corners without ground from running away.
        left = t.T @ t + 0.01 * len(some) * np.diag([0, 1, 1, 1, 1, 1])
        fit = np.linalg.solve(left, t.T @ v).astype(np.float32)
        reach = 11.0
    drift = terms @ fit
    size = float(np.linalg.norm(drift, axis=2).max())
    return (lab - drift, size) if size < 30 else (lab, 0.0)


def _rgb(lab):
    """Inverse of `_lab`, clipped to the visible range."""
    fy = (lab[..., 0] + 16) / 116
    f = np.stack([fy + lab[..., 1] / 500, fy, fy - lab[..., 2] / 200], axis=-1)
    t = np.where(f > 6 / 29, f**3, (f - 16 / 116) * 3 * (6 / 29) ** 2)
    xyz = t * np.array([0.95047, 1.0, 1.08883])
    m = np.array(
        [
            [3.2404542, -1.5371385, -0.4985314],
            [-0.9692660, 1.8760108, 0.0415560],
            [0.0556434, -0.2040259, 1.0572252],
        ]
    )
    v = np.clip(xyz @ m.T, 0, 1)
    v = np.where(v > 0.0031308, 1.055 * v ** (1 / 2.4) - 0.055, 12.92 * v)
    return (255 * v).astype(np.float32)


def _mixture(color, others, limit=9.0):
    """True when a color is only a blend of two others."""
    n = len(others)
    for a in range(n):
        for b in range(a + 1, n):
            line = others[b] - others[a]
            size = float(line @ line)
            if size < 1:
                continue
            t = float((color - others[a]) @ line / size)
            if 0.12 < t < 0.88:
                if np.linalg.norm(color - others[a] - t * line) < limit:
                    return True
    return False


def _label(lab, centers, rounds=4, pull=1.0):
    """Nearest color for every pixel, where neighbors have a say in close calls."""
    h, w = lab.shape[:2]
    cost = np.stack(
        [((lab - c) ** 2).sum(axis=2) / (2 * CALM * CALM) for c in centers]
    ).astype(np.float32)
    owner = cost.argmin(axis=0)
    for _ in range(rounds):
        vote = np.stack(
            [
                imaging.gaussian((owner == k).astype(np.float32), 1.0)
                for k in range(len(centers))
            ]
        )
        fresh = (cost - 4 * pull * vote).argmin(axis=0)
        if (fresh == owner).all():
            break
        owner = fresh
    return owner


def _absorb(owner, smallest, inner):
    """Give specks to the color around them. Returns (owner, specks, pixels).

    A speck on the ground stays from `smallest` pixels on, so that it can be reported as
    a mark. Inside thread it needs `inner` pixels, because a hole for a mark that cannot
    be sewn would only weaken the thread around it.
    """
    n = int(owner.max()) + 1
    count = area = 0
    for turn in range(4):
        small = np.zeros(owner.shape, dtype=bool)
        for k in range(n):
            mine = owner == k
            if not mine.any():
                continue
            labels, sizes = imaging.components(mine, limit=400000)
            tiny = sizes < smallest
            if turn:
                # What a speck touches is only clear once the crumbs are gone.
                beside = np.bincount(labels.ravel(), _touch(owner == 0).ravel())
                rim = np.bincount(labels.ravel(), _touch(~mine).ravel())
                enclosed = beside <= 0.5 * np.maximum(rim, 1)
                tiny |= (sizes < inner) & (enclosed | (k == 0))
            tiny[0] = False
            small |= tiny[labels]
        if not small.any():
            if turn:
                break
            continue
        labels, sizes = imaging.components(small, limit=400000)
        count, area = count + len(sizes) - 1, area + int(small.sum())
        vote = np.stack(
            [
                imaging.gaussian(((owner == k) & ~small).astype(np.float32), 1.5)
                for k in range(n)
            ]
        )
        # The whole speck goes to one color, so that no new crumbs appear.
        total = np.stack([np.bincount(labels.ravel(), v.ravel()) for v in vote])
        best = np.where(total.max(axis=0) > 0, total.argmax(axis=0), 0)
        owner = np.where(small, best[labels], owner)
    return owner, count, area


def _touch(mask):
    """Pixels beside the mask."""
    wide = np.pad(mask, 1)
    near = wide[:-2, 1:-1] | wide[2:, 1:-1] | wide[1:-1, :-2] | wide[1:-1, 2:]
    return near.astype(np.float32)


def wanted(image, flat, exclude=()):
    """True when this picture needs solid colors, from its ground and its flat colors.

    White or nearly white ground keeps the older readings: exact flat colors, or the hue
    of thread and print, which needs pale cloth behind it. On tinted or dark ground only
    truly flat colors are taken as they are. Colors that are shades of each other show
    that a painting was mistaken for flat artwork.
    """
    rgb = np.asarray(image.convert("RGB")).astype(np.float32)
    ignored = np.zeros(rgb.shape[:2], dtype=bool)
    for x, y, bw, bh in exclude:
        ignored[y : y + bh, x : x + bw] = True
    if ignored.all():
        return False
    if thin_edge(rgb)[1]:
        # The other readings would take the thin edge for the cloth.
        return True
    light, a, b = ground_color(rgb, ignored)[0]
    if light >= 90 and np.hypot(a, b) <= 8:
        return False
    if flat is None:
        return True
    tones = _lab(np.array(flat.palette, dtype=np.float32))
    gaps = np.linalg.norm(tones[:, None] - tones[None], axis=2)
    return bool(gaps[~np.eye(len(tones), dtype=bool)].min() < 10)


def read(
    image,
    *,
    exclude=(),
    max_colors=12,
    smallest_px=6.0,
    inner_px=None,
    pale=False,
    ground=None,
    around=None,
):
    """Reduce a picture to flat colors. Returns a `Reading`, or None without artwork.

    `ground` names the color that is bare cloth, and `around` the color of what lies
    around the artwork in a photo. Both are found in the picture when they are None.
    """
    rgb = np.asarray(image.convert("RGB")).astype(np.float32)
    h, w = rgb.shape[:2]
    ignored = np.zeros((h, w), dtype=bool)
    for x, y, bw, bh in exclude:
        ignored[y : y + bh, x : x + bw] = True
    beside = surroundings(rgb, around)
    if beside:
        ignored |= beside[1]
    lab = _lab(rgb).astype(np.float32)
    base, rim = ground_color(rgb, ignored, ground)
    lab, drift = _even_light(lab, base, ignored)
    # How rough the calm parts are decides how far smoothing has to reach.
    fine = np.linalg.norm(lab - imaging.gaussian(lab, 1.2), axis=2)
    grain = float(np.median(fine[~ignored]))
    rounds = 1 if grain < 1.0 else 2 if grain < 5 else 3
    calm = _smooth(lab, 2, CALM + min(6.0, grain), rounds)
    centers = _palette(calm, base, ignored, max_colors)
    owner = _label(calm, centers)
    owner[ignored] = 0
    flat = _rgb(lab) if drift else rgb
    tones = _tones(flat, owner, range(len(centers)), centers)
    paper = _paper(rgb, ground)
    seen = _visible(rgb, ignored, paper)
    owner = _faint(flat, owner, tones, seen | _continued(rgb, seen, ignored, paper))
    before = owner
    owner = _fringe(flat, owner, tones)
    owner = _no_blends(flat, owner, before, tones, seen)
    owner, weak = _too_pale(flat, owner, seen) if not pale else (owner, [])
    owner = _borders(
        flat, owner, _tones(flat, owner, range(len(centers)), centers), smallest_px
    )
    owner, specks, pixels = _absorb(owner, smallest_px, inner_px or smallest_px)
    owner = _matched(
        rgb, owner, _tones(flat, owner, range(len(centers)), centers), seen
    )
    used = [0] + [k for k in range(1, len(centers)) if (owner == k).any()]
    slot = np.zeros(len(centers), dtype=np.int64)
    slot[used] = np.arange(len(used))
    owner, colors = slot[owner], _tones(flat, owner, used, centers)
    owner = _corners(flat, owner, colors, ignored)
    cover = _coverage(flat, owner, colors, ignored)
    drawn = owner > 0
    if not drawn.any():
        return None
    gap = np.linalg.norm(lab - _lab(colors)[owner], axis=2)
    shapes = []
    for k in range(1, len(colors)):
        sizes = imaging.components(owner == k, limit=400000)[1]
        shapes.append(sizes[1:][sizes[1:] >= (inner_px or smallest_px)])
    inside = _pale_inside(rgb, base, seen | drawn, ignored)
    pale = sum(n for _, n in inside) / max(1, int((~ignored).sum()))
    metrics = dict(
        shapes=sum(map(len, shapes)),
        ground_rgb=[int(round(float(v))) for v in colors[0]],
        ground_share_of_border=round(rim, 3),
        light_drift=round(drift, 1),
        grain=round(grain, 2),
        colors=len(colors) - 1,
        # Color and pixels of areas that hardly differ from the ground. Not sewn.
        left_as_ground=[dict(rgb=c, pixels=n) for c, n in weak],
        # Parts between drawn shapes that are paler still. They are named, not sewn.
        pale_inside=[dict(rgb=c, pixels=n) for c, n in inside],
        pale_inside_share=round(pale, 4),
        specks_joined=specks,
        specks_joined_px=pixels,
        # Mean distance between picture and thread color. Large means many shades.
        simplified=round(float(gap[drawn].mean()), 1),
    )
    spools = _spools(rgb, owner, colors, seen)
    art = imaging.FlatArt(
        tuple(tuple(int(round(float(v))) for v in c) for c in spools),
        cover,
        round(float((gap[drawn] < 15).mean()), 4),
        bool(colors[0].min() >= 200),
    )
    notes = [f"shades were reduced to {len(colors) - 1} thread colors"]
    if beside:
        tone = [int(round(float(v))) for v in beside[0]]
        metrics["around_rgb"] = tone
        notes.append(
            f"the color rgb {tone} at the edge of the picture was read as the"
            " surroundings of the artwork and is not sewn"
        )
    elif ground is None and thin_edge(rgb)[1]:
        notes.append(
            "the line around the picture was read as a drawn frame and is sewn. If it is"
            " only the edge of a photo, crop the picture"
        )
    if ground is None and rim < SURE:
        other = _second_ground(rgb, lab, base, ignored)
        if other:
            metrics["ground_could_be"] = other
            notes.append(
                f"the cloth color is uncertain: rgb {metrics['ground_rgb']} was read as"
                f" cloth, and rgb {other} is common too. Name the cloth color if this"
                " is wrong"
            )
    if weak:
        listed = ", ".join(str(c) for c, _ in sorted(weak, key=lambda v: -v[1])[:3])
        notes.append(
            f"very pale areas near rgb {listed} were read as ground and are not sewn"
        )
    if pale >= 0.003:
        listed = ", ".join(str(c) for c, _ in inside[:3])
        notes.append(
            f"parts between drawn shapes near rgb {listed}, {pale:.1%} of the picture,"
            " hardly differ from the ground and are not sewn"
        )
    if specks:
        notes.append(
            f"{specks} specks too small to sew were joined to their surroundings"
        )
    shapes = np.sort(np.concatenate(shapes or [np.zeros(0)]))[::-1]
    return Reading(art, tuple(notes), metrics, shapes)


def _second_ground(rgb, lab, base, ignored, least=0.1):
    """The usual color of everything but the ground, if it covers a good part."""
    away = (np.linalg.norm(lab - base, axis=2) > 25) & ~ignored
    if away.sum() < least * away.size:
        return None
    tone = _commonest(rgb[away])
    near = np.linalg.norm(rgb[away] - tone, axis=1) < 40
    if near.sum() < least * away.size:
        return None
    return [int(round(float(v))) for v in tone]


def _pale_inside(rgb, base, drawn, ignored, apart=9.0, smallest=25):
    """Parts that hardly differ from the ground, but lie between drawn shapes.

    White petals on pale green paper are an example. A stain on old paper differs from
    the ground just as much, so sewing by color alone would sew stains. What tells them
    apart is the border: drawn shapes enclose a petal, bare paper surrounds a stain, and
    the shadow along a shape has bare paper on one side.
    Returns [(color, pixels)], the largest first. They are named and not sewn.
    """
    calm = imaging.gaussian(_lab(rgb).astype(np.float32), 0.8)
    far = np.linalg.norm(calm - base, axis=2) > apart
    part = imaging.opening(far & ~drawn & ~ignored, 1.0)
    labels, sizes = imaging.components(part, limit=400000)
    ys, xs = np.nonzero(labels)
    which = labels[ys, xs]
    order = np.argsort(which, kind="stable")
    ys, xs = ys[order], xs[order]
    ends = np.cumsum(sizes[1:])
    found = []
    for k in np.flatnonzero(sizes[1:] >= smallest) + 1:
        mine = slice(ends[k - 1] - sizes[k], ends[k - 1])
        y, x = ys[mine], xs[mine]
        spot = tuple(slice(max(0, v.min() - 5), v.max() + 6) for v in (y, x))
        area = labels[spot] == k
        ring = imaging.dilate(area, 3.0) & ~imaging.dilate(area, 1.0)
        if not ring.any() or drawn[spot][ring].mean() < 0.7:
            continue
        tone = np.median(calm[y, x], axis=0)
        for one in found:
            if np.linalg.norm(one[0] - tone) < 8:
                one[1] += len(y)
                break
        else:
            found.append([tone, len(y)])
    found.sort(key=lambda v: -v[1])
    return [
        ([int(round(float(v))) for v in _rgb(t[None, None])[0, 0]], n) for t, n in found
    ]


def _palette(calm, base, ignored, max_colors):
    """Thread colors, ground first. Every color has places where it is itself."""
    h, w = calm.shape[:2]
    step = np.zeros((h, w), dtype=np.float32)
    for axis in (0, 1):
        gap = np.linalg.norm(np.diff(calm, axis=axis), axis=2)
        pad = [(0, 0), (0, 0)]
        for side in ((1, 0), (0, 1)):
            pad[axis] = side
            step = np.maximum(step, np.pad(gap, pad))
    # Broad areas speak first. Thin lines and small figures are never quite even, so
    # the farthest color from everything around it speaks for them.
    still = (step < 5) & ~ignored
    extreme = _extremes(calm) & ~ignored
    found = []
    for members, floor in ((still, 0.002), (extreme, 0.004)):
        points = calm[members]
        if len(points) < 40:
            continue
        points = points[:: max(1, len(points) // 60000)]
        found.append(_peaks(points, 0.75 * APART, 40, floor=floor)[0])
    centers = base[None].astype(np.float32)
    for group in found:
        for c in group:
            if np.linalg.norm(centers - c, axis=1).min() > 0.75 * APART:
                centers = np.vstack([centers, c[None]])
    return _settle(calm, centers.astype(np.float32), ignored, max_colors)


def _extremes(calm):
    """Pixels that differ from the mean around them more than all their neighbors do."""
    around = imaging.gaussian(calm, 4.0)
    off = np.linalg.norm(calm - around, axis=2)
    return (off > 10) & (off >= imaging.window_max(off, 1))


def _settle(calm, centers, ignored, max_colors):
    """Drop colors that are blends, steps of one shade, or hardly present."""
    room = ~ignored
    total = max(1, int(room.sum()))
    gaps = np.stack([((calm - c) ** 2).sum(axis=2) for c in centers])
    while len(centers) > 2:
        owner = gaps.argmin(axis=0)
        owner[ignored] = 0
        area = np.bincount(owner[room], minlength=len(centers)) / total
        weak = None
        for k in sorted(range(1, len(centers)), key=lambda k: area[k]):
            if area[k] < 0.0006:
                weak = k
                break
            if not _mixture(centers[k], np.delete(centers, k, axis=0)):
                continue
            mine = owner == k
            core = imaging.erode(mine, 1.0).sum() / max(1, mine.sum())
            if core < 0.25 and _seam(mine, owner):
                weak = k
                break
        if weak is None:
            weak = _shade(calm, centers, owner, area)
        if weak is None and len(centers) - 1 > max_colors:
            # Too many threads. The least important one is small and close to another.
            cost = [
                area[k]
                * np.linalg.norm(
                    np.delete(centers, k, axis=0) - centers[k], axis=1
                ).min()
                for k in range(1, len(centers))
            ]
            weak = 1 + int(np.argmin(cost))
        if weak is None:
            break
        centers = np.delete(centers, weak, axis=0)
        gaps = np.delete(gaps, weak, axis=0)
    return centers


def _seam(mine, owner):
    """True when an area mostly lies between two other colors, as a blended edge does."""
    ys, xs = np.nonzero(mine)
    kinds = np.zeros(len(ys), dtype=np.int64)
    for k in range(int(owner.max()) + 1):
        near = imaging.window_max((owner == k).astype(np.uint8), 2)[ys, xs] > 0
        kinds += near
    # The area itself counts as one.
    return float((kinds >= 3).mean()) > 0.6


def _shade(calm, centers, owner, area):
    """The smaller of two colors that pass into each other without a border."""
    n = len(centers)
    pairs, jumps = [], []
    for axis in (0, 1):
        size = owner.shape[axis]
        one = imaging._along(owner, axis, 1, size - 4)
        two = imaging._along(owner, axis, 2, size - 4)
        meet = one != two
        far = imaging._along(calm, axis, 0, size - 4)[meet]
        other = imaging._along(calm, axis, 3, size - 4)[meet]
        low, high = np.minimum(one[meet], two[meet]), np.maximum(one[meet], two[meet])
        pairs.append(low * n + high)
        jumps.append(np.linalg.norm(far - other, axis=1))
    pairs, jumps = np.concatenate(pairs), np.concatenate(jumps)
    best = None
    for a in range(n):
        for b in range(max(a + 1, 1), n):
            gap = float(np.linalg.norm(centers[a] - centers[b]))
            if gap > 2.0 * APART or (best is not None and gap >= best[0]):
                continue
            limit = 0.65
            if _one_hue(centers[a], centers[b]):
                mine = jumps[pairs == a * n + b]
                soft = not len(mine) or float(np.median(mine)) < 0.6 * gap
                limit = 2.0 if soft else 1.0
            if gap < limit * APART:
                best = gap, b if a == 0 or area[b] <= area[a] else a
    return None if best is None else best[1]


def _one_hue(a, b, neutral=11.0):
    """True when two colors differ like light and shadow on one thread."""
    apart = float(np.hypot(*(a[1:] - b[1:])))
    if apart < 0.4 * abs(float(a[0] - b[0])) + 3:
        return True
    if min(np.hypot(*a[1:]), np.hypot(*b[1:])) < neutral:
        return False
    if apart > abs(float(a[0] - b[0])) + 8:
        # Shadow changes the lightness. Olive beside gold, equally light, is a thread.
        return False
    turn = np.degrees(np.arctan2(a[2], a[1]) - np.arctan2(b[2], b[1]))
    return abs((turn + 180) % 360 - 180) < 25


def _visible(rgb, ignored, paper=None):
    """Pixels that the comparison with the picture will ask thread for.

    The same rule as in `source_audit`: clear contrast to the ground, and at least about
    half of the strongest contrast beside it, or a color of its own. An area of another
    hue counts at any contrast. Reading and comparison must agree on what a visible mark
    is. Otherwise faint marks get lost without being listed.
    """
    paper = _paper(rgb) if paper is None else paper
    contrast = np.abs(rgb - paper).max(axis=2)
    contrast[ignored] = 0
    strong = contrast > 0.55 * imaging.window_max(contrast, 2)
    seen = strong | (_other_thread(rgb, paper, contrast) > 0.5)
    return (contrast > VISIBLE) & seen | _own_hue(rgb, paper, contrast) & ~ignored


def _continued(rgb, seen, ignored, paper=None):
    """Faint parts of lines that are clearly visible elsewhere.

    A pencil line fades and comes back. The eye follows it, and a thread should too. A
    faint line counts only together with visible parts of the same line, and only above
    the grain of the paper.
    """
    paper = _paper(rgb) if paper is None else paper
    contrast = np.abs(rgb - paper).max(axis=2)
    contrast[ignored] = 0
    calm = imaging.gaussian(contrast, 0.7)
    bare = calm[calm < VISIBLE]
    if not len(bare) or not seen.any():
        return np.zeros_like(seen)
    middle = float(np.median(bare))
    noise = 1.4826 * float(np.median(np.abs(bare - middle)))
    level = max(0.4 * VISIBLE, middle + 4 * noise)
    if level >= VISIBLE:
        return np.zeros_like(seen)
    crest = (calm > level) & _crest(calm)
    # The blurred rim of a strong thin line is no line of its own.
    strong = contrast > 0.55 * imaging.window_max(contrast, 2)
    weak = crest & (strong | ~imaging.dilate(seen, 2.0))
    # Where a line suddenly gets fainter, that leaves a gap of one or two pixels.
    weak |= crest & imaging.closing(weak | seen, 1.5)
    labels, sizes = imaging.components(weak | seen, limit=400000)
    share = np.bincount(labels.ravel(), seen.ravel(), minlength=len(sizes))
    keep = (share >= 4) & (share >= 0.15 * sizes)
    keep[0] = False
    return keep[labels] & weak


def _crest(values, away=3, margin=1.3):
    """Pixels that stand out from both sides in one direction, as a line does.

    The blurred edge of an area stands out from one side only, and so does a stain.
    """
    h, w = values.shape
    wide = np.pad(values, away, mode="edge")
    out = np.zeros((h, w), dtype=bool)
    for dy, dx in ((0, 1), (1, 0), (1, 1), (1, -1)):
        far = away if 0 in (dx, dy) else away - 1
        sides = [
            wide[away + k * dy : away + k * dy + h, away + k * dx : away + k * dx + w]
            for k in (-far, far)
        ]
        out |= values > margin * np.maximum(*sides)
    return out


def _faint(rgb, owner, colors, seen):
    """Give thin pale strokes the thread they are a blend of.

    A line narrower than a pixel or two never reaches its full color, so the nearest
    color would call it ground.
    """
    pale = (owner == 0) & seen
    if len(colors) < 2 or not pale.any():
        return owner
    p = rgb[pale] - colors[0]
    line = colors[1:] - colors[0]
    size = np.maximum((line**2).sum(axis=1), 1.0)
    part = np.clip(p @ line.T / size, 0, 1)
    gap = np.linalg.norm(p[:, None] - part[..., None] * line[None], axis=2)
    out = owner.copy()
    out[pale] = 1 + gap.argmin(axis=1)
    return out


def _fringe(rgb, owner, colors, close=30.0):
    """Give thin seams to one of the two colors that they are a blend of.

    Black that fades into yellow paper passes through olive. A leaf thread of nearly
    that olive must not follow every black outline. Only seams a pixel or two wide are
    looked at, and only blends of the two colors that really lie beside them.
    """
    n = len(colors)
    near = np.stack(
        [imaging.window_max((owner == k).astype(np.uint8), 2) for k in range(n)]
    )
    out = owner.copy()
    for k in range(1, n):
        mine = owner == k
        if not mine.any():
            continue
        seam = mine & ~imaging.dilate(imaging.opening(mine, 1.3), 1.5)
        ys, xs = np.nonzero(seam)
        if not len(ys):
            continue
        p = rgb[ys, xs]
        best = np.full(len(ys), close, dtype=np.float32)
        goal = np.full(len(ys), k)
        for a in range(n):
            for b in range(a + 1, n):
                if k in (a, b):
                    continue
                beside = (near[a, ys, xs] > 0) & (near[b, ys, xs] > 0)
                if not beside.any():
                    continue
                line = colors[b] - colors[a]
                t = np.clip((p - colors[a]) @ line / max(1.0, float(line @ line)), 0, 1)
                off = np.linalg.norm(p - colors[a] - t[:, None] * line, axis=1)
                better = beside & (off < best)
                best = np.where(better, off, best)
                goal = np.where(better, np.where(t > 0.5, b, a), goal)
        # A true thin line has its own color. It lies nearer to it than to the blend.
        own = np.linalg.norm(p - colors[k], axis=1)
        out[ys, xs] = np.where(best < own + 8, goal, k)
    return out


def _no_blends(rgb, owner, before, colors, seen):
    """Give up a color that is only the soft edge between two others.

    Such a color lies between them in tone, and most of it was found along seams. What
    is left of it has no area of its own.
    """
    lab = _lab(colors)
    calm = imaging.gaussian(_lab(rgb).astype(np.float32), 1.0)
    left = list(range(1, len(colors)))
    while left:
        # Without one blend, the next one can lie between two others that remain.
        for k in left:
            mine = owner == k
            if not mine.any():
                continue
            others = [j for j in range(len(colors)) if j == 0 or (owner == j).any()]
            others.remove(k)
            if len(others) < 2 or not _mixture(lab[k], lab[others]):
                continue
            body = imaging.erode(mine, 1.5).sum()
            weak = mine.sum() < 0.5 * (before == k).sum() or body < 0.12 * mine.sum()
            if not weak:
                if body >= 0.45 * mine.sum() or not _slope(calm, owner, lab, k, others):
                    continue
                # A broad area of the same tone elsewhere is no edge. It stays.
                mine &= ~imaging.dilate(imaging.opening(mine, 3), 3)
            rest = _faint(rgb, np.where(mine, 0, owner), colors[others], seen & mine)
            owner = np.where(mine, np.array(others)[np.where(mine, rest, 0)], owner)
            break
        else:
            break
        left.remove(k)
    return owner


def _slope(calm, owner, lab, k, others, wide=5, steep=0.11):
    """True when a color mostly shows where one of two others turns into the other.

    A blurred edge changes all the way through. A stripe of its own, even a narrow one,
    has a middle that stays the same.
    """
    mine = owner == k
    near = {j: imaging.dilate(owner == j, wide) & mine for j in others}
    for n, a in enumerate(others):
        for b in others[n + 1 :]:
            between = near[a] & near[b]
            if between.sum() < 0.5 * mine.sum():
                continue
            if not _mixture(lab[k], lab[[a, b]]):
                continue
            line = lab[b] - lab[a]
            part = (calm - lab[a]) @ line / float(line @ line)
            change = np.hypot(*np.gradient(part))
            if np.median(change[between]) > steep:
                return True
    return False


def _too_pale(rgb, owner, seen):
    """Leave areas unsewn that hardly differ from the ground. Returns (owner, list).

    The comparison with the picture cannot tell such an area from the ground, so thread
    on it could never be confirmed. Every color that is left out this way is listed.
    """
    share = imaging.gaussian(seen.astype(np.float32), 1.5)
    like = (owner > 0) & (share < 0.15) & ~seen
    # The opening finds areas and skips the rims of drawn shapes. Its rounded corners
    # belong to the area too.
    weak = imaging.dilate(imaging.opening(like, 2.0), 2.0) & like
    left = []
    for k in range(1, int(owner.max()) + 1):
        mine = weak & (owner == k)
        if mine.sum() >= 12:
            tone = np.median(rgb[mine], axis=0)
            left.append(([int(round(float(v))) for v in tone], int(mine.sum())))
    return np.where(weak, 0, owner), left


def _tones(rgb, owner, used, centers):
    """Thread colors as seen in the middle of their areas."""
    out = []
    for k in used:
        mine = owner == k
        if not mine.any():
            out.append(_rgb(centers[k]))
            continue
        core = imaging.erode(mine, 1.0)
        if core.sum() < max(12, 0.1 * mine.sum()):
            core = mine
        out.append(np.median(rgb[core], axis=0))
    return np.array(out, dtype=np.float32)


def _matched(rgb, owner, colors, seen, limit=10.0, margin=5.0):
    """Give every separate area the thread that is closest to its own visible color.

    Smoothing can pull a small dark spot towards its pale surroundings. No color is
    given up here: an area only moves to a thread that clearly fits it better.
    """
    out, tones = owner.copy(), _lab(colors)
    present = np.bincount(owner.ravel(), minlength=len(colors)) > 0
    for k in range(1, len(colors)):
        labels, counts = imaging.components(owner == k, limit=400000)
        where = np.flatnonzero((labels > 0) & seen)
        if not len(where):
            continue
        where = where[np.argsort(labels.ravel()[where], kind="stable")]
        names = labels.ravel()[where]
        parts = np.split(where, np.flatnonzero(np.diff(names)) + 1)
        usual = np.stack([np.median(rgb.reshape(-1, 3)[v], axis=0) for v in parts])
        away = np.linalg.norm(_lab(usual)[:, None] - tones[None], axis=2)
        away[:, ~present] = np.inf
        # The ground is no thread.
        away[:, 0] = np.inf
        best = away.argmin(axis=1)
        near, own = away.min(axis=1), away[:, k]
        moved = (own > limit) & (near < own - margin) & (near < 1.5 * limit)
        thread = np.full(len(counts), k)
        for n in np.flatnonzero(moved).tolist():
            thread[labels.ravel()[parts[n][0]]] = best[n]
        out = np.where(labels > 0, thread[labels], out)
    return out


def _borders(rgb, owner, colors, smallest, limit=10.0, margin=5.0):
    """Move the border between two threads to where the picture changes its color.

    In a soft transition, smoothing can carry one color far into the other one. A part
    that clearly fits the thread beside it better goes to that thread.
    """
    tones = _lab(colors)
    calm = imaging.gaussian(_lab(rgb).astype(np.float32), 1.5)
    away = np.stack([np.linalg.norm(calm - t, axis=2) for t in tones], axis=2)
    present = np.bincount(owner.ravel(), minlength=len(colors)) > 0
    # The ground is no thread. What is drawn stays drawn.
    away[:, :, ~present | (np.arange(len(colors)) == 0)] = np.inf
    own = np.take_along_axis(away, owner[:, :, None], axis=2)[:, :, 0]
    best, near = away.argmin(axis=2), away.min(axis=2)
    wrong = (owner > 0) & (own > limit) & (near < own - margin) & (near < 1.5 * limit)
    out = owner.copy()
    radius = max(1, round(math.sqrt(smallest / math.pi)))
    for k in np.unique(best[wrong]).tolist():
        part = imaging.opening(wrong & (best == k), radius)
        # Back to the full width that opening took away.
        part = imaging.dilate(part, radius) & (owner > 0) & (away[:, :, k] < own)
        labels, _ = imaging.components(part, limit=400000)
        beside = np.unique(labels[imaging.dilate(owner == k, 2)])
        out[np.isin(labels, beside[beside > 0])] = k
    return out


def _spools(rgb, owner, colors, seen, limit=10.0):
    """Thread to load for each color, close to what the picture shows on the whole.

    The darkest middle of a fine pen line is no color that anyone sees. A thread may
    differ from the usual visible color of its lines by at most `limit` in Lab.
    """
    out = colors.copy()
    for k in range(1, len(colors)):
        mine = (owner == k) & seen
        if mine.sum() < 12:
            continue
        # The rim of an area is blended with the cloth, and a fine line is all rim.
        solid = imaging.distance(mine, limit=4) > 2
        if solid.sum() >= 40:
            mine = solid
        usual = np.median(rgb[mine], axis=0).astype(np.float32)
        gap = float(np.linalg.norm(_lab(usual[None]) - _lab(colors[k][None])))
        if gap > limit:
            out[k] = usual + (colors[k] - usual) * limit / gap
    return out


def _corners(rgb, owner, colors, ignored):
    """Close the joints of thin lines on the ground that only meet at pixel corners.

    An outline cannot pass through a corner, so a slanting line one pixel wide would
    fall into dashes. The pixel beside the corner that looks more like the line joins.
    """
    out = owner.copy()
    lines = colors.astype(np.float32)
    for turn in (1, -1):
        # `turn` 1 joins down to the right, and -1 down to the left.
        o, free, near = (v[:, ::turn] for v in (owner, ignored, rgb))
        a, b, right, below = o[:-1, :-1], o[1:, 1:], o[:-1, 1:], o[1:, :-1]
        open_ = ~(free[:-1, 1:] | free[1:, :-1])
        ys, xs = np.nonzero((a > 0) & (a == b) & (right == 0) & (below == 0) & open_)
        k = a[ys, xs]
        one = np.linalg.norm(near[ys, xs + 1] - lines[k], axis=1)
        two = np.linalg.norm(near[ys + 1, xs] - lines[k], axis=1)
        first = one <= two
        view = out[:, ::turn]
        view[np.where(first, ys, ys + 1), np.where(first, xs + 1, xs)] = k
    return out


def _coverage(rgb, owner, colors, ignored):
    """One plane per color. Pixels at a border are split between its two sides."""
    n = len(colors)
    h, w = owner.shape
    edge = np.zeros((h, w), dtype=bool)
    for axis in (0, 1):
        turn = np.diff(owner, axis=axis) != 0
        pad = [(0, 0), (0, 0)]
        for side in ((1, 0), (0, 1)):
            pad[axis] = side
            edge |= np.pad(turn, pad)
    cover = np.stack([(owner == k).astype(np.float32) for k in range(n)])
    ys, xs = np.nonzero(edge & ~ignored)
    if not len(ys):
        return cover
    mine = owner[ys, xs]
    # The strongest other color beside the pixel is the other side of this border.
    near = np.stack([imaging.gaussian(cover[k], 0.7)[ys, xs] for k in range(n)])
    near[mine, np.arange(len(ys))] = -1
    other = near.argmax(axis=0)
    line = colors[other] - colors[mine]
    size = np.maximum((line**2).sum(axis=1), 1.0)
    part = np.clip(((rgb[ys, xs] - colors[mine]) * line).sum(axis=1) / size, 0, 1)
    cover[:, ys, xs] = 0
    cover[mine, ys, xs] = 1 - part
    cover[other, ys, xs] = part
    for k in range(1, n):
        # A line one or two pixels wide never shows its full color. Its edge lies where
        # it falls to half of its own peak, not to half of the thread color.
        peak = imaging.window_max(cover[k], 2)
        cover[k] = np.minimum(1, cover[k] / np.maximum(peak, 0.3))
    # The label already says which side is stronger, so it keeps more than half.
    cover[mine, ys, xs] = np.maximum(cover[mine, ys, xs], 0.51)
    ground = owner == 0
    rest = np.maximum(cover[1:].sum(axis=0), 1e-6)
    room = np.where(ground, 0.49, 1.0)
    cover[1:] *= np.where(rest > room, room / rest, 1.0)
    cover[0] = 1 - cover[1:].sum(axis=0)
    return cover


def smallest_pixels(mm_per_pixel, smallest_mm2):
    """Pixels of the smallest sewable area, as (on the ground, inside thread)."""
    whole = smallest_mm2 / max(mm_per_pixel, 1e-6) ** 2
    return float(max(4.0, 0.25 * whole)), float(max(4.0, whole))
