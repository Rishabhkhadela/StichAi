"""Artwork to object graph. Every rule is geometric and is recorded with its reason.

No artwork name, sample hash or fixed palette is used here. Anything this module
cannot decide is marked for confirmation, and nothing visible is dropped in silence.
"""

import hashlib
import io
import math
from dataclasses import asdict, dataclass, replace

import numpy as np
from PIL import Image
from shapely import STRtree, affinity, buffer, contains_xy, linestrings
from shapely.geometry import LineString, MultiLineString, MultiPolygon, Point, Polygon
from shapely.ops import linemerge, unary_union

from . import (
    folds,
    grids,
    imaging,
    linework,
    necks,
    painted,
    picked_areas,
    rings,
    source_direction,
    stroke_graph,
)
from . import mesh as open_grid
from .layer_order import SOLID_PART
from .object_graph import (
    EmbroideryObject,
    Evidence,
    Intent,
    ObjectGraph,
    Relation,
    Stroke,
    polygon_record,
)
from .object_order import CROWD, LARGE
from .ruling import straighten
from .source_audit import open_shares, thread_tones, unlisted

UP = 4
# Half a thread width in millimeters. Above it a pixel is too coarse for reading colors,
# and then they are read from a finer picture, up to the second value.
COARSE, FINE = 0.2, 0.16
# Pixels of that finer picture. It is only read, so it needs less memory than tracing.
READING = 2_000_000
# Share of the visible artwork without thread from which a picture is read once more, with
# pixels of `DETAIL` millimeters. Up to `AGAIN` objects there is time for that.
SPARSE, DETAIL, AGAIN = 0.018, 0.1, 900
# A finer picture also shows grain and shades. It has to leave clearly less open.
MUCH = 0.85
# A thread this far from the picture gets the shade that the picture shows. The audit
# refuses a little more than that.
SHADE = 14.0


@dataclass(frozen=True)
class InterpretConfig:
    width_mm: float = 96.0
    height_mm: float | None = None
    crop: tuple[int, int, int, int] | None = None
    exclude: tuple[tuple[int, int, int, int], ...] = ()
    panel: int | None = None
    max_inks: int = 12
    line_width: float = 1.15
    satin_width: float = 6.6
    # Where the picture shows folds, satin columns lie side by side. Such a column may
    # be wider, because every throw above 6 mm is split into shorter stitches.
    fold_satin_width: float = 12.0
    satin_floor: float = 0.7
    smallest_area: float = 0.35
    smallest_opening: float = 0.3
    tuck: float = 0.35
    detect_frames: bool = True
    max_objects: int = 2000
    # "auto" decides from the picture. "hue" reads shaded thread or print on pale cloth,
    # "colors" reduces a painting, scan or photo on any ground to solid thread colors.
    color_reading: str = "auto"
    # "few" joins light and dark shades of one color. "close" keeps them as threads of
    # their own, which shows more of a shaded picture and needs more spools.
    shades: str = "few"
    # Colors of the picture as red, green, blue. `ground` is bare cloth, and `around` is
    # what surrounds the artwork in a photo. None finds them in the picture.
    ground: tuple[int, int, int] | None = None
    around: tuple[int, int, int] | None = None
    # What a person marked as artwork or as cloth. See `picked_areas`.
    areas: tuple[dict, ...] = ()
    # Also sew dots of an outline color that no line meets. Shaded thread leaves such
    # spots as well, so a person has to ask for them.
    loose_dots: bool = False

    def __post_init__(self):
        object.__setattr__(self, "areas", picked_areas.checked(self.areas))
        for k in ("ground", "around"):
            v = getattr(self, k)
            if v is None:
                continue
            if len(v) != 3 or any(type(c) is not int or not 0 <= c <= 255 for c in v):
                raise ValueError(f"invalid {k} color")
        if self.color_reading not in ("auto", "hue", "colors"):
            raise ValueError("invalid color_reading")
        if self.shades not in ("few", "close"):
            raise ValueError("invalid shades")
        for k in (
            "width_mm",
            "line_width",
            "satin_width",
            "fold_satin_width",
            "satin_floor",
            "smallest_area",
            "smallest_opening",
        ):
            v = getattr(self, k)
            if type(v) not in (int, float) or not math.isfinite(v) or v <= 0:
                raise ValueError("invalid " + k)
        if not 2 <= self.width_mm <= 400 or not 0 <= self.tuck <= 1:
            raise ValueError("invalid interpretation size")


class _Frame:
    """Pixel to millimeter mapping. Y points up and the origin is the center."""

    def __init__(self, bounds, width_mm, height_mm=None):
        x0, y0, x1, y1 = bounds
        scale = width_mm / (x1 - x0)
        if height_mm:
            scale = min(scale, height_mm / (y1 - y0))
        self.scale = scale
        self.cx, self.cy = (x0 + x1) / 2, (y0 + y1) / 2

    def point(self, x, y):
        return (x - self.cx) * self.scale, (self.cy - y) * self.scale

    def shape(self, g):
        s = self.scale
        return affinity.affine_transform(g, [s, 0, 0, -s, -self.cx * s, self.cy * s])


def _open(raw):
    im = Image.open(io.BytesIO(raw))
    if im.width * im.height > 16_000_000:
        raise ValueError("image has too many pixels")
    im.load()
    if im.mode in ("RGBA", "LA", "P"):
        rgba = im.convert("RGBA")
        base = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        im = Image.alpha_composite(base, rgba)
    return im.convert("RGB")


def _select(im, cfg, notes):
    """Apply the crop, or pick a single artwork card inside a screenshot."""
    if cfg.crop:
        x0, y0, x1, y1 = cfg.crop
        if not (0 <= x0 < x1 <= im.width and 0 <= y0 < y1 <= im.height):
            raise ValueError("the crop lies outside the picture")
        return im.crop(cfg.crop), tuple(cfg.crop)
    panels = imaging.find_panels(im)
    if not panels:
        return im, (0, 0, *im.size)
    if cfg.panel is not None:
        if not 0 <= cfg.panel < len(panels):
            raise ValueError("unknown artwork panel")
        box = panels[cfg.panel].box
    elif len(panels) == 1:
        box = panels[0].box
        notes.append("one artwork card was found and its page background was ignored")
    else:
        raise ValueError(f"{len(panels)} separate artworks found. Choose one of them")
    # Stay clear of the rounded card edge and its shadow.
    inset = 4
    box = (box[0] + inset, box[1] + inset, box[2] - inset, box[3] - inset)
    return im.crop(box), box


def _reduce(im, notes, limit=700):
    """Bound work on large inputs. Lines stay several samples wide."""
    room = imaging.MAX_PIXELS // UP**2
    if max(im.size) <= limit and im.width * im.height <= room:
        return im, 1.0
    # One pixel less on each side, because rounding must not pass the limit.
    k = min(
        limit / max(im.size), (math.sqrt(room) - 1) / math.sqrt(im.width * im.height)
    )
    notes.append(f"image was reduced to {k:.2f} of its size for tracing")
    size = (round(im.width * k), round(im.height * k))
    return im.resize(size, Image.Resampling.LANCZOS), k


def _finer(whole, im, k, cfg, coarse=COARSE, fine=FINE):
    """A larger version of `im` for reading colors, with its scale.

    Tracing has a fixed budget, so a pixel covers more of the cloth the larger a design
    is. Reading the colors needs far less memory, and the tracing grid takes its edges
    from there. Only very crowded pictures are read again like this. In a sketch or a
    photograph a finer picture also shows the grain, which then costs more than it gives.
    """
    pixel = cfg.width_mm / im.width
    if k >= 1 or pixel <= coarse:
        return im, k
    room = READING / (whole.width * whole.height)
    scale = min(1.0, k * pixel / fine, math.sqrt(room))
    if scale < 1.1 * k:
        return im, k
    size = round(whole.width * scale), round(whole.height * scale)
    return whole.resize(size, Image.Resampling.LANCZOS), scale


def _solid_colors(
    im, cfg, skip, flat, corner=(0, 0), scale=1.0, whole=None, detail=False
):
    """Reading of a painting, scan or photo as solid colors, or None.

    The planes of the result are finer than `im` when that is needed, see `_finer`.
    """
    named = cfg.ground or cfg.around or cfg.areas
    if cfg.color_reading == "hue":
        if named:
            raise ValueError("a named ground needs the reading as solid colors")
        return None
    if cfg.color_reading == "auto" and not named and not painted.wanted(im, flat, skip):
        return None
    most = int(0.8 * cfg.max_objects)
    if detail:
        im, scale = _finer(whole, im, scale, cfg, DETAIL, DETAIL)
        skip = _skipped(cfg, scale)
    solid = _read_colors(im, cfg, skip, corner, scale, most)
    if solid and whole is not None and len(solid.shapes) > most:
        # Seen too coarsely, thin shapes fall apart and count several times.
        im, finer = _finer(whole, im, scale, cfg)
        if finer != scale:
            skip = _skipped(cfg, finer)
            solid = _read_colors(im, cfg, skip, corner, finer, most)
    if solid and len(solid.shapes) > cfg.max_objects:
        # Large shapes are divided later on, so some room is kept.
        keep = int(0.85 * cfg.max_objects)
        area = float(solid.shapes[keep]) * (cfg.width_mm / im.width) ** 2
        area = math.ceil(20 * area + 1) / 20
        error = TooManyShapes(
            f"more than {cfg.max_objects} objects: this picture has "
            f"{len(solid.shapes)} separate shapes that are large enough to sew at this "
            f"size. A smallest area of {area:g} mm² would keep about {keep} of them"
        )
        error.smallest_area = area
        raise error
    return solid


def _read_colors(im, cfg, skip, corner, scale, most):
    outside, inside = painted.smallest_pixels(
        cfg.width_mm / im.width, cfg.smallest_area
    )
    return painted.read(
        im,
        exclude=skip,
        max_colors=cfg.max_inks,
        smallest_px=outside,
        inner_px=inside,
        # Chosen by hand, this reading also sews what hardly differs from the ground.
        pale=cfg.color_reading == "colors",
        ground=cfg.ground,
        around=cfg.around,
        # Shapes that touch are divided later on. One in five becomes two.
        most=most,
        areas=picked_areas.masks(cfg.areas, im.size, scale, corner),
        apart=painted.CLOSE if cfg.shades == "close" else painted.APART,
    )


FULL = "the design has as many objects as allowed, so this dot is only listed"


class TooManyShapes(ValueError):
    """The picture has more shapes than one design may hold.

    `smallest_area` is the setting that would keep the larger ones. It is a proposal.
    Nothing is left out unless a user chooses that value.
    """

    smallest_area = None


def _lightness(im):
    """Tone from dark 0 to light 1, for the direction of visible thread."""
    rgb = np.asarray(im.convert("RGB")).astype(np.float32) / 255
    return rgb @ np.array([0.299, 0.587, 0.114], dtype=np.float32)


def prepared_picture(raw, cfg=None):
    """The picture as solid colors, as `interpret` uses it, or None for other readings.

    For review only. The comparison with the source never reads it.
    """
    cfg = cfg or InterpretConfig()
    im = _open(raw)
    whole, box = _select(im, cfg, [])
    im, k = _reduce(whole, [])
    skip = _skipped(cfg, k)
    flat = imaging.flat_art(im, exclude=skip, max_colors=cfg.max_inks)
    solid = _solid_colors(im, cfg, skip, flat, box[:2], k, whole)
    art = solid.art if solid else flat
    if art is None:
        return None
    tones = np.array(art.palette, dtype=np.float32)
    out = np.tensordot(art.coverage, tones, axes=(0, 0))
    return Image.fromarray(np.clip(out + 0.5, 0, 255).astype(np.uint8))


def _skipped(cfg, k):
    return [tuple(round(v * k) for v in box) for box in cfg.exclude]


def _halo(mask, others, up):
    """True when a color exists only as a thin seam between two other colors."""
    # Half resolution is enough for a yes or no answer.
    mask, others = mask[::2, ::2], others[::2, ::2]
    core = imaging.opening(mask, 0.8 * up)
    kept = core.sum() / max(1, mask.sum())
    if kept >= 0.35:
        return False
    near = imaging.dilate(others, 1.1 * up)
    return (mask & near).sum() / max(1, mask.sum()) > 0.75


def _masks(field, inks):
    """One mask per thread. Seam colors join the neighbor they blend from."""
    up = np.stack(
        [
            np.clip(
                imaging.resize(imaging.gaussian(field.absorbance[..., k], 0.45), UP),
                0,
                1,
            )
            for k in range(3)
        ],
        axis=-1,
    )
    density = up.max(axis=2)
    drawn = _drawn(density, field.absorbance)
    names = list(range(len(inks)))
    patches = {}
    tint = imaging._tint(up)
    while True:
        layers = imaging.ink_layers(
            up, [inks[i] for i in names], blend=2 * UP, tint=tint
        )
        for slot, i in enumerate(names):
            if i in patches:
                layers[slot] = np.where(patches[i], layers[slot], 0)
        # Neighboring samples vote, so thread texture does not split one color.
        layers = np.stack([imaging.gaussian(v, 0.8 * UP) for v in layers])
        owner = np.where(drawn, layers.argmax(axis=0), -1)
        if len(names) < 3:
            break
        seam = None
        for slot in sorted(range(len(names)), key=lambda s: inks[names[s]].share):
            mask = owner == slot
            if names[slot] in patches:
                continue
            if not mask.any() or _halo(mask, (owner >= 0) & ~mask, UP):
                seam = slot
                break
        if seam is None:
            break
        patch = _patch(owner == seam, UP)
        if patch is not None and inks[names[seam]].hue is None:
            # Deep shade has no hue either. Little black beside color is shade.
            if patch.sum() < 0.03 * drawn.sum():
                patch = None
        if patch is None:
            names.pop(seam)
        else:
            # A real area of this thread exists. Only its thin seams go elsewhere.
            patches[names[seam]] = patch
    return density, drawn, owner, names


def _drawn(density, absorbance):
    """Where thread or print covers the ground, at `UP` samples per pixel.

    The threshold is half way between a line and its surroundings. Between two close
    lines the ground never gets fully pale, so its own darkness counts as well.
    """
    peak = imaging.gaussian(imaging.window_max(density, 2 * UP), UP)
    base = density > np.maximum(0.16, 0.5 * peak)
    other = imaging.resize(imaging.other_thread(absorbance), UP) > 0.5
    base |= other & (density > 0.25)
    core = imaging.opening(base[::2, ::2], 1.6 * UP / 2)
    if core.sum() <= 0.06 * base[::2, ::2].sum():
        # Printed lines have no thread shine. Every dip between them is a gap.
        return base & ~_dips(density, peak)
    strength = np.asarray(absorbance).max(axis=2)
    way, _ = imaging.orientation(strength)
    calm = imaging.resize(imaging.along_lines(strength, way, 4.0), UP)
    gaps = _dips(calm, imaging.gaussian(imaging.window_max(calm, 2 * UP), UP))
    # Smoothing may run over a crossing line or pale thread. The picture decides there.
    gaps &= base & ~other & (density < 0.72 * peak)
    # Shine on thread comes in short patches. A gap between lines runs on.
    labels, counts = imaging.components(gaps)
    wide = imaging.peaks(labels, imaging.distance(gaps, limit=4 * UP), len(counts))
    run = counts / np.maximum(2 * wide, 1)
    keep = (run >= 12 * UP) & (run >= 5 * 2 * wide)
    keep[0] = False
    return base & ~keep[labels]


def _dips(density, peak):
    low = imaging.gaussian(imaging.window_min(density, UP), 0.5 * UP)
    return (low < 0.72 * peak) & (density <= 0.5 * (peak + low))


def _spools(im, inks, names, owner, black, inside):
    """Thread colors as seen in the middle of each thread, away from every edge."""
    rgb = np.asarray(im)
    small = owner[UP // 2 :: UP, UP // 2 :: UP]
    out = list(inks)
    for slot, i in enumerate(names):
        if slot == black:
            continue
        core = imaging.erode(small == slot, 1.6)
        if inside is not None:
            core &= inside
        if core.sum() >= 80:
            tone = np.median(rgb[core], axis=0)
            out[i] = replace(inks[i], rgb=tuple(int(round(float(v))) for v in tone))
    return tuple(out)


def _early_hoop(field, inks):
    """Find a hoop before the thread colors are final. Works on source pixels.

    Returns (mask of the inside, hoop record in `UP` samples) or None.
    """
    layers = imaging.ink_layers(imaging.gaussian(field.absorbance, 0.6), inks)
    owner = np.where(field.strength > 0.22, layers.argmax(axis=0), -1)
    parts = [g for k in range(len(inks)) for g in _polygons(owner == k, 12.0)]
    found = _hoop([affinity.scale(g, UP, UP, origin=(0, 0)) for g in parts])
    if not found:
        return None
    (cx, cy), r, _ = found
    h, w = owner.shape
    yy, xx = np.mgrid[0:h, 0:w] + 0.5
    return np.hypot(xx * UP - cx, yy * UP - cy) < 0.93 * r, found


def _even_lines(owner, black, field, inks, line):
    """Give every thin line one thread along its whole length, black included.

    A line is only a few pixels wide and the picture stores its color coarsely. Single
    pixels therefore waver between threads. The full line does not.
    """
    drawn = owner >= 0
    wide = imaging.opening(drawn, 0.7 * line)
    slim = drawn & ~imaging.dilate(wide, 1.5)
    slim, _ = imaging.drop_small(slim, 20 * UP)
    if not slim.any():
        return owner
    graph = stroke_graph.build(slim, smoothing=2.0, minimum_pixels=20)
    tone = np.asarray(field.absorbance)
    depth = tone.max(axis=2)
    slots = [k for k in range(len(inks)) if k != black]
    hues = np.array([inks[k].hue for k in slots])

    def verdict(look):
        hue, tint = imaging._tint(look.mean(axis=0)[None])
        off = np.abs((hues - hue[0] + 180) % 360 - 180)
        return black if tint[0] < imaging.NEUTRAL else slots[int(off.argmin())]

    paint = np.full(owner.shape, -1)
    h, w = owner.shape
    chains = _chains(graph.strokes)
    known, short = {}, {}
    for n, s in enumerate(graph.strokes):
        p = np.array(s.points)
        i = (
            np.clip(p[:, 1].astype(int), 0, h - 1),
            np.clip(p[:, 0].astype(int), 0, w - 1),
        )
        x = np.clip(p[:, 0] / UP - 0.5, 0, tone.shape[1] - 1.001)
        y = np.clip(p[:, 1] / UP - 0.5, 0, tone.shape[0] - 1.001)
        weight = imaging.bilinear(depth, x, y)
        core = weight >= np.quantile(weight, 0.4)
        look = np.stack(
            [imaging.bilinear(tone[..., k], x, y)[core] for k in range(3)], axis=1
        )
        if s.length < 6 * UP:
            short[n] = i, look
            continue
        paint[i] = known[n] = verdict(look)
    for n, (i, look) in short.items():
        # Too short for a mean color. Read it with the line that it continues.
        near = owner[i]
        near = near[near >= 0]
        whole = [short[m][1] if m in short else None for m in chains[n]]
        if len(whole) > 1:
            sure = [known[m] for m in chains[n] if m in known]
            parts = np.concatenate([v for v in whole if v is not None])
            if sure:
                paint[i] = np.bincount(sure).argmax()
            else:
                paint[i] = verdict(parts)
        elif len(near):
            paint[i] = np.bincount(near).argmax()
    paint[~slim] = -1
    # Spread each verdict across the width of its line.
    for _ in range(int(0.7 * line) + 3):
        for axis, step in ((0, 1), (0, -1), (1, 1), (1, -1)):
            near = np.roll(paint, step, axis=axis)
            paint = np.where(slim & (paint < 0) & (near >= 0), near, paint)
    return np.where(paint >= 0, paint, owner)


# Lines vary around their usual width. Up to this share more is still the same pen.
PEN = 1.3


def _pen(mask):
    """Usual width of the lines in a drawing, in samples. Zero without a drawing."""
    graph = stroke_graph.build(mask, smoothing=2.0, minimum_pixels=20)
    widths = [w for s in graph.strokes for w in s.widths]
    return float(np.median(widths)) if len(widths) > 50 else 0.0


# One satin network up to this length stays easy to route, to check and to edit.
LONGEST_SATIN = 420.0


def _portions(strokes, longest):
    """Divide a connected drawing at its junctions into connected parts.

    Complete side branches stay together, so a part ends where it started and the
    next part can go on from the same junction.
    """
    size = [math.fsum(map(math.dist, s.points, s.points[1:])) for s in strokes]
    if sum(size) <= longest:
        return [list(range(len(strokes)))]
    at = {}
    for n, s in enumerate(strokes):
        for k in {s.a, s.b}:
            at.setdefault(k, []).append(n)
    out, used, seen = [], set(), set()

    def walk(root):
        """Sizes of all branches, without recursion. Full ones leave as a part."""
        order, stack, seen_ = [], [(root, None)], {root}
        while stack:
            node, via = stack.pop()
            order.append((node, via))
            for n in at[node]:
                if n in used or n == via:
                    continue
                used.add(n)
                other = strokes[n].b if strokes[n].a == node else strokes[n].a
                if other in seen_:
                    loose.setdefault(node, []).append(n)
                    continue
                seen_.add(other)
                above[other] = (node, n)
                stack.append((other, n))
        seen.update(seen_)
        return order

    for root in at:
        if root in seen:
            continue
        above, loose = {}, {}
        held = {}
        for node, _ in reversed(walk(root)):
            mine = held.pop(node, [])
            mine.append(loose.get(node, []))
            group, total = [], 0.0
            for branch in sorted(mine, key=lambda b: sum(size[n] for n in b)):
                length = sum(size[n] for n in branch)
                if group and total + length > longest:
                    out.append(group)
                    group, total = [], 0.0
                group = group + branch
                total += length
            if node in above:
                up, n = above[node]
                if total + size[n] > longest and group:
                    out.append(group)
                    group = []
                held.setdefault(up, []).append([*group, n])
            elif group:
                out.append(group)
    return [sorted(v) for v in out]


def _chains(strokes, turn=20.0):
    """For every stroke, the strokes that continue it straight across junctions."""
    ends = {}
    for n, s in enumerate(strokes):
        p = np.array(s.points)
        for node, line in ((s.a, p), (s.b, p[::-1])):
            far = line[np.hypot(*(line - line[0]).T) <= 3 * UP][-1]
            v = far - line[0]
            size = float(np.hypot(*v))
            if size > 0:
                ends.setdefault(node, []).append((n, v / size))
    group = list(range(len(strokes)))

    def find(k):
        while group[k] != k:
            group[k] = group[group[k]]
            k = group[k]
        return k

    for around in ends.values():
        pairs = []
        for i, (a, u) in enumerate(around):
            for b, v in around[i + 1 :]:
                bend = math.degrees(math.acos(float(np.clip(-(u @ v), -1, 1))))
                if a != b and bend <= turn:
                    pairs.append((round(bend, 6), a, b))
        used = set()
        for _, a, b in sorted(pairs):
            if a not in used and b not in used:
                used |= {a, b}
                group[find(a)] = find(b)
    members = {}
    for k in range(len(strokes)):
        members.setdefault(find(k), []).append(k)
    return [members[find(k)] for k in range(len(strokes))]


def _patch(mask, up):
    """Area where a seam color is a thread of its own, or None.

    A blend between two threads is one or two pixels wide. A patch that holds a disc
    of three pixels cannot be a blend.
    """
    core, _ = imaging.drop_small(imaging.opening(mask, 1.5 * up), 12 * up * up)
    return imaging.dilate(core, 0.75 * up) if core.any() else None


def _flat_masks(flat, size):
    """One mask per exact color, with subpixel edges from the color coverage.

    `size` is that of the traced picture. The planes may be finer.
    """
    if flat.coverage.shape[1:] == size[::-1]:
        cover = np.stack([imaging.resize(v, UP) for v in flat.coverage])
    else:
        grid = size[0] * UP, size[1] * UP
        cover = np.stack(
            [
                np.asarray(Image.fromarray(v).resize(grid, Image.Resampling.BICUBIC))
                for v in flat.coverage
            ]
        )
    drawn = cover[0] < 0.5
    owner = np.where(drawn, cover[1:].argmax(axis=0), -1)
    total = float(flat.coverage[1:].sum())
    inks = tuple(
        imaging.Ink(
            "ink-%02d" % i,
            rgb,
            None,
            round(float(flat.coverage[i + 1].sum()) / total, 6),
        )
        for i, rgb in enumerate(flat.palette[1:])
    )
    return inks, np.clip(1 - cover[0], 0, 1), drawn, owner


def _below_lines(mask, line, broad):
    """Where a color area runs on below a thin black line that crosses it.

    The color must show on both sides. The added part lies wholly below the line.
    Thin colored lines are joined later, one by one, along their own direction.
    """
    slim = line & ~imaging.opening(line, 2.2 * UP)
    solid = imaging.opening(mask, broad)
    return imaging.closing(solid, 2.0 * UP) & slim & ~mask


def _blackness(field, ink):
    """Strength of black alone, so that a black line shows on top of any color."""
    least = field.absorbance.min(axis=2) / max(0.2, 1 - max(ink.rgb) / 255)
    return np.clip(imaging.resize(imaging.gaussian(least, 0.45), UP), 0, 1)


def _clean(mask, up, opening_px):
    """Remove pixel crumbs that no thread could show. Real open spaces are kept."""
    mask, filled = imaging.fill_small_holes(mask, max(2, int(opening_px)))
    mask, crumbs = imaging.drop_small(mask, max(2, int(0.8 * up * up)))
    return mask, filled, crumbs


def _polygons(mask, minimum=4.0):
    field = imaging.gaussian(mask.astype(np.float32), 1.6) - 0.5
    out = []
    for g in imaging.field_polygons(field, 0.0, minimum_area=minimum):
        g = g.simplify(0.35)
        if g.is_valid and g.geom_type == "Polygon" and not g.is_empty:
            out.append(g)
        else:
            g = g.buffer(0)
            out += [
                p
                for p in getattr(g, "geoms", [g])
                if p.geom_type == "Polygon" and p.area > minimum
            ]
    return out


def _corners(g, *, side=3.0 * UP, reach=7.0 * UP):
    """Polygon with rebuilt corners, or None when its sides are not straight."""
    small = math.sqrt(g.area)
    side = min(side, 0.4 * small)
    ring = np.array(g.exterior.simplify(min(0.7 * UP, 0.09 * small)).coords)[:-1]
    if len(ring) < 3:
        return None
    dense = np.array(g.exterior.segmentize(1.0).coords)
    sides = []
    for a, b in zip(ring, np.roll(ring, -1, axis=0)):
        size = float(np.hypot(*(b - a)))
        if size < side:
            continue
        way = (b - a) / size
        off = (dense - a) @ np.array([-way[1], way[0]])
        along = (dense - a) @ way
        trim = min(0.2 * size, 2.0 * UP)
        q = dense[
            (np.abs(off) < min(0.9 * UP, 0.12 * small))
            & (along > trim)
            & (along < size - trim)
        ]
        if len(q) > 3:
            sides.append([way, q, size])
    # A drawn side bends a little. Its parts still run the same way.
    k = 0
    while len(sides) > 3 and k < len(sides):
        a, b = sides[k], sides[(k + 1) % len(sides)]
        turn = math.degrees(math.acos(max(-1.0, min(1.0, float(a[0] @ b[0])))))
        q = np.vstack([a[1], b[1]])
        way, off = _axis(q)
        if turn < 16 and off <= 1.0 * UP:
            way = way if way @ (a[0] * a[2] + b[0] * b[2]) > 0 else -way
            sides[k] = [way, q, a[2] + b[2]]
            del sides[(k + 1) % len(sides)]
            k = 0
        elif turn < 16 and min(a[2], b[2]) < 0.2 * max(a[2], b[2]):
            # The end of a side bends away where its corner is worn.
            del sides[k if a[2] < b[2] else (k + 1) % len(sides)]
            k = 0
        else:
            k += 1
    # A worn corner is a few pixels long. It is not a side of its own.
    while len(sides) > 3:
        k = min(range(len(sides)), key=lambda i: sides[i][2])
        rest = sorted(v[2] for v in sides)[1:]
        if sides[k][2] > 4.2 * UP or sides[k][2] > 0.12 * rest[len(rest) // 2]:
            break
        del sides[k]
    straight = sum(v[2] for v in sides)
    if not 3 <= len(sides) <= 8 or straight < 0.68 * g.exterior.length:
        return None
    lines = []
    for way, q, _ in sides:
        axis, off = _axis(q)
        if off > 1.0 * UP:
            return None
        lines.append((q.mean(axis=0), axis if axis @ way > 0 else -axis))
    corners = []
    for (p, u), (q, v) in zip(lines, lines[1:] + lines[:1]):
        cross = u[0] * v[1] - u[1] * v[0]
        if abs(cross) < math.sin(math.radians(14)):
            return None
        t = ((q - p)[0] * v[1] - (q - p)[1] * v[0]) / cross
        spot = p + t * u
        if g.distance(Point(spot)) > reach:
            return None
        corners.append(spot)
    out = Polygon(corners, [r.coords for r in g.interiors])
    if not out.is_valid or out.symmetric_difference(g).area > 0.3 * g.area:
        return None
    return out


def _axis(q):
    """Main direction of a point set and its largest distance from that line."""
    p = q - q.mean(axis=0)
    way = np.linalg.svd(p, full_matrices=False)[2][0]
    return way, float(np.abs(p @ np.array([-way[1], way[0]])).max())


def _crop_mask(polygon, shape_, margin=4):
    x0, y0, x1, y1 = polygon.bounds
    x0, y0 = max(0, int(x0) - margin), max(0, int(y0) - margin)
    x1 = min(shape_[1], int(math.ceil(x1)) + margin)
    y1 = min(shape_[0], int(math.ceil(y1)) + margin)
    return imaging.inside(polygon, x0, y0, x1, y1), x0, y0


def _graph(mask, density, x0, y0, *, smoothing, bridge=0.0):
    h, w = mask.shape
    window = None if density is None else density[y0 : y0 + h, x0 : x0 + w]
    return stroke_graph.build(
        mask,
        density=window,
        smoothing=smoothing,
        minimum_pixels=6,
        bridge=bridge,
        support=0.10,
    )


def _strokes(graph, frame, x0, y0, members=None):
    out = []
    for i in range(len(graph.strokes)) if members is None else members:
        s = graph.strokes[i]
        pts = tuple(
            tuple(round(v, 4) for v in frame.point(x + x0, y + y0)) for x, y in s.points
        )
        out.append(
            Stroke(s.a, s.b, pts, tuple(round(w * frame.scale, 4) for w in s.widths))
        )
    return tuple(out)


def _steady(stroke, reach):
    """Widths of a drawn line without the grain of the picture.

    The median over `reach` millimeters to both sides ignores single rough spots. A
    line that really grows wider or narrower keeps doing so.
    """
    points = np.array(stroke.points, dtype=float)
    widths = np.array(stroke.widths, dtype=float)
    along = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(points, axis=0).T))])
    lo = np.searchsorted(along, along - reach, "left")
    hi = np.searchsorted(along, along + reach, "right")
    # Equal room on both sides. Otherwise a taper would be cut short at its end.
    here = np.arange(len(along))
    room = np.minimum(here - lo, hi - 1 - here)
    return np.array([np.median(widths[i - r : i + r + 1]) for i, r in zip(here, room)])


def _girth(strokes):
    """Length-weighted width quantiles of a stroke network in millimeters."""
    widths, weight = [], []
    for s in strokes:
        p = np.array(s.points)
        d = np.hypot(*np.diff(p, axis=0).T)
        w = np.array(s.widths)
        widths.append((w[1:] + w[:-1]) / 2)
        weight.append(d)
    w, m = np.concatenate(widths), np.concatenate(weight)
    order = np.argsort(w)
    w, m = w[order], np.cumsum(m[order])

    def q(f):
        return float(w[min(len(w) - 1, np.searchsorted(m, f * m[-1]))])

    return dict(p10=q(0.1), p50=q(0.5), p90=q(0.9), p98=q(0.98), length=float(m[-1]))


def _alike(holes):
    """True for openings of one size and one plain shape, as between crossing bars."""
    size = np.array([h.area for h in holes])
    same = np.abs(np.log2(size / np.median(size))) < 1
    plain = [h.area > 0.6 * h.minimum_rotated_rectangle.area for h in holes]
    return float((same & np.array(plain)).mean()) >= 0.6


def _heavy(poly, line=0.9, share=0.15):
    """True for a shape in mm with much area that no double line covers."""
    body = poly.buffer(-line / 2).buffer(line / 2 + 0.05).intersection(poly)
    return body.area > share * poly.area


def _lattice(polygon, scale, density, painted=False):
    """Regular open grid: many small similar openings to bare cloth at an even pitch.

    In a painting, leaves and scrolls that touch enclose many openings as well. There
    the openings must also look alike.
    """
    holes = []
    for r in polygon.interiors:
        h = Polygon(r)
        x, y = h.representative_point().coords[0]
        if density[int(y), int(x)] < 0.35:
            holes.append(h)
    small = [h for h in holes if h.area * scale**2 < 9]
    if len(small) < 9 or (painted and not _alike(small)):
        return None
    c = np.array([h.centroid.coords[0] for h in small])
    gap = np.hypot(*(c[:, None] - c[None]).transpose(2, 0, 1))
    np.fill_diagonal(gap, np.inf)
    near = np.sort(gap, axis=1)[:, :2].mean(axis=1)
    pitch = float(np.median(near))
    even = float((np.abs(near - pitch) < 0.3 * pitch).mean())
    if even < 0.6 or pitch * scale > 8:
        return None
    side = math.sqrt(float(np.median([h.area for h in small])))
    return dict(pitch=pitch, holes=len(small), regular=even, bar=max(0.5, pitch - side))


def _hoop(parts):
    """Find a round frame, even when a clasp interrupts it. Returns (center, radius)."""
    total = sum(g.area for g in parts)
    best = None
    for g in parts:
        box = g.bounds
        reach = max(box[2] - box[0], box[3] - box[1])
        if g.area > 0.6 * total or g.area > 0.12 * reach**2 or reach < 60:
            continue
        p = np.array(g.exterior.segmentize(4).coords)
        # Algebraic circle fit. The outline holds both rims, so the fit is central.
        m = np.column_stack([p, np.ones(len(p))])
        sol, *_ = np.linalg.lstsq(m, (p**2).sum(axis=1), rcond=None)
        c = sol[:2] / 2
        r = math.sqrt(max(0.0, sol[2] + c @ c))
        if r <= 0:
            continue
        off = np.hypot(*(p - c).T) / r - 1
        turn = np.unique((np.degrees(np.arctan2(*(p - c).T[::-1])) // 5).astype(int))
        if np.abs(off).mean() > 0.05 or len(turn) < 54:
            continue
        held = sum(
            o.area
            for o in parts
            if o is not g
            and math.dist(o.representative_point().coords[0], c) < 0.97 * r
        )
        if held >= 0.8 * (total - g.area) and (best is None or r > best[1]):
            best = (tuple(c), r, g)
    return best


def _hugs(g, center, r):
    """A thin arc that follows the ring closely is its shadow on the cloth."""
    p = np.array(g.exterior.segmentize(4).coords) - center
    d = np.hypot(*p.T)
    if d.min() < 0.78 * r or np.ptp(d) > 0.16 * r:
        return False
    turn = np.unique((np.degrees(np.arctan2(p[:, 1], p[:, 0])) // 3).astype(int))
    return len(turn) >= 4


def _on_rim(g, center, clear):
    """A crumb that lies wholly on the inner edge of the ring is part of its shadow."""
    p = np.array(g.exterior.coords) - center
    return float(np.hypot(*p.T).min()) >= 0.985 * clear


def _soft_shade(g, density, center, r):
    """A weak soft patch beside the ring is its shadow. Thread is far darker."""
    if Point(center).distance(g) < 0.55 * r:
        return False
    part, x0, y0 = _crop_mask(g, density.shape)
    h, w = part.shape
    inside = density[y0 : y0 + h, x0 : x0 + w][part]
    return len(inside) > 0 and float(np.quantile(inside, 0.95)) < 0.26


def interpret(raw, cfg=None, *, name="Artwork", plans=None):
    """Return an ObjectGraph for image bytes. Deterministic for equal input.

    `plans` receives {id: (object, first plan)} for objects that were tried here, so
    that `digitize` need not plan them again.

    A painting that leaves too much of its visible artwork without thread is read a
    second time from a finer picture. The reading that leaves less open is kept.
    """
    cfg = cfg or InterpretConfig()
    first = {}
    graph, thread = _interpret(raw, cfg, name, first)
    best, sewn = (graph, first), thread
    if thread is not None and len(graph.objects) <= AGAIN:
        open_ = max(open_shares(raw, graph, thread))
        if open_ > SPARSE:
            second = {}
            try:
                other, thread = _interpret(raw, cfg, name, second, detail=True)
            except TooManyShapes:
                thread = None
            if thread is not None:
                left = max(open_shares(raw, other, thread))
                if left < MUCH * open_:
                    best, sewn = (other, second), thread
                chosen = "finer" if best[0] is other else "first"
                shares = dict(first=round(open_, 4), finer=round(left, 4), kept=chosen)
                best[0].metrics["read_again"] = shares
    if plans is not None:
        plans.update(best[1])
    graph = best[0]
    tones = thread_tones(raw, graph, sewn, SHADE) if sewn is not None else {}
    if tones:
        # Shapes and stitches stay. Only the spool to load is another shade.
        graph.metrics["thread_shades_corrected"] = sorted(tones)
        graph = replace(graph, colors={**graph.colors, **tones})
    return graph


def _interpret(raw, cfg, name, plans, detail=False):
    """One reading. Returns the graph and, for a painting, the area under its thread.

    The area is None when a finer picture could not show more.
    """
    sewn_line = cfg.line_width
    notes, metrics = [], {}
    im = _open(raw)
    size = im.size
    whole, box = _select(im, cfg, notes)
    im, k = _reduce(whole, notes)
    skip = _skipped(cfg, k)
    flat = imaging.flat_art(im, exclude=skip, max_colors=cfg.max_inks)
    painting = _solid_colors(im, cfg, skip, flat, box[:2], k, whole, detail)
    if painting:
        flat = painting.art
        inks, density, drawn, owner = _flat_masks(flat, im.size)
        wide = flat.coverage.shape[2]
        if wide != im.width:
            notes.append(f"colors were read at {wide / whole.width:.2f} of its size")
        names = list(range(len(inks)))
        metrics["color_reading"] = "shades reduced to solid colors"
        metrics["prepared"] = painting.metrics
        notes += painting.notes
        notes.append("the background color was read as cloth and is not sewn")
    elif flat:
        inks, density, drawn, owner = _flat_masks(flat, im.size)
        names = list(range(len(inks)))
        metrics["color_reading"] = "exact flat colors"
        metrics["flat_share"] = flat.flat_share
        for thin, full in flat.faded:
            notes.append(
                f"thin lines near rgb {list(thin)} were read as thread {list(full)}"
            )
        if not flat.ground_is_pale:
            notes.append("the background color was read as cloth and is not sewn")
    else:
        field = imaging.ink_field(im, exclude=skip)
        reading = []
        inks = imaging.separate_inks(field, max_inks=cfg.max_inks, reading=reading)
        if not inks:
            raise ValueError("no artwork was found on the background")
        early = _early_hoop(field, inks) if cfg.detect_frames else None
        if early:
            # Wood is not thread. Its color must not hide or shift a thread color.
            again = []
            inside = imaging.separate_inks(
                replace(field, ignored=field.ignored | ~early[0]),
                max_inks=cfg.max_inks,
                reading=again,
            )
            if inside:
                inks, reading = inside, again
        density, drawn, owner, names = _masks(field, inks)
        metrics["color_reading"] = "hue of shaded thread or print"
        metrics["thread_hues"] = reading
        if any(v["unsure"] for v in reading):
            notes.append("one color may hold two close threads. Check the thread list")
        notes.append("shades of one hue were read as light on a single thread")
    grooves, circles, nets = {}, [], []
    black = None
    ys, xs = np.nonzero(drawn)
    rough = cfg.width_mm / max(1, xs.max() - xs.min())
    if not flat:
        black = next((s for s, i in enumerate(names) if inks[i].hue is None), None)
        if early:
            ys, xs = np.nonzero(
                np.kron(early[0], np.ones((UP, UP), dtype=bool)) & drawn
            )
            rough = cfg.width_mm / max(1, xs.max() - xs.min())
        if black is not None and len(names) > 2:
            # What is a line in the picture does not depend on the wanted size. How a
            # line is sewn does, and that is decided later from its real width.
            pen = float(PEN * _pen(owner == black) * rough)
            if pen > cfg.line_width:
                metrics["picture_line_mm"] = round(pen, 3)
                cfg = replace(cfg, line_width=pen)
            owner = _even_lines(
                owner, black, field, [inks[i] for i in names], cfg.line_width / rough
            )
        grooves = folds.grooves(field.absorbance, owner, UP)
        inks = _spools(im, inks, names, owner, black, early and early[0])
        hues = {k: inks[i].hue for k, i in enumerate(names) if inks[i].hue is not None}
        if hues:
            pixel = rough * UP
            circles = rings.read(
                field.absorbance,
                owner[UP // 2 :: UP, UP // 2 :: UP],
                -2 if black is None else black,
                hues,
                pixel,
                line_mm=cfg.line_width,
            )
            nets = grids.read(
                field.absorbance,
                owner,
                -2 if black is None else black,
                hues,
                UP,
                cfg.line_width / pixel,
            )
            if nets:
                owner = grids.clear(
                    owner,
                    field.absorbance,
                    nets,
                    -2 if black is None else black,
                    UP,
                    cfg.line_width / pixel,
                )
            if circles:
                before = owner
                owner = rings.clear(
                    owner,
                    circles,
                    -2 if black is None else black,
                    hues,
                    UP,
                    cfg.line_width / rough,
                )
    metrics["threads_found"] = len(inks)
    metrics["threads_kept"] = len(names)
    layers = []
    hidden = {}
    for slot, i in enumerate(names):
        # An opening below this size closes under 0.4 mm thread in any case.
        mask, filled, crumbs = _clean(
            owner == slot, UP, cfg.smallest_opening / rough**2
        )
        metrics.setdefault("pixel_crumbs", {})[inks[i].name] = dict(
            count=len(crumbs),
            pixels=round(sum(crumbs) / UP**2, 2),
            pinholes_filled=round(filled / UP**2, 2),
        )
        if black is not None and slot != black:
            below = _below_lines(mask, owner == black, 0.62 * cfg.line_width / rough)
            if below.any():
                hidden[inks[i].name] = below
                # A thin line that shows inside a filled area lies on top of it.
                metrics.setdefault("lines_on_top", []).append(
                    [inks[names[black]].name, inks[i].name]
                )
                mask = mask | below
        layers.append((inks[i], mask, _polygons(mask)))
    everything = [g for _, _, parts in layers for g in parts]
    if not everything and not circles and not nets:
        raise ValueError("no artwork was found on the background")
    frames, ids = [], set()
    hoop = _hoop(everything) if cfg.detect_frames else None
    if not hoop and not flat and early:
        # Its light and dark side were read as two colors. The circle still holds.
        hoop = early[1]
    if hoop:
        # The clasp and the shadow outside the ring belong to the hoop as well.
        (cx, cy), r, ring = hoop
        rim = np.hypot(*(np.array(ring.exterior.coords) - (cx, cy)).T)
        # The clear inside of the ring. Its shadow reaches a little further in.
        clear = min(0.955 * r, float(np.quantile(rim[rim > 0.8 * r], 0.1)) - UP)
        disc = Point(cx, cy).buffer(0.955 * r, quad_segs=48)
        frames = [
            g
            for g in everything
            if g is ring
            or g.intersection(disc).area < 0.5 * g.area
            or _hugs(g, (cx, cy), r)
            or _on_rim(g, (cx, cy), clear)
            or _soft_shade(g, density, (cx, cy), r)
        ]
        ids = {id(g) for g in frames}
        metrics["frame_disc_source_px"] = [
            round(box[0] + cx / (UP * k), 3),
            round(box[1] + cy / (UP * k), 3),
            round(clear / (UP * k), 3),
        ]
        notes.append("an embroidery hoop was found around the design and left out")
    body = [g for g in everything if id(g) not in ids]
    pad = 0.5 * linework.THREAD
    # A stray speck must not decide the size of the design.
    solid = [g for g in body if g.area > 6 * UP**2] or body
    solid = solid + [
        Point((f.center[0] + 0.5) * UP, (f.center[1] + 0.5) * UP).buffer(f.reach * UP)
        for f in circles
    ]
    solid += [
        LineString((np.array([v.start, v.stop]) + 0.5) * UP).buffer(v.width * UP / 2)
        for g in nets
        for v in g.lines
    ]
    x0, y0, x1, y1 = MultiPolygon(solid).bounds
    frame = _Frame(
        (x0, y0, x1, y1),
        cfg.width_mm - 2 * pad,
        cfg.height_mm and cfg.height_mm - 2 * pad,
    )
    metrics["mm_per_source_pixel"] = frame.scale * UP * k
    if metrics["mm_per_source_pixel"] > 0.3:
        notes.append(
            f"the picture is coarse: one pixel covers {metrics['mm_per_source_pixel']:.2f}"
            " mm. A larger picture would keep finer detail"
        )
    metrics["center_source_px"] = [
        round(box[0] + frame.cx / (UP * k), 6),
        round(box[1] + frame.cy / (UP * k), 6),
    ]
    b = _Builder(cfg, frame, density, layers, ids, metrics, notes)
    b.thread_line = sewn_line
    b.drawn, b.hidden = drawn, hidden
    b.nets = [(g, {k: inks[i] for k, i in enumerate(names)}) for g in nets]
    b.circles = [(f, {k: inks[i] for k, i in enumerate(names)}) for f in circles]
    if circles:
        # Cloth that shows inside a ring cuts it off, up to the line that ends it.
        bare = imaging.opening(before < 0, 1.2 * UP)
        dark = before == (-2 if black is None else black)
        b.bare = bare | (imaging.dilate(bare, 1.0 * UP) & dark)
    if circles and black is not None:
        for f in circles:
            for slot in sorted({v.slot for v in f.bands}):
                pair = [inks[names[black]].name, inks[names[slot]].name]
                if pair not in metrics.setdefault("lines_on_top", []):
                    metrics["lines_on_top"].append(pair)
    if hoop:
        # Crumbs of the hoop's shadow are no part of the design, even where they line up.
        yy, xx = np.mgrid[0 : drawn.shape[0], 0 : drawn.shape[1]] + 0.5
        (cx, cy), r, _ = hoop
        b.room = np.hypot(xx - cx, yy - cy) < 0.955 * r
        b.room &= (abs(xx - (x0 + x1) / 2) < (x1 - x0) / 2 + UP) & (
            abs(yy - (y0 + y1) / 2) < (y1 - y0) / 2 + UP
        )
    b.grooves = {inks[names[s]].name: g for s, g in grooves.items()}
    if black is not None:
        b.support[inks[names[black]].name] = _blackness(field, inks[names[black]])
        b.support_mask = owner == black
    if not flat:
        b.texture = field.absorbance.mean(axis=2)
        b.own = {inks[i].name: owner == slot for slot, i in enumerate(names)}
    if painting:
        # Painted shapes touch in many places. None of them was ever one satin shape.
        b.crowded = 24
        b.touching = True
        b.texture = _lightness(im)
        b.own = {inks[i].name: owner == slot for slot, i in enumerate(names)}
    b.run()
    # Simple artwork keeps the exact result of the older readings. The audit still names
    # every mark that they overlook.
    careful = painting or len(b.objects) - b.marks > CROWD
    if careful:
        b.plans = plans
        b.fit_all({ink.name: ink for ink in inks})
    objects, relations = b.objects, b.relations
    if not objects:
        raise ValueError("nothing in this artwork is large enough to sew at this size")
    colors = {ink.name: list(ink.rgb) for ink, *_ in layers}
    used = {o.color for o in objects}
    graph = ObjectGraph(
        name=name,
        width_mm=(x1 - x0) * frame.scale + 2 * pad,
        height_mm=(y1 - y0) * frame.scale + 2 * pad,
        source=dict(
            sha256=hashlib.sha256(raw).hexdigest(),
            size_px=list(size),
            crop_px=list(box),
            exclude_px=[list(v) for v in cfg.exclude],
            settings={
                k: list(v) if type(v) is tuple else v
                for k, v in asdict(cfg).items()
                if k not in ("crop", "exclude")
                and (k, v)
                not in (
                    ("color_reading", "auto"),
                    ("shades", "few"),
                    ("ground", None),
                    ("around", None),
                    ("areas", ()),
                    ("loose_dots", False),
                )
            },
        ),
        colors={k: v for k, v in colors.items() if k in used},
        objects=tuple(objects),
        relations=tuple(relations),
        notes=tuple(notes),
        metrics=metrics,
    )
    if not careful:
        return graph, None
    missed = unlisted(raw, graph, b.thread(), cfg.smallest_area)
    if missed:
        n, named = len(b.objects), {ink.name: ink for ink in inks}
        b.recover(missed, named)
        b.fit_all(named, n)
        used = {o.color for o in b.objects}
        graph = replace(
            graph,
            objects=tuple(b.objects),
            relations=tuple(b.relations),
            colors={k: v for k, v in colors.items() if k in used},
            notes=tuple(notes),
        )
    pixel = cfg.width_mm / im.width
    more = painting and k < 1 and pixel > DETAIL and wide <= 1.1 * im.width
    if not (more or painting and detail):
        return graph, None
    for o in graph.active:
        # Grids and rings were not tried so far. Digitizing takes these plans as well.
        if o.kind != "mark" and o.id not in b.plans:
            b.plan(o)
    return graph, b.thread()


class _Builder:
    def __init__(self, cfg, frame, density, layers, framed, metrics, notes):
        self.cfg, self.frame, self.density = cfg, frame, density
        self.layers, self.framed = layers, framed
        self.metrics, self.notes = metrics, notes
        self.objects, self.relations = [], []
        self.tiny = []
        self.count = {}
        self.drawn, self.hidden, self.grooves, self.support = None, {}, {}, {}
        self.cells = self.support_mask = self.texture = self.room = None
        self.own = {}
        self.circles, self.nets, self.bare = [], [], None
        self.marks = 0

    def name(self, kind):
        self.count[kind] = self.count.get(kind, 0) + 1
        return f"{kind.replace('_', '-')}-{self.count[kind]:03d}"

    def run(self):
        for grid, inks in self.nets:
            self.add_grid(grid, inks)
        made = [self.add_rings(family, inks) for family, inks in self.circles]
        self.stack_rings(
            [v for m in made for v in m[0]], [v for m in made for v in m[1]]
        )
        done, sizes = 0, [g.area for *_, parts in self.layers for g in parts]
        least = self.cfg.smallest_area / self.frame.scale**2
        large = sum(size >= least for size in sizes)
        self.close_edge = large > LARGE
        # Dots only take what the larger shapes leave of the allowed objects.
        self.room_for_dots = max(0, int(self.most() - 1.25 * large))
        for ink, mask, parts in self.layers:
            parts = self.drawing(ink, mask, parts)
            parts, mask = self.open_grids(ink, mask, parts)
            parts = self.thin_lines(ink, mask, parts)
            if self.support:
                parts = [g if id(g) in self.framed else self.sharpen(g) for g in parts]
            for g in sorted(parts, key=lambda g: (-g.area, g.bounds)):
                # A mark that is too small to sew is only listed. It costs no work.
                full = len(self.objects) - self.marks >= self.most()
                if full and g.area >= least and self.make_room():
                    full = False
                if full and g.area >= least:
                    raise self.too_many(done, sizes)
                done += 1
                if id(g) in self.framed:
                    self.add_frame(ink, g)
                else:
                    self.add(ink, g)
        if self.scraps:
            self.notes.append(
                f"{self.scraps} specks of the hoop and its shadow were left out too"
            )
        self.order_colors()
        self.metrics["too_small"] = self.tiny
        if self.tiny:
            self.notes.append(
                f"{len(self.tiny)} marks are smaller than one stitch at this size. "
                "Enlarge the design or accept leaving them out"
            )

    def most(self):
        """Objects allowed in one design."""
        return self.cfg.max_objects

    def too_many(self, done, sizes):
        """The error for a picture whose shapes make more objects than allowed."""
        most = self.most()
        error = TooManyShapes(f"more than {most} objects")
        if not self.touching:
            return error
        # Touching shapes were divided. Each one gave this many objects so far.
        each = max(1.0, (len(self.objects) - self.marks) / max(1, done))
        keep = min(int(0.8 * most / each), len(sizes) - 1)
        area = sorted(sizes, reverse=True)[keep] * self.frame.scale**2
        area = max(area, 1.2 * self.cfg.smallest_area)
        error.smallest_area = area = math.ceil(20 * area + 1) / 20
        error.args = (
            f"more than {most} objects: touching shapes had to be divided. A smallest "
            f"area of {area:g} mm² would keep about {keep} of {len(sizes)} shapes",
        )
        return error

    scraps = 0
    # Dots that one stitch draws.
    seeds = room_for_dots = 0
    # In a design of many small shapes the run below each edge lies closer to it.
    close_edge = False
    thread_line = InterpretConfig.line_width

    def add_grid(self, grid, inks):
        """Every thread of a regular grid as one connected drawing."""
        for slot in sorted({v.slot for v in grid.lines}):
            node, strokes = {}, []
            for a, b, p, q, wide in grids.strokes(grid, slot):
                ends = [
                    self.frame.point((x + 0.5) * UP, (y + 0.5) * UP) for x, y in (p, q)
                ]
                n = max(3, math.ceil(math.dist(*ends) / 0.5) + 1)
                points = tuple(
                    tuple(round(float(v), 4) for v in p) for p in np.linspace(*ends, n)
                )
                for k in (a, b):
                    node.setdefault(k, len(node))
                strokes.append(
                    Stroke(
                        node[a],
                        node[b],
                        points,
                        (round(wide * self.frame.scale * UP, 4),) * n,
                    )
                )
            shape_ = unary_union(
                [LineString(v.points).buffer(v.widths[0] / 2) for v in strokes]
            )
            self.push_lines(
                inks[slot],
                shape_,
                tuple(strokes),
                _girth(strokes),
                Evidence(shape_.area, basis="grid read from its even openings"),
                None,
                "grid lines",
            )
        self.metrics.setdefault("grids", []).append(
            dict(
                lines=len(grid.lines),
                threads=len({v.slot for v in grid.lines}),
                pitch_mm=[
                    round(float(np.hypot(*v)) * self.frame.scale * UP, 3)
                    for v in (grid.u, grid.v)
                ],
            )
        )

    def add_rings(self, family, inks):
        """Rings around one center. Returns the areas and the lines among them.

        Lines of one thread are joined only where a black line covers the joint.
        """
        s = self.frame.scale * UP
        x, y = (family.center[0] + 0.5) * UP, (family.center[1] + 0.5) * UP
        cx, cy = self.frame.point(x, y)
        first = len(self.objects)

        def arc(radius, a, b):
            """Points of a ring from angle step a to b. `radius` is in source pixels."""
            n = max(
                8, math.ceil((b - a) * 2 * math.pi * radius * s / rings.ANGLES / 0.5)
            )
            at = np.linspace(a, b, n + 1)
            turn = np.arange(rings.ANGLES + 1)
            wave = np.interp(
                at % rings.ANGLES, turn, np.r_[family.stretch, family.stretch[0]]
            )
            r, t = radius * s * wave, np.radians(at * 360 / rings.ANGLES)
            spots = np.stack([cx + r * np.cos(t), cy - r * np.sin(t)], axis=1)
            out = [(round(p, 4), round(q, 4)) for p, q in spots.tolist()]
            if b - a == rings.ANGLES:
                out[-1] = out[0]
            return out

        far = (family.reach + 2) * UP
        h, w = self.bare.shape
        x0, x1 = max(0, int(x - far)), min(w, int(x + far) + 1)
        y0, y1 = max(0, int(y - far)), min(h, int(y + far) + 1)
        window = np.zeros_like(self.bare)
        window[y0:y1, x0:x1] = self.bare[y0:y1, x0:x1]
        cloth = [self.frame.shape(g) for g in _polygons(window)]
        cloth = unary_union(cloth) if cloth else Polygon()
        areas, lines = [], {}
        for n, band in enumerate(family.bands):
            if band.line:
                lines.setdefault(band.slot, []).append(band)
                continue
            # Black over a small center hides it. The area goes on below.
            disc = n == 0 and band.inner * s < 1.0
            for a, b in rings.arcs(band):
                whole = b - a == rings.ANGLES
                rim = arc(band.outer, a, b)
                if disc and whole:
                    poly = Polygon(rim)
                else:
                    hole = arc(max(band.inner, 0.1), a, b)
                    poly = Polygon(rim, [hole]) if whole else Polygon(rim + hole[::-1])
                middle = LineString(arc(band.radius, a, b))
                for part in _cut_ring(poly, cloth):
                    self.ring_area(inks[band.slot], part, middle, band, disc)
        areas = self.objects[first:]
        first = len(self.objects)
        for slot, bands in sorted(lines.items()):
            joints = {i: [] for i in range(len(bands))}
            hidden = []
            for i, (p, q) in enumerate(zip(bands, bands[1:])):
                for k in rings.spokes(family, p.radius, q.radius):
                    if p.present[k] and q.present[k]:
                        joints[i].append(k)
                        joints[i + 1].append(k)
                        hidden.append((i, k))
                        break
            node, strokes = {}, []

            def at(i, k, node=node):
                return node.setdefault((i, k % rings.ANGLES), len(node))

            for i, band in enumerate(bands):
                wide = round((band.outer - band.inner) * s, 4)
                for a, b in rings.arcs(band, joints[i]):
                    points = arc(band.radius, a, b)
                    strokes.append(
                        Stroke(at(i, a), at(i, b), tuple(points), (wide,) * len(points))
                    )
            for i, k in hidden:
                ends = [arc(v.radius, k, k + 1)[0] for v in bands[i : i + 2]]
                n = max(3, math.ceil(math.dist(*ends) / 0.5) + 1)
                points = [
                    tuple(round(float(v), 4) for v in p) for p in np.linspace(*ends, n)
                ]
                points[0], points[-1] = ends
                strokes.append(
                    Stroke(at(i, k), at(i + 1, k), tuple(points), (0.4,) * n)
                )
            shape_ = unary_union(
                [LineString(v.points).buffer(max(v.widths) / 2) for v in strokes]
            )
            self.push_lines(
                inks[slot],
                shape_,
                tuple(strokes),
                _girth(strokes),
                Evidence(shape_.area, basis="ring lines read around their center"),
                None,
                "ring lines",
            )
        self.metrics.setdefault("ring_systems", []).append(
            dict(
                center_mm=[round(cx, 3), round(cy, 3)],
                radius_mm=round(family.reach * s, 3),
                rings=len(family.bands),
                complete=sum(b.closed for b in family.bands),
            )
        )
        return areas, self.objects[first:]

    def ring_area(self, ink, poly, middle, band, disc):
        """One filled ring, or the part of it that the picture shows."""
        wide = (band.outer - band.inner) * self.frame.scale * UP
        evidence = Evidence(poly.area, basis="ring read around its center")
        whole = bool(poly.interiors) and band.closed
        strokes = []
        inside = middle.intersection(poly)
        if inside.geom_type == "MultiLineString":
            # The ring starts somewhere. That point is no end.
            inside = linemerge(inside)
        for g in getattr(inside, "geoms", [inside]):
            if g.geom_type != "LineString" or g.length < 0.6:
                continue
            points = [(round(p, 4), round(q, 4)) for p, q in g.coords]
            k = 2 * len(strokes)
            strokes.append(
                Stroke(
                    k,
                    k if points[0] == points[-1] else k + 1,
                    tuple(points),
                    (round(wide, 4),) * len(points),
                )
            )
        if whole:
            strokes = strokes[:1]
        if disc or not strokes or wide > self.cfg.satin_width:
            self.push_fill(
                ink, poly, (), evidence, None, "center of rings" if disc else "ring"
            )
            return
        self.push(
            ink,
            "ring" if whole else "column",
            "ring" if whole else "part of a ring",
            poly,
            tuple(strokes),
            evidence,
            Intent(
                "satin",
                alternatives=("directional_fill",),
                reason=f"ring {wide:.1f} mm wide suits satin",
            ),
            None,
        )

    def stack_rings(self, areas, lines):
        """Ring lines that cross a ring area of another thread lie on top of it."""
        pairs = {}
        for o in lines:
            drawn = MultiLineString([LineString(v.points) for v in o.strokes])
            for area in areas:
                if area.color != o.color and drawn.intersects(area.polygon):
                    self.relations.append(
                        Relation("above", o.id, area.id, "visible", "ring line")
                    )
                    pairs[(o.color, area.color)] = True
        known = self.metrics.get("lines_on_top", [])
        for a, b in sorted(pairs):
            # One thread order serves both ways only when no ring asks the opposite.
            if (b, a) not in pairs and [b, a] not in known and [a, b] not in known:
                self.metrics.setdefault("lines_on_top", []).append([a, b])

    def add_frame(self, ink, g):
        if g.area * self.frame.scale**2 < 12:
            self.scraps += 1
            return
        self.objects.append(
            EmbroideryObject(
                self.name("frame"),
                "hoop or outer frame",
                "frame",
                ink.name,
                polygon_record(self.frame.shape(g)),
                (),
                Evidence(
                    g.area * self.frame.scale**2, basis="thin ring around the design"
                ),
                Intent("none", alternatives=("satin", "directional_fill")),
                review="excluded",
                reasons=("looks like the embroidery hoop, not part of the design",),
            )
        )

    def drawing(self, ink, mask, parts):
        """Trace an ink that is all thin lines as one network. Returns the rest.

        Tracing together lets the graph bridge a faint gap between two pieces.
        """
        inside = [g for g in parts if id(g) not in self.framed]
        if not inside:
            return parts
        s = self.frame.scale
        area = sum(g.area for g in inside)
        if len(inside) != len(parts):
            mask = mask & ~self.raster([g for g in parts if id(g) in self.framed])
        if self.room is not None:
            mask = mask & self.room
        broad = imaging.opening(mask, 0.62 * self.cfg.line_width / s)
        if ink.name in self.support:
            # Black lines swell where several of them meet. That is not an area.
            broad = imaging.opening(mask, max(2.8 * UP, 0.62 * self.cfg.line_width / s))
        if broad.sum() > 0.06 * area:
            return parts
        graph = stroke_graph.build(
            mask,
            density=self.support.get(ink.name, self.density),
            # Leaf teeth and small curls are one or two pixels high.
            smoothing=1.8 if self.drawn is not None and not self.support else 3.0,
            minimum_pixels=20,
            bridge=(8.0 if ink.name in self.support else 4.0) * UP,
            support=0.30 if ink.name in self.support else 0.10,
        )
        if ink.name in self.support:
            # Straight on across a bright fill, where the line looks fainter.
            graph = stroke_graph.link_ends(
                graph, self.drawn & (self.support[ink.name] > 0.3), 12.0 * UP
            )
        strokes = _strokes(graph, self.frame, 0, 0)
        if not strokes:
            return parts
        # The reading of shaded thread keeps its exact result until its owner decides.
        asked = self.cfg.loose_dots or not self.support
        dots = self.without_line(inside, strokes) if asked else []
        if dots:
            left = {id(g) for g in dots}
            inside = [g for g in inside if id(g) not in left]
            if not inside:
                return parts
        whole = unary_union([self.frame.shape(g) for g in inside])
        self.metrics.setdefault("line_drawings", {})[ink.name] = dict(
            lines=len(strokes),
            bridged_gaps=len(graph.bridges),
            longest_bridge_mm=round(
                max([b["gap"] for b in graph.bridges], default=0) * s, 3
            ),
            removed_spurs=len(graph.spurs),
            merged_junctions=graph.merged_junctions,
            notes=list(graph.notes),
        )
        self.push_lines(
            ink,
            whole,
            strokes,
            _girth(strokes),
            Evidence(whole.area, basis="visible thin lines"),
            None,
            None,
        )
        return [g for g in parts if id(g) in self.framed] + dots

    def without_line(self, parts, strokes):
        """Sewable parts that no traced line meets, such as round dots.

        A dot has no middle line. In a color of dots alone nothing would remain of it.
        """
        lines = STRtree([LineString(v.points) for v in strokes])
        least = self.cfg.smallest_area / self.frame.scale**2
        large = [g for g in parts if g.area >= least]
        shapes = [self.frame.shape(g) for g in large]
        met = set(lines.query(shapes, predicate="intersects")[0].tolist())
        return [g for i, g in enumerate(large) if i not in met]

    def thin_lines(self, ink, mask, parts):
        """Trace the thin colored lines of a drawing with black outlines.

        A colored line that stops at a black line and goes on behind it is one line.
        """
        inside = [g for g in parts if id(g) not in self.framed]
        if not self.support or ink.name in self.support or not inside:
            return parts
        s = self.frame.scale
        if len(inside) != len(parts):
            mask = mask & ~self.raster([g for g in parts if id(g) in self.framed])
        if self.room is not None:
            mask = mask & self.room
        line = self.cfg.line_width / s
        core = imaging.opening(mask, 0.62 * line)
        labels, counts = imaging.components(core)
        room = imaging.peaks(labels, imaging.distance(core), len(counts))
        # A corner or crossing swells a little. That is still part of the line.
        broad = (counts > 5 * line**2) | (room > 1.0 * line)
        broad[0] = False
        slim = mask & ~imaging.dilate(broad[labels], 1.5)
        labels, counts = imaging.components(slim)
        room = imaging.peaks(labels, imaging.distance(slim, 4 * UP), len(counts))
        # A rim or corner left over from a broad area is short for its width.
        keep = counts >= np.maximum(10 * UP * UP, 4 * (2 * room) ** 2)
        keep[0] = False
        slim = keep[labels]
        if not slim.any():
            return parts
        graph = stroke_graph.build(slim, smoothing=3.0, minimum_pixels=20)
        graph = stroke_graph.link_ends(graph, self.drawn, 10.0 * UP, corners=True)
        strokes = _strokes(graph, self.frame, 0, 0)
        if not strokes:
            return parts
        shapes = _polygons(slim)
        whole = unary_union([self.frame.shape(g) for g in shapes])
        self.metrics.setdefault("line_drawings", {})[ink.name] = dict(
            lines=len(strokes),
            bridged_gaps=len(graph.bridges),
            longest_bridge_mm=round(
                max([b["gap"] for b in graph.bridges], default=0) * s, 3
            ),
            removed_spurs=len(graph.spurs),
            merged_junctions=graph.merged_junctions,
            notes=list(graph.notes),
        )
        self.push_lines(
            ink,
            whole,
            strokes,
            _girth(strokes),
            Evidence(whole.area, basis="visible thin colored lines"),
            None,
            None,
        )
        rest, _ = imaging.drop_small(mask & ~slim, int(self.cfg.smallest_area / s**2))
        labels, counts = imaging.components(rest)
        front = imaging.dilate(self.support_mask, 1.5 * UP)
        beside = np.bincount(labels.ravel(), front.ravel(), len(counts))
        # A color fringe along a black line is blur. It is not a piece of thread.
        fringe = (counts < 4 * line**2) & (beside > 0.7 * counts)
        fringe[0] = False
        if fringe.any():
            self.metrics["fringe_mm2"] = round(
                self.metrics.get("fringe_mm2", 0) + float(counts[fringe].sum()) * s**2,
                3,
            )
            rest &= ~fringe[labels]
        return [g for g in parts if id(g) in self.framed] + _polygons(rest)

    def sharpen(self, g):
        """Give a shape with straight sides its corners back.

        Averaging rounds every corner. The straight sides still show where they meet.
        """
        out = _corners(g)
        if out is None:
            return g
        added = self.raster([out.difference(g)]) & ~self.raster([g])
        # A corner may reach below another thread. It may not reach bare ground.
        if added.any() and self.drawn[added].mean() < 0.7:
            return g
        return out

    def raster(self, polygons):
        """One mask for some of the traced polygons, with a margin of one sample."""
        out = np.zeros(self.density.shape, dtype=bool)
        for g in polygons:
            if g.is_empty:
                continue
            part, x0, y0 = _crop_mask(g.buffer(1.5), out.shape)
            h, w = part.shape
            out[y0 : y0 + h, x0 : x0 + w] |= part
        return out

    # --- open grids ------------------------------------------------------------

    def open_grids(self, ink, mask, parts):
        """Turn a regular lattice into straight bars. Returns the solid rest."""
        s = self.frame.scale
        inside = [g for g in parts if id(g) not in self.framed]
        if self.drawn is None or not inside:
            return parts, mask
        # Another color may frame the outer cells, so any thread can bound a cell.
        # A bar is made only where this color shows.
        if self.cells is None:
            found = open_grid.find_cells(
                ~self.drawn, self.drawn, largest=(7.0 / s) ** 2
            )
            self.cells = (found, open_grid.fit(found) if found else ())
        cells, meshes = self.cells
        if not meshes:
            return parts, mask
        usual = float(np.median(cells.areas[cells.full])) if cells.full.any() else 0
        thin = np.zeros_like(mask)
        report = []
        for m in meshes:
            skew = abs(m.u[0] * m.v[1] - m.u[1] * m.v[0])
            skew /= np.hypot(*m.u) * np.hypot(*m.v)
            bar = m.pitch - math.sqrt(usual * skew)
            if m.pitch * s > 8 or not 0.8 * UP < bar < 0.75 * m.pitch:
                continue
            region = self.grid_region(cells, m, mask, usual, bar)
            pieces = open_grid.bars(
                m,
                region,
                mask,
                self.drawn,
                hidden=int(min(1.6 * m.pitch, 3.5 / s)),
                share=0.6 if len(self.layers) < 3 else 0.45,
                reach=int(max(self.cfg.tuck, 0.5) / s),
            )
            if len(pieces) < 2:
                continue
            full = self.density[mask]
            share = float(self.density[region].mean() / np.quantile(full, 0.9))
            width = m.pitch * (1 - math.sqrt(max(0.05, 1 - min(share, 0.95)))) * s
            made = self.add_bars(ink, m, pieces, float(width))
            thin |= region & mask
            report.append(
                dict(
                    color=ink.name,
                    cells=len(m.index),
                    pitch_mm=round(m.pitch * s, 3),
                    bar_mm=round(width, 3),
                    bars=len(pieces),
                    objects=made,
                    residual_of_pitch=round(m.residual, 4),
                )
            )
        if not report:
            return parts, mask
        self.metrics.setdefault("open_grids", []).extend(report)
        solid = mask & ~thin
        solid = imaging.opening(solid, 0.6 * UP)
        solid, _ = imaging.drop_small(solid, int(0.6 / s**2))
        rest = [g for g in parts if id(g) in self.framed]
        return rest + _polygons(solid), solid

    def grid_region(self, cells, m, mask, usual, bar):
        """Visible extent of one grid: its cells, cut cells and the bars between."""
        inverse = np.linalg.inv(np.stack([m.u, m.v]))
        spots = (cells.centers - m.origin) @ inverse
        index = np.array(list(m.index.values()))
        low, high = index.min(axis=0) - 1.2, index.max(axis=0) + 1.2
        near = ((spots >= low) & (spots <= high)).all(axis=1)
        near &= cells.areas <= 1.6 * usual
        # Another grid of the same color may lie in the same box.
        full = cells.centers[cells.full][list(m.index)]
        gap = np.hypot(*(cells.centers[:, None] - full[None]).transpose(2, 0, 1))
        near &= gap.min(axis=1) <= 2.2 * max(np.hypot(*m.u), np.hypot(*m.v))
        chosen = np.zeros(int(cells.labels.max()) + 1, dtype=bool)
        chosen[cells.ids[near]] = True
        holes = chosen[cells.labels]
        return imaging.closing(holes, 1.05 * bar) & (mask | holes)

    def add_bars(self, ink, m, pieces, width):
        points, edges = open_grid.network(m, pieces)
        spot = {k: self.frame.point(*p) for k, p in points.items()}
        strokes = []
        for a, b in edges:
            p, q = np.array(spot[a]), np.array(spot[b])
            n = max(1, math.ceil(math.dist(p, q) / 0.5))
            line = tuple(
                tuple(round(float(v), 4) for v in p + (q - p) * k / n)
                for k in range(n + 1)
            )
            strokes.append(Stroke(a, b, line, (round(width, 4),) * (n + 1)))
        made = 0
        for members in _connected(strokes):
            chosen = tuple(strokes[i] for i in members)
            length = sum(math.dist(s.points[0], s.points[-1]) for s in chosen)
            if length < 0.6:
                continue
            area = unary_union(
                [
                    LineString((s.points[0], s.points[-1])).buffer(
                        max(0.5 * linework.THREAD, width / 2), quad_segs=4
                    )
                    for s in chosen
                ]
            )
            self.push(
                ink,
                "lattice",
                "open grid",
                area,
                chosen,
                Evidence(
                    round(length * width, 3),
                    basis=f"even openings, pitch {m.pitch * self.frame.scale:.1f} mm",
                ),
                Intent(
                    "double_running",
                    spread_mm=round(max(0.0, min(0.2, width / 2 - 0.2)), 3),
                    alternatives=("running", "bean"),
                    reason="open grid follows each visible bar",
                ),
                None,
            )
            made += 1
        return made

    # --- one connected area --------------------------------------------------

    def add(self, ink, g):
        s = self.frame.scale
        if g.area * s * s < self.cfg.smallest_area:
            mark = self.frame.shape(g)
            if self.short_mark(ink, mark):
                return
            c = mark.centroid
            need = self.cfg.width_mm * linework.mark_scale(mark)
            self.push_mark(ink, mark, (), g.area * s * s, need)
            self.tiny.append(
                dict(
                    color=ink.name,
                    at_mm=[round(c.x, 2), round(c.y, 2)],
                    area_mm2=round(g.area * s * s, 4),
                    minimum_design_width_mm=round(need, 1),
                )
            )
            return
        grid = _lattice(g, s, self.density, self.touching)
        if grid and not (self.touching and _heavy(self.frame.shape(g))):
            self.add_lattice(ink, g, grid)
            return
        pieces, cuts = self.fold(ink, g)
        for piece in pieces:
            self.cuts, self.whole = cuts, g
            self.add_plain(ink, piece, None, "fold" if len(pieces) > 1 else None)
        self.cuts = self.whole = None

    def fold(self, ink, g):
        """Separate pieces of one color along the dark grooves between them."""
        lines = [
            v.points
            for v in self.grooves.get(ink.name, ())
            if v.length > 5 * UP and LineString(v.points).intersects(g)
        ]
        # The gap itself is one thread at most. The needle lands on both sides of it.
        slit = min(2.6, 0.2 / self.frame.scale)
        for _ in range(12):
            if not lines:
                return [g], None
            pieces = folds.carve(g, lines, slit)
            small = [p for p in pieces if p.area * self.frame.scale**2 < 1.5]
            if not small:
                break
            # A groove that cuts off a crumb says nothing useful there.
            crumb = small[-1].buffer(slit)
            touching = [p for p in lines if LineString(p).intersects(crumb)]
            if not touching:
                pieces = [p for p in pieces if p is not small[-1]]
                break
            worst = min(touching, key=lambda p: LineString(p).length)
            lines = [p for p in lines if p is not worst]
        self.metrics["fold_lines"] = self.metrics.get("fold_lines", 0) + len(lines)
        wide = unary_union(
            [LineString(p).simplify(0.3).buffer(1.4, cap_style="flat") for p in lines]
        )
        # No thread passes a neck below its own width, so such parts are separate.
        neck, crumb = 0.2 / self.frame.scale, 1.5 / self.frame.scale**2
        return [q for p in pieces for q in folds.part(p, neck, crumb)], wide

    cuts = whole = None

    def trace(self, g, *, line):
        if self.cuts is not None:
            # Thin gaps vanish between samples. Tracing uses a slightly wider cut.
            cut = g.difference(self.cuts)
            parts = [
                p for p in getattr(cut, "geoms", [cut]) if p.geom_type == "Polygon"
            ]
            g = max(parts, key=lambda p: p.area) if parts else g
        mask, x0, y0 = _crop_mask(g, self.density.shape)
        graph = _graph(
            mask,
            self.density if line else None,
            x0,
            y0,
            smoothing=3.0 if line else 4.0,
        )
        return _strokes(graph, self.frame, x0, y0), graph

    def add_plain(self, ink, g, parent=None, label=None):
        cfg = self.cfg
        poly = self.frame.shape(g)
        strokes, graph = self.trace(g, line=False)
        visible = Evidence(poly.area, basis="visible color area")
        if not strokes:
            # A compact blob thins to a point. Rows or a short bar can still fill it.
            self.push_blob(ink, poly, visible, parent, label)
            return
        girth = _girth(strokes)
        if self.touching and girth["length"] < 1.0:
            # A dot has a centerline too, but no line of stitches fits on it.
            self.push_blob(ink, poly, visible, parent, label)
            return
        if girth["p90"] <= cfg.line_width:
            fine, _ = self.trace(g, line=True)
            n = len(self.objects)
            self.push_lines(ink, poly, fine or strokes, girth, visible, parent, label)
            if label != SOLID_PART:
                self.solids(ink, poly, self.objects[n:], parent)
            return
        if self.touching:
            parts = necks.separate(poly, strokes)
            if self.push_parts(ink, parts, parent, label):
                return
        slender = girth["length"] / max(girth["p50"], 1e-6)
        lone_ring = len(poly.interiors) == 1 and all(s.a == s.b for s in strokes)
        full = poly.area / poly.minimum_rotated_rectangle.area
        limit = self.satin_limit()
        if girth["p98"] <= limit and self.divide(ink, poly, strokes, parent, label):
            return
        if girth["p98"] <= limit and (slender >= 1.8 or lone_ring or len(strokes) > 1):
            kind = "ring" if lone_ring else "column"
            alternatives = ("directional_fill",)
            self.push(
                ink,
                kind,
                label or ("ring" if lone_ring else "satin shape"),
                poly,
                strokes,
                visible,
                Intent(
                    "satin",
                    alternatives=alternatives,
                    reason=f"width {girth['p10']:.1f} to {girth['p98']:.1f} mm suits satin",
                ),
                parent,
            )
            return
        # Plain blocks fill better in rows. Mixed shapes split into both.
        # A plain triangle tapers as well, but one set of rows fills it best.
        plain = poly.area > 0.9 * poly.convex_hull.area
        if girth["p10"] < 0.4 * girth["p98"] and full < 0.55 and not plain:
            if self.split(ink, g, girth, visible, parent):
                return
            if self.divide(ink, poly, strokes, parent, label):
                return
        if self.cuts is not None and g.intersects(self.cuts):
            # Rows run across a groove that does not separate two columns.
            healed = g.buffer(3.0).buffer(-3.0).intersection(self.whole)
            if healed.geom_type == "Polygon":
                poly = self.frame.shape(healed)
        self.push_fill(ink, poly, strokes, visible, parent, label)

    # More branches than this in one shape are too many for one continuous path.
    crowded = 80
    # True for paintings, where shapes that merely touch are not one object.
    touching = False

    def divide(self, ink, poly, strokes, parent, label):
        """Sew a shape with very many branches as several objects."""
        if len(strokes) <= self.crowded:
            return False
        return self.push_parts(ink, necks.divide(poly, strokes), parent, label)

    def push_parts(self, ink, parts, parent, label):
        if len(parts) < 2:
            return False
        self.metrics["shapes_divided"] = self.metrics.get("shapes_divided", 0) + 1
        self.metrics["divided_into"] = self.metrics.get("divided_into", 0) + len(parts)
        f, s = self.frame, 1 / self.frame.scale
        for part in parts:
            g = affinity.affine_transform(part, [s, 0, 0, -s, f.cx, f.cy])
            if part.area < self.cfg.smallest_area:
                self.add(ink, g)
            else:
                self.add_plain(ink, g, parent, label or "part")
        return True

    def satin_limit(self):
        """Widest satin here. Folds are the evidence that satin was sewn this wide."""
        if self.cuts is None:
            return self.cfg.satin_width
        return max(self.cfg.satin_width, self.cfg.fold_satin_width)

    def push_blob(self, ink, poly, evidence, parent, label, line=True):
        """A small mark becomes one short satin bar along its longer axis.

        Without `line` a narrow mark is filled too, and not sewn as a line.
        """
        ring = list(poly.minimum_rotated_rectangle.exterior.coords)
        sides = [
            (ring[0], ring[1], ring[2], ring[3]),
            (ring[1], ring[2], ring[3], ring[0]),
        ]
        a, b, c, d = max(sides, key=lambda s: math.dist(s[0], s[1]))
        long, short = math.dist(a, b), math.dist(b, c)
        if short > self.cfg.satin_width:
            self.push_fill(ink, poly, (), evidence, parent, label)
            return
        p = ((a[0] + d[0]) / 2, (a[1] + d[1]) / 2)
        q = ((b[0] + c[0]) / 2, (b[1] + c[1]) / 2)
        inset = min(0.3, 0.2 * long)
        points = tuple(
            tuple(round(u + f * (v - u), 4) for u, v in zip(p, q))
            for f in np.linspace(inset / long, 1 - inset / long, 5).tolist()
        )
        bar = (Stroke(0, 1, points, (round(short, 4),) * 5),)
        if line and short <= self.cfg.line_width:
            girth = dict(p50=short)
            self.push_lines(
                ink, poly, bar, girth, evidence, parent, label or "small mark"
            )
            return
        self.push(
            ink,
            "column",
            label or "small mark",
            poly,
            bar,
            evidence,
            Intent(
                "satin", alternatives=("directional_fill",), reason="compact small mark"
            ),
            parent,
        )

    def push_fill(self, ink, poly, strokes, evidence, parent, label=None):
        from .direction_fill import FillConfig, best_angle

        angle, why = self.thread_angle(ink, poly), "rows follow the visible thread"
        if angle is None:
            angle, why = best_angle(poly, FillConfig()), "wider than safe satin"
        self.push(
            ink,
            "fill",
            label or "filled shape",
            poly,
            strokes,
            evidence,
            Intent(
                "directional_fill",
                angle_deg=round(angle, 2),
                alternatives=("satin",) if strokes else (),
                reason=why,
            ),
            parent,
        )

    def thread_angle(self, ink, poly):
        """Direction of the thread seen inside a filled area, or None if unclear."""
        if self.texture is None:
            return None
        f = self.frame
        s = 1 / f.scale
        shape_ = affinity.affine_transform(poly, [s, 0, 0, -s, f.cx, f.cy])
        part, x0, y0 = _crop_mask(shape_, self.density.shape)
        # Work on whole source pixels, clear of every edge and of lines on top.
        x0, y0 = x0 // UP, y0 // UP
        x1 = min(self.texture.shape[1], x0 + part.shape[1] // UP + 1)
        y1 = min(self.texture.shape[0], y0 + part.shape[0] // UP + 1)
        own = self.own[ink.name][y0 * UP : y1 * UP, x0 * UP : x1 * UP]
        yy, xx = np.mgrid[y0:y1, x0:x1] * UP + 0.5 * UP
        body = contains_xy(shape_, xx, yy) & own[UP // 2 :: UP, UP // 2 :: UP]
        room = imaging.distance(body)
        body, core = room >= 1.5, room > 2.6
        if core.sum() < 70:
            return None
        weight = body.astype(np.float32)
        tone = self.texture[y0:y1, x0:x1]
        calm = imaging.gaussian(tone * weight, 1.5)
        calm = calm / np.maximum(imaging.gaussian(weight, 1.5), 1e-3)
        gy, gx = np.gradient(np.where(body, tone - calm, 0))
        xx, yy = float((gx * gx)[core].sum()), float((gy * gy)[core].sum())
        xy = float((gx * gy)[core].sum())
        lively = (tone - calm)[core].std() >= 0.008
        if not lively or math.hypot(xx - yy, 2 * xy) < 0.55 * (xx + yy):
            if not self.touching:
                return None
            # In a painting only parts of an area may show brush strokes or veins. They
            # count when they are clear, cover enough of it and agree with each other.
            turn, sure = source_direction.field(tone, body)
            clear = np.where(core & (sure > source_direction.SURE), sure, 0)
            angle, even = source_direction.usual(turn, clear)
            if (clear > 0).sum() < 0.12 * core.sum() or even < 0.75:
                return None
            return angle
        # Tone changes across a thread. The thread runs at a right angle to that.
        return -(0.5 * math.degrees(math.atan2(2 * xy, xx - yy)) + 90) % 180

    def solids(self, ink, poly, lines, parent):
        """Fill the solid spots of a line drawing, which its centerlines leave bare.

        The lines stay whole below them, because they hold the drawing together.
        """
        r = 0.5 * self.cfg.line_width
        body = poly.buffer(-r).buffer(r).intersection(poly)
        spots = [p for p in getattr(body, "geoms", [body]) if p.area >= 1.5]
        lines = [o for o in lines if o.kind != "mark"]
        if any("satin" in o.intent.technique for o in lines):
            # Satin along the lines already covers their full width.
            return
        thread = unary_union(
            [
                LineString(s.points).buffer(0.45 + o.intent.spread_mm)
                for o in lines
                for s in o.strokes
            ]
        )
        if sum(p.area for p in spots) > 0.6 * poly.area:
            # This is one short thick line. Its own thread covers it, up to the rim.
            spots = [p for p in spots if p.difference(thread).area >= 1]
        if sum(p.area for p in spots) < 0.03 * poly.area:
            return
        n, f, s = len(self.objects), self.frame, 1 / self.frame.scale
        for p in spots:
            g = affinity.affine_transform(p, [s, 0, 0, -s, f.cx, f.cy])
            self.add_plain(ink, g, parent, SOLID_PART)
        note = "a solid part covers the lines of the same drawing"
        self.stack(self.objects[n:], lines, note)

    def split(self, ink, g, girth, evidence, parent):
        """Separate broad areas from slender arms of the same color."""
        mask, x0, y0 = _crop_mask(g, self.density.shape)
        r = 0.5 * self.satin_limit() / self.frame.scale
        wide = imaging.opening(mask, r)
        if not wide.any() or wide.sum() > 0.92 * mask.sum():
            return False
        slim = mask & ~imaging.dilate(wide, 1.5)
        # Crumbs return to the broad part below, so no area is lost here.
        slim, _ = imaging.drop_small(slim, int(6 / self.frame.scale**2))
        if not slim.any():
            return False
        reach = self.cfg.tuck / self.frame.scale
        broad = mask & ~slim
        made = []
        for part in _polygons(broad):
            part = affinity.translate(part, x0, y0)
            if part.area * self.frame.scale**2 < self.cfg.smallest_area:
                continue
            n = len(self.objects)
            self.push_fill(
                ink,
                self.frame.shape(part),
                (),
                Evidence(part.area * self.frame.scale**2, basis="broad part"),
                parent,
            )
            made += self.objects[n:]
        arms = imaging.dilate(slim, reach) & mask
        for part in _polygons(arms):
            part = affinity.translate(part, x0, y0)
            n = len(self.objects)
            self.add_plain(ink, part, parent, "arm")
            self.stack(
                self.objects[n:],
                made,
                "the arm overlaps the broad part of the same color",
            )
        return True

    def add_lattice(self, ink, g, grid):
        """Separate solid borders from an open grid and keep every open cell."""
        s = self.frame.scale
        mask, x0, y0 = _crop_mask(g, self.density.shape)
        # A crossing of two bars is wider than one bar. The border is wider still.
        r = min(0.6 * grid["pitch"], 1.2 * grid["bar"])
        wide = imaging.opening(mask, r)
        thin = mask & ~imaging.dilate(wide, 1.0)
        # Corner crumbs of the opening are not grid bars. They stay with the border.
        thin, _ = imaging.drop_small(thin, 1.2 * grid["bar"] * grid["pitch"])
        solid = mask & ~thin
        solid, _ = imaging.drop_small(solid, int(0.9 * grid["pitch"] ** 2))
        thin = mask & ~solid
        borders = []
        for part in _polygons(solid):
            n = len(self.objects)
            self.add_plain(ink, affinity.translate(part, x0, y0), None, "border")
            borders += self.objects[n:]
        reach = max(self.cfg.tuck, 0.5) / s
        bars = mask & imaging.dilate(thin, reach)
        for part in _polygons(bars):
            part = affinity.translate(part, x0, y0)
            poly = self.frame.shape(part)
            strokes, _ = self.trace(part, line=False)
            if not strokes or poly.area < self.cfg.smallest_area:
                continue
            girth = _girth(strokes)
            n = len(self.objects)
            self.push(
                ink,
                "lattice",
                "open grid",
                poly,
                strokes,
                Evidence(
                    poly.area,
                    basis=f"{grid['holes']} even openings, pitch {grid['pitch'] * s:.1f} mm",
                ),
                Intent(
                    "double_running",
                    spread_mm=round(max(0.0, min(0.2, girth["p50"] / 2 - 0.2)), 3),
                    alternatives=("running", "bean"),
                    reason="open grid follows each visible bar",
                ),
                None,
            )
            self.stack(
                borders, self.objects[n:], "the border covers the ends of the grid"
            )

    def push_lines(self, ink, poly, strokes, girth, evidence, parent, label):
        pixel = self.metrics["mm_per_source_pixel"]
        strokes, ruled = straighten(
            _reach_ends(strokes, poly), pixel, arcs=bool(self.support)
        )
        if ruled["applied"]:
            self.metrics.setdefault("ruled", []).append(dict(ruled, color=ink.name))
        groups = _connected(strokes)
        spread = (
            max(0.0, min(0.2, girth["p50"] / 2 - 0.2)) if girth["p50"] > 0.6 else 0.0
        )
        for members in groups:
            chosen = tuple(strokes[i] for i in members)
            length = sum(
                math.fsum(map(math.dist, s.points, s.points[1:])) for s in chosen
            )
            if length < 0.6:
                dot = unary_union(
                    [LineString(v.points).buffer(max(v.widths) / 2) for v in chosen]
                )
                if dot.geom_type == "Polygon" and self.short_mark(ink, dot):
                    continue
                c = chosen[0].points[0]
                shape_ = dot if dot.geom_type == "Polygon" else dot.convex_hull
                need = self.cfg.width_mm * linework.mark_scale(shape_)
                self.push_mark(ink, None, chosen, sum(map(_ink_area, chosen)), need)
                self.tiny.append(
                    dict(
                        color=ink.name,
                        at_mm=[round(c[0], 2), round(c[1], 2)],
                        length_mm=round(length, 3),
                        minimum_design_width_mm=round(need, 1),
                    )
                )
                continue
            if _girth(chosen)["p50"] > self.thread_line:
                self.push_wide_line(ink, chosen, evidence, parent, label)
                continue
            alternatives = ["running", "bean"]
            if girth["p50"] >= self.cfg.satin_floor and len(groups) == 1:
                alternatives.insert(0, "satin")
            self.push(
                ink,
                "line_drawing",
                label or "line drawing",
                poly if len(groups) == 1 and poly.geom_type == "Polygon" else None,
                chosen,
                Evidence(
                    round(sum(_ink_area(s) for s in chosen), 3), basis=evidence.basis
                ),
                Intent(
                    "double_running",
                    spread_mm=round(spread, 3),
                    alternatives=tuple(alternatives),
                    reason=f"line width {girth['p50']:.2f} mm is too fine for a fill",
                ),
                parent,
                need=_line_width_needed(chosen, poly, self.cfg.width_mm),
            )

    def push_wide_line(self, ink, strokes, evidence, parent, label):
        """A line that is wider than running stitches cover becomes satin."""
        # The trace pinches where another color crosses. The pen itself does not.
        usual = _girth(strokes)["p50"]
        strokes = tuple(
            replace(
                s,
                widths=tuple(
                    round(float(min(max(w, 0.75 * usual), 1.3 * usual)), 4)
                    for w in _steady(s, 3 * usual)
                ),
            )
            for s in strokes
        )
        for members in _portions(strokes, LONGEST_SATIN):
            part = tuple(strokes[i] for i in members)
            legs = [
                (p, q, (u + v) / 4)
                for s in part
                for p, q, u, v in zip(s.points, s.points[1:], s.widths, s.widths[1:])
                if p != q
            ]
            strips = []
            if legs:
                lines = linestrings([v[:2] for v in legs])
                strips = buffer(lines, [v[2] for v in legs], quad_segs=6)
            poly = unary_union(strips).simplify(0.02)
            if poly.geom_type != "Polygon":
                poly = max(poly.geoms, key=lambda g: g.area)
            self.push(
                ink,
                "column",
                label or "wide line",
                poly,
                part,
                Evidence(round(poly.area, 3), basis=evidence.basis),
                Intent(
                    "satin",
                    alternatives=("directional_fill",),
                    reason=f"line width {usual:.2f} mm is too wide for running stitch",
                ),
                parent,
            )

    def short_mark(self, ink, shape):
        """Sew a very small mark as one line where a full stitch fits inside it."""
        found = linework.holds_a_stitch(shape)
        room = len(self.objects) - self.marks < self.most()
        dots = self.touching and room and self.seeds < self.room_for_dots
        dot = linework.seed(shape) if dots and not found else None
        if dot:
            self.seeds += 1
            self.push(
                ink,
                "line_drawing",
                "small dot",
                None,
                (Stroke(0, 1, *dot),),
                Evidence(round(shape.area, 4), basis="visible small mark"),
                Intent(
                    "bean",
                    alternatives=("double_running",),
                    reason="one stitch sewn three times is as large as this dot",
                ),
                None,
            )
            return True
        if not found:
            return False
        points, widths = found
        self.push(
            ink,
            "line_drawing",
            "small mark",
            None,
            (Stroke(0, 1, points, widths),),
            Evidence(round(shape.area, 4), basis="visible small mark"),
            Intent(
                "double_running",
                spread_mm=round(max(0.0, min(0.2, (widths[0] - 0.4) / 2)), 3),
                alternatives=("bean",),
                reason="one short line fills this small mark",
            ),
            None,
        )
        return True

    def recover(self, missed, inks):
        """Add marks that only the unreduced picture shows. Tiny ones are only listed."""
        sewn = listed = 0
        for m in missed:
            n = len(self.objects)
            large = m.area >= self.cfg.smallest_area
            if not m.doubt and (large or self.touching and m.area >= linework.SEED):
                f, u = self.frame, m.unit / self.frame.scale
                x = m.corner[0] / f.scale + f.cx
                y = f.cy - m.corner[1] / f.scale
                # The outline is traced on a finer grid, as for every other shape.
                fine = np.kron(m.mask, np.ones((3, 3), dtype=bool))
                for g in _polygons(fine):
                    g = affinity.affine_transform(g, [u / 3, 0, 0, u / 3, x, y])
                    if not large:
                        self.short_mark(inks[m.color], f.shape(g))
                    elif g.area * f.scale**2 >= 0.5 * self.cfg.smallest_area:
                        self.add_plain(inks[m.color], g, None, "small mark")
            if len(self.objects) == n:
                mark = Polygon(m.box)
                need = self.cfg.width_mm * linework.mark_scale(mark)
                chosen = m.area >= InterpretConfig.smallest_area
                reason = "smaller than the chosen smallest area" if chosen else None
                self.push_mark(inks[m.color], mark, (), m.area, need, m.doubt or reason)
                listed += 1
            else:
                sewn += 1
        self.within_limit()
        if sewn:
            self.notes.append(f"{sewn} small marks were added from the full picture")
        if listed:
            self.notes.append(f"{listed} small marks are listed but not sewn")

    def make_room(self, some=40):
        """Give up the smallest dots for larger shapes. They stay in the list of marks.

        Dots take what larger shapes leave of the allowed objects. How many pieces the
        larger ones need is only known at the end.
        """
        dots = [
            (o.evidence.visible_area_mm2, k)
            for k, o in enumerate(self.objects)
            if o.label == "small dot"
        ]
        for _, k in sorted(dots)[:some]:
            o = self.objects[k]
            self.seeds -= 1
            self.marks += 1
            shape_ = linework.visible(o)
            need = self.cfg.width_mm * linework.mark_scale(shape_)
            self.objects[k] = EmbroideryObject(
                o.id,
                "mark below stitch size",
                "mark",
                o.color,
                None,
                o.strokes,
                o.evidence,
                Intent("none", reason=FULL),
                review="needs_confirmation",
                reasons=(FULL,),
                minimum_design_width_mm=round(float(need), 1),
            )
        return bool(dots)

    def within_limit(self):
        while (over := len(self.objects) - self.marks - self.most()) > 0:
            if not self.make_room(over):
                raise TooManyShapes(f"more than {self.most()} objects")

    def push_mark(self, ink, poly, strokes, area, need, reason=None):
        """A visible mark below one stitch stays listed until the user decides."""
        self.marks += 1
        self.objects.append(
            EmbroideryObject(
                self.name("mark"),
                "mark below stitch size",
                "mark",
                ink.name,
                None if poly is None else polygon_record(poly),
                tuple(strokes),
                Evidence(round(float(area), 4), basis="visible small mark"),
                Intent("none", reason=reason or "shorter than one stitch at this size"),
                review="needs_confirmation",
                reasons=(reason or "too small to sew at this size",),
                minimum_design_width_mm=round(float(need), 1),
            )
        )

    def inferred(self, ink, poly):
        """Area below a front line. It is not visible, so it is reported apart."""
        below = self.hidden.get(ink.name)
        if below is None or poly is None:
            return 0.0
        f = self.frame
        s = 1 / f.scale
        shape_ = affinity.affine_transform(poly, [s, 0, 0, -s, f.cx, f.cy])
        part, x0, y0 = _crop_mask(shape_, below.shape)
        h, w = part.shape
        return float((part & below[y0 : y0 + h, x0 : x0 + w]).sum()) * f.scale**2

    def push(
        self, ink, kind, label, poly, strokes, evidence, intent, parent, need=None
    ):
        under = self.inferred(ink, poly) if kind not in ("line_drawing",) else 0.0
        if under > 0.01:
            evidence = Evidence(
                max(0.0, evidence.visible_area_mm2 - under),
                round(under, 4),
                evidence.contrast,
                (evidence.basis + "; runs on below a black line")[:400],
            )
        if self.close_edge and kind in FILLED:
            intent = replace(intent, close_edge=True)
        self.objects.append(
            EmbroideryObject(
                self.name(kind),
                label,
                kind,
                ink.name,
                None if poly is None else polygon_record(poly),
                tuple(strokes),
                evidence,
                intent,
                parent,
                minimum_design_width_mm=need,
            )
        )

    def thread(self):
        """Area under the thread of every object that was tried."""
        out = {}
        for o in self.objects:
            known = self.plans.get(o.id)
            if known and known[1]["layers"]:
                out[o.id] = self.prints[o.id]
        return out

    # First plan of every object that was tried, or None for the older readings.
    plans = None
    # Area under the thread of each of these plans.
    prints = None

    def plan(self, o):
        from . import object_digitizer

        plan = object_digitizer.plan_object(o)
        self.plans[o.id] = o, plan
        self.prints = self.prints or {}
        if plan["layers"]:
            # Measured a moment ago. Later it would have to be calculated again.
            path = plan["layers"][0]["paths"][-1]["needle_positions"]
            self.prints[o.id] = linework.imprint([(q["x_mm"], q["y_mm"]) for q in path])
        return _filled(plan)

    def fit_all(self, inks, since=0):
        """Divide every object from number `since` on that no stitch path fills.

        This comes after the layers are settled, because that step moves edges. So the
        plans made here are the final ones, and digitizing takes them as they are.
        """
        out, parts, changed = self.objects[:since], {}, False
        self.packed = len(self.objects) - self.marks > AGAIN
        for o in self.objects[since:]:
            made = [o]
            if o.kind in FILLED:
                made = self.fit(o, inks[o.color], parts)
            elif o.kind == "line_drawing":
                made = self.curl(o, inks[o.color])
                if o not in made:
                    parts[o.id] = [p.id for p in made]
                changed = changed or made != [o]
            out += made
        if not parts and not changed:
            return

        def ends(name):
            """Final objects for one name. A part can be divided again."""
            if name in parts:
                return [k for p in parts[name] for k in ends(p)]
            return [name] if name in kept else []

        kept = {o.id for o in out}
        self.objects = [
            replace(o, parent=next(iter(ends(o.parent)), None)) if o.parent else o
            for o in out
        ]
        # A division that was given up leaves relations without objects. They go too.
        self.relations = [
            replace(r, a=a, b=b)
            for r in self.relations
            for a in ends(r.a)
            for b in ends(r.b)
        ]
        self.metrics["fitted"] = len(parts)

    def fit(self, o, ink, parts, level=0):
        """The object, or its parts if they cover more of it together."""
        from .object_digitizer import TARGET

        before = self.plan(o)
        if before >= TARGET or level >= 5:
            return [o]
        best = None
        for shapes in necks.halves(o.polygon, o.strokes):
            others, self.objects = self.objects, []
            f, s = self.frame, 1 / self.frame.scale
            for part in shapes:
                small = part.area < self.cfg.smallest_area
                if small and self.short_mark(ink, part):
                    continue
                g = affinity.affine_transform(part, [s, 0, 0, -s, f.cx, f.cy])
                self.add_plain(ink, g, o.parent, o.label or "part")
            made, self.objects = self.objects, others
            out, below, after = [], {}, 0.0
            for p in made:
                if p.kind in FILLED:
                    out += self.fit(p, ink, below, level + 1)
                else:
                    self.plan(p)
                    out.append(p)
            size = 0.0
            for p in out:
                if p.polygon is not None:
                    size += p.polygon.area
                    after += p.polygon.area * _filled(self.plans[p.id][1])
            # Parts of a line overlap a little. Nothing counts twice.
            after *= min(1.0, o.polygon.area / max(size, 1e-9))
            if best is None or after > best[0]:
                best = after, out, below | {o.id: [p.id for p in made]}
            if after >= TARGET * o.polygon.area:
                break
        if best is None or best[0] <= before * o.polygon.area + 0.1:
            return [self.closer(o, before)]
        parts.update(best[2])
        return best[1]

    def closer(self, o, before):
        """The object with a run closer to its edge, if that covers more of it."""
        if o.intent.close_edge:
            return o
        plan, area = self.plans[o.id], self.prints.get(o.id)
        other = replace(o, intent=replace(o.intent, close_edge=True))
        if self.plan(other) > before:
            return other
        self.plans[o.id], self.prints[o.id] = plan, area
        return o

    def curl(self, o, ink):
        """A line that is curled up more tightly than one stitch is a dot."""
        self.plan(o)
        plan = self.plans[o.id][1]
        gaps = any(i["code"] == "line_detail_missing" for i in plan["issues"])
        if plan["layers"] and not gaps:
            return self.body(o, ink) if self.touching else [o]
        dot = unary_union(
            [LineString(v.points).buffer(max(v.widths) / 2) for v in o.strokes]
        )
        if plan["layers"]:
            return self.solid_dot(o, ink, dot) or self.resumed(o, ink)
        others, self.objects = self.objects, []
        if dot.geom_type != "Polygon" or not self.short_mark(ink, dot):
            shape_ = dot if dot.geom_type == "Polygon" else dot.convex_hull
            need = self.cfg.width_mm * linework.mark_scale(shape_)
            self.push_mark(ink, shape_, o.strokes, dot.area, need)
        made, self.objects = self.objects, others
        for p in made:
            self.plan(p)
        return made

    def resumed(self, o, ink, level=0):
        """The line and, if its path stopped on the way, the rest as further lines.

        In a net of hundreds of lines one spot can leave no room for a legal stitch, and
        everything behind it stayed bare. The lines that were not reached start again
        from an end of their own.
        """
        plan = self.plans[o.id][1]
        if not self.touching or level >= 4 or len(o.strokes) < 2 or not plan["layers"]:
            return [o]
        path = plan["layers"][0]["paths"][-1]["needle_positions"]
        near = linework.imprint([(q["x_mm"], q["y_mm"]) for q in path]).buffer(0.05)
        drawn = [LineString(v.points) for v in o.strokes]
        bare = [v.difference(near).length for v in drawn]
        if sum(bare) < max(3.0, 0.03 * sum(v.length for v in drawn)):
            return [o]
        far = [b > 0.5 * v.length for b, v in zip(bare, drawn)]
        parts = []
        for want in (False, True):
            chosen = tuple(v for v, f in zip(o.strokes, far) if f is want)
            parts += [tuple(chosen[i] for i in g) for g in _connected(chosen)]
        if len(parts) < 2:
            return [o]
        others, self.objects = self.objects, []
        for lines in parts:
            length = sum(LineString(v.points).length for v in lines)
            wide = unary_union(
                [LineString(v.points).buffer(max(v.widths) / 2 + 0.1) for v in lines]
            )
            shape_ = o.polygon.intersection(wide) if o.polygon is not None else wide
            if length < 0.6:
                dot = shape_ if shape_.geom_type == "Polygon" else shape_.convex_hull
                need = self.cfg.width_mm * linework.mark_scale(dot)
                self.push_mark(ink, dot, lines, dot.area, need)
                continue
            self.push(
                ink,
                "line_drawing",
                o.label,
                shape_ if shape_.geom_type == "Polygon" else None,
                lines,
                Evidence(
                    round(sum(_ink_area(v) for v in lines), 3), basis=o.evidence.basis
                ),
                o.intent,
                o.parent,
                need=o.minimum_design_width_mm,
            )
        made, self.objects = self.objects, others
        out = []
        for p in made:
            self.plan(p)
            whole = p.kind != "line_drawing"
            out += [p] if whole else self.resumed(p, ink, level + 1)
        return out

    # In a very full design every further spot has to be worth its cut.
    packed = False

    def body(self, o, ink):
        """The line, with a filled spot wherever it swells to more than its thread.

        The bud at the end of a painted stem is a little wider than two threads. Too
        small for a shape of its own, it stayed part of the stem and was sewn as a line
        through its middle, with bare paint on both sides.
        """
        if (
            o.polygon is None
            or max((max(v.widths) for v in o.strokes), default=0) < 0.8
        ):
            return [o]
        least, spot_least = (0.5, 0.5) if self.packed else (0.3, 0.15)
        path = self.plans[o.id][1]["layers"][0]["paths"][-1]["needle_positions"]
        thread = linework.imprint([(q["x_mm"], q["y_mm"]) for q in path])
        near = thread.buffer(0.15)
        if o.polygon.difference(near).area < least:
            return [o]
        if o.polygon.area <= 4 and not o.polygon.interiors:
            # The whole mark is one small body. Filled, it needs no line below.
            whole = self.solid_dot(o, ink, o.polygon)
            if whole:
                return whole
        swell = o.polygon.buffer(-0.35).buffer(0.35).intersection(o.polygon)
        made, note = [], "a solid part covers the lines of the same drawing"
        for spot in getattr(swell, "geoms", [swell]):
            bare = spot.difference(near).area
            if spot.geom_type != "Polygon" or spot.area < 0.5 or bare < spot_least:
                continue
            parts = self.solid_dot(replace(o, parent=o.id), ink, spot) or []
            covered = [
                linework.imprint(
                    [
                        (q["x_mm"], q["y_mm"])
                        for q in self.plans[p.id][1]["layers"][0]["paths"][-1][
                            "needle_positions"
                        ]
                    ]
                )
                for p in parts
            ]
            if (
                parts
                and spot.difference(unary_union([near, *covered])).area < 0.5 * bare
            ):
                made += parts
        # What lies above or below the line does so for its spots as well.
        self.relations += [
            replace(r, a=p.id if r.a == o.id else r.a, b=p.id if r.b == o.id else r.b)
            for p in made
            for r in self.relations
            if o.id in (r.a, r.b)
        ]
        self.stack(made, [o], note)
        return [o, *made]

    def solid_dot(self, o, ink, dot, largest=4.0):
        """The filled dot for a small knot of lines, or None if it covers less.

        Lines this close together leave no cloth between them. A stitch along them
        would skip some, but a few stitches across cover them all.
        """
        from .object_digitizer import TARGET

        if dot.geom_type != "Polygon" or dot.area > largest:
            return None
        rings = [r for r in dot.interiors if Polygon(r).area > 0.15]
        dot = Polygon(dot.exterior, rings)
        others, self.objects = self.objects, []
        self.push_blob(ink, dot, o.evidence, o.parent, "small mark", line=False)
        made, self.objects = self.objects, others
        for p in made:
            if p.kind not in FILLED or self.plan(p) < TARGET:
                return None
        return made

    def stack(self, upper, lower, note):
        for a in upper:
            for b in lower:
                if a.polygon is None or b.polygon is None:
                    continue
                if a.polygon.intersects(b.polygon):
                    self.relations.append(
                        Relation("above", a.id, b.id, "visible", note)
                    )

    # --- different colors ----------------------------------------------------

    def order_colors(self):
        """Front and back from continuity: the interrupted color lies behind."""
        from .hidden_travel import join
        from .layer_order import settle

        if self.drawn is not None:
            self.objects, self.relations, report = join(self.objects, self.relations)
            self.metrics["hidden_runs"] = report
        self.objects, self.relations = settle(
            self.objects, self.relations, self.cfg, self.metrics, self.notes
        )


# Kinds that a satin or a set of rows has to fill.
FILLED = ("column", "ring", "fill")


def _filled(plan):
    """Share of an object that its first plan covers."""
    if not plan["layers"]:
        return 0.0
    if plan["status"] == "supported":
        return 1.0
    return max((t.get("ratio", 0.0) for t in plan["object"]["attempts"]), default=0.0)


def _cut_ring(poly, cloth):
    """Parts of a ring where the picture shows thread."""
    # Blur along the border is no gap. A real one reaches well into the ring.
    away = cloth.intersection(poly).buffer(-0.2).buffer(0.2)
    if away.area < 0.02 * poly.area:
        return [poly]
    left = poly.difference(cloth).buffer(-0.2).buffer(0.2)
    return [
        g
        for g in getattr(left, "geoms", [left])
        if g.geom_type == "Polygon" and g.area > 0.5
    ]


def _reach_ends(strokes, poly):
    """Extend free line ends to the artwork edge, less half a thread.

    Thinning stops about half a line width before the end of a line.
    """
    degree = {}
    for s in strokes:
        for node in (s.a, s.b):
            degree[node] = degree.get(node, 0) + 1
    out = []
    for s in strokes:
        points, widths = list(s.points), list(s.widths)
        for front in (True, False):
            if degree[s.a if front else s.b] != 1 or len(points) < 2:
                continue
            line = points if front else points[::-1]
            tip = np.array(line[0])
            back = next((q for q in line[1:] if math.dist(q, line[0]) >= 0.6), line[-1])
            v = tip - np.array(back)
            size = float(np.hypot(*v))
            if size < 0.1:
                continue
            wide = widths[0] if front else widths[-1]
            end = tip + v / size * (0.8 * wide + 0.3)
            ray = poly.intersection(LineString((tip, end)))
            room = max(
                (
                    g.length
                    for g in getattr(ray, "geoms", [ray])
                    if g.geom_type == "LineString" and g.distance(Point(tip)) < 1e-6
                ),
                default=0.0,
            )
            room -= 0.5 * linework.THREAD
            if room < 0.05:
                continue
            spot = tuple(round(float(x), 4) for x in tip + v / size * room)
            if front:
                points.insert(0, spot)
                widths.insert(0, wide)
            else:
                points.append(spot)
                widths.append(wide)
        out.append(Stroke(s.a, s.b, tuple(points), tuple(widths)))
    return tuple(out)


def _ink_area(s):
    return math.fsum(
        math.dist(p, q) * (u + v) / 2
        for p, q, u, v in zip(s.points, s.points[1:], s.widths, s.widths[1:])
    )


def _connected(strokes):
    parent = {}

    def find(v):
        while parent.setdefault(v, v) != v:
            parent[v] = parent[parent[v]]
            v = parent[v]
        return v

    for s in strokes:
        parent[find(s.a)] = find(s.b)
    groups = {}
    for i, s in enumerate(strokes):
        groups.setdefault(find(s.a), []).append(i)
    return sorted(groups.values(), key=lambda g: (-len(g), g))


def _line_width_needed(strokes, poly, width):
    """Design width at which the narrowest quarter of open spaces stays open."""
    holes = [Polygon(r) for p in getattr(poly, "geoms", [poly]) for r in p.interiors]
    details = []
    for h in holes:
        clear = linework._inscribed(h)
        if clear > 0:
            # Thread is 0.4 mm. An opening needs visible cloth beside it.
            drawn = float(np.median([w for s in strokes for w in s.widths]))
            details.append((clear + max(0.0, drawn - linework.THREAD), 0.6))
    return linework.minimum_width(width, details, share=0.95)
