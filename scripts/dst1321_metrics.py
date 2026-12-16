"""Measure development artifacts without modifying the engine or attempting held-out designs."""

import math
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

from dst1321 import read, sha, write
from PIL import Image, ImageDraw
from shapely import prepare, union_all
from shapely.geometry import LineString, Polygon, shape
from stitchai_engine.dst_reader import decode
from stitchai_engine.simulation import load_scene
from stitchai_engine.simulation_render import render
from stitchai_engine.tatami import components


def distribution(values):
    if not values:
        return None
    return dict(
        count=len(values),
        minimum=min(values),
        median=statistics.median(values),
        mean=statistics.mean(values),
        maximum=max(values),
    )


def candidates(d, doc):
    groups = defaultdict(list)
    records = []
    for p in doc["plans"]:
        g = shape(p["original"])
        prepare(g)
        paths = legs = positions = 0
        misses = []
        lengths = []
        for layer in p["layers"]:
            for path in layer["paths"]:
                pts = [(v["x_mm"], v["y_mm"]) for v in path["needle_positions"]]
                positions += len(pts)
                paths += 1
                groups[
                    "underlay" if layer["role"] == "UNDERLAY" else path["stitch_type"]
                ].append((pts, tuple(doc["threads"][p["color"]])))
                for i, (a, b) in enumerate(zip(pts, pts[1:])):
                    legs += 1
                    line = LineString([a, b])
                    lengths.append(line.length)
                    if not g.covers(line):
                        misses.append(
                            dict(
                                path=paths,
                                leg=i,
                                start=a,
                                end=b,
                                outside_mm=line.difference(g).length,
                            )
                        )
        records.append(
            dict(
                region=p["region"],
                strategy=p["strategy"],
                status=p["status"],
                issues=p["issues"],
                area_mm2=g.area,
                paths=paths,
                positions=positions,
                legs=legs,
                outside=misses,
                lengths_mm=distribution(lengths),
                coverage=p["coverage"].get("top"),
                angle=p["profile"]["top_angle"],
            )
        )
    write(d / "candidate-measures.json", records)
    if (d / "regions.json").exists():
        for name in ["running", "satin", "tatami", "underlay", "combined"]:
            im = Image.new("RGB", (1650, 1450), "#f6f6f0")
            draw = ImageDraw.Draw(im)

            def xy(p):
                return round(825 + p[0] * 17), round(750 - p[1] * 17)

            for p in doc["plans"]:
                for poly in components(shape(p["original"])):
                    for ring in [poly.exterior, *poly.interiors]:
                        draw.line([xy(a) for a in ring.coords], fill="#bdc4c8")
            lines = sum(groups.values(), []) if name == "combined" else groups[name]
            for pts, rgb in lines:
                coords = list(map(xy, pts))
                draw.line(coords, fill=rgb, width=2)
                for x, y in coords:
                    draw.ellipse((x - 1, y - 1, x + 1, y + 1), fill="#2d3450")
                x, y = coords[0]
                draw.rectangle((x - 1, y - 1, x + 1, y + 1), fill="#11806c")
            draw.text(
                (30, 18),
                f"{d.parent.name} / {d.name} / {name}    {len(lines)} candidate paths   |   Green entry, dots at penetrations   |   NO ELIGIBLE SEQUENCE",
                fill="#792842",
                font_size=23,
            )
            if not lines:
                draw.text(
                    (30, 64),
                    "Source boundaries only. No paths generated for this layer.",
                    fill="#233a51",
                    font_size=22,
                )
            im.save(d / (name + "-candidates.png"))
    return dict(
        paths=sum(r["paths"] for r in records),
        positions=sum(r["positions"] for r in records),
        legs=sum(r["legs"] for r in records),
        outside=sum(len(r["outside"]) for r in records),
        statuses=Counter(r["status"] for r in records),
    )


def raster_guards(v):
    """Map raw pixel boundaries and 0.1 mm records to a common exact integer frame."""
    from fractions import Fraction

    t = v["coordinate_transform"]
    x, y, w, h = t["source_bounds_px"]
    assert t["target_width_mm"] and all(value.is_integer() for value in (x, y, w, h))
    scale = Fraction(str(t["target_width_mm"])) / int(w)
    # LCM is unnecessary. 20 * denominator units per mm represents half pixels.
    step = 2 * scale.denominator

    def ring(points):
        result = []
        for u, v in points:
            assert float(u).is_integer() and float(v).is_integer()
            a, b = int(2 * (u - x) - w), int(h - 2 * (v - y))
            result.append((a * 10 * scale.numerator, b * 10 * scale.numerator))
        return result

    guards = {}
    for region in v["regions"]:
        parts = [
            Polygon(ring(p["exterior"]), [ring(hole) for hole in p["holes"]])
            for p in region["geometry"]["raw_pixel_components"]
        ]
        assert all(p.is_valid for p in parts)
        g = union_all(parts)
        prepare(g)
        guards[region["source_region_id"]] = g
    return guards, step


def movement_plate(d, doc, actual, steps, thread_mm):
    """Three engineering panels from actual decoded records and source rings."""
    from PIL import ImageChops
    from shapely import bounds

    regions = {p["region"]: shape(p["original"]) for p in doc["plans"]}
    x, y, r, t = bounds(union_all(list(regions.values())))
    size = 680
    scale = (size - 70) / max(r - x, t - y)

    def at(p):
        return round(size / 2 + (p[0] - (x + r) / 2) * scale), round(
            size / 2 - (p[1] - (y + t) / 2) * scale
        )

    def blank():
        return Image.new("L", (size, size))

    source = blank()
    density = blank()
    thread = Image.new("RGB", (size, size), "#f4f6f4")
    jumps = thread.copy()
    td = ImageDraw.Draw(thread)
    jd = ImageDraw.Draw(jumps)
    for geom in regions.values():
        for part in components(geom):
            piece = blank()
            pd = ImageDraw.Draw(piece)
            for j, ring in enumerate([part.exterior, *part.interiors]):
                coords = [at(p) for p in ring.coords]
                pd.polygon(coords, fill=255 if j == 0 else 0)
                td.line(coords, fill="#b3c1c7")
                jd.line(coords, fill="#b3c1c7")
            source = ImageChops.lighter(source, piece)
    points = [at((x / 10, y / 10)) for x, y in actual["points"]]
    for command, step in zip(doc["commands"], steps, strict=True):
        for i in range(
            step["first_record"], step["first_record"] + step["record_count"]
        ):
            op = actual["rows"][i][0]
            if op not in ("JUMP", "STITCH"):
                continue
            a, b = points[i : i + 2]
            if op == "JUMP":
                jd.line([a, b], fill="#b65320", width=2)
                continue
            td.line([a, b], fill=tuple(doc["threads"][command["color"]]), width=2)
            u, v = b
            td.ellipse((u - 2, v - 2, u + 2, v + 2), fill="#0c1428")
            length = math.dist(a, b)
            if length == 0:
                continue
            dx, dy = (u - a[0]) / length, (v - a[1]) / length
            m, n = (u + a[0]) / 2, (v + a[1]) / 2
            if length >= 18:
                td.polygon(
                    [
                        (m + 4 * dx, n + 4 * dy),
                        (m - 3 * dx - 3 * dy, n - 3 * dy + 3 * dx),
                        (m - 3 * dx + 3 * dy, n - 3 * dy - 3 * dx),
                    ],
                    fill="#118169",
                )
            w = thread_mm * scale / 2
            band = blank()
            ImageDraw.Draw(band).polygon(
                [
                    (round(z[0] - sign * w * dy), round(z[1] + sign * w * dx))
                    for z, sign in [(a, 1), (b, 1), (b, -1), (a, -1)]
                ],
                fill=1,
            )
            density = ImageChops.add(density, band)
    map_img = Image.new("RGB", (size, size), "#f4f6f4")
    map_img.paste("#d15246", mask=source)
    map_img.paste("#188578", mask=density.point(lambda c: 255 if c == 1 else 0))
    map_img.paste("#28386f", mask=density.point(lambda c: 255 if c > 1 else 0))
    plate = Image.new("RGB", (3 * size, size + 106), "white")
    title = ImageDraw.Draw(plate)
    for i, (im, label) in enumerate(
        zip(
            [thread, jumps, map_img],
            [
                "Needle positions and direction",
                "Needle-up moves including approach",
                "Band estimate   /   0.4 mm",
            ],
            strict=True,
        )
    ):
        plate.paste(im, (i * size, 52))
        title.text((i * size + 20, 12), label, font_size=24, fill="#152f48")
    title.text(
        (20, size + 64),
        d.name
        + "   /   Independently decoded DST     |     Red gaps, teal single coverage, navy overlap. Raster edges are approximate. Running is outline only.",
        font_size=21,
        fill="#152f48",
    )
    plate.save(d / "movement-plate.png")


def machine(d, doc, r, thread_mm=0.4):
    raw = (d / "design.dst").read_bytes()
    assert sha(raw) == r["dst_sha256"]
    actual = decode(raw)
    guards, step = raster_guards(read(d / "vectors.json"))
    raster_misses = 0
    steps = read(d / "quantization.json")
    points = actual["points"]
    cfg = read(d / "configuration.json")
    plans = {p["region"]: p for p in doc["plans"]}
    shapes = {k: shape(p["original"]) for k, p in plans.items()}
    for g in shapes.values():
        prepare(g)
    strokes = defaultdict(list)
    lengths = []
    travel = []
    rows = actual["rows"]
    invalid = hoop = holes = outside = 0
    offset = 0
    for c, s in zip(doc["commands"], steps, strict=True):
        assert s["command"] == c["id"] and s["first_record"] == offset
        offset += s["record_count"]
        assert list(points[offset]) == s["position_units"]
        for i in range(s["first_record"], offset):
            op, dx, dy = rows[i]
            assert op == c["op"]
            a, b = [(x / 10, y / 10) for x, y in points[i : i + 2]]
            hoop += int(
                abs(b[0]) > cfg["hoop_width"] / 2 or abs(b[1]) > cfg["hoop_height"] / 2
            )
            invalid += int(max(abs(dx), abs(dy)) > 121 or op == "STITCH" and a == b)
            if op == "JUMP":
                travel.append(math.dist(a, b))
            if op != "STITCH":
                continue
            line = LineString((a, b))
            lengths.append(line.length)
            k = c["region"]
            g = shapes[k]
            outside += int(not g.covers(line))
            original_leg = LineString(
                [(x * step, y * step) for x, y in points[i : i + 2]]
            )
            raster_misses += int(not guards[k].covers(original_leg))
            holes += sum(
                line.relate_pattern(Polygon(h), "T********")
                for part in components(g)
                for h in part.interiors
            )
            if plans[k]["layers"][c["layer"]]["role"] == "TOP_STITCH":
                strokes[k].append(line)
    assert offset == len(rows) and rows[-1][0] == "END" and lengths
    coverage = []
    for k, g in shapes.items():
        p = plans[k]
        if p["strategy"] == "running":
            continue
        bands = [seg.buffer(thread_mm / 2, cap_style="flat") for seg in strokes[k]]
        envelope = union_all(bands)
        gap = g.difference(envelope)
        density = sum(seg.length for seg in strokes[k]) / g.area
        coverage.append(
            dict(
                region=k,
                strategy=p["strategy"],
                thread_mm=thread_mm,
                ratio=1 - gap.area / g.area,
                gap_mm2=gap.area,
                overlap_mm2=sum(b.area for b in bands) - envelope.area,
                overflow_mm2=envelope.difference(g).area,
                density_mm_per_mm2=density,
                relative_density_error=density * p["profile"].get("fill_pitch", 0.4) - 1
                if p["strategy"] == "tatami"
                else None,
            )
        )
    report = dict(
        header=actual["header"],
        sha256=sha(raw),
        records=len(rows),
        compared_commands=len(steps),
        ops=Counter(a for a, _, _ in rows),
        length_mm=distribution(lengths),
        travel_mm=sum(travel),
        invalid=invalid,
        hoop=hoop,
        holes=holes,
        float_covers_misses=outside,
        raw_pixel_outside=raster_misses,
        coverage=coverage,
        maximum_rounding_mm=max(
            s["error_mm"] for s in steps if s["error_mm"] is not None
        ),
    )
    write(d / "decoded.json", dict(report, rows=rows, points=points))
    movement_plate(d, doc, actual, steps, thread_mm)
    scene = load_scene(dst=d / "design.dst")
    render(scene, "technical", size=900, fabric="linen").save(d / "decoded.png")
    return report


def evaluate(d):
    r = read(d / "result.json")
    r.update(
        native=False, technical=(d / "design.stai").exists(), physical=None, visual=None
    )
    if not r["technical"]:
        return r
    doc = read(d / "design.stai")
    assert sha((d / "design.stai").read_bytes()) == r["native_sha256"]
    r.update(
        native=r["quality"] == "SUPPORTED"
        and bool(doc["commands"])
        and not doc["excluded"],
        provisional=candidates(d, doc),
        simulation=read(d / "simulation_scene.json")["stats"],
    )
    if (d / "vectors.json").exists():
        v = read(d / "vectors.json")["validation_report"]
        r.update(
            min_iou=v["minimum_raster_reconstruction_iou"],
            boundary_px=v["maximum_boundary_deviation_px"],
            geometry_valid=v["passed"],
            holes_preserved=all(
                x["expected_holes"] == x["actual_holes"] for x in v["regions"]
            ),
        )
    if r["decode"]:
        r["decoded"] = machine(d, doc, r)
    return r


def summary(rows):
    return dict(
        attempted=len(rows),
        technical=sum(r["technical"] for r in rows),
        native=sum(r["native"] for r in rows),
        strict=sum(r["machine"] == "EXPORTED" for r in rows),
        decoded=sum(bool(r["decode"]) for r in rows),
    )


def main(root, group):
    cases = read(Path("datasets/dst1321/development.json")) + read(
        root / "approved.json"
    )
    rows = []
    for case in cases:
        row = evaluate(root / group / case["id"])
        assert row["sha256"] == case["sha256"] and row["config"] == case["config"]
        rows.append(row)
        print(
            group,
            row["id"],
            row["native"],
            row.get("decoded", {}).get("raw_pixel_outside"),
            [round(t["ratio"], 4) for t in row.get("decoded", {}).get("coverage", [])],
            flush=True,
        )
    results = dict(
        all=summary(rows),
        categories={
            key: summary([r for r in rows if r["category"] == key])
            for key in ["simple", "medium", "complex"]
        },
        owner=summary(rows[-2:]),
        cases=rows,
    )
    print(results["all"], results["categories"])
    write(root / (group + "-benchmark.json"), results)


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2])
