"""What a person would see: the original picture beside the finished stitches.

The fixed measure `source-pixels-5` compares with a picture whose colors were already
reduced. It accepts the mixture where fine colors lie closer together than thread. This
second, separate measure compares with the original pixels, at several viewing distances.
It never replaces the fixed one, blocks no file by itself and approves nothing. It names
places where the stitches look different, so that a person can decide.

Detail that is finer than thread cannot be sewn at this size. It is reported on its own
and never counted as a fault of the stitches.
"""

import numpy as np
from PIL import Image

from . import imaging
from .source_audit import THREAD, _lab, _levels, _linear

VERSION = "perceptual-1"
# Millimeters per sample. Two samples lie across one thread.
CELL = 0.2
# Half the width in millimeters of the gaps between two rows that thread closes.
CLOSES = 0.1
# Blur in millimeters: as fine as thread can show, reading distance, arm's length, far.
SCALES = (0.2, 0.5, 1.0, 2.0)
# CIEDE2000 steps. Beside each other, 10 is clearly another color, 20 another hue.
OTHER, FAR = 10.0, 20.0
# A tone needs this share of the artwork and this area to be asked about.
SHARE, AREA = 0.004, 3.0
# A tone counts as shown where the stitches come this close to it.
NEAR = 12.0
MOST_TONES = 24
# Contrast in steps of lightness that hatching or shading needs to be seen.
RELIEF = 4.0
MOST_PLACES = 12
# Steepest change of color per cell that counts as an edge of the original.
EDGE = 4.0
# Structural likeness below this shows another pattern, or none.
UNLIKE = 0.45
# A patch in this far a color is wrong at first sight.
PATCH = 16.0
# Pale artwork without thread differs this much from the cloth.
PALE = 7.0
# Two tones this far apart are two colors to the eye.
MERGED = 9.0
# So far apart without their lightness, or they are shades of one color.
HUE = 6.0
# Cells whose colors are compared together. So few stay in the processor cache.
BLOCK = 8192
ROWS = 16
# Share of the artwork from which a finding is listed, and from which it is major.
LEAST = dict(
    color_lost=0.003,
    colors_merged=0.01,
    wrong_patch=0.001,
    pattern_lost=0.02,
    shading_lost=0.02,
    not_sewn=0.01,
)
MAJOR = dict(
    color_lost=0.02,
    colors_merged=0.03,
    wrong_patch=0.01,
    pattern_lost=0.08,
    shading_lost=0.08,
    not_sewn=0.03,
)


def difference(a, b):
    """CIEDE2000 between two arrays of L*a*b* colors."""
    a, b = np.asarray(a, np.float32), np.asarray(b, np.float32)
    if a.ndim != 2 or len(a) <= BLOCK:
        return _difference(a, b)
    parts = range(0, len(a), BLOCK)
    each = b.ndim == 2
    return np.concatenate(
        [_difference(a[n : n + BLOCK], b[n : n + BLOCK] if each else b) for n in parts]
    )


def _between(a, b, mask):
    """The difference where the mask holds, 0 elsewhere. No other cell is asked for."""
    out = np.zeros(mask.shape, np.float32)
    out[mask] = difference(a[mask], b[mask] if np.ndim(b) == a.ndim else b)
    return out


def _within(colors, middle, most):
    """Whether each color lies this close to one color.

    The difference is never smaller than its part in lightness. Most colors are out by
    that alone, and the rest of the formula is not needed for them.
    """
    tone = colors[:, 0]
    # The part in lightness is divided by this at the most.
    far = max(abs(float(k) - 50) for k in (tone.min(), tone.max(), middle[0]))
    widest = most * (1 + 0.015 * far) + 0.01
    maybe = np.flatnonzero(np.abs(tone - np.float32(middle[0])) <= widest)
    tone = tone[maybe]
    level = (tone + np.float32(middle[0])) / 2 - 50
    room = most * (1 + 0.015 * level**2 / np.sqrt(20 + level**2)) + 0.01
    maybe = maybe[np.abs(tone - np.float32(middle[0])) <= room]
    out = np.zeros(len(colors), dtype=bool)
    out[maybe] = difference(colors[maybe], middle) <= most
    return out


def _difference(a, b):
    la, lb = a[..., 0], b[..., 0]
    ca, cb = np.hypot(a[..., 1], a[..., 2]), np.hypot(b[..., 1], b[..., 2])
    mean = ((ca + cb) / 2) ** 7
    g = 0.5 * (1 - np.sqrt(mean / (mean + 25.0**7)))
    ax, bx = a[..., 1] * (1 + g), b[..., 1] * (1 + g)
    ca, cb = np.hypot(ax, a[..., 2]), np.hypot(bx, b[..., 2])
    ha = np.degrees(np.arctan2(a[..., 2], ax)) % 360
    hb = np.degrees(np.arctan2(b[..., 2], bx)) % 360
    gray = ca * cb == 0
    turn = hb - ha
    turn = np.where(turn > 180, turn - 360, np.where(turn < -180, turn + 360, turn))
    turn = np.where(gray, 0, turn)
    dl, dc = lb - la, cb - ca
    dh = 2 * np.sqrt(ca * cb) * np.sin(np.radians(turn / 2))
    mid, c = (la + lb) / 2, (ca + cb) / 2
    h = np.where(gray, ha + hb, (ha + turn / 2) % 360)
    t = (
        1
        - 0.17 * np.cos(np.radians(h - 30))
        + 0.24 * np.cos(np.radians(2 * h))
        + 0.32 * np.cos(np.radians(3 * h + 6))
        - 0.20 * np.cos(np.radians(4 * h - 63))
    )
    sl = 1 + 0.015 * (mid - 50) ** 2 / np.sqrt(20 + (mid - 50) ** 2)
    sc, sh = 1 + 0.045 * c, 1 + 0.015 * c * t
    c7 = c**7
    rot = (
        -2
        * np.sqrt(c7 / (c7 + 25.0**7))
        * np.sin(np.radians(60 * np.exp(-(((h - 275) / 25) ** 2))))
    )
    x, y, z = dl / sl, dc / sc, dh / sh
    return np.sqrt(np.maximum(0, x * x + y * y + z * z + rot * y * z))


def _shrunk(values, size):
    """Mean over each cell of the working raster."""
    im = Image.fromarray(np.asarray(values, dtype=np.float32), "F")
    return np.asarray(im.resize(size, Image.Resampling.BOX))


def _laid(v):
    """The thread of every pixel, 0 for cloth. Thread is soft and closes small gaps."""
    owner = np.asarray(v.owner)
    reach = max(1, int(CLOSES / v.unit))
    wide = imaging.window_max(owner, reach)
    closed = ~(imaging.window_max((wide == 0).astype(np.uint8), reach) > 0)
    return np.where(owner == 0, np.where(closed, wide, 0), owner)


def _pictures(v, graph):
    """(original, stitches) in linear light, the artwork, and the scope, all in cells."""
    width, height = v.im.width * v.mm, v.im.height * v.mm
    size = max(8, round(width / CELL)), max(8, round(height / CELL))
    pixels = np.asarray(v.rgb)
    light = _levels()[pixels.astype(np.uint8)]
    original = np.stack([_shrunk(light[..., k], size) for k in range(3)], axis=-1)
    paper = np.asarray(v.paper, dtype=np.float32)
    bare = np.median(paper.reshape(-1, 3), axis=0)
    chart = [bare, *(graph.colors[n] for n in v.names)]
    threads = _linear(np.array(chart, dtype=float)).astype(np.float32)
    owner = _laid(v)
    sewn = np.stack([_shrunk(threads[:, k][owner], size) for k in range(3)], axis=-1)
    drawn = v.ink if v.drawn is None else v.ink | v.drawn
    artwork = _shrunk(drawn | (owner > 0), size) > 0.4
    scope = _shrunk(v.outside, size) < 0.5
    cover = _shrunk(owner > 0, size)
    return original, sewn, artwork & scope, scope, cover, _lab(threads[0], True)


def _colored(linear):
    """L*a*b* of a raster in linear light, a few rows at a time."""
    out = np.empty(linear.shape)
    for y in range(0, len(linear), ROWS):
        out[y : y + ROWS] = _lab(linear[y : y + ROWS], True)
    return out


def _tones(lab, mask):
    """Colors of the original, largest first: [(tone, cells of it)]. Deterministic."""
    left = np.flatnonzero(mask)
    colors = lab.reshape(-1, 3)[left]
    least = max(SHARE * len(left), AREA / CELL**2)
    found = []
    free = np.ones(len(left), dtype=bool)
    while free.sum() >= least and len(found) < MOST_TONES:
        mine = colors[free]
        bins = np.floor(mine / 6).astype(np.int64) + 64
        code = bins[:, 0] * 4096 * 4096 + bins[:, 1] * 4096 + bins[:, 2]
        names, count = np.unique(code, return_counts=True)
        middle = np.median(mine[code == names[np.argmax(count)]], axis=0)
        for _ in range(2):
            close = _within(mine, middle, 8)
            if not close.any():
                break
            middle = np.median(mine[close], axis=0)
        close = np.zeros(len(left), dtype=bool)
        close[free] = _within(mine, middle, 8)
        if not close.any():
            break
        free &= ~close
        if close.sum() >= least:
            found.append((middle, left[close]))
    return found


def _rgb(lab):
    """The nearest screen color, for showing a tone."""
    f = (lab[0] + 16) / 116
    f = np.array([f + lab[1] / 500, f, f - lab[2] / 200])
    t = np.where(f > 6 / 29, f**3, (116 * f - 16) * 27 / 24389)
    v = (t * np.array([0.95047, 1.0, 1.08883])) @ np.linalg.inv(
        np.array(
            [
                [0.4124564, 0.3575761, 0.1804375],
                [0.2126729, 0.7151522, 0.0721750],
                [0.0193339, 0.1191920, 0.9503041],
            ]
        )
    ).T
    v = np.clip(v, 0, 1)
    v = np.where(v > 0.0031308, 1.055 * v ** (1 / 2.4) - 0.055, 12.92 * v)
    return [int(round(255 * float(k))) for k in v]


def _places(mask, v, most=MOST_PLACES, least=1.0):
    """The largest connected places of a mask as boxes in millimeters."""
    # Places closer than a thread or two belong together.
    whole = imaging.dilate(mask, 2)
    labels, count = imaging.components(whole, limit=10**6)
    count = np.bincount(labels[mask], minlength=len(count))
    count[0] = 0
    out = []
    height, width = mask.shape
    rows, columns = np.nonzero(mask)
    mine = labels[rows, columns]
    for k in np.argsort(-count, kind="stable")[:most].tolist():
        area = float(count[k]) * CELL**2
        if area < least:
            break
        here = mine == k
        ys, xs = rows[here], columns[here]
        sx, sy = v.im.width * v.k / width, v.im.height * v.k / height
        x0, y0 = v.place(float(xs.min()) * sx, float(ys.min()) * sy)
        x1, y1 = v.place(float(xs.max() + 1) * sx, float(ys.max() + 1) * sy)
        out.append(
            dict(
                box_mm=[round(n, 1) for n in (x0, min(y0, y1), x1, max(y0, y1))],
                area_mm2=round(area, 1),
            )
        )
    return out


def assess(v, graph):
    """The whole assessment for one scene, see `source_audit.scene`."""
    original, sewn, artwork, scope, cover, bare = _pictures(v, graph)
    cells = int(artwork.sum())
    if not cells:
        return dict(version=VERSION, measured=False, findings=[], doubtful=False)
    fine, near = SCALES[0], SCALES[1]
    seen, shown, off, color = {}, {}, {}, []
    for s in SCALES:
        seen[s] = _colored(np.maximum(imaging.gaussian(original, s / CELL), 0))
        shown[s] = _colored(np.maximum(imaging.gaussian(sewn, s / CELL), 0))
        off[s] = _between(seen[s], shown[s], artwork)
        d = off[s][artwork]
        color.append(
            dict(
                blur_mm=s,
                mean=round(float(d.mean()), 2),
                worst_twentieth=round(float(np.percentile(d, 95)), 2),
                other_color_share=round(float((d > OTHER).mean()), 4),
                far_color_share=round(float((d > FAR).mean()), 4),
            )
        )
    tones, found = _colors(v, graph, seen, shown, off, artwork, cover)
    alike = likeness(seen[near], shown[near], 1.0)
    steep = slope(seen[fine])
    edges = artwork & (steep > EDGE)
    kept = imaging.window_max(slope(shown[fine]), 2) > 0.4 * steep
    contrast = relief(seen[near], 1.0)
    strong = artwork & (contrast > RELIEF)
    flat = strong & (relief(shown[near], 1.0) < 0.5 * contrast)
    crossed = artwork & (alike < UNLIKE)
    wrong = imaging.opening(artwork & (off[near] > PATCH), 0.4 / CELL)
    # Shading that the eye sees from close by, and that no thread can draw.
    raw = relief(_colored(original), 0.5)
    tiny = artwork & (raw > RELIEF) & (relief(seen[near], 0.5) < 0.35 * raw)
    open_ = scope & (cover < 0.2)
    pale = open_ & (_between(seen[near], bare, open_) > PALE)
    pale = imaging.opening(pale, 0.6 / CELL)
    found += [
        ("wrong_patch", wrong, {}),
        ("pattern_lost", crossed, {}),
        ("shading_lost", flat & ~crossed, {}),
        ("not_sewn", pale, {}),
    ]
    findings = []
    for kind, mask, facts in found:
        area = float(mask.sum()) * CELL**2
        share = float(mask.sum()) / cells
        if share < LEAST[kind] or area < AREA:
            continue
        findings.append(
            dict(
                kind=kind,
                major=share >= MAJOR[kind],
                share=round(share, 4),
                area_mm2=round(area, 1),
                **facts,
                places=_places(mask, v),
            )
        )
    findings.sort(key=lambda f: (not f["major"], -f["share"]))
    return dict(
        version=VERSION,
        measured=True,
        artwork_mm2=round(cells * CELL**2, 1),
        color=color,
        tones=tones,
        likeness=round(float(alike[artwork].mean()), 4),
        edges_kept=round(float(kept[edges].mean()) if edges.any() else 1.0, 4),
        finer_than_thread_share=round(float(tiny.sum()) / cells, 4),
        findings=findings,
        doubtful=any(f["major"] for f in findings),
        advice=_advice(graph, findings, float(tiny.sum()) / cells),
        # Part of the picture that `drawn` covers, to lay both over each other.
        box_px=list(graph.source["crop_px"]),
    )


def _advice(graph, findings, fine):
    """What could bring the lost parts back. Every one is a choice for a person."""
    major = {f["kind"] for f in findings if f["major"]}
    out = []
    few = graph.source.get("settings", {}).get("shades", "few") == "few"
    if few and major & {"color_lost", "colors_merged", "wrong_patch", "shading_lost"}:
        out.append("shades")
    if fine > 0.4 and major & {"pattern_lost", "shading_lost", "colors_merged"}:
        out.append("larger")
    if "not_sewn" in major:
        out.append("places")
    return out


def drawn(v, graph, most=1400):
    """The stitches in their thread colors, in the frame of the compared picture."""
    paper = np.median(np.asarray(v.paper, dtype=np.float32).reshape(-1, 3), axis=0)
    chart = [paper, *(graph.colors[n] for n in v.names)]
    chart = np.clip(np.round(np.array(chart, dtype=float)), 0, 255).astype(np.uint8)
    out = Image.fromarray(_laid(v).astype(np.uint8), "L")
    out.putpalette(chart.tobytes())
    out = out.convert("RGB")
    out.thumbnail((most, most), Image.Resampling.BOX)
    return out


def _colors(v, graph, seen, shown, off, artwork, cover):
    """(what became of every tone, findings about colors)."""
    fine, near = SCALES[0], SCALES[1]
    cells = int(artwork.sum())
    chart = np.array([graph.colors[n] for n in v.names], dtype=float)
    thread = _lab(_linear(chart), True)
    covered = artwork & (cover > 0.5)
    owner = np.zeros(artwork.shape, dtype=np.int64)
    laid = shown[fine][covered]
    owner[covered] = np.argmin([difference(laid, t) for t in thread], axis=0)
    rows, found, masks = [], [], []
    for tone, mine in _tones(seen[fine], artwork):
        mask = np.zeros(artwork.size, dtype=bool)
        mask[mine] = True
        mask = mask.reshape(artwork.shape)
        # What stays after half a thread is taken away on both sides can be sewn.
        wide = imaging.opening(mask, THREAD / 2 / CELL)
        used = np.bincount(owner[mask & covered], minlength=len(v.names))
        apart = [float(difference(t, tone)) for t in thread]
        lost = wide & (off[fine] > OTHER)
        rows.append(
            dict(
                rgb=_rgb(tone),
                share=round(len(mine) / cells, 4),
                area_mm2=round(len(mine) * CELL**2, 1),
                kept=round(float((off[fine][mask] <= OTHER).mean()), 3),
                kept_from_afar=round(float((off[near][mask] <= OTHER).mean()), 3),
                wide_enough=round(float(wide.sum()) / len(mine), 3),
                sewn_as_rgb=_rgb(np.median(shown[fine][mask], axis=0)),
                thread=v.names[int(used.argmax())] if used.any() else None,
                nearest_thread=v.names[int(np.argmin(apart))],
                nearest_difference=round(min(apart), 1),
            )
        )
        masks.append((tone, wide))
        if lost.sum() >= 0.35 * max(1, wide.sum()):
            facts = {k: rows[-1][k] for k in ("rgb", "sewn_as_rgb", "nearest_thread")}
            facts["nearest_difference"] = rows[-1]["nearest_difference"]
            found.append(("color_lost", lost, facts))
    for i, (a, (tone, wide)) in enumerate(zip(rows, masks)):
        for b, (other, area) in zip(rows[:i], masks[:i]):
            # The smaller tone gives way. Where it was named as lost, that is enough.
            gap = float(difference(tone, other))
            if a["thread"] is None or a["thread"] != b["thread"] or gap < MERGED:
                continue
            # Light and shadow on one thread are no two colors.
            level = np.array([50.0, 1, 1]), np.array([0.0, 1, 1])
            hue = [level[0] * (1, 0, 0) + level[1] * t for t in (tone, other)]
            if float(difference(*hue)) < HUE:
                continue
            found.append(
                (
                    "colors_merged",
                    wide,
                    dict(
                        rgb=a["rgb"],
                        with_rgb=b["rgb"],
                        thread=a["thread"],
                        apart=round(gap, 1),
                    ),
                )
            )
            break
    return rows, found


def light(lab):
    return lab[..., 0]


def relief(lab, reach):
    """Local contrast of lightness: the spread within `reach` millimeters."""
    tone = light(lab)
    mean = imaging.gaussian(tone, reach / CELL)
    square = imaging.gaussian(tone * tone, reach / CELL)
    return np.sqrt(np.maximum(0, square - mean * mean))


def likeness(a, b, reach):
    """Structural similarity of lightness (Wang and others, 2004) in each cell."""
    x, y = light(a) / 100, light(b) / 100

    def blur(q):
        return imaging.gaussian(q, reach / CELL)

    mx, my = blur(x), blur(y)
    vx, vy = blur(x * x) - mx * mx, blur(y * y) - my * my
    both = blur(x * y) - mx * my
    c1, c2 = 0.01**2, 0.03**2
    return ((2 * mx * my + c1) * (2 * both + c2)) / (
        (mx * mx + my * my + c1) * (np.maximum(vx, 0) + np.maximum(vy, 0) + c2)
    )


def slope(lab):
    """Steepest change of color per cell, in CIELAB steps."""
    down = np.zeros(lab.shape[:2], np.float32)
    right = np.zeros_like(down)
    down[1:-1] = np.linalg.norm(lab[2:] - lab[:-2], axis=-1) / 2
    right[:, 1:-1] = np.linalg.norm(lab[:, 2:] - lab[:, :-2], axis=-1) / 2
    return np.maximum(down, right)


__all__ = ["VERSION", "assess", "difference", "drawn"]
