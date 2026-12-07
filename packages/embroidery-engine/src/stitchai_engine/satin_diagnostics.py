"""Vector and raster diagnostics sharing one physical coordinate transform."""

import json
import math
from dataclasses import asdict
from xml.etree import ElementTree as ET
from PIL import Image, ImageDraw
from .satin_coverage import measure_coverage, rail_profile

VIEWS = {
    "original_centerline": ("source", "original"),
    "extended_centerline": ("source", "extended"),
    "endpoint_extension": ("source", "extended", "original"),
    "end_cap_detail": (
        "source",
        "envelope",
        "missing",
        "overflow",
        "A",
        "B",
        "stitches",
        "points",
    ),
    "satin_envelope": ("source", "envelope", "A", "B"),
    "coverage_overlay": ("source", "envelope", "missing", "overflow", "A", "B"),
    "uncovered_regions": ("source", "missing"),
    "overflow_regions": ("source", "overflow"),
    "stitch_detail": ("source", "A", "B", "stitches", "points"),
}
COLORS = dict(
    source="#c8c8c8",
    envelope="#68b780",
    missing="#da3037",
    overflow="#e200aa",
    A="#1868b3",
    B="#e08222",
    original="#784598",
    extended="#167444",
    stitches="#365879",
    points="#152f50",
)
RASTERS = {"coverage_overlay", "uncovered_regions", "overflow_regions", "stitch_detail"}
FILES = (
    tuple(
        n + ".svg" for n in VIEWS if n not in ("uncovered_regions", "overflow_regions")
    )
    + tuple(n + ".png" for n in sorted(RASTERS))
    + ("rail_spacing_profile.svg", "coverage_statistics.json")
)


def element(parent, tag, **attrs):
    return ET.SubElement(
        parent, tag, {k.replace("_", "-"): str(v) for k, v in attrs.items()}
    )


def render(directory, result, source=None):
    column = next(iter(result.columns), None)
    assessment = None
    shapes = {"source": source}
    lines = {}
    profile = []
    points = []
    if column:
        assessment, geometries = measure_coverage(column, result.config)
        shapes = dict(zip(("source", "envelope", "missing", "overflow"), geometries))
        lines = {
            "A": column.correspondence.rail_a.points_mm,
            "B": column.correspondence.rail_b.points_mm,
            "original": column.original_centerline_mm or column.centerline_mm,
            "extended": column.extended_centerline_mm or column.centerline_mm,
        }
        path = result.stitch_paths[0]
        profile = rail_profile(column, path, result.config)
        points = [p.as_tuple() for p in path.needle_positions]
        lines["stitches"] = points
    payload = dict(
        status=result.status,
        coverage=asdict(assessment) if assessment else None,
        extensions=[asdict(x) for x in column.endpoint_extensions] if column else [],
        rail_profile=profile,
        warnings=result.validation.warnings,
        errors=result.validation.errors,
    )
    (directory / "coverage_statistics.json").write_text(
        json.dumps(payload, indent=2, allow_nan=False), encoding="utf-8"
    )
    bounds = shapes["source"].bounds if shapes["source"] is not None else (0, 0, 1, 1)
    for name, layers in VIEWS.items():
        x, y, X, Y = bounds
        if name == "end_cap_detail" and column:
            x0, y0 = column.centerline_mm[0]
            radius = max(s.width_mm for s in column.correspondence.cross_sections)
            x, y, X, Y = x0 - radius, y0 - radius, x0 + radius, y0 + radius
        scale = 1340 / max(X - x, Y - y, 1e-6)
        width, height = 1440, math.ceil((Y - y) * scale) + 110
        project = lambda p: (50 + (p[0] - x) * scale, 30 + (Y - p[1]) * scale)
        root = ET.Element(
            "svg", xmlns="http://www.w3.org/2000/svg", viewBox=f"0 0 {width} {height}"
        )
        img = Image.new("RGB", (width, height), "white")
        draw = ImageDraw.Draw(img)
        for key in layers:
            color = COLORS[key]
            shape = shapes.get(key)
            if shape is not None:
                mask = Image.new("L", img.size, 0)
                painter = ImageDraw.Draw(mask)
                for poly in getattr(shape, "geoms", [shape]):
                    if poly.geom_type != "Polygon" or poly.is_empty:
                        continue
                    commands = []
                    for index, ring in enumerate((poly.exterior, *poly.interiors)):
                        coords = list(map(project, ring.coords))
                        commands.append(
                            "M"
                            + " L".join(f"{a:.4f} {b:.4f}" for a, b in coords)
                            + " Z"
                        )
                        painter.polygon(coords, fill=255 if index == 0 else 0)
                    element(
                        root,
                        "path",
                        d=" ".join(commands),
                        fill=color,
                        fill_rule="evenodd",
                        opacity=0.65 if key == "envelope" else 1,
                    )
                if key == "envelope":
                    mask = mask.point(lambda v: int(v * 0.65))
                img.paste(color, mask=mask)
            if key in lines and len(lines[key]) >= 2:
                pts = list(map(project, lines[key]))
                element(
                    root,
                    "polyline",
                    points=" ".join(f"{a:.4f},{b:.4f}" for a, b in pts),
                    fill="none",
                    stroke=color,
                    stroke_width=1.4,
                    stroke_dasharray="7 4" if key == "original" else "none",
                )
                draw.line(pts, fill=color, width=2)
            if key == "points":
                for a, b in map(project, points):
                    element(root, "circle", cx=a, cy=b, r=2, fill=color)
                    draw.ellipse((a - 2, b - 2, a + 2, b + 2), fill=color)
        if name == "end_cap_detail" and column:
            # Two independent detail windows share magnification and geometry.
            original_items = list(root)
            bx, by = project(column.centerline_mm[-1])
            root = ET.Element(
                "svg",
                xmlns="http://www.w3.org/2000/svg",
                viewBox=f"0 0 {width} {height}",
            )
            half = width / 2
            for offset, cx, cy, title in (
                (0, *project(column.centerline_mm[0]), "Start"),
                (half, bx, by, "End"),
            ):
                panel = element(
                    root,
                    "svg",
                    x=offset,
                    y=0,
                    width=half,
                    height=height - 64,
                    viewBox=f"{cx - half / 2} {cy - (height - 64) / 2} {half} {height - 64}",
                )
                panel.extend(original_items)
                element(root, "text", x=offset + 18, y=22, font_size=18).text = title
        # Opaque legend strip also masks any geometry beyond the cropped detail.
        element(root, "rect", x=0, y=height - 62, width=width, height=62, fill="white")
        draw.rectangle((0, height - 62, width, height), fill="white")
        for i, key in enumerate(layers):
            a = 20 + 130 * i
            element(
                root, "text", x=a, y=height - 34, fill=COLORS[key], font_size=17
            ).text = key
            draw.text((a, height - 50), key, fill=COLORS[key], font_size=17)
        length = 10 ** math.floor(math.log10(120 / scale))
        ax, ay = width - 195, height - 36
        element(
            root,
            "line",
            x1=ax,
            y1=ay,
            x2=ax + length * scale,
            y2=ay,
            stroke="black",
            stroke_width=3,
        )
        element(root, "text", x=ax, y=ay + 22).text = f"{length:g} mm"
        draw.line((ax, ay, ax + length * scale, ay), fill="black", width=3)
        draw.text((ax, ay + 3), f"{length:g} mm", fill="black")
        if name in RASTERS:
            img.save(directory / (name + ".png"))
        if name + ".svg" in FILES:
            ET.ElementTree(root).write(directory / (name + ".svg"), encoding="utf-8")
    root = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", viewBox="0 0 1440 420")
    target = result.config.same_rail_spacing_mm
    xmax = max((r["station_mm"] for r in profile), default=1.0)
    ymax = max([target] + [r["spacing_mm"] for r in profile]) * 1.08
    for side in ("A", "B"):
        pts = [
            (
                65 + 1280 * r["station_mm"] / max(xmax, 1e-9),
                345 - 295 * r["spacing_mm"] / ymax,
            )
            for r in profile
            if r["rail"] == side
        ]
        element(
            root,
            "polyline",
            points=" ".join(f"{a:.3f},{b:.3f}" for a, b in pts),
            stroke=COLORS[side],
            fill="none",
        )
    for val in (0, target):
        y = 345 - 295 * val / ymax
        element(
            root,
            "line",
            x1=65,
            x2=1345,
            y1=y,
            y2=y,
            stroke="gray",
            stroke_dasharray="4 4",
        )
        element(root, "text", x=5, y=y).text = f"{val:g} mm"
    element(
        root, "text", x=65, y=389
    ).text = (
        f"Station 0 to {xmax:.3f} mm   |   Same-rail spacing   |   A blue   B orange"
    )
    ET.ElementTree(root).write(directory / "rail_spacing_profile.svg", encoding="utf-8")
