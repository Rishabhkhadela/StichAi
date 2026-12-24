"""Compare finished stitches with the source pixels.

The digitizer proves that stitches match its own objects. This audit asks the other
question: do they match the picture? It reads the original bytes and the final needle
positions. It does not read the masks, objects or widths found by the interpreter, so
an interpretation error cannot hide here. Only the scale and position are shared.
"""

import io
import math

import numpy as np
from PIL import Image, ImageDraw

from . import imaging

THREAD = 0.4
# CIE76 distance that nobody would call the same thread, even with shading.
COLOR_LIMIT = 30.0
# Where two threads meet, a picture mixes them over about this many of its pixels.
EDGE_PX = 1.25
# Smallest opening, in source pixels, for a count that does not depend on the size.
OPENING_PX = 6


def _paper(rgb):
    """Bare tone at every pixel. A photo is lit unevenly, so the tone may drift."""
    base = _tone(rgb)
    h, w = rgb.shape[:2]
    size = max(12, min(h, w) // 9)
    ny, nx = max(1, round(h / size)), max(1, round(w / size))
    grid = np.tile(base.astype(np.float32), (ny, nx, 1))
    if base.min() > 150:
        for j in range(ny):
            for i in range(nx):
                cell = rgb[
                    j * h // ny : (j + 1) * h // ny, i * w // nx : (i + 1) * w // nx
                ].reshape(-1, 3)
                # Only a small drift is light. A larger one is artwork.
                calm = cell[np.abs(cell - base).max(axis=1) <= 60]
                even = calm[np.ptp(calm, axis=1) <= np.ptp(base) + 22]
                if len(even) >= 0.15 * len(cell):
                    grid[j, i] = np.median(even, axis=0)
    planes = [
        np.asarray(
            Image.fromarray(grid[..., k]).resize((w, h), Image.Resampling.BILINEAR)
        )
        for k in range(3)
    ]
    return np.stack(planes, axis=-1)


def _other_thread(rgb, paper, contrast, limit=30.0):
    """1 where a pixel is neither cloth nor cloth blended with its darkest neighbor."""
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
    off = np.linalg.norm(rgb - paper - part[..., None] * line, axis=2)
    return ((off > limit) & (contrast > 45)).astype(np.float32)


def _tone(rgb):
    """The border tone if it is even, or else the usual bright tone."""
    border = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
    tone = np.median(border, axis=0)
    if (np.abs(border - tone).max(axis=1) <= 30).mean() > 0.6:
        return tone
    pale = rgb[rgb.min(axis=2) > 150]
    if len(pale) > 0.12 * rgb.shape[0] * rgb.shape[1]:
        return np.median(pale, axis=0)
    return np.median(border, axis=0)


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


class Scene:
    """The picture and the sewn thread on one raster. Read by every comparison."""

    def __init__(self, **values):
        self.__dict__.update(values)


def scene(raw, graph, document):
    """Rasterize source ink and final thread at one scale and position."""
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
    cx, cy = graph.metrics["center_source_px"]
    # Work near 0.1 mm per sample, within a fixed budget.
    k = max(1, min(6, math.ceil(mm / 0.12)))
    k = min(k, max(1, int(math.sqrt(4e6 / (im.width * im.height)))))
    unit = mm / k
    size = (im.width * k, im.height * k)
    rgb = np.asarray(im).astype(np.float32)
    paper = _paper(rgb)
    contrast = np.abs(rgb - paper).max(axis=2)
    skip = np.zeros(contrast.shape, dtype=bool)
    for x, y, w, h in graph.source.get("exclude_px", ()):
        skip[max(0, y) : y + h, max(0, x) : x + w] = True
    contrast[skip] = 0
    peak = imaging.window_max(contrast, 2)
    fine = imaging.resize(contrast, k)
    ink = (fine > 0.55 * imaging.resize(peak, k)) & (fine > 45)
    # Pale thread beside dark thread is weaker than half of its neighbor. It is still
    # thread, because no mix of the neighbor and the cloth has its color.
    ink |= (imaging.resize(_other_thread(rgb, paper, contrast), k) > 0.5) & (fine > 45)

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
    outside = np.array(out_of_scope)
    if "frame_disc_source_px" in graph.metrics:
        # The table around an embroidery hoop is not artwork.
        u, v, r = graph.metrics["frame_disc_source_px"]
        yy, xx = np.ogrid[0 : size[1], 0 : size[0]]
        outside |= np.hypot(xx - (u - x0) * k, yy - (v - y0) * k) > r * k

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
    return Scene(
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


def audit(raw, graph, document, seen=None):
    """Return measured differences between the picture and the sewn thread."""
    v = seen or scene(raw, graph, document)
    im, rgb, paper, mm, k, unit = v.im, v.rgb, v.paper, v.mm, v.k, v.unit
    ink, owner, sewn, outside, names = v.ink, v.owner, v.sewn, v.outside, v.names
    pixel, place = v.pixel, v.place

    slack = max(0.25, 0.75 * mm)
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
        gap = np.linalg.norm(_lab(seen) - _lab(thread), axis=1)
        # A line of two or three pixels is blended with the cloth all the way
        # through. There, any mix of this thread and the cloth is the right color.
        thin = inner[core] <= 2 * k
        cloth = np.broadcast_to(paper, rgb.shape)[
            np.minimum(ys // k, im.height - 1), np.minimum(xs // k, im.width - 1)
        ]
        for part in (0.4, 0.55, 0.7, 0.85):
            mix = part * thread[thin] + (1 - part) * cloth[thin]
            gap[thin] = np.minimum(
                gap[thin], np.linalg.norm(_lab(seen[thin]) - _lab(mix), axis=1)
            )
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
                gap[beside] = np.minimum(
                    gap[beside], np.linalg.norm(_lab(seen[beside]) - _lab(mix), axis=1)
                )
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
    return dict(
        method="source-pixels-4",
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


def _lost(ink, reached, graph, unit, pixel, place, floor=0.12):
    """Separate source marks without thread that no listed object accounts for."""
    labels, counts = imaging.components(ink)
    hit = np.bincount(labels.ravel(), weights=reached.ravel(), minlength=len(counts))
    alone = (hit < 0.25 * counts) & (counts * unit**2 >= floor)
    alone[0] = False
    if not alone.any():
        return []
    known = Image.new("1", ink.shape[::-1])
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
    listed = np.bincount(
        labels.ravel(), weights=np.asarray(known).ravel(), minlength=len(counts)
    )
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
    stack = [wide[j : j + h, i : i + w] for j in range(3) for i in range(3)]
    return np.median(np.stack(stack), axis=0)


def _lab(rgb):
    """CIE L*a*b* under D65."""
    v = np.asarray(rgb, dtype=np.float64) / 255
    v = np.where(v > 0.04045, ((v + 0.055) / 1.055) ** 2.4, v / 12.92)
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
