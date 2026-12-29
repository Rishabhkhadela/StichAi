"""Compare finished stitches with the source pixels.

The digitizer proves that stitches match its own objects. This audit asks the other
question: do they match the picture? It reads the original bytes and the final needle
positions. It does not read the masks, objects or widths found by the interpreter, so
an interpretation error cannot hide here. Only the scale and position are shared.
"""

import hashlib
import io
import math
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw
from shapely.geometry import shape as geometry
from shapely.ops import unary_union

from . import disputed, imaging, picked_areas
from .recent import Recent

THREAD = 0.4
# CIE76 distance that nobody would call the same thread, even with shading.
COLOR_LIMIT = 30.0
# Where two threads meet, a picture mixes them over about this many of its pixels.
EDGE_PX = 1.25
# Largest change of hue, in Lab, that uneven light and paper can explain.
HUE_DRIFT = 9.0
# From this change of hue on, an area is another color, even if it is just as bright.
OWN_HUE = 14.0
# A border color that covers less of the picture is a thin edge, not cloth.
MARGIN = 0.03
# A thin edge along more of the border is a drawn frame and belongs to the artwork.
FRAME = 0.6
# Smallest opening, in source pixels, for a count that does not depend on the size.
OPENING_PX = 6
# Rows of a picture that are measured together. A large picture needs less memory then.
BAND = 96
# Colors that are compared at a time.
ROWS = 1 << 16


def _paper(rgb, named=None):
    """Bare tone at every pixel. A photo is lit unevenly, so the tone may drift."""
    base = _tone(rgb, named)
    h, w = rgb.shape[:2]
    size = max(12, min(h, w) // 9)
    ny, nx = max(1, round(h / size)), max(1, round(w / size))
    grid = np.tile(base.astype(np.float32), (ny, nx, 1))
    if base.min() > 150:
        own = _lab(base[None].astype(np.float32))
        for j in range(ny):
            for i in range(nx):
                cell = rgb[
                    j * h // ny : (j + 1) * h // ny, i * w // nx : (i + 1) * w // nx
                ].reshape(-1, 3)
                # Only a small drift is light. A larger one is artwork.
                calm = cell[np.abs(cell - base).max(axis=1) <= 60]
                even = calm[np.ptp(calm, axis=1) <= np.ptp(base) + 22]
                if len(even) >= 0.15 * len(cell):
                    tone = np.median(even, axis=0)
                    # Light makes the ground brighter or darker, but keeps its hue.
                    if np.hypot(*(_lab(tone[None]) - own)[0, 1:]) <= HUE_DRIFT:
                        grid[j, i] = tone
    planes = [
        np.asarray(
            Image.fromarray(grid[..., k]).resize((w, h), Image.Resampling.BILINEAR)
        )
        for k in range(3)
    ]
    return np.stack(planes, axis=-1)


def even_paper(paper, limit=10.0):
    """The bare tone without the places that took a pale area for the ground.

    Light changes slowly over a picture. A place in the middle of a white flower, where
    the tone jumps, shows the flower. The fixed measurement keeps the first estimate.
    """
    h, w = paper.shape[:2]
    size = max(12, min(h, w) // 9)
    ny, nx = max(1, round(h / size)), max(1, round(w / size))
    if ny < 3 or nx < 3:
        return paper
    ys = ((np.arange(ny) + 0.5) * h / ny).astype(int)
    xs = ((np.arange(nx) + 0.5) * w / nx).astype(int)
    tones = paper[ys][:, xs].reshape(-1, 3)
    v, u = (a.ravel() for a in np.mgrid[-1 : 1 : ny * 1j, -1 : 1 : nx * 1j])
    form = np.stack([np.ones_like(u), u, v, u * u, u * v, v * v], axis=1)
    # Most of the places show the ground. The fit leaves the others out step by step.
    good = np.abs(tones - np.median(tones, axis=0)).max(axis=1) <= 2 * limit
    for _ in range(8):
        if good.sum() < 0.5 * len(good):
            return paper
        fit = form @ np.linalg.lstsq(form[good], tones[good], rcond=None)[0]
        off = np.abs(tones - fit).max(axis=1)
        now = off <= limit
        if (now == good).all():
            break
        good = now
    if good.all():
        return paper
    tones = np.where(good[:, None], tones, fit).reshape(ny, nx, 3).astype(np.float32)
    planes = [
        np.asarray(
            Image.fromarray(tones[..., k]).resize((w, h), Image.Resampling.BILINEAR)
        )
        for k in range(3)
    ]
    return np.stack(planes, axis=-1)


# Least contrast, in one RGB channel, of a mark on ground of unknown calmness.
VISIBLE = 45.0
# No area is fainter than this. A person would not call it drawn.
FAINTEST = 24.0
# Speck of cloth texture, as a share of the smallest area that can be sewn.
SPECK = 0.6


# Smallest area to sew, in pixels, of a picture as the reader sees it.
USUAL = 60.0
# Longest side in pixels at which faint areas are judged. The reading works at this size.
LOOK = 700


def _spread(values):
    """Usual value and usual deviation. A few strong marks do not change them."""
    middle = float(np.median(values))
    return middle, 1.4826 * float(np.median(np.abs(values - middle)))


def foreground(contrast, seen, skip, least, rgb=None):
    """What is drawn, judged by how calm the cloth itself is.

    One limit for every picture takes the weave of a satin for artwork, and pale petals
    on smooth paper for cloth. Here the bare ground tells how far it varies. Specks that
    do not stand out from that are texture. An area below the usual limit is drawn if it
    is clearly outside of what the ground does, large enough to sew, and has a clear
    edge. A stain and a shadow fade out instead.

    `seen` is what the fixed limit finds and `least` the smallest area to sew, in pixels.
    With the picture itself, a pale area also takes along weaker parts of its color.
    Returns (drawn, facts about the ground).
    """
    # All distances grow with the picture, so that a larger scan reads the same.
    s = max(1.0, math.sqrt(least / USUAL))
    calm = imaging.gaussian(contrast.astype(np.float32), 0.7 * s)
    away = ~imaging.dilate(imaging.opening(seen, 1.0), 4 * s) & ~skip
    if away.sum() < 500:
        away = ~seen & ~skip
    if away.sum() < 500:
        return seen, None
    middle, noise = _spread(contrast[away])
    facts = dict(middle=round(middle, 1), noise=round(noise, 1), texture_px=0)
    facts["faint_px"] = 0
    out = seen
    high, low = (
        middle + 7 * noise,
        max(FAINTEST, float(np.dot(_spread(calm[away]), (1, 6)))),
    )
    if high > VISIBLE:
        labels, counts = imaging.components(seen, limit=400000)
        peak = imaging.peaks(labels, contrast, len(counts))
        weak = (counts < SPECK * least) & (peak < high)
        weak[0] = False
        # A crumb beside a drawn line is a piece of that line.
        strong = seen & ~weak[labels]
        beside = np.bincount(
            labels.ravel(), imaging.dilate(strong, 3 * s).ravel(), len(counts)
        )
        weak &= beside < 0.5 * counts
        out = seen & ~weak[labels]
        facts["texture_px"] = int(counts[weak].sum())
    if low < VISIBLE:
        # The blurred rim of a strong shape is no faint area of its own.
        room = (calm > low) & ~skip & ~seen
        labels, counts = imaging.components(
            room & ~imaging.dilate(seen, 2 * s), limit=400000
        )
        if len(counts) > 1:
            inside = labels > 0
            edge = inside & ~imaging.erode(inside | seen, s)
            reach = round(2 * s)
            jump = imaging.window_max(calm, reach) + imaging.window_max(-calm, reach)
            names, steps, own = labels[edge], jump[edge], calm[inside]
            size = np.maximum(np.bincount(labels[inside], own, len(counts)), 1e-6)
            mean = size / np.maximum(counts, 1)
            rim = np.maximum(np.bincount(names, minlength=len(counts)), 1)
            step = np.bincount(names, steps, len(counts)) / rim
            keep = (counts >= least) & (step > 0.6 * (mean - middle))
            keep[0] = False
            if keep.any():
                # What is clear of the ground carries its weaker parts along.
                soft = max(0.66 * FAINTEST, float(np.dot(_spread(calm[away]), (1, 4))))
                found = keep[labels] & inside
                found = imaging.dilate(found, 4 * s) & (calm > soft) & ~skip & ~seen
                # The blurred rim is no part of a pale area either. A dark line across
                # the area is no measure for that.
                own = np.where(seen, 0, np.minimum(calm, VISIBLE))
                found &= calm > 0.55 * imaging.window_max(own, 2)
                if rgb is not None:
                    found = _weaker(
                        calm, found, seen, skip, soft, middle, least, s, rgb
                    )
                out = out | found
                facts["faint_px"] = int(found.sum())
    return out, facts


def _weaker(calm, found, seen, skip, soft, middle, least, s, rgb):
    """Grow pale areas into their slightly weaker parts, across dark lines as well.

    A part belongs to a pale area nearby when it has about the same color, and when it
    ends as clearly wherever it borders on bare ground. A part between lines has no such
    border. The shade between the dots of a stippled shadow has another color.

    Only a pale area with some body takes other parts along. The narrow shade beside a
    painted stem does not.
    """
    own = np.where(seen, 0, np.minimum(calm, VISIBLE))
    solid = calm > 0.55 * imaging.window_max(own, 2)
    for _ in range(6):
        body = found & imaging.dilate(imaging.erode(found, 4 * s), 5 * s)
        if not body.any():
            break
        room = (calm > soft) & ~skip & ~found & ~imaging.dilate(seen, 2 * s)
        labels, counts = imaging.components(room, limit=400000)
        if len(counts) < 2:
            break
        inside = labels > 0
        size = np.bincount(labels[inside], calm[inside], len(counts))
        mean = size / np.maximum(counts, 1)
        # Tone of the pale area nearby, over the usual width of a line.
        share = np.maximum(imaging.gaussian(body.astype(np.float32), 2.5 * s), 1e-3)
        beside = inside & imaging.dilate(body, 5 * s)
        meets = np.bincount(labels[beside], minlength=len(counts))

        def nearby(values):
            part = imaging.gaussian(np.where(body, values, 0), 2.5 * s) / share
            sums = np.bincount(labels[beside], part[beside], len(counts))
            return sums / np.maximum(meets, 1)

        tone, off = nearby(calm), np.zeros(len(counts))
        for k in range(3):
            mine = np.bincount(labels[inside], rgb[..., k][inside], len(counts))
            off = np.maximum(
                off, np.abs(mine / np.maximum(counts, 1) - nearby(rgb[..., k]))
            )
        edge = inside & ~imaging.erode(inside | seen | found, s)
        reach = round(2 * s)
        jump = imaging.window_max(calm, reach) + imaging.window_max(-calm, reach)
        rim = np.bincount(labels[edge], minlength=len(counts))
        step = np.bincount(labels[edge], jump[edge], len(counts)) / np.maximum(rim, 1)
        clear = (rim < 0.5 * np.sqrt(counts)) | (step > 0.6 * (mean - middle))
        more = (counts >= 0.25 * least) & (meets > 0) & clear
        more &= (mean > 0.7 * tone) & (mean < 1.4 * tone) & (off < 0.5 * FAINTEST)
        more[0] = False
        if not more.any():
            break
        grown = imaging.dilate(more[labels], 2 * s) & (calm > soft) & ~skip & ~seen
        found = found | grown & solid
    return found


def continued(rgb, seen, ignored, paper=None):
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


def _no_blend(rgb, paper, contrast):
    """How far a pixel is from any blend of the cloth and its strongest neighbor.

    Returns (distance, contrast of that neighbor), both for every pixel.
    """
    if len(contrast) > BAND + 4:
        # A few rows at a time, each with the two rows around it.
        off, best = np.empty_like(contrast), np.empty_like(contrast)
        for y in range(0, len(contrast), BAND):
            a, b = max(0, y - 2), min(len(contrast), y + BAND + 2)
            part = _no_blend(rgb[a:b], paper[a:b], contrast[a:b])
            end = min(len(contrast), y + BAND)
            off[y:end], best[y:end] = (v[y - a : end - a] for v in part)
        return off, best
    wide = np.pad(contrast, 2, mode="edge")
    tone = np.pad(rgb, ((2, 2), (2, 2), (0, 0)), mode="edge")
    h, w = contrast.shape
    best, dark = contrast.copy(), rgb.copy()
    for j in range(5):
        for i in range(5):
            near = wide[j : j + h, i : i + w]
            more = near > best
            best = np.where(more, near, best)
            dark[more] = tone[j : j + h, i : i + w][more]
    line = dark - paper
    size = np.maximum((line**2).sum(axis=2), 1.0)
    part = np.clip(((rgb - paper) * line).sum(axis=2) / size, 0, 1)
    return np.linalg.norm(rgb - paper - part[..., None] * line, axis=2), best


def _other_thread(rgb, paper, contrast, limit=30.0, blend=None):
    """1 where a pixel is neither cloth nor cloth blended with its darkest neighbor."""
    off, _ = blend or _no_blend(rgb, paper, contrast)
    return ((off > limit) & (contrast > 45)).astype(np.float32)


def _own_hue(rgb, paper, contrast, blend=None):
    """Areas as bright as the ground, but clearly of another hue.

    Olive leaves on mauve paper differ from it by less than 45 in every channel, and
    nobody would call them bare. Only areas count, because a blurred edge between two
    colors also passes through other hues. Shadow and dirt keep the hue of the ground.
    A narrow gap between two red shapes is pink in the picture and still bare.
    """
    lab = imaging.gaussian(_lab_picture(rgb), 0.7)
    far = np.empty(contrast.shape, dtype=bool)
    for y in range(0, len(far), BAND):
        away = lab[y : y + BAND, :, 1:] - _lab(paper[y : y + BAND])[..., 1:]
        far[y : y + BAND] = np.hypot(away[..., 0], away[..., 1]) > OWN_HUE
    seen = (contrast > 45) & (contrast > 0.55 * imaging.window_max(contrast, 2))
    far &= ~seen
    if not far.any():
        return far
    off, beside = blend or _no_blend(rgb, paper, contrast)
    far &= (off > 15) | (beside <= 45)
    return imaging.dilate(imaging.opening(far, 1.0), 1.0) & far


def _like(rgb, tone, limit=40.0):
    return np.linalg.norm(rgb - np.asarray(tone, dtype=np.float32), axis=-1) < limit


def thin_edge(rgb):
    """(usual color of the border, whether it is a thin edge, share of the border)."""
    border = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
    tone = _ground(rgb, border)
    thin = float(_like(rgb, tone).mean()) < MARGIN
    return tone, thin, float(_like(border, tone).mean())


def surroundings(rgb, named=None):
    """What lies around the artwork in a photo, as (tone, mask), or None.

    A black strip beside a photographed cloth is neither cloth nor thread. It is found
    when the usual color of the border covers almost nothing of the picture. A line all
    around the picture is a drawn frame, and nobody wants to lose that. A wall covers
    more, and only a person can tell it from cloth, so its color can be `named`.
    """
    if named is None:
        tone, thin, share = thin_edge(rgb)
        if not thin or share > FRAME:
            return None
    else:
        tone = _picked(rgb, named)
    labels, _ = imaging.components(_like(rgb, tone), limit=400000)
    rim = np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]])
    mask = np.isin(labels, np.unique(rim[rim > 0]))
    # The blurred line where it meets the artwork belongs to neither of them.
    return tone, imaging.dilate(mask, 2.0)


def _picked(rgb, named):
    """The color of the picture that a person pointed at, or a clear refusal."""
    near = _like(rgb, named)
    if near.mean() < 0.01:
        raise ValueError(f"the picture has no area near the color {list(named)}")
    return np.median(rgb[near], axis=0)


def _tone(rgb, named=None):
    """Tone of the bare ground: the one that a person named, or the usual one."""
    if named is not None:
        return _picked(rgb, named)
    tone, thin, _ = thin_edge(rgb)
    # Under a thin edge, the cloth is what covers most of the picture.
    return _commonest(rgb.reshape(-1, 3)) if thin else tone


def _ground(rgb, border):
    """The border tone if it is even, or else the usual bright tone."""
    tone = np.median(border, axis=0)
    if (np.abs(border - tone).max(axis=1) <= 30).mean() > 0.6:
        return tone
    pale = rgb[rgb.min(axis=2) > 150]
    if len(pale) > 0.12 * rgb.shape[0] * rgb.shape[1]:
        return np.median(pale, axis=0)
    return _commonest(border)


def _commonest(pixels, close=40.0):
    """The tone that most pixels are near to. It always is a tone of the picture.

    The median of each channel can mix black, orange and green into a brown that the
    artwork does not have. That happens where a pattern runs off the picture.
    """
    cell = np.floor(np.asarray(pixels) / 16).astype(np.int64)
    cube = np.zeros((18, 18, 18))
    np.add.at(cube, tuple(cell.T + 1), 1)
    near = sum(
        np.roll(cube, (i, j, k), axis=(0, 1, 2))
        for i in (-1, 0, 1)
        for j in (-1, 0, 1)
        for k in (-1, 0, 1)
    )
    seat = np.array(np.unravel_index(int(near.argmax()), near.shape)) - 1
    tone = 16.0 * seat + 8
    for _ in range(3):
        mine = pixels[np.linalg.norm(pixels - tone, axis=1) < close]
        if not len(mine):
            break
        tone = np.median(mine, axis=0)
    return tone


def _clusters(mask, floor, unit, place, limit=12):
    labels, counts = imaging.components(mask)
    out = []
    for k in np.argsort(-counts):
        area = float(counts[k]) * unit
        if not k or area < floor:
            continue
        ys, xs = np.nonzero(labels == k)
        x, y = place(xs.mean() + 0.5, ys.mean() + 0.5)
        out.append(
            dict(
                at_mm=[round(float(x), 2), round(float(y), 2)], area_mm2=round(area, 3)
            )
        )
        if len(out) >= limit:
            break
    return out


def _typical(pixels, thread):
    """The usual color of these pixels, and how far the spool is from it."""
    tone = np.median(pixels, axis=0)
    error = np.linalg.norm(_lab(tone[None]) - _lab(thread[None]))
    return [int(round(float(v))) for v in tone], round(float(error), 1)


# So many pixels of one thread are enough to know its usual color.
SAMPLE = 20000


def solid_tones(v):
    """{thread: (solid mm², some of its pixels in the picture)}.

    Solid is what `_compare` takes to judge a thread: away from edges and other threads.
    A merge of two threads can so be judged before anything is sewn again.
    """
    if getattr(v, "solid", None) is not None:
        return v.solid
    ink, k = v.ink if v.drawn is None else v.drawn, v.k
    core = (imaging.distance(ink, limit=2 * k + 1) > 2 * k) & v.sewn
    calm = _median3(v.rgb)
    v.solid = {}
    for i, name in enumerate(v.names):
        ys, xs = np.nonzero(core & (v.owner == i + 1))
        if len(ys) * v.unit**2 < 1:
            v.solid[name] = 0.0, np.empty((0, 3), dtype=np.float32)
            continue
        others = imaging.dilate(v.sewn & (v.owner != i + 1), EDGE_PX * k)[ys, xs]
        if (~others).sum() * v.unit**2 >= 1:
            ys, xs = ys[~others], xs[~others]
        area = len(ys) * v.unit**2
        step = max(1, len(ys) // SAMPLE)
        ys, xs = ys[::step] // k, xs[::step] // k
        seen = calm[np.minimum(ys, v.im.height - 1), np.minimum(xs, v.im.width - 1)]
        v.solid[name] = float(area), seen.astype(np.float32)
    return v.solid


class Scene:
    """The picture and the sewn thread on one raster. Read by every comparison."""

    def __init__(self, **values):
        self.__dict__.update(values)


def _read(raw, graph):
    """What the picture itself shows, before any thread is drawn over it.

    Returns (picture, its pixels, bare tone, samples per pixel, ink, part around it).
    """
    im = Image.open(io.BytesIO(raw))
    im.load()
    if im.mode in ("RGBA", "LA", "P"):
        rgba = im.convert("RGBA")
        white = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        im = Image.alpha_composite(white, rgba)
    im = im.convert("RGB")
    x0, y0, x1, y1 = graph.source["crop_px"]
    im = im.crop((x0, y0, x1, y1))
    mm = graph.metrics["mm_per_source_pixel"]
    # Work near 0.1 mm per sample, within a fixed budget.
    k = max(1, min(6, math.ceil(mm / 0.12)))
    k = min(k, max(1, int(math.sqrt(4e6 / (im.width * im.height)))))
    rgb = np.asarray(im).astype(np.float32)
    settings = graph.source.get("settings", {})
    paper = _paper(rgb, settings.get("ground"))
    contrast = np.abs(rgb - paper).max(axis=2)
    skip = np.zeros(contrast.shape, dtype=bool)
    around = surroundings(rgb, settings.get("around"))
    if around:
        skip |= around[1]
    for x, y, w, h in graph.source.get("exclude_px", ()):
        skip[max(0, y) : y + h, max(0, x) : x + w] = True
    marked = picked_areas.masks(
        settings.get("areas", ()), im.size, corner=graph.source["crop_px"][:2]
    )
    if marked:
        skip = (skip | marked[1]) & ~marked[0]
    contrast[skip] = 0
    blend = _no_blend(rgb, paper, contrast)
    other = _own_hue(rgb, paper, contrast, blend) & ~skip
    peak = imaging.window_max(contrast, 2)
    fine = imaging.resize(contrast, k)
    ink = (fine > 0.55 * imaging.resize(peak, k)) & (fine > 45)
    # Pale thread beside dark thread is weaker than half of its neighbor. It is still
    # thread, because no mix of the neighbor and the cloth has its color.
    pale = _other_thread(rgb, paper, contrast, blend=blend)
    ink |= (imaging.resize(pale, k) > 0.5) & (fine > 45)
    ink |= imaging.resize(other.astype(np.float32), k) > 0.5
    if marked:
        ink |= imaging.resize(marked[0].astype(np.float32), k) > 0.5
    drawn, facts = _drawn(rgb, paper, contrast, skip, ink, k, settings, mm)
    if facts is not None and max(im.size) > LOOK:
        drawn, facts = _from_afar(im, paper, skip, ink, drawn, facts, settings, mm)
    return im, rgb, paper, k, ink, around, drawn, facts


def _drawn(rgb, paper, contrast, skip, ink, k, settings, mm):
    """The ink when the cloth itself says how strong a mark has to be.

    Returns (ink or None, facts). None where that changes nothing.
    """
    seen = contrast > VISIBLE
    least = settings.get("smallest_area", 0.35) / mm**2
    even = even_paper(paper)
    if even is not paper:
        paper, contrast = even, np.where(skip, 0, np.abs(rgb - even).max(axis=2))
    out, facts = foreground(contrast, seen, skip, least, rgb)
    if facts is not None and max(contrast.shape) <= LOOK:
        # The faint parts of a visible line belong to the line.
        out = out | continued(rgb, out, skip, paper)
        facts["faint_px"] = int((out & ~seen).sum())
    if facts is None or not (facts["faint_px"] or facts["texture_px"]):
        return None, facts
    faint = imaging.resize((out & ~seen).astype(np.float32), k) > 0.5
    texture = imaging.resize((seen & ~out).astype(np.float32), k) > 0.5
    facts["faint"], facts["texture"] = faint & ~ink, texture & ink
    return ink & ~texture | faint, facts


def _from_afar(im, paper, skip, ink, drawn, facts, settings, mm):
    """The faint areas of a large picture, judged on a reduced copy of it.

    Averaging takes the grain away, so that a pale area shows more clearly. The specks of
    the weave can only be judged at full size.
    """
    f = LOOK / max(im.size)
    size = (round(im.width * f), round(im.height * f))
    rgb = np.asarray(im.resize(size, Image.Resampling.LANCZOS)).astype(np.float32)
    # The bare tone may change over the picture, but only slowly.
    ys = np.minimum(((np.arange(size[1]) + 0.5) / f).astype(int), im.height - 1)
    xs = np.minimum(((np.arange(size[0]) + 0.5) / f).astype(int), im.width - 1)
    paper, skip = paper[ys][:, xs], skip[ys][:, xs]
    contrast = np.abs(rgb - paper).max(axis=2)
    contrast[skip] = 0
    seen = contrast > VISIBLE
    even = even_paper(paper)
    if even is not paper:
        paper, contrast = even, np.where(skip, 0, np.abs(rgb - even).max(axis=2))
    least = settings.get("smallest_area", 0.35) / (mm / f) ** 2
    out, seen_facts = foreground(contrast, seen, skip, least, rgb)
    texture = facts.get("texture", np.zeros_like(ink))
    facts = dict(facts, faint_px=0, texture=texture, faint=np.zeros_like(ink))
    if seen_facts is not None:
        out = out | continued(rgb, out, skip, paper)
        found = Image.fromarray((out & ~seen).astype(np.uint8) * 255)
        found = found.resize(ink.shape[::-1], Image.Resampling.BILINEAR)
        facts["faint"] = (np.asarray(found) > 127) & ~ink
        facts["faint_px"] = int((out & ~seen).sum())
    if not (facts["faint_px"] or facts["texture_px"]):
        return None, facts
    return ink & ~facts["texture"] | facts["faint"], facts


# The last picture that was read. One conversion looks for missed marks and compares the
# finished stitches later, and nothing in the picture changes in between.
_LAST = Recent(1)


def scene(raw, graph, document):
    """Rasterize source ink and final thread at one scale and position."""
    x0, y0, x1, y1 = graph.source["crop_px"]
    mm = graph.metrics["mm_per_source_pixel"]
    cx, cy = graph.metrics["center_source_px"]
    key = hashlib.sha256(raw).digest(), mm, repr(sorted(graph.source.items()))
    im, rgb, paper, k, ink, around, drawn, facts = _LAST.get(
        key, lambda: _read(raw, graph)
    )
    ink = ink.copy()
    unit = mm / k
    size = (im.width * k, im.height * k)

    def pixel(x, y):
        return ((x / mm + cx - x0) * k, (cy - y0 - y / mm) * k)

    def place(px, py):
        return (px / k + x0 - cx) * mm, (cy - y0 - py / k) * mm

    out_of_scope = Image.new("1", size)
    pen = ImageDraw.Draw(out_of_scope)
    for o in graph.objects:
        if o.review == "excluded" and o.kind != "mark" and o.polygon is not None:
            ring = [pixel(*p) for p in o.polygon.buffer(3 * mm).exterior.coords]
            pen.polygon(ring, fill=1)
            for hole in o.polygon.buffer(3 * mm).interiors:
                pen.polygon([pixel(*p) for p in hole.coords], fill=0)
    protected = [geometry(g) for g in graph.metrics.get("protected", ())]
    for g in protected:
        # A person drew this opening. It is named in the result and not compared.
        ring = [pixel(*p) for p in g.buffer(3 * mm).exterior.coords]
        pen.polygon(ring, fill=1)
    outside = np.array(out_of_scope)
    if "frame_disc_source_px" in graph.metrics:
        # The table around an embroidery hoop is not artwork.
        u, v, r = graph.metrics["frame_disc_source_px"]
        yy, xx = np.ogrid[0 : size[1], 0 : size[0]]
        outside |= np.hypot(xx - (u - x0) * k, yy - (v - y0) * k) > r * k

    if around:
        outside |= imaging.resize(around[1].astype(np.float32), k) > 0.5

    names = sorted(graph.colors)
    slot = {f"color-{n}": i + 1 for i, n in enumerate(names)}
    top = Image.new("L", size, 0)
    pen = ImageDraw.Draw(top)
    width = max(1, round(THREAD / unit))
    last = None
    for c in document["commands"]:
        if c["op"] == "STITCH":
            here = pixel(*c["point"])
            if last is not None:
                pen.line([last, here], fill=slot[c["color"]], width=width)
            last = here
        elif c["point"]:
            last = pixel(*c["point"])
    owner = np.asarray(top)
    ink &= ~outside
    if graph.metrics.get("color_reading") != "shades reduced to solid colors":
        # Every other way of reading a picture uses the fixed limit.
        drawn = None
    return Scene(
        drawn=None if drawn is None else drawn & ~outside,
        facts=facts,
        im=im,
        rgb=rgb,
        paper=paper,
        mm=mm,
        k=k,
        unit=unit,
        size=size,
        ink=ink,
        owner=owner,
        sewn=owner > 0,
        outside=outside,
        names=names,
        pixel=pixel,
        place=place,
    )


def tolerance(mm):
    """Distance in millimeters up to which thread counts for a drawn pixel."""
    return max(0.25, 0.75 * mm)


# What the second measurement repeats. All else is reported once.
MEANING = (
    "source_ink_mm2",
    "missing_share",
    "missing",
    "lost_marks",
    "extra_share",
    "extra",
    "threads",
    "color_error_mean",
    "wrong_color_share",
    "wrong_color_share_with_edges",
    "openings_in_picture",
)


def confirmed(graph):
    """Whether a person agreed with what was read as artwork and as cloth."""
    return any(e.get("op") == "confirm_ground" for e in graph.edits)


def audit(raw, graph, document, seen=None):
    """Return measured differences between the picture and the sewn thread.

    One fixed limit of contrast decides what counts as drawn, so that results stay
    comparable from version to version. Where the cloth is calmer or rougher than this
    limit assumes, `semantic` holds the same comparison with a limit taken from the
    cloth. It is a second opinion and never replaces the first one silently.
    """
    v = seen or scene(raw, graph, document)
    out = _compare(v, graph, v.ink)
    if graph.metrics.get("protected"):
        area = unary_union([geometry(g) for g in graph.metrics["protected"]]).area
        out["protected_mm2"] = round(area, 2)
    if v.drawn is None:
        return out
    first = v.masks
    drawn, settled = disputed.decided(v, graph)
    again = _compare(v, graph, drawn)
    v.semantic_masks, v.masks = v.masks, first
    area = v.unit**2
    faint, texture = (v.facts[n] & ~v.outside for n in ("faint", "texture"))
    pale = []
    for o in graph.objects:
        if o.kind == "mark" or o.polygon is None or o.review == "excluded":
            continue
        x, y = (int(q) for q in v.pixel(*o.polygon.representative_point().coords[0]))
        if 0 <= y < faint.shape[0] and 0 <= x < faint.shape[1] and faint[y, x]:
            pale.append(o.id)
    out["semantic"] = dict(
        method="source-semantic-1",
        ground=dict(middle=v.facts["middle"], noise=v.facts["noise"]),
        # Drawn below the fixed limit, and texture of the cloth above it.
        faint_mm2=round(float(faint.sum()) * area, 2),
        texture_mm2=round(float(texture.sum()) * area, 2),
        faint_objects=pale,
        confirmed=confirmed(graph) or settled,
        **{k: again[k] for k in MEANING},
    )
    return out


def _compare(v, graph, ink):
    im, rgb, paper, mm, k, unit = v.im, v.rgb, v.paper, v.mm, v.k, v.unit
    owner, sewn, outside, names = v.owner, v.sewn, v.outside, v.names
    pixel, place = v.pixel, v.place

    slack = tolerance(mm)
    reach = int(math.ceil((slack + 0.2) / unit)) + 1
    to_thread = imaging.distance(~sewn, limit=reach) * unit
    to_ink = imaging.distance(~ink, limit=reach) * unit
    missing = ink & (to_thread > slack)
    extra = sewn & (to_ink > slack + 0.1) & ~outside
    total = max(1, int(ink.sum()))

    # Color is judged away from edges, where the picture itself is blended.
    inner = imaging.distance(ink, limit=max(reach, 2 * k + 1))
    core = (inner > max(0.8 * k, 1)) & sewn
    mean_error = wrong_share = blended_share = beside_share = None
    threads = {}
    wrong = np.zeros_like(core)
    if core.any():
        ys, xs = np.nonzero(core)
        calm = _median3(rgb)
        seen = calm[
            np.minimum(ys // k, im.height - 1), np.minimum(xs // k, im.width - 1)
        ]
        palette = np.array([graph.colors[n] for n in names], dtype=np.float32)
        thread = palette[owner[core] - 1]
        gap = _apart(seen, thread)
        # A line of two or three pixels is blended with the cloth all the way
        # through. There, any mix of this thread and the cloth is the right color.
        thin = inner[core] <= 2 * k
        cloth = np.broadcast_to(paper, rgb.shape)[
            np.minimum(ys // k, im.height - 1), np.minimum(xs // k, im.width - 1)
        ]
        for part in (0.4, 0.55, 0.7, 0.85):
            mix = part * thread[thin] + (1 - part) * cloth[thin]
            gap[thin] = np.minimum(gap[thin], _apart(seen[thin], mix))
        blended_share = round(float((gap > COLOR_LIMIT).sum()) / total, 5)
        first, touching = gap > COLOR_LIMIT, np.zeros(len(gap), dtype=bool)
        # The picture also blends two threads that meet, over about one of its pixels.
        # A mix that holds a good part of the sewn thread is no wrong color there.
        for i in range(len(names)):
            beside = imaging.dilate(owner == i + 1, EDGE_PX * k)[ys, xs]
            beside &= owner[core] != i + 1
            touching |= beside
            beside &= gap > COLOR_LIMIT
            for part in (0.4, 0.55, 0.7, 0.85):
                mix = part * thread[beside] + (1 - part) * palette[i]
                gap[beside] = np.minimum(gap[beside], _apart(seen[beside], mix))
        beside_share = round(float((first & touching).sum()) / total, 5)
        mean_error = round(float(gap.mean()), 2)
        wrong[ys, xs] = gap > COLOR_LIMIT
        wrong_share = round(float(wrong.sum()) / total, 5)
        # The picture's typical color under each thread, against the spool to load.
        for i, name in enumerate(names):
            mine = (owner[core] == i + 1) & ~thin
            if mine.sum() * unit**2 < 1:
                continue
            # Beside another thread the picture mixes both, as it does beside cloth.
            others = imaging.dilate(sewn & (owner != i + 1), EDGE_PX * k)[ys, xs]
            clear = mine & ~others
            solid = clear.sum() * unit**2 >= 1
            typical, error = _typical(seen[clear if solid else mine], palette[i])
            threads[name] = dict(
                source_rgb=typical,
                error=error,
                area_mm2=round(float((clear if solid else mine).sum()) * unit**2, 1),
                # The same with every pixel that touches another thread.
                error_with_edges=_typical(seen[mine], palette[i])[1],
            )

    bare = ~ink & ~outside
    labels, counts = imaging.components(bare, diagonal=False)
    edge = np.unique(
        np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]])
    )
    kept = opened = 0
    closed = []
    room = clear = 0.0
    floor = 1.0 / unit**2
    covered = np.bincount(labels.ravel(), weights=sewn.ravel(), minlength=len(counts))
    for j in np.flatnonzero(counts >= floor):
        if not j or j in edge:
            continue
        opened += 1
        room += float(counts[j])
        clear += float(counts[j] - covered[j])
        if covered[j] <= 0.5 * counts[j]:
            kept += 1
        elif len(closed) < 12:
            ys, xs = np.nonzero(labels == j)
            x, y = place(xs.mean() + 0.5, ys.mean() + 0.5)
            closed.append([round(float(x), 2), round(float(y), 2)])
    # A larger design has more openings above 1 mm². This set is the same at any size.
    same = counts >= OPENING_PX * k * k
    same[edge] = same[0] = False
    lost = _lost(ink, to_thread <= slack, graph, unit, pixel, place)
    # For drawings of the result. The numbers below come from these very masks.
    v.masks = dict(missing=missing, extra=extra, wrong=wrong)
    return dict(
        method="source-pixels-5",
        sample_mm=round(unit, 4),
        tolerance_mm=round(slack, 3),
        source_ink_mm2=round(total * unit**2, 2),
        missing_share=round(float(missing.sum()) / total, 5),
        missing=_clusters(missing, 0.05, unit**2, place),
        lost_marks=lost,
        extra_share=round(float(extra.sum()) / max(1, int(sewn.sum())), 5),
        extra=_clusters(extra, 0.05, unit**2, place),
        color_error_mean=mean_error,
        color_limit=COLOR_LIMIT,
        threads=threads,
        wrong_color_share=wrong_share,
        # The same without any allowance where two threads meet.
        wrong_color_share_with_edges=blended_share,
        # The part of it that lies right beside another thread. More threads mean more
        # such borders, and the picture blurs every one of them.
        wrong_color_share_at_borders=beside_share,
        wrong_color=_clusters(wrong, 0.3, unit**2, place),
        openings=opened,
        openings_kept=kept,
        openings_closed_at_mm=closed,
        openings_in_picture=dict(
            minimum_px=OPENING_PX,
            found=int(same.sum()),
            kept=int((same & (covered <= 0.5 * counts)).sum()),
        ),
        # An opening may stay open and still get smaller. This share shows that.
        open_area_kept=round(clear / room, 5) if room else None,
        excluded_mm2=round(float(outside.sum()) * unit**2, 2),
    )


def unlisted(raw, graph, sewn=None, tiny=0.35):
    """Visible marks that no object of a new graph accounts for.

    A mark of a few pixels gets lost when a large picture is reduced. Each one is
    returned with its outline box, area, nearest thread and its own pixels.
    `sewn` holds {id: area under its thread} for objects that already have a plan.
    """
    v = scene(raw, graph, dict(commands=()))
    known = np.zeros(v.size[::-1], dtype=bool)
    for o in graph.active:
        if o.kind == "mark":
            continue
        if sewn and o.id in sewn:
            # What the thread really reaches. An outline can hold a bare corner.
            _paint(known, sewn[o.id], v)
        elif o.kind == "line_drawing" and o.strokes:
            # Thread follows the lines, which may miss a blob inside the outline.
            wide = max(1, round((THREAD + 2 * o.intent.spread_mm) / v.unit))
            lines = Image.new("1", v.size)
            pen = ImageDraw.Draw(lines)
            for s in o.strokes:
                pen.line([v.pixel(*p) for p in s.points], fill=1, width=wide)
            known |= np.asarray(lines)
        elif o.polygon is not None:
            _paint(known, o.polygon, v)
    # The same distance as in `audit`, so that both agree about every mark.
    slack = tolerance(v.mm)
    reach = int(math.ceil((slack + 0.2) / v.unit)) + 1
    gap = imaging.distance(~known, limit=reach) * v.unit
    # A crumb that only the end of a path comes near may lose it again, because the
    # start of a path moves later on.
    known, close = gap <= slack, gap <= 0
    names = sorted(graph.colors)
    palette = _lab(np.array([graph.colors[n] for n in names], dtype=np.float32))
    named = _named(graph, v)
    found = _separate(v, v.ink, known, close, named, tiny)
    if v.drawn is not None:
        # Pale places that only the second comparison sees. Nobody but a person can
        # tell such a spot from a fold or a stain.
        for y, x in found:
            named[y, x] = True
        found += _separate(v, v.drawn, known, close, named, tiny)
    out = []
    for y, x in found:
        a, b = v.place(x.min(), y.max() + 1), v.place(x.max() + 1, y.min())
        tone = np.median(v.rgb[y // v.k, x // v.k], axis=0).astype(np.float32)
        k = int(np.linalg.norm(palette - _lab(tone[None]), axis=1).argmin())
        mask = np.zeros((np.ptp(y) + 9, np.ptp(x) + 9), dtype=bool)
        mask[y - y.min() + 4, x - x.min() + 4] = True
        doubt = None
        if v.ink[y, x].mean() < 0.3:
            doubt = "so pale that it may belong to the cloth"
        elif v.drawn is not None and v.facts["texture"][y, x].mean() > 0.6:
            doubt = "looks like the weave of the cloth"
        out.append(
            Unlisted(
                box=(a, (b[0], a[1]), b, (a[0], b[1])),
                area=float(len(y)) * v.unit**2,
                color=names[k],
                mask=mask,
                corner=v.place(x.min() - 4, y.min() - 4),
                unit=v.unit,
                doubt=doubt,
            )
        )
    return out


def open_shares(raw, graph, sewn):
    """Shares of the visible artwork that the planned thread leaves open.

    An estimate before digitizing, with the distance and both limits of `audit`: what
    the fixed limit sees, and what stands out from the cloth, if that was read.
    """
    v = scene(raw, graph, dict(commands=()))
    known = np.zeros(v.size[::-1], dtype=bool)
    for shape in sewn.values():
        _paint(known, shape, v)
    slack = tolerance(v.mm)
    reach = int(math.ceil((slack + 0.2) / v.unit)) + 1
    far = imaging.distance(~known, limit=reach) * v.unit > slack
    inks = [v.ink] if v.drawn is None else [v.ink, v.drawn]
    return tuple(float((i & far).sum() / max(1, i.sum())) for i in inks)


def thread_tones(raw, graph, sewn, limit):
    """Typical picture color of every thread that is farther than `limit` from it.

    `audit` compares each thread with the clear middle of its areas. Fine lines are
    blended with the cloth when a picture is reduced, and a thread chosen there is too
    pale for the places where the same lines are wide. This looks at the full picture.
    """
    v = scene(raw, graph, dict(commands=()))
    inner = imaging.distance(v.ink, limit=2 * v.k + 1)
    clear = inner > 2 * v.k
    if not clear.any():
        return {}
    ys, xs = np.nonzero(clear)
    calm = _median3(v.rgb)
    seen = calm[
        np.minimum(ys // v.k, v.im.height - 1), np.minimum(xs // v.k, v.im.width - 1)
    ]
    masks = {}
    for o in graph.active:
        if o.id in sewn:
            if o.color not in masks:
                masks[o.color] = np.zeros(v.size[::-1], dtype=bool)
            _paint(masks[o.color], sewn[o.id], v)
    out = {}
    for name, mask in masks.items():
        mine = mask[ys, xs]
        for other, mask_ in masks.items():
            if other != name:
                mine &= ~mask_[ys, xs]
        if mine.sum() * v.unit**2 < 1:
            continue
        thread = np.array(graph.colors[name], np.float32)
        tone, error = _typical(seen[mine], thread)
        if error <= limit:
            continue
        # Only a thread that is this very tone blended with the cloth was read too pale.
        # A pale paint also has some dark places under it, but no such color.
        part = np.linspace(0.3, 0.9, 13, dtype=np.float32)[:, None]
        cloth = np.median(v.paper[::4, ::4].reshape(-1, 3), axis=0)
        mixed = part * np.array(tone, np.float32) + (1 - part) * cloth
        if np.linalg.norm(_lab(mixed) - _lab(thread[None]), axis=1).min() < 6:
            out[name] = tone
    return out


def _separate(v, ink, known, close, named, tiny):
    """Pixels of each separate mark in `ink` that no object accounts for."""
    labels, counts = imaging.components(ink, limit=400000)
    hit = np.bincount(labels.ravel(), weights=known.ravel(), minlength=len(counts))
    # The audit asks for a quarter. A path still moves a little when its start is chosen
    # later on, so a mark that is only just reached counts as missed here. On a mark that
    # is too small to sew, and so is only named, a stitch more or less decides, and on a
    # mark of three picture pixels a tenth of a millimeter does.
    size = counts * v.unit**2
    share = np.where(size < 0.2, 0.85, np.where(size < tiny, 0.6, 0.4))
    near = np.bincount(labels.ravel(), weights=close.ravel(), minlength=len(counts))
    hit = np.where(size < 0.15, near, hit)
    some = (hit < share * counts) & (size >= LOST)
    some &= np.bincount(labels.ravel(), named.ravel(), len(counts)) < 0.25 * counts
    some[0] = False
    if not some.any():
        return []
    ys, xs = np.nonzero(some[labels])
    which = labels[ys, xs]
    order = np.argsort(which, kind="stable")
    ys, xs, which = ys[order], xs[order], which[order]
    parts = np.split(np.arange(len(which)), np.flatnonzero(np.diff(which)) + 1)
    return [(ys[part], xs[part]) for part in parts]


def _named(graph, v):
    """Pixels of the marks themselves.

    The audit is content with a listed mark within half a millimeter. A dot beside a
    listed dot would then never get a line of its own in the list.
    """
    known = Image.new("1", v.size)
    pen = ImageDraw.Draw(known)
    for o in graph.objects:
        if o.kind != "mark" or o.review == "excluded":
            continue
        if o.polygon is not None:
            pen.polygon([v.pixel(*p) for p in o.polygon.exterior.coords], fill=1)
        for s in o.strokes:
            for p, wide in zip(s.points, s.widths):
                (x, y), r = v.pixel(*p), wide / 2 / v.unit
                pen.ellipse([x - r, y - r, x + r, y + r], fill=1)
    return imaging.dilate(np.asarray(known), 0.1 / v.unit)


def _paint(mask, shape, v):
    """Set the pixels of an area in millimeters. Its holes stay as they are."""
    for g in getattr(shape, "geoms", [shape]):
        if g.geom_type != "Polygon" or g.is_empty:
            continue
        ring = np.array([v.pixel(*p) for p in g.exterior.coords])
        x0, y0 = np.maximum(np.floor(ring.min(axis=0)).astype(int) - 1, 0)
        x1, y1 = np.minimum(np.ceil(ring.max(axis=0)).astype(int) + 2, v.size)
        if x1 <= x0 or y1 <= y0:
            continue
        part = Image.new("1", (int(x1 - x0), int(y1 - y0)))
        pen = ImageDraw.Draw(part)
        pen.polygon([(x - x0, y - y0) for x, y in ring.tolist()], fill=1)
        for hole in g.interiors:
            inner = [v.pixel(*p) for p in hole.coords]
            pen.polygon([(x - x0, y - y0) for x, y in inner], fill=0)
        mask[y0:y1, x0:x1] |= np.asarray(part)


@dataclass(frozen=True)
class Unlisted:
    """A visible mark that a reading missed. All lengths are in millimeters."""

    box: tuple
    area: float
    color: str
    mask: np.ndarray
    corner: tuple
    unit: float
    # Why this may be no artwork at all. Such a mark is listed and never sewn unasked.
    doubt: str | None = None


# Marks below this many square millimeters are grain. Nobody would miss them.
LOST = 0.12


def _listed(graph, shape, unit, pixel):
    """Pixels at the marks that are named in the graph, but not sewn."""
    known = Image.new("1", shape[::-1])
    pen = ImageDraw.Draw(known)
    for o in graph.objects:
        if o.kind != "mark" and o.review != "excluded":
            continue
        spots = []
        if o.polygon is not None:
            spots = [pixel(*p) for p in o.polygon.exterior.coords]
        for s in o.strokes:
            spots += [pixel(*p) for p in s.points]
        r = 0.5 / unit
        xs, ys = zip(*spots)
        pen.rectangle([min(xs) - r, min(ys) - r, max(xs) + r, max(ys) + r], fill=1)
    return np.asarray(known)


def _lost(ink, reached, graph, unit, pixel, place, floor=LOST):
    """Separate source marks without thread that no listed object accounts for."""
    labels, counts = imaging.components(ink)
    hit = np.bincount(labels.ravel(), weights=reached.ravel(), minlength=len(counts))
    alone = (hit < 0.25 * counts) & (counts * unit**2 >= floor)
    alone[0] = False
    if not alone.any():
        return []
    known = _listed(graph, ink.shape, unit, pixel)
    listed = np.bincount(labels.ravel(), weights=known.ravel(), minlength=len(counts))
    out = []
    for k in np.flatnonzero(alone & (listed < 0.5 * counts)):
        ys, xs = np.nonzero(labels == k)
        x, y = place(xs.mean() + 0.5, ys.mean() + 0.5)
        out.append(
            dict(
                at_mm=[round(float(x), 2), round(float(y), 2)],
                area_mm2=round(float(counts[k]) * unit**2, 3),
            )
        )
    return sorted(out, key=lambda v: (-v["area_mm2"], v["at_mm"]))[:40]


def _median3(rgb):
    """Median of a 3 by 3 window. Calms thread texture without moving edges."""
    wide = np.pad(rgb, ((1, 1), (1, 1), (0, 0)), mode="edge")
    h, w = rgb.shape[:2]
    out = np.empty_like(rgb)
    # Nine copies of a large picture would need more memory than all else together.
    for y in range(0, h, BAND):
        rows = min(BAND, h - y)
        stack = [
            wide[y + j : y + j + rows, i : i + w] for j in range(3) for i in range(3)
        ]
        out[y : y + rows] = np.median(np.stack(stack), axis=0)
    return out


def _linear(rgb):
    v = np.asarray(rgb, dtype=np.float64) / 255
    return np.where(v > 0.04045, ((v + 0.055) / 1.055) ** 2.4, v / 12.92)


@lru_cache(1)
def _levels():
    """The 256 values that a picture channel can have."""
    return _linear(np.arange(256))


def _lab_picture(rgb):
    """The same as `_lab` for the whole numbers of a picture, with less memory."""
    out = np.empty(rgb.shape, dtype=np.float32)
    for y in range(0, len(rgb), BAND):
        out[y : y + BAND] = _lab(_levels()[rgb[y : y + BAND].astype(np.uint8)], True)
    return out


def _apart(a, b):
    """CIE76 distance between two long lists of colors, taken in parts.

    The steps of `_lab` hold several numbers of eight bytes for every channel. For all
    pixels at once that was the highest memory use of a whole job.
    """
    out = np.empty(len(a))
    for i in range(0, len(a), ROWS):
        part = slice(i, i + ROWS)
        out[part] = np.linalg.norm(_lab(a[part]) - _lab(b[part]), axis=1)
    return out


def _lab(rgb, linear=False):
    """CIE L*a*b* under D65."""
    v = rgb if linear else _linear(rgb)
    m = np.array(
        [
            [0.4124564, 0.3575761, 0.1804375],
            [0.2126729, 0.7151522, 0.0721750],
            [0.0193339, 0.1191920, 0.9503041],
        ]
    )
    t = v @ m.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(t > 216 / 24389, np.cbrt(t), (24389 / 27 * t + 16) / 116)
    return np.stack(
        [
            116 * f[..., 1] - 16,
            500 * (f[..., 0] - f[..., 1]),
            200 * (f[..., 1] - f[..., 2]),
        ],
        axis=-1,
    )
