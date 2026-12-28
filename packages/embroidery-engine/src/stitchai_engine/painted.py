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
    continued,
    even_paper,
    foreground,
    surroundings,
    thin_edge,
)

# CIE76 distance below which two areas get one thread.
APART = 17.0
# The same for a reading that keeps light and dark shades as threads of their own.
CLOSE = 9.0
# Share of the picture from which a color close to another can be a paint of its own.
OWN = 0.01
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


# A dot of this share of the smallest area can still be drawn by one stitch.
DOT = 0.58
# Lab distance from its surroundings at which a dot is certainly a drawn one.
CLEAR = 35.0


def _absorb(owner, smallest, inner, centers=None):
    """Give specks to the color around them. Returns (owner, specks, pixels).

    A speck on the ground stays from `smallest` pixels on, so that it can be reported as
    a mark. Inside thread it needs `inner` pixels, because a hole for a mark that cannot
    be sewn would only weaken the thread around it. With the colors in `centers`, a dot
    that differs strongly from the thread around it stays from a smaller size on.
    """
    n = int(owner.max()) + 1
    count = area = 0
    kept = np.zeros(owner.shape, dtype=bool)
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
        small &= ~kept
        if not small.any():
            if turn:
                break
            continue
        labels, sizes = imaging.components(small, limit=400000)
        vote = np.stack(
            [
                imaging.gaussian(((owner == k) & ~small).astype(np.float32), 1.5)
                for k in range(n)
            ]
        )
        # The whole speck goes to one color, so that no new crumbs appear.
        total = np.stack([np.bincount(labels.ravel(), v.ravel()) for v in vote])
        best = np.where(total.max(axis=0) > 0, total.argmax(axis=0), 0)
        if centers is not None and turn:
            own = np.zeros(len(sizes), dtype=np.int64)
            own[labels[small]] = owner[small]
            pure = np.bincount(labels.ravel(), (owner == own[labels]).ravel()) == sizes
            away = np.linalg.norm(centers[own] - centers[best], axis=1)
            dot = pure & (own > 0) & (best > 0) & (away > CLEAR)
            dot &= sizes >= DOT * inner
            dot[0] = False
            kept |= dot[labels]
            small &= ~kept
            sizes = np.where(dot, 0, sizes)
        count += int((sizes[1:] > 0).sum())
        area += int(small.sum())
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
    most=None,
    areas=None,
    apart=APART,
):
    """Reduce a picture to flat colors. Returns a `Reading`, or None without artwork.

    `ground` names the color that is bare cloth, and `around` the color of what lies
    around the artwork in a photo. Both are found in the picture when they are None.
    With more than `most` shapes, small areas of an own color get no thread of their own.
    Two areas closer in color than `apart` get one thread.
    """
    rgb = np.asarray(image.convert("RGB")).astype(np.float32)
    h, w = rgb.shape[:2]
    ignored = np.zeros((h, w), dtype=bool)
    for x, y, bw, bh in exclude:
        ignored[y : y + bh, x : x + bw] = True
    beside = surroundings(rgb, around)
    if beside:
        ignored |= beside[1]
    marked = np.zeros((h, w), dtype=bool)
    if areas:
        # A person decided. Cloth is never sewn there, and artwork always is.
        marked, cloth = areas
        ignored = (ignored | cloth) & ~marked
    lab = _lab(rgb).astype(np.float32)
    base, rim = ground_color(rgb, ignored, ground)
    lab, drift = _even_light(lab, base, ignored)
    # How rough the calm parts are decides how far smoothing has to reach.
    fine = np.linalg.norm(lab - imaging.gaussian(lab, 1.2), axis=2)
    grain = float(np.median(fine[~ignored]))
    rounds = 1 if grain < 1.0 else 2 if grain < 5 else 3
    calm = _smooth(lab, 2, CALM + min(6.0, grain), rounds)
    centers = _palette(calm, base, ignored, max_colors, apart)
    owner = _label(calm, centers)
    owner[ignored] = 0
    flat = _rgb(lab) if drift else rgb
    tones = _tones(flat, owner, range(len(centers)), centers)
    paper = _paper(rgb, ground)
    seen = _visible(rgb, ignored, paper)
    seen |= marked
    fixed = seen
    paper = even_paper(paper)
    seen, calmness = foreground(
        np.where(ignored, 0, np.abs(rgb - paper).max(axis=2)),
        seen,
        ignored,
        inner_px or smallest_px,
        rgb,
    )
    owner = _faint(flat, owner, tones, seen | continued(rgb, seen, ignored, paper))
    before = owner
    owner = _fringe(flat, owner, tones)
    owner = _no_blends(flat, owner, before, tones, seen)
    owner, weak = _too_pale(flat, owner, seen) if not pale else (owner, [])
    owner = _borders(
        flat, owner, _tones(flat, owner, range(len(centers)), centers), smallest_px
    )
    owner, specks, pixels = _absorb(
        owner, smallest_px, inner_px or smallest_px, centers
    )
    owner = _matched(
        rgb, owner, _tones(flat, owner, range(len(centers)), centers), seen
    )
    least = inner_px or smallest_px
    owner = _scattered(_blurred(flat, owner, centers), centers, least)
    owner, centers = _pale_lines(flat, owner, centers, seen & ~fixed, least, max_colors)
    plain, dropped, added = (owner, centers), 0, []
    for new in (ACCENTS, 1, 0):
        owner, centers, added = _accents(
            flat, *plain, seen, seen & ~fixed, ignored, least, max_colors, new, apart
        )
        # Threads for small areas divide the shapes around them.
        if most is None or _count(owner, least) <= most:
            break
        dropped = new or dropped
    else:
        if _count(plain[0], least) < _count(owner, least):
            (owner, centers), added = plain, []
    if added:
        # Rims that had no fitting neighbor before may belong to a new thread.
        tones = _lab(_tones(flat, owner, range(len(centers)), centers))
        owner = _scattered(owner, tones, least, len(plain[1]))
    returned = 0
    if not pale:
        bare = _cloth_between(flat, owner, centers, seen | marked, least)
        returned = int(bare.sum())
        owner = np.where(bare, 0, owner)
    if marked.any():
        owner, centers = _marked(flat, owner, centers, marked, least)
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
        # How calm the ground is, and what that changed about what counts as drawn.
        calmness=calmness,
        # Colors of small areas that became threads of their own.
        accents=[dict(rgb=c, pixels=n) for c, n in added],
        grain=round(grain, 2),
        colors=len(colors) - 1,
        # Color and pixels of areas that hardly differ from the ground. Not sewn.
        left_as_ground=[dict(rgb=c, pixels=n) for c, n in weak],
        # Parts between drawn shapes that are paler still. They are named, not sewn.
        pale_inside=[dict(rgb=c, pixels=n) for c, n in inside],
        pale_inside_share=round(pale, 4),
        # Pixels that a thread had taken although they show the cloth.
        cloth_returned_px=returned,
        specks_joined=specks,
        specks_joined_px=pixels,
        # Mean distance between picture and thread color. Large means many shades.
        simplified=round(float(gap[drawn].mean()), 1),
    )
    faint = seen & ~fixed & drawn
    spools = _spools(rgb, owner, colors, seen, faint)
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
    if faint.mean() >= 0.003:
        notes.append(
            f"pale areas, {faint.mean():.1%} of the picture, hardly differ from the"
            " ground but have a clear edge. They were read as artwork and are sewn"
        )
    if dropped:
        metrics["accents_dropped"] = True
        notes.append(
            "small areas of an own color were joined to the nearest thread, because"
            " this design has very many shapes. A larger smallest area makes room"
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


def _palette(calm, base, ignored, max_colors, apart=APART):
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
        found.append(_peaks(points, 0.75 * apart, 40, floor=floor)[0])
    centers = base[None].astype(np.float32)
    for group in found:
        for c in group:
            if np.linalg.norm(centers - c, axis=1).min() > 0.75 * apart:
                centers = np.vstack([centers, c[None]])
    points = calm[still]
    points = points[:: max(1, len(points) // 60000)]
    centers = _overlooked(points, centers.astype(np.float32), apart)
    return _settle(calm, centers, ignored, max_colors, points, apart)


def _overlooked(points, centers, apart=APART):
    """Add even areas whose color lies between the found ones.

    In a dark picture the olive of a leaf and a black outline are so close that one peak
    stands for both of them, somewhere in between. What stays far from every color shows
    that. Each color then moves to the middle of what is left to it.
    """
    if len(points) < 1000:
        return centers
    many, near = len(centers), 0.5 * apart
    gap = np.sqrt(((points - centers[_nearest(points, centers)]) ** 2).sum(axis=1))
    rest = points[gap > near]
    if len(rest) < OWN * len(points):
        return centers
    found, share = _peaks(rest, near, 40, floor=0.02)
    more = centers
    for i in np.argsort(-share, kind="stable"):
        if share[i] * len(rest) < 0.3 * OWN * len(points):
            break
        away = np.linalg.norm(more - found[i], axis=1)
        if away.min() > near and not (away[many:] < 1.3 * near).any():
            more = np.vstack([more, found[i][None]]).astype(np.float32)
    if len(more) == many:
        return centers
    for _ in range(3):
        owner = _nearest(points, more)
        for k in range(1, len(more)):
            mine = points[owner == k]
            mine = mine[np.linalg.norm(mine - more[k], axis=1) < near]
            if len(mine) >= 40:
                more[k] = np.median(mine, axis=0)
    good = list(range(many))
    for k in range(many, len(more)):
        away = np.linalg.norm(more[good] - more[k], axis=1)
        # A color that hardly occurs cannot show a gap.
        others = [
            good[i]
            for i in np.flatnonzero(away < 2 * apart)
            if (owner == good[i]).sum() > OWN * len(points)
        ]
        if away.min() > near and all(
            _two_paints(points, more[k], more[v], apart) for v in others
        ):
            good.append(k)
    # Without a new color everything stays as it was.
    return more[good] if len(good) > many else centers


def _two_paints(points, a, b, apart=APART):
    """Whether two colors are two paints and not two shades of one.

    Shades pass into each other, so that every tone between them occurs as well. Between
    two paints there is a gap, however close they are.
    """
    way = b - a
    gap = float(np.linalg.norm(way))
    if gap < 0.5 * apart or not len(points):
        return False
    along = (points - a) @ (way / gap)
    beside = np.linalg.norm(points - a - along[:, None] * (way / gap), axis=1)
    along = along[beside < 0.5 * gap] / gap
    # How often each tone on the way from -0.35 to 1.35 occurs.
    often = np.histogram(along, bins=17, range=(-0.35, 1.35))[0]
    often = (often[:-1] + often[1:]) / 2
    ends = min(often[:6].max(), often[10:].max())
    return bool(ends >= 0.2 * OWN * len(points) and often[6:10].min() < 0.7 * ends)


def _extremes(calm):
    """Pixels that differ from the mean around them more than all their neighbors do."""
    around = imaging.gaussian(calm, 4.0)
    off = np.linalg.norm(calm - around, axis=2)
    return (off > 10) & (off >= imaging.window_max(off, 1))


def _settle(calm, centers, ignored, max_colors, points, apart=APART):
    """Drop colors that are blends, steps of one shade, or hardly present."""
    room = ~ignored
    total = max(1, int(room.sum()))
    # One plane for each color. A color that goes takes its plane along, and nothing is
    # copied: with many colors this is the largest piece of memory of the whole reading.
    gaps = [((calm - c) ** 2).sum(axis=2) for c in centers]
    while len(centers) > 2:
        owner = _lowest(gaps)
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
            weak = _shade(calm, centers, owner, area, points, apart)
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
        del gaps[weak]
    return centers


def _lowest(planes):
    """Number of the smallest plane at every pixel, the first one of equals."""
    least, owner = planes[0].copy(), np.zeros(planes[0].shape, dtype=np.int64)
    for k, plane in enumerate(planes[1:], 1):
        less = plane < least
        owner[less] = k
        np.minimum(least, plane, out=least)
    return owner


def _seam(mine, owner):
    """True when an area mostly lies between two other colors, as a blended edge does."""
    ys, xs = np.nonzero(mine)
    kinds = np.zeros(len(ys), dtype=np.int64)
    for k in range(int(owner.max()) + 1):
        near = imaging.window_max((owner == k).astype(np.uint8), 2)[ys, xs] > 0
        kinds += near
    # The area itself counts as one.
    return float((kinds >= 3).mean()) > 0.6


def _shade(calm, centers, owner, area, points, apart=APART):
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
            if gap > 2.0 * apart or (best is not None and gap >= best[0]):
                continue
            limit = 0.65
            if _one_hue(centers[a], centers[b]):
                mine = jumps[pairs == a * n + b]
                soft = not len(mine) or float(np.median(mine)) < 0.6 * gap
                limit = 2.0 if soft else 1.0
            if gap < limit * apart and not (
                a
                and min(area[a], area[b]) > OWN
                and _two_paints(points, *centers[[a, b]], apart)
            ):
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


# Lab distance at which an area no longer is a shade of the thread it was given.
OTHER = 20.0
# Threads that small areas may add to a design.
ACCENTS = 4
# Pale spots without a hue of their own that cover less of the picture than this get no
# thread by themselves. A large pale area is always sewn.
SPOTS = 0.005
# CIE76 distance from the cloth up to which such a spot may be only another light on it.
NEAR = 19.0
# The same for a broad area whose hue is off as well, in all and in hue alone.
BROAD, HUE = 12.0, 10.0


def _marked(rgb, owner, centers, marked, least):
    """Give thread to everything inside the areas that a person marked as artwork."""
    labels, counts = imaging.components(marked & (owner == 0), limit=400000)
    lab = _lab(rgb).astype(np.float32)
    owner = owner.copy()
    for k in (np.argsort(-counts[1:], kind="stable") + 1).tolist():
        mine = labels == k
        tone = np.median(lab[mine], axis=0)
        away = np.linalg.norm(centers[1:] - tone, axis=1)
        if len(away) and (counts[k] < least or away.min() < 0.6 * OTHER):
            owner[mine] = 1 + int(away.argmin())
            continue
        owner[mine] = len(centers)
        centers = np.vstack([centers, tone[None].astype(centers.dtype)])
    return owner, centers


def _count(owner, least):
    """Shapes that are large enough to sew."""
    kinds = np.flatnonzero(np.bincount(owner.ravel()))
    sizes = [imaging.components(owner == k)[1][1:] for k in kinds.tolist() if k]
    return sum(int((v >= least).sum()) for v in sizes)


def _accents(
    rgb, owner, centers, seen, faint, ignored, least, most, new=ACCENTS, apart=APART
):
    """Areas with a color of their own that no thread shows.

    The gold middle of a flower covers a few hundredths of a percent of a picture. The
    palette is made from what is common, so it goes to the olive of the leaves. Here
    every area that is large enough to sew and clearly off its thread is asked for its
    color. It moves to a thread that fits, or its color becomes one more thread.
    Returns (owner, centers, [(color, pixels)] of the new threads).
    """
    tones = _lab(_tones(rgb, owner, range(len(centers)), centers))
    present = np.bincount(owner.ravel(), minlength=len(centers)) > 0
    lab = imaging.gaussian(_lab(rgb).astype(np.float32), 0.6)
    own = np.linalg.norm(lab - tones[owner], axis=2)
    # At a border, the picture blends two colors.
    rim = np.zeros(owner.shape, dtype=bool)
    for axis in (0, 1):
        turn = np.diff(owner, axis=axis) != 0
        pad = [(0, 0), (0, 0)]
        for side in ((1, 0), (0, 1)):
            pad[axis] = side
            rim |= np.pad(turn, pad)
    bare = owner == 0
    # What stands out from calm cloth with a clear edge is drawn, however pale it is.
    bold = np.where(faint, 0.35, 0.6) * OTHER
    odd = np.where(bare, seen & (own > bold), (own > OTHER) & ~rim) & ~ignored
    broad = imaging.gaussian(lab, 1.2) - tones[owner]
    hue = np.hypot(broad[..., 1], broad[..., 2])
    shifted = ~bare & (np.linalg.norm(broad, axis=2) > BROAD) & (hue > HUE)
    shifted = imaging.opening(shifted & ~rim & ~ignored, 2.0)
    out, found = owner.copy(), []
    for part, loose, small in (
        (odd, np.where(bare, own > bold - 0.1 * OTHER, own > 0.6 * OTHER), least),
        (shifted & ~odd, shifted | (own > BROAD) & ~bare, 8 * least),
    ):
        _collect(
            part,
            loose & ~ignored,
            small,
            lab,
            owner,
            tones,
            present,
            out,
            found,
            least,
            faint,
            apart,
        )
    added, room = [], owner.size
    for tone, places, size in sorted(found, key=lambda v: -v[2]):
        # A color of its own is worth a thread change from a few square millimeters on.
        # Scattered crumbs on the ground are dirt.
        inside = sum(n for _, _, n, bed in places if bed)
        large = size / len(places) >= 4 * least
        if size < max(4 * least, 0.0003 * room) or not (large or inside > 0.5 * size):
            continue
        if size < SPOTS * room and _only_light(tone, tones[0]):
            pale = sum(int(faint[spot][area].sum()) for spot, area, _, _ in places)
            # The shadow of an edge, or worn cloth. A person sees it in the list. If it
            # stands out a little more, it stays with the closest thread.
            if pale > 0.5 * size or np.linalg.norm(tone - tones[0]) < NEAR:
                continue
        if len(added) >= new or len(centers) - 1 >= most + 2:
            break
        for spot, area, _, _ in places:
            out[spot][area] = len(centers)
        centers = np.vstack([centers, tone[None].astype(centers.dtype)])
        rgb_ = _rgb(tone[None, None])[0, 0]
        added.append(([int(round(float(v))) for v in rgb_], size))
    return out, centers, added


def _scattered(owner, centers, least, end=None):
    """Give up a thread that would only sew specks and rims of a color close to others.

    Nobody changes the thread for the pale seam between a petal and the cloth. Threads
    from number `end` on are never given up.
    """
    out = owner.copy()
    present = np.flatnonzero(np.bincount(owner.ravel(), minlength=len(centers)))
    for k in present[present > 0].tolist():
        if end is not None and k >= end:
            break
        mine = owner == k
        solid = imaging.erode(mine, 1.0).sum()
        # What a new thread leaves over is no design of its own, however compact.
        sure = 0.25 if end is None else 0.75
        if mine.sum() >= 120 * least or solid > max(least, sure * mine.sum()):
            continue
        away = np.linalg.norm(centers - centers[k], axis=1)
        others = [v for v in present.tolist() if v != k and (out == v).any()]
        best = min(others, key=lambda v: away[v])
        # The more of it there is, the closer the other color has to be.
        if away[best] < (OTHER if mine.sum() < 40 * least else 0.75 * OTHER):
            out[mine] = best
    return out


def _blurred(rgb, owner, centers):
    """Give the blur of thin lines back to the thread of these lines.

    A line of one picture pixel mixes with the cloth. A whole lattice of such lines then
    looks like a thread of its own, halfway between its paint and the cloth. Such a
    thread is thin everywhere, and it lies between its paint and the cloth. The ridge of
    each line is the paint, and what is paler beside the ridge is cloth.
    """
    lab = _lab(rgb).astype(np.float32)
    used = [k for k in range(1, len(centers)) if (owner == k).any()]
    tone = {
        k: np.median(lab[owner == k], axis=0) for k in [0, *used] if k or 0 in owner
    }
    if 0 not in tone:
        return owner
    out = owner.copy()
    for k in used:
        mine = owner == k
        mixes = []
        for j in used:
            way = tone[j] - tone[0]
            size = float(way @ way)
            if j == k or size < OTHER**2:
                continue
            part = float((tone[k] - tone[0]) @ way) / size
            off = float(np.linalg.norm(tone[k] - tone[0] - part * way))
            if 0.2 < part < 0.75 and off < 14:
                mixes.append((off, j))
        if not mixes:
            continue
        deep = imaging.distance(mine, limit=6)[mine]
        off, j = min(mixes)
        near = mine & imaging.dilate(owner == j, 2.5)
        way = tone[j] - tone[0]
        part = ((lab - tone[0]) @ way).astype(np.float32)
        between = (
            off < 8
            and float((tone[k] - tone[0]) @ way) < 0.5 * float(way @ way)
            and _only_light(tone[k], tone[0])
            and _lined(mine, owner == j, part / float(way @ way))
        )
        if not between and ((deep > 2.5).mean() > 0.15 or (deep > 1.4).mean() > 0.5):
            continue
        bare = mine & imaging.dilate(owner == 0, 1.5)
        # A pink stripe between red ones touches no cloth. It is a thread of its own.
        if not between and (
            near.sum() < 0.5 * mine.sum() or bare.sum() < 0.2 * mine.sum()
        ):
            continue
        # A piece on its own, such as a stamp on the cloth, keeps the thread.
        labels, counts = imaging.components(mine, limit=400000)
        met = np.bincount(labels[near], minlength=len(counts))
        lines = met > 0
        lines[0] = False
        lines = lines[labels]
        ridge = part >= 0.8 * imaging.window_max(np.where(mine, part, 0), 1)
        out[lines & ridge] = j
        out[lines & ~ridge] = 0
        rest = out == k
        if 0 < rest.sum() < SPOTS * rest.size:
            # A few pieces that are only another light on the cloth are no thread.
            left = np.median(lab[rest], axis=0)
            if np.linalg.norm(left - tone[0]) < NEAR and _only_light(left, tone[0]):
                out[rest] = 0
    return out


def _lined(mine, lines, part):
    """Whether an area is what lies between fine lines, and no paint of its own.

    The cells of a drawn lattice are lit by the lines around them. Seen closely they
    look like broad areas, but lines run all through them and none of them is far away.
    `part` tells how far each pixel is on the way from the cloth to the lines.
    """
    crest = imaging.window_max(np.where(mine, part, 0).astype(np.float32), 3)[mine]
    close = imaging.dilate(lines, 4.0)[mine]
    return float((crest > 0.6).mean()) >= 0.8 and float(close.mean()) >= 0.6


def _cloth_between(rgb, owner, centers, seen, least, margin=3.0):
    """Cloth that a thread took because it lies between shapes of about its tone.

    Navy cloth between dark red flowers is nearly as dark as the shade of their thread.
    Smoothing and the colors of the neighbors then close the gap. An area belongs to the
    cloth if nothing drawn is visible in it and its own color is that of the cloth. Rims
    are blends and prove nothing, so only areas with a middle of their own go back.
    """
    taken = (owner > 0) & ~seen
    if not taken.any() or not (owner == 0).any():
        return np.zeros(owner.shape, dtype=bool)
    lab = imaging.gaussian(_lab(rgb).astype(np.float32), 0.6)
    tones = _lab(_tones(rgb, owner, range(len(centers)), centers))
    own = np.linalg.norm(lab - tones[owner], axis=2)
    cloth = np.linalg.norm(lab - tones[0], axis=2)
    middle = imaging.opening(taken & (cloth + margin < own), 1.0)
    part = imaging.dilate(middle, 1.0) & taken & (cloth < own)
    labels, sizes = imaging.components(part, limit=400000)
    large = sizes >= least
    large[0] = False
    return large[labels]


def _pale_lines(rgb, owner, centers, faint, least, most):
    """A thread of its own for pale lines that got the thread of something brighter.

    Gray stems between white flowers are too thin to show their color in an even area,
    so they went to the white thread. All of them together show it on their crests.
    """
    lab = _lab(rgb).astype(np.float32)
    enough = max(40 * least, 0.003 * owner.size)
    out = owner.copy()
    for k in range(1, len(centers)):
        mine = owner == k
        pale = mine & faint
        if min(pale.sum(), (mine & ~faint).sum()) < enough:
            continue
        away = np.linalg.norm(lab - centers[0], axis=2)
        crest = pale & (away >= 0.9 * imaging.window_max(np.where(pale, away, 0), 1))
        if crest.sum() < 0.1 * enough:
            continue
        tone = np.median(lab[crest], axis=0)
        gap = np.linalg.norm(centers - tone, axis=1)
        gap[[v for v in range(len(centers)) if not (owner == v).any()]] = np.inf
        bright = np.median(lab[mine & ~faint], axis=0)
        own = float(np.linalg.norm(bright - tone))
        if own < OTHER or gap[0] < 0.5 * OTHER:
            continue
        gap[[0, k]] = np.inf
        best = int(gap.argmin())
        if gap[best] >= 0.6 * OTHER:
            if len(centers) - 1 >= most + 2:
                continue
            best = len(centers)
            centers = np.vstack([centers, tone[None].astype(centers.dtype)])
        # The rim of a white flower is as pale as a stem, but white is right beside it.
        middle = np.linalg.norm(np.stack([tone, bright]) - centers[0], axis=1).mean()
        pale = mine & (imaging.window_max(np.where(mine, away, 0), 2) < middle)
        labels, counts = imaging.components(pale, limit=400000)
        whole = counts >= least
        whole[0] = False
        out[whole[labels]] = best
    return out, centers


def _collect(
    part, loose, small, lab, owner, tones, present, out, found, least, faint, apart
):
    """Sort areas by color: to a thread that fits, or to `found` as a new color."""
    labels, counts = imaging.components(part, limit=400000)
    known = present.copy()
    known[0] = False
    ys, xs = np.nonzero(labels)
    order = np.argsort(labels[ys, xs], kind="stable")
    ys, xs = ys[order], xs[order]
    ends = np.cumsum(counts[1:])
    for k in (np.argsort(-counts[1:], kind="stable") + 1).tolist():
        if counts[k] < 0.4 * small:
            break
        y, x = (v[ends[k - 1] - counts[k] : ends[k - 1]] for v in (ys, xs))
        spot = (
            slice(max(0, y.min() - 3), y.max() + 4),
            slice(max(0, x.min() - 3), x.max() + 4),
        )
        core = labels[spot] == k
        area = imaging.dilate(core, 1.5) & loose[spot] | core
        # Thin remains between two shapes are their blend.
        deep = imaging.distance(np.pad(area, 1), limit=6)[1:-1, 1:-1]
        if area.sum() < small or deep.max() < 1.9:
            continue
        # The middle shows the color as it is. The rim is blended.
        full = (deep > 1.4) & core
        solid = full.sum() >= max(12, least) and deep.max() > 2.5
        tone = np.median(lab[spot][full if full.sum() >= 6 else core], axis=0)
        away = np.linalg.norm(tones - tone, axis=1)
        away[~known] = np.inf
        best = int(away.argmin())
        mine = int(np.bincount(owner[spot][core]).argmax())
        if best != mine and away[best] < 0.6 * OTHER:
            out[spot][area] = best
            continue
        ring = np.bincount(owner[spot][imaging.dilate(area, 2.0) & ~area])
        near = np.flatnonzero(ring)
        beside = tones[[v for v in {*near.tolist(), mine} if present[v]]]
        if not solid and len(beside) > 1:
            # Light mixes in RGB. Between two strong hues that is far off in Lab.
            seen_as = _rgb(np.vstack([beside, tone])[None])[0]
            if _mixture(tone, beside) or _mixture(seen_as[-1], seen_as[:-1], 18.0):
                continue
        shade = [tones[v] for v in {mine, 0}]
        if faint[spot][core].mean() > 0.5:
            # A shadow on the cloth has no clear edge.
            shade = [tones[mine]] if mine else []
        if any(
            _one_hue(tone, t) and np.linalg.norm(tone - t) < 2 * apart for t in shade
        ):
            # Light and shadow on one thread, or on the cloth.
            continue
        bed = bool(len(ring)) and ring[0] < 0.5 * ring.sum()
        size = int(area.sum())
        for one in found:
            if np.linalg.norm(one[0] - tone) < 0.7 * OTHER:
                one[1].append((spot, area, size, bed))
                one[2] += size
                break
        else:
            found.append([tone, [(spot, area, size, bed)], size])


def _only_light(tone, ground):
    """Whether a pale spot is the cloth in another light, and no paint.

    A shadow is a darker cloth, with the same hue. A worn place is a grayer one. The pale
    paint of a bud has a hue that the cloth does not have.
    """
    light, *hue = np.abs(tone - ground)
    if float(light) > 1.3 * float(np.hypot(*hue)):
        return True
    return float(np.hypot(*tone[1:])) < 0.8 * float(np.hypot(*ground[1:]))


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


def _spools(rgb, owner, colors, seen, faint=None, limit=10.0):
    """Thread to load for each color, close to what the picture shows on the whole.

    The darkest middle of a fine pen line is no color that anyone sees. A thread may
    differ from the usual visible color of its lines by at most `limit` in Lab.
    """
    out = colors.copy()
    for k in range(1, len(colors)):
        mine = (owner == k) & seen
        if mine.sum() < 12:
            continue
        pale = faint is not None and faint[mine].mean() > 0.5
        if faint is not None and not pale:
            # The faint parts of a line do not decide which thread it gets.
            mine &= ~faint
        # The rim of an area is blended with the cloth, and a fine line is all rim.
        solid = imaging.distance(mine, limit=4) > 2
        if solid.sum() >= 40:
            mine = solid
        usual = np.median(rgb[mine], axis=0).astype(np.float32)
        if pale:
            # What was read as uneven light moved a pale color toward the cloth.
            out[k] = usual
            continue
        gap = float(np.linalg.norm(_lab(usual[None]) - _lab(colors[k][None])))
        away = [float(np.abs(c - colors[0]).max()) for c in (colors[k], usual)]
        if faint is not None and faint[owner == k].any() and away[0] < away[1]:
            # The faint parts pulled the color of this thread toward the cloth.
            out[k] = usual
        elif gap > limit:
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
