"""Deterministic CPU reference renderer. All deposition follows event order."""

import math
from collections import Counter
from PIL import Image, ImageDraw
from shapely.geometry import Polygon
from shapely.geometry import shape


def viewport(scene, size, hoop=False):
    if not 128 <= size <= 4096:
        raise ValueError("resolution must be 128–2048")
    bounds = list(scene["bounds"])
    for r in scene["regions"]:
        g = r["original"]
        if g:
            a, b, c, d = shape(g).bounds
            bounds = [
                min(bounds[0], a),
                min(bounds[1], b),
                max(bounds[2], c),
                max(bounds[3], d),
            ]
    if hoop and scene["hoop"]:
        bounds = scene["hoop"]
    a, b, c, d = bounds
    scale = (size * 0.84) / max(1, c - a, d - b)
    return scale, lambda p: (
        size / 2 + (p[0] - (a + c) / 2) * scale,
        size / 2 - (p[1] - (b + d) / 2) * scale,
    )


def render(
    scene,
    mode="technical",
    size=1024,
    width=0.32,
    fabric="linen",
    light=45,
    count=None,
    block=None,
    role=None,
    svg=False,
    highlight=0.3,
    shadow=0.4,
    roughness=0.5,
    ambient=0.9,
    texture_scale=1,
    texture_angle=0,
    texture_intensity=0.12,
    fabric_color=None,
):
    if not 0.02 <= width <= 3 or not math.isfinite(light):
        raise ValueError("invalid appearance settings")
    if not 128 <= size <= 2048:
        raise ValueError("resolution must be 128–2048")
    if (
        not all(
            math.isfinite(v) and 0 <= v <= 1
            for v in (highlight, shadow, roughness, ambient, texture_intensity)
        )
        or not 0.25 <= texture_scale <= 8
    ):
        raise ValueError("material settings out of bounds")
    output_size = size
    if not svg and mode == "realistic":
        size *= 2
    scale, xy = viewport(scene, size, mode == "hoop")
    image = Image.new(
        "RGBA",
        (size, size),
        (
            (0, 0, 0, 0)
            if fabric == "transparent"
            else fabric_color
            or {"dark": "#333a38", "denim": "#455d76"}.get(fabric, "#eeebe3")
        ),
    )
    pen = ImageDraw.Draw(image)
    parts = []

    def stroke(a, b, color, w=1, dash=False):
        if svg:
            parts.append(
                f'<path d="M{a[0]:.3f},{a[1]:.3f}L{b[0]:.3f},{b[1]:.3f}" stroke="rgb{tuple(color)}" stroke-width="{w:.2f}" stroke-linecap="round"'
                + (' stroke-dasharray="5 4"' if dash else "")
                + "/>"
            )
            return
        w = max(1, round(w))
        pen.line([a, b], fill=color, width=w)
        if w >= 3:
            radius = (w - 1) / 2
            for x, y in (a, b):
                pen.ellipse(
                    (x - radius, y - radius, x + radius, y + radius), fill=color
                )

    if fabric in ("linen", "dark", "denim") and mode in ("realistic", "fabric"):
        base = image.getpixel((0, 0))[:3]
        yarn = tuple(int(c * (1 - texture_intensity)) for c in base)
        step = max(2, round(5 * texture_scale * size / output_size))
        angle = math.radians(texture_angle + (35 if fabric == "denim" else 0))
        for i in range(-size, size * 2, step):
            pen.line((i, 0, i + size * math.sin(angle), size), fill=yarn)
            pen.line((0, i, size, i - size * math.sin(angle)), fill=yarn)
    if mode in ("coverage", "invalid", "geometry"):
        for r in scene["regions"]:
            if mode == "coverage" and r.get("uncovered"):
                geometry = shape(r["uncovered"])
                mask = Image.new("L", image.size)
                paint = ImageDraw.Draw(mask)
                for poly in getattr(geometry, "geoms", [geometry]):
                    if not isinstance(poly, Polygon) or poly.is_empty:
                        continue
                    paint.polygon([xy(p) for p in poly.exterior.coords], fill=170)
                    for hole in poly.interiors:
                        paint.polygon([xy(p) for p in hole.coords], fill=0)
                image.paste("#d75e50", mask=mask)
            for key, col in (
                ("original", (126, 126, 126)),
                ("compensated", (146, 101, 153)),
                ("footprint", (56, 156, 103)),
            ):
                if not r[key]:
                    continue
                g = shape(r[key])
                for poly in getattr(g, "geoms", [g]):
                    if not isinstance(poly, Polygon) or poly.is_empty:
                        continue
                    for ring in (poly.exterior, *poly.interiors):
                        coords = list(ring.coords)
                        for a, b in zip(coords, coords[1:]):
                            stroke(xy(a), xy(b), col)
    events = scene["events"]
    if count is None:
        count = len(events)
    if not 0 <= count <= len(events):
        raise ValueError("command index outside timeline")
    density = Counter()
    side = math.cos(math.radians(light)), math.sin(math.radians(light))
    shades = {}

    def shade(rgb, gain):
        if (rgb, gain) not in shades:
            shades[rgb, gain] = tuple(
                min(255, round(v * gain + max(0, gain - 1) * 55)) for v in rgb
            )
        return shades[rgb, gain]

    for i in range(count):
        e = events[i]
        op = e["op"]
        if block is not None and e["block"] != block or role and role != e.get("role"):
            continue
        if mode in ("fabric", "geometry", "coverage", "hoop"):
            continue
        a, b = xy(e["start"]), xy(e["end"])
        rgb = tuple(scene["blocks"][e["block"]]["rgb"] or [77, 89, 102])
        if mode == "events":
            if op in ("TRIM", "COLOR_CHANGE", "STOP", "END"):
                col = {
                    "TRIM": (180, 42, 115),
                    "COLOR_CHANGE": (47, 133, 138),
                    "STOP": (225, 156, 36),
                    "END": (62, 68, 72),
                }[op]
                stroke((b[0] - 3, b[1] - 3), (b[0] + 3, b[1] + 3), col, 2)
                stroke((b[0] + 3, b[1] - 3), (b[0] - 3, b[1] + 3), col, 2)
            elif op == "STITCH":
                col = (224, 136, 36) if e.get("role") == "UNDERLAY" else (55, 105, 172)
                if e.get("tag") == "hidden":
                    col = (14, 137, 126)
                if e.get("tag") in ("tie_off", "tie_in"):
                    col = (63, 119, 45)
                stroke(a, b, col)
                if i == 0 or events[i - 1].get("path") != e.get("path"):
                    stroke(a, a, (40, 120, 70), 4)
                if i + 1 == count or events[i + 1].get("path") != e.get("path"):
                    stroke(b, b, (168, 62, 45), 4)
                dx, dy = b[0] - a[0], b[1] - a[1]
                length = math.hypot(dx, dy)
                if length > 10:
                    x, y = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
                    stroke(
                        (
                            x - 3 * dx / length + 2 * dy / length,
                            y - 3 * dy / length - 2 * dx / length,
                        ),
                        (x, y),
                        col,
                    )
            continue
        if mode == "jumps":
            if op == "JUMP":
                stroke(a, b, (211, 114, 34), 1, True)
            continue
        if mode == "trims":
            if op == "TRIM":
                stroke((a[0] - 3, a[1] - 3), (a[0] + 3, a[1] + 3), (183, 38, 116), 2)
            continue
        if op != "STITCH":
            continue
        if mode == "density":
            density[tuple(math.floor(v / 0.5) for v in e["end"])] += 1
        elif mode == "needles":
            stroke(b, b, (20, 48, 82), 3)
        elif mode == "invalid":
            if e.get("invalid"):
                stroke(*map(xy, e["quantized"]), (224, 30, 33), 3)
        elif mode == "comparison":
            if e.get("quantized"):
                stroke(a, b, (44, 94, 185), 3)
                stroke(*map(xy, e["quantized"]), (148, 39, 153), 1)
            elif e.get("original"):
                src = scene["native_segments"][str(e["source_index"])]
                stroke(*map(xy, src), (44, 94, 185), 3)
                stroke(a, b, (38, 132, 88), 1)
        elif mode in ("length", "error"):
            v = min(
                1, e["length"] / 8 if mode == "length" else e.get("error", 0) / 0.070711
            )
            stroke(a, b, (round(235 * v), 80, round(225 * (1 - v))), 3)
        elif mode == "realistic":
            w = max(1, width * scale)
            dx, dy = b[0] - a[0], b[1] - a[1]
            length = math.hypot(dx, dy) or 1
            nx, ny = -dy / length, dx / length
            lighting = nx * side[0] + ny * side[1]
            for fraction, offset, gain in (
                (1, 0, 1 - shadow),
                (0.78, 0, ambient),
                (0.30 + 0.26 * roughness, 0.12 * lighting, 1 + highlight / 3),
                (0.14, 0.22 * lighting, 1 + highlight),
            ):
                ox, oy = nx * w * offset, ny * w * offset
                stroke(
                    (a[0] + ox, a[1] + oy),
                    (b[0] + ox, b[1] + oy),
                    shade(rgb, gain),
                    w * fraction,
                )
        else:
            stroke(a, b, rgb, 1.6)
    for (x, y), v in density.items():
        a, b = xy((x * 0.5, y * 0.5 + 0.5)), xy((x * 0.5 + 0.5, y * 0.5))
        pen.rectangle([a, b], fill=(min(255, 80 + v * 20), 65, 85))
    if mode == "hoop" and scene["hoop"]:
        x, y, X, Y = scene["hoop"]
        corners = [(x, y), (X, y), (X, Y), (x, Y), (x, y)]
        for a, b in zip(corners, corners[1:]):
            stroke(xy(a), xy(b), (63, 68, 73), 2)
    bar = min(5, round(size * 0.18 / scale, 2))
    color = (54, 58, 63)
    if fabric != "transparent":
        stroke((12, size - 15), (12 + scale * bar, size - 15), color, 2)
        pen.text((12, size - 32), f"{bar:g} mm  |  {mode}", fill=color)
        parts.append(
            f'<text x="12" y="{size-24}" font-size="12">{bar:g} mm | {mode}</text>'
        )
    if svg:
        return (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 '
            + f'{size} {size}">'
            + "".join(parts)
            + "</svg>"
        ).encode()
    return (
        image.resize((output_size, output_size), Image.Resampling.LANCZOS)
        if size != output_size
        else image
    )
