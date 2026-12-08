"""Phase 7 diagnostic drawings share the same millimeter-to-page transform."""

from pathlib import Path
import json, math
from xml.etree import ElementTree as ET
from PIL import Image, ImageDraw
from shapely.geometry import shape, Polygon
from shapely.ops import unary_union
from .tatami import components

VIEWS = {
    "vector_preview": "source",
    "original_geometry": "source",
    "compensated_geometry": "comp",
    "compensation_overlay": "comp",
    "compensation_vectors": "vectors",
    "center_walk": "CENTER_WALK",
    "edge_walk": "EDGE_WALK",
    "zigzag_underlay": "ZIGZAG",
    "tatami_underlay": "TATAMI",
    "underlay_stitches": "UNDERLAY",
    "top_stitches": "TOP_STITCH",
    "layered_stitches": "both",
    "needle_points": "points",
    "penetration_density": "density",
    "coverage_overlay": "coverage",
    "protected_holes": "holes",
    "collision_overlay": "collision",
    "unsupported_regions": "status",
}
RASTER = {
    "compensation_overlay",
    "layered_stitches",
    "needle_points",
    "penetration_density",
    "unsupported_regions",
}


def render(out, r, original=None, neighbors=None, timing=None):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)

    def dump(n, data):
        (out / (n + ".json")).write_text(
            json.dumps(data, indent=2, sort_keys=True, allow_nan=False), encoding="utf8"
        )

    dump("layered_stitch_plan", r)
    dump(
        "underlay_selection",
        dict(strategies=r["strategies"], reason=r["selection"], profile=r["profile"]),
    )
    dump("compensation_statistics", r["statistics"])
    dump(
        "validation_report",
        dict(
            status=r["status"], issues=r["issues"], neighbor_check=r["neighbor_check"]
        ),
    )
    dump("stitch_paths", r["layers"])
    dump("stitch_statistics", dict(**r["statistics"], timing=timing))
    src, comp = map(shape, (r["original"], r["compensated"]))
    x, y, X, Y = src.union(comp).bounds
    scale = 1320 / max(X - x, Y - y, 1e-6)
    H = int((Y - y) * scale) + 120
    xy = lambda p: (55 + (p[0] - x) * scale, 35 + (Y - p[1]) * scale)
    names = set()
    for name, view in VIEWS.items():
        matching = [l for l in r["layers"] if l["strategy"] == view]
        if view.isupper() and view not in ("TOP_STITCH", "UNDERLAY") and not matching:
            continue
        svg = ET.Element(
            "svg", xmlns="http://www.w3.org/2000/svg", viewBox=f"0 0 1440 {H}"
        )
        im = Image.new("RGB", (1440, H), "white")
        draw = ImageDraw.Draw(im)

        def area(g, color):
            mask = Image.new("L", im.size, 0)
            m = ImageDraw.Draw(mask)
            for p in components(g):
                if p.is_empty:
                    continue
                d = []
                for i, ring in enumerate([p.exterior, *p.interiors]):
                    pts = [xy(pt) for pt in ring.coords]
                    m.polygon(pts, fill=0 if i else 255)
                    d.append("M" + " L".join(f"{a:.4f},{b:.4f}" for a, b in pts) + " Z")
                ET.SubElement(
                    svg, "path", d=" ".join(d), fill=color, **{"fill-rule": "evenodd"}
                )
            im.paste(color, mask=mask)

        def line(pts, color):
            pts = list(map(xy, pts))
            if len(pts) < 2:
                return
            ET.SubElement(
                svg,
                "polyline",
                points=" ".join(f"{a:.4f},{b:.4f}" for a, b in pts),
                fill="none",
                stroke=color,
                **{"stroke-width": "1.7"},
            )
            draw.line(pts, fill=color, width=2)

        def point(p, radius, color):
            a, b = xy(p)
            draw.ellipse((a - radius, b - radius, a + radius, b + radius), fill=color)
            ET.SubElement(
                svg, "circle", cx=str(a), cy=str(b), r=str(radius), fill=color
            )

        area(src, "#bdbdbd")
        if view == "comp":
            area(
                comp if name == "compensated_geometry" else comp.difference(src),
                "#9952c4",
            )
        if view == "holes":
            area(
                unary_union([Polygon(h) for p in components(src) for h in p.interiors]),
                "#612f91",
            )
        if view == "collision" and neighbors is not None:
            area(comp.intersection(unary_union(neighbors)), "#cf149c")
        if view == "coverage" and r["footprint"]:
            f = shape(r["footprint"])
            area(f.intersection(comp), "#96c6a0")
            area(comp.difference(f), "#df3845")
            area(f.difference(comp), "#cc00ae")
        if view == "vectors":
            for a, b in r["compensation_vectors"]:
                line([a, b], "#8c3baf")
        if view == "status" and r["status"] != "supported":
            area(src, "#d34945")
        if view == "density":
            size = r["profile"]["density_cell"]
            for ix, iy, n in r["statistics"].get("density_grid", []):
                point(((ix + 0.5) * size, (iy + 0.5) * size), min(14, 1 + n), "#583a8c")
        for l in r["layers"]:
            if view not in (l["strategy"], l["role"], "both", "points"):
                continue
            for path in l["paths"]:
                pts = [(p["x_mm"], p["y_mm"]) for p in path["needle_positions"]]
                color = "#da7426" if l["role"] == "UNDERLAY" else "#3169b4"
                line(pts, color)
                if view == "points":
                    for p in pts:
                        point(p, 2, color)
        label = f"{name} | {r['status']} | gray artwork   purple compensation   orange underlay   blue top   green covered   red uncovered   magenta overflow/collision"
        if view == "collision":
            label += " | " + r["neighbor_check"]
        bar = 10 ** math.floor(math.log10(150 / scale))
        draw.text((25, H - 65), label, fill="black")
        draw.line((25, H - 30, 25 + bar * scale, H - 30), fill="black", width=2)
        draw.text((35 + bar * scale, H - 36), f"{bar:g} mm", fill="black")
        ET.SubElement(svg, "text", x="25", y=str(H - 55)).text = label
        ET.SubElement(svg, "path", d=f"M25 {H - 30} h{bar * scale}", stroke="black")
        ET.SubElement(
            svg, "text", x=str(35 + bar * scale), y=str(H - 25)
        ).text = f"{bar:g} mm"
        ET.ElementTree(svg).write(out / (name + ".svg"), encoding="utf8")
        names.add(name + ".svg")
        if name in RASTER:
            im.save(out / (name + ".png"))
            names.add(name + ".png")
        if name == "original_geometry":
            (original if original is not None else im).save(out / "original.png")
    manifest = out / ".phase7-views.json"
    allowed = {n + ".svg" for n in VIEWS} | {n + ".png" for n in RASTER}
    if manifest.exists():
        for n in (set(json.loads(manifest.read_text())) & allowed) - names:
            (out / n).unlink(missing_ok=True)
    manifest.write_text(json.dumps(sorted(names)))
