"""Draw diagnostics from source commands and decoded DST positions."""

from PIL import Image, ImageDraw
from shapely.geometry import shape
from xml.sax.saxutils import escape


def render(out, doc, decoded, steps, cfg):
    layers = {
        k: []
        for k in (
            "original_geometry",
            "original_stitches",
            "quantized_stitches",
            "decoded_stitches",
            "decoded_jump_paths",
            "color_blocks",
            "hoop_boundary",
            "quantization_errors",
        )
    }

    def segment(layer, a, b, color):
        layers[layer].append((a, b, color))

    for plan in doc["plans"]:
        g = shape(plan["original"])
        for poly in getattr(g, "geoms", [g]):
            for ring in (poly.exterior, *poly.interiors):
                for a, b in zip(ring.coords, list(ring.coords)[1:]):
                    segment("original_geometry", a, b, "#888888")
    src = q = (0, 0)
    for c, s in zip(doc["commands"], steps):
        if c["point"]:
            p = c["point"]
            z = tuple(v / 10 for v in s["position_units"])
            if c["op"] == "STITCH":
                segment("original_stitches", src, p, "#3164bb")
                segment("quantized_stitches", q, z, "#8945bb")
                rgb = doc["threads"][c["color"]]
                segment(
                    "color_blocks",
                    q,
                    z,
                    "#%02x%02x%02x" % tuple(rgb) if rgb else "#555555",
                )
            segment("quantization_errors", p, z, "#cc2222")
            src, q = p, z
    points = [(x / 10, y / 10) for x, y in decoded["points"]]
    for (op, _, _), a, b in zip(decoded["rows"], points, points[1:]):
        if op == "STITCH":
            segment("decoded_stitches", a, b, "#238349")
        if op == "JUMP":
            segment("decoded_jump_paths", a, b, "#d07810")
    w, h = cfg.width / 2 - cfg.margin, cfg.height / 2 - cfg.margin
    corners = [
        (x - cfg.origin_x, y - cfg.origin_y)
        for x, y in [(-w, -h), (w, -h), (w, h), (-w, h), (-w, -h)]
    ]
    for a, b in zip(corners, corners[1:]):
        segment("hoop_boundary", a, b, "#555555")
    layers["quantization_overlay"] = (
        layers["original_stitches"]
        + layers["quantized_stitches"]
        + layers["quantization_errors"]
    )
    for name, lines in layers.items():
        if not lines:
            continue
        xs, ys = zip(*(p for a, b, col in lines for p in (a, b)))
        scale = 1180 / max(max(xs) - min(xs), max(ys) - min(ys), 1)

        def xy(p):
            return (30 + (p[0] - minx) * scale, 30 + (maxy - p[1]) * scale)

        minx, maxy = min(xs), max(ys)
        height = int((maxy - min(ys)) * scale) + 100
        im = Image.new("RGB", (1240, height), "white")
        draw = ImageDraw.Draw(im)
        svg = []
        for a, b, color in lines:
            x, y = xy(a)
            X, Y = xy(b)
            dash = ' stroke-dasharray="6 4"' if name == "decoded_jump_paths" else ""
            svg.append(
                f'<path d="M{x:.3f} {y:.3f}L{X:.3f} {Y:.3f}" stroke="{color}"{dash}/>'
            )
            draw.line((x, y, X, Y), fill=color, width=2)
        bar = min(10, 100 / scale)
        label = f"{name.replace('_',' ')} | {bar:.2g} mm"
        svg.append(
            f'<path d="M30 {height-30}h{bar*scale}" stroke="black"/><text x="150" y="{height-25}">{escape(label)}</text>'
        )
        draw.text((150, height - 30), label, fill="black")
        draw.line((30, height - 30, 30 + bar * scale, height - 30), fill="black")
        if name != "quantization_errors":
            (out / (name + ".svg")).write_text(
                f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1240 {height}">'
                + "".join(svg)
                + "</svg>"
            )
        if name in ("decoded_stitches", "quantization_overlay", "quantization_errors"):
            if name == "quantization_errors":
                for a, b, _ in lines:
                    from math import dist

                    x, y = xy(a)
                    level = min(255, round(255 * dist(a, b) / 0.070711))
                    draw.ellipse(
                        (x - 3, y - 3, x + 3, y + 3), fill=(level, 30, 255 - level)
                    )
                draw.text(
                    (440, height - 30), "Blue 0 mm to red 0.070711 mm", fill="black"
                )
            im.save(
                out
                / (
                    (
                        "quantization_error_heatmap"
                        if name == "quantization_errors"
                        else name
                    )
                    + ".png"
                )
            )
