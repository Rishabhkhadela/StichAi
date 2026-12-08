"""Geometry-only diagnostic views for one selected source region."""

import json
import math
from dataclasses import asdict
from xml.etree import ElementTree as ET
from PIL import Image, ImageDraw
from shapely.geometry import LineString
from shapely import affinity
from .tatami import components, rotate
from .tatami_validation import coverage_shapes

VIEWS = {
    "vector_preview.svg": "source",
    "tatami_suitability.png": "status",
    "rotated_geometry.svg": "rotated",
    "scanlines.svg": "scan",
    "row_intervals.svg": "interval",
    "row_directions.svg": "direction",
    "stagger_pattern.svg": "needles",
    "tatami_stitches.svg": "stitches",
    "needle_points.png": "needles",
    "stitch_detail.svg": "detail",
    "stitch_detail.png": "detail",
    "stitch_length_heatmap.png": "length",
    "local_connectors.svg": "connectors",
    "coverage_overlay.svg": "coverage",
    "coverage_overlay.png": "coverage",
    "uncovered_regions.png": "missing",
    "overflow_regions.png": "overflow",
    "unsupported_regions.png": "unsupported",
}
JSON_NAMES = (
    "tatami_regions.json",
    "stitch_paths.json",
    "stitch_statistics.json",
    "coverage_statistics.json",
    "validation_report.json",
    "fill_angle_candidates.json",
)
OWNED = frozenset((*VIEWS, *JSON_NAMES, "original.png"))


def write_json(path, data):
    path.write_text(
        json.dumps(data, sort_keys=True, indent=2, allow_nan=False), encoding="utf-8"
    )


def render(directory, source, result, original, timing):
    directory.mkdir(parents=True, exist_ok=True)
    p = components(source)
    _, raw, inside, missing, overflow = coverage_shapes(
        p, result.paths, result.config.row_spacing
    )
    payload = asdict(result)
    for name, data in zip(
        JSON_NAMES,
        (
            {
                k: v
                for k, v in payload.items()
                if k
                in (
                    "config",
                    "intervals",
                    "suitability",
                    "angle",
                    "source_region_id",
                    "color_id",
                    "status",
                )
            },
            payload["paths"],
            {**result.statistics, **timing},
            result.coverage,
            result.validation,
            result.candidates,
        ),
    ):
        write_json(directory / name, data)
    angle = result.angle or 0
    rotated = affinity.rotate(source, -angle, origin=(0, 0))
    segments = []
    for f in result.paths:
        pts = [p.as_tuple() for p in f.path.needle_positions]
        segments.extend(zip(pts, pts[1:], f.intervals))
    views = dict(VIEWS)
    if original is None:
        views["original.png"] = "vector source"
    else:
        original.save(directory / "original.png")
    for name, view in views.items():
        shape = rotated if view == "rotated" else source
        x, y, X, Y = shape.bounds
        if view == "detail" and segments:
            a = segments[0][0]
            r = max(2 * result.config.target_length, 3 * result.config.row_spacing)
            x, y, X, Y = a[0] - r, a[1] - r, a[0] + r, a[1] + r
        scale = 1300 / max(X - x, Y - y, 1e-6)
        width, height = 1440, math.ceil((Y - y) * scale) + 135
        project = lambda pt: (55 + (pt[0] - x) * scale, 40 + (Y - pt[1]) * scale)
        svg = name.endswith(".svg")
        root = ET.Element(
            "svg", xmlns="http://www.w3.org/2000/svg", viewBox=f"0 0 {width} {height}"
        )
        img = Image.new("RGB", (width, height), "white") if not svg else None
        draw = ImageDraw.Draw(img) if img else None

        def line(a, b, color, w=2):
            a, b = project(a), project(b)
            if svg:
                ET.SubElement(
                    root,
                    "line",
                    x1=str(a[0]),
                    y1=str(a[1]),
                    x2=str(b[0]),
                    y2=str(b[1]),
                    stroke=color,
                    **{"stroke-width": str(w)},
                )
            else:
                draw.line([a, b], fill=color, width=w)

        def dot(a):
            u, v = project(a)
            if svg:
                ET.SubElement(
                    root, "circle", cx=str(u), cy=str(v), r="2.4", fill="#123052"
                )
            else:
                draw.ellipse((u - 2, v - 2, u + 2, v + 2), fill="#123052")

        def surface(geometry, color, alpha=1):
            mask = Image.new("L", img.size, 0) if img else None
            painter = ImageDraw.Draw(mask) if mask else None
            for poly in components(geometry):
                if poly.is_empty:
                    continue
                commands = []
                for i, ring in enumerate((poly.exterior, *poly.interiors)):
                    coords = [project(pt) for pt in ring.coords]
                    if svg:
                        commands.append(
                            "M"
                            + " L".join(f"{a:.4f} {b:.4f}" for a, b in coords)
                            + " Z"
                        )
                    else:
                        painter.polygon(coords, fill=int(255 * alpha) if i == 0 else 0)
                if svg:
                    ET.SubElement(
                        root,
                        "path",
                        d=" ".join(commands),
                        fill=color,
                        opacity=str(alpha),
                        **{"fill-rule": "evenodd"},
                    )
            if img:
                img.paste(color, mask=mask)

        surface(shape, "#c8c8c8")
        if view in ("coverage", "missing", "overflow"):
            if view == "coverage":
                surface(inside, "#319857", 0.65)
            if view != "overflow":
                surface(missing, "#df3035")
            if view != "missing":
                surface(overflow, "#db00b7")
        if view in ("unsupported", "status") and result.status != "supported":
            surface(shape, "#ce5940")
        if view == "status" and result.status == "supported":
            surface(shape, "#65b781")
        if view == "scan":
            for level in sorted({s.y for s in result.intervals}):
                line(
                    rotate(rotated.bounds[0], level, angle),
                    rotate(rotated.bounds[2], level, angle),
                    "#7b7092",
                    1,
                )
        if view in ("interval", "direction"):
            for s in result.intervals:
                left, right = rotate(s.lo, s.y, angle), rotate(s.hi, s.y, angle)
                line(left, right, "#2679ad" if s.filled else "#d23138")
                if view == "direction":
                    reverse = bool(s.row % 2) != result.config.reverse
                    tip = s.lo if reverse else s.hi
                    d = min(0.22, (s.hi - s.lo) / 4) * (-1 if reverse else 1)
                    for sign in (-1, 1):
                        line(
                            rotate(tip - d, s.y + sign * abs(d) / 2, angle),
                            rotate(tip, s.y, angle),
                            "#123052",
                        )
        if view in ("stitches", "needles", "detail", "length", "connectors"):
            for a, b, tag in segments:
                if view == "connectors" and tag != -1:
                    continue
                color = "#df7924" if tag == -1 else "#2877b0"
                if view == "length" and tag != -1:
                    t = min(1.0, math.dist(a, b) / result.config.maximum_length)
                    color = f"#{int(200 * t):02x}48{int(230 * (1 - t)):02x}"
                line(a, b, color)
                if view in ("detail", "needles"):
                    dot(a)
                    dot(b)
        length = 10 ** math.floor(math.log10(170 / scale))
        bar = length * scale
        legend = f"{view}  |  {result.status}  |  gray: source   blue: fill   navy: penetrations   orange: connectors   green: covered   red: uncovered   magenta: overflow"
        if view == "length":
            legend = f"Movement length (mm)   blue: 0   red: {result.config.maximum_length:g}   orange: local connector"
        ox, oy = 50, height - 30
        if svg:
            ET.SubElement(
                root,
                "rect",
                x="0",
                y=str(height - 75),
                width=str(width),
                height="75",
                fill="white",
            )
            ET.SubElement(root, "text", x="50", y=str(oy - 16)).text = legend
            ET.SubElement(
                root,
                "line",
                x1=str(ox),
                x2=str(ox + bar),
                y1=str(oy),
                y2=str(oy),
                stroke="black",
            )
            ET.SubElement(
                root, "text", x=str(ox + bar + 8), y=str(oy + 4)
            ).text = f"{length:g} mm"
            ET.ElementTree(root).write(directory / name, encoding="utf-8")
        else:
            draw.rectangle((0, height - 75, width, height), fill="white")
            draw.text((50, oy - 34), legend, fill="black", font_size=15)
            draw.line((ox, oy, ox + bar, oy), fill="black", width=3)
            draw.text((ox + bar + 8, oy - 6), f"{length:g} mm", fill="black")
            img.save(directory / name)
