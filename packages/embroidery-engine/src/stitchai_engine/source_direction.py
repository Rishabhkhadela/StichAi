"""Compare the direction of the sewn thread with the lines and threads of the picture.

A photographed embroidery shows which way its thread runs, and a drawing shows the way of
its hatching. The gradient of the picture tells that direction, together with how sure it
is. Only places inside one drawn area count, because every outline has a direction too.

Method `source-direction-1`. It reads the picture and the final stitches, and nothing of
what the reading decided.
"""

import colorsys
import math
from dataclasses import dataclass, replace

import numpy as np
from PIL import Image, ImageDraw

from . import imaging

METHOD = "source-direction-1"
# Least agreement of the gradients in one place, from 0 to 1, that shows a direction.
SURE = 0.5
# Least variation of brightness, from 0 to 1, that is more than the grain of a scan.
LIVELY = 0.012
# Difference in degrees up to which two directions agree for the eye.
CLOSE = 25.0
# Smallest measured area of an object in square millimeters.
LEAST = 1.0


def field(tone, inside, reach=3.0):
    """Direction of visible lines at every pixel, and how sure it is.

    `tone` is the brightness from 0 to 1 and `inside` the area to look at. Nothing beside
    that area counts. Returns (degrees from 0 to 180 with y pointing up, sureness).
    """
    weight = inside.astype(np.float32)
    room = np.maximum(imaging.gaussian(weight, 1.5), 1e-3)
    calm = imaging.gaussian(tone * weight, 1.5) / room
    # The slow change of light across a petal is no thread.
    fine = np.where(inside, tone - calm, 0).astype(np.float32)
    gy, gx = np.gradient(fine)
    core = imaging.erode(inside, 1.0)
    gx, gy = gx * core, gy * core
    near = np.maximum(imaging.gaussian(core.astype(np.float32), reach), 1e-3)
    xx, yy, xy = (
        imaging.gaussian((a * b).astype(np.float32), reach) / near
        for a, b in ((gx, gx), (gy, gy), (gx, gy))
    )
    power = xx + yy
    sure = np.hypot(xx - yy, 2 * xy) / np.maximum(power, 1e-9)
    lively = np.sqrt(np.maximum(imaging.gaussian(fine**2 * core, reach) / near, 0))
    sure = np.where(core & (lively > LIVELY), sure, 0)
    # Brightness changes across a thread. The thread runs at a right angle to that.
    angle = -(0.5 * np.degrees(np.arctan2(2 * xy, xx - yy)) + 90) % 180
    return angle, sure.astype(np.float32)


def usual(angle, weight):
    """Weighted usual direction in degrees, and how much the parts agree (0 to 1)."""
    total = float(weight.sum())
    if total <= 0:
        return None, 0.0
    turn = np.radians(2 * angle)
    c = float((np.cos(turn) * weight).sum()) / total
    s = float((np.sin(turn) * weight).sum()) / total
    return 0.5 * math.degrees(math.atan2(s, c)) % 180, math.hypot(c, s)


def apart(a, b):
    """Smallest angle between two directions, from 0 to 90 degrees."""
    return np.abs((np.asarray(a) - b + 90) % 180 - 90)


def _thread(document, v):
    """Direction and object of the uppermost thread at every sample."""
    turned, whose = Image.new("L", v.size, 0), Image.new("I", v.size, 0)
    pens = ImageDraw.Draw(turned), ImageDraw.Draw(whose)
    width = max(1, round(0.4 / v.unit))
    names, last = {}, None
    for c in document["commands"]:
        if not c["point"]:
            continue
        here = v.pixel(*c["point"])
        if c["op"] == "STITCH" and last is not None and here != last:
            way = math.degrees(math.atan2(last[1] - here[1], here[0] - last[0])) % 180
            one = names.setdefault(c.get("object") or c.get("region"), len(names) + 1)
            pens[0].line([last, here], fill=1 + round(way) % 180, width=width)
            pens[1].line([last, here], fill=one, width=width)
        last = here
    return np.asarray(turned), np.asarray(whose), {n: k for k, n in names.items()}


@dataclass
class Look:
    """Directions of the picture and of the thread, one value for each picture pixel."""

    angle: np.ndarray
    sure: np.ndarray
    turned: np.ndarray
    whose: np.ndarray
    inside: np.ndarray
    names: dict


def look(document, v):
    """Measure both directions. `v` is the scene of the comparison."""
    turned, whose, names = _thread(document, v)
    k = v.k
    # One value for each pixel of the picture, taken from the middle of its samples.
    m = k // 2
    turned, whose = turned[m::k, m::k], whose[m::k, m::k]
    tone = v.rgb @ np.array([0.299, 0.587, 0.114], dtype=np.float32) / 255
    drawn = (v.ink if v.drawn is None else v.ink | v.drawn)[m::k, m::k]
    # Each thread color is one area. Where two of them meet, the picture has an edge.
    owner = np.where(drawn, v.owner[m::k, m::k], 0)
    inside = np.zeros(owner.shape, dtype=bool)
    for one in np.unique(owner[owner > 0]):
        inside |= imaging.erode(imaging.closing(owner == one, 1.0), 1.0)
    angle, sure = field(tone, inside)
    return Look(angle, sure, turned, whose, inside, names)


def compare(document, v, seen=None):
    """Agreement of thread and picture. `v` is the scene of the comparison."""
    seen = seen or look(document, v)
    angle, sure, turned, whose = seen.angle, seen.sure, seen.turned, seen.whose
    inside, names = seen.inside, seen.names
    clear = inside & (sure > SURE) & (turned > 0)
    pixel = v.mm**2
    out = dict(
        method=METHOD,
        looked_at_mm2=round(float(inside.sum()) * pixel, 1),
        clear_mm2=round(float(clear.sum()) * pixel, 1),
        objects=[],
    )
    if not clear.any():
        return out
    off = apart(angle, turned.astype(np.float32) - 1)
    weight = np.where(clear, sure, 0)
    out["close_share"] = round(float(weight[off <= CLOSE].sum() / weight.sum()), 3)
    out["mean_difference_deg"] = round(float((off * weight).sum() / weight.sum()), 1)
    ids, back = np.unique(whose[clear], return_inverse=True)
    for j, one in enumerate(ids.tolist()):
        mine = back == j
        area = float(mine.sum()) * pixel
        if area < LEAST or one not in names:
            continue
        w, a = weight[clear][mine], angle[clear][mine]
        way, even = usual(a, w)
        sewn, steady = usual(turned[clear][mine].astype(np.float32) - 1, w)
        out["objects"].append(
            dict(
                object=names[one],
                clear_mm2=round(area, 2),
                picture_deg=round(way, 1),
                picture_even=round(even, 2),
                thread_deg=round(sewn, 1),
                thread_even=round(steady, 2),
                difference_deg=round(float((off[clear][mine] * w).sum() / w.sum()), 1),
            )
        )
    out["objects"].sort(key=lambda o: (-o["clear_mm2"], str(o["object"])))
    return out


# How even a direction in the picture has to be before anybody is asked to follow it.
EVEN = 0.8


def turns(found, graph):
    """Offers to turn the rows of a fill the way the picture clearly shows.

    Nothing changes by itself. The brush strokes of a painting are no thread, so a person
    decides for every object.
    """
    objects, out = {o.id: o for o in graph.active}, []
    for row in found["objects"]:
        o = objects.get(row["object"])
        if o is None or o.intent.technique != "directional_fill" or o.polygon is None:
            continue
        if row["picture_even"] < EVEN or row["difference_deg"] <= CLOSE:
            continue
        if row["clear_mm2"] < max(3 * LEAST, 0.2 * o.polygon.area):
            continue
        out.append(
            dict(
                question=f"{o.label}: the picture shows lines at"
                f" {row['picture_deg']:.0f}°, the rows run at {row['thread_deg']:.0f}°.",
                advice="Turn the rows if these lines are thread. Leave them if they are"
                " brush strokes or shading.",
                objects=[o.id],
                edit=dict(
                    op="set_angle", object=o.id, angle_deg=round(row["picture_deg"], 1)
                ),
            )
        )
    return out


def maps(seen):
    """(picture, thread, color of every degree) as RGB from 0 to 1."""
    wheel = np.array(
        [colorsys.hsv_to_rgb(a / 180, 0.85, 0.9) for a in range(180)], np.float32
    )
    paper = np.where(seen.inside, 0.78, 0.96)[..., None].repeat(3, axis=2)
    clear = (seen.inside & (seen.sure > SURE))[..., None]
    left = np.where(clear, wheel[np.round(seen.angle).astype(int) % 180], paper)
    sewn = (seen.turned > 0)[..., None]
    ways = np.maximum(seen.turned.astype(int) - 1, 0) % 180
    return left, np.where(sewn, wheel[ways], 0.96), wheel


def picture(seen, side=900):
    """The directions as colors: the picture on the left, the thread on the right.

    A color stands for a direction, as the four strokes below show. Gray means that the
    picture shows no clear direction there.
    """
    h, w = seen.inside.shape
    both = np.empty((h, 2 * w + max(4, w // 50), 3), dtype=np.uint8)
    # A few rows at a time. The whole picture in fractions would need most of a worker.
    for y in range(0, h, imaging.BAND):
        rows = slice(y, y + imaging.BAND)
        parts = {
            k: getattr(seen, k)[rows] for k in ("angle", "sure", "turned", "inside")
        }
        left, right, wheel = maps(replace(seen, **parts))
        gap = np.ones((len(left), both.shape[1] - 2 * w, 3))
        both[rows] = np.concatenate([left, gap, right], axis=1) * 255
    im = Image.fromarray(both)
    im.thumbnail((2 * side, side), Image.Resampling.BOX)
    out = Image.new("RGB", (im.width, im.height + 44), "white")
    out.paste(im, (0, 0))
    pen = ImageDraw.Draw(out)
    for k, angle in enumerate((0, 45, 90, 135)):
        x, y = 30 + 44 * k, im.height + 22
        dx, dy = 13 * math.cos(math.radians(angle)), 13 * math.sin(math.radians(angle))
        tone = tuple(int(255 * c) for c in wheel[angle])
        pen.line([(x - dx, y + dy), (x + dx, y - dy)], fill=tone, width=5)
    return out
