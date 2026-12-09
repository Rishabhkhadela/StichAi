"""Inspect a machine-independent sequence made from explicit layered plan files."""

import argparse
from collections import Counter
from itertools import groupby
import json
from pathlib import Path
from xml.sax.saxutils import escape
from PIL import Image, ImageDraw
from shapely.geometry import shape
from .sequencing import sequence, SequencingConfig


def dump(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf8")


def diagnostics(out, plans, result):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    names = (
        "original_geometry compensated_geometry dependency_graph original_path_order optimized_path_order "
        "baseline_sequence optimized_sequence color_blocks path_entry_exit travel_paths jump_paths hidden_travel "
        "trim_locations reinforcement_stitches underlay_sequence top_stitch_sequence complete_stitch_plan"
    ).split()
    owned = out / "phase8_diagnostics.json"
    if not owned.exists() and any(
        (out / f).exists()
        for f in [
            "validation_report.json",
            "baseline_command_stream.json",
            "penetration_density.png",
            *(name + ".svg" for name in names),
        ]
    ):
        raise ValueError("destination already contains diagnostics from another run")
    dump(owned, {"producer": "stitchai-sequence", "schema": 1})
    for name in names:
        (out / (name + ".svg")).unlink(missing_ok=True)
    for name in ("complete_stitch_plan.png", "penetration_density.png"):
        (out / name).unlink(missing_ok=True)
    base = result.get("baseline", {})
    commands = result["commands"]
    validated = result.get("validation", {})
    initial = result.get("initial_thread")
    for name, data in {
        "command_stream": dict(
            status=result["status"],
            origin_mm=[0, 0],
            initial_thread=initial,
            commands=commands,
        ),
        "baseline_command_stream": dict(
            origin_mm=[0, 0],
            initial_thread=next((c["color"] for c in base.get("commands", [])), None),
            commands=base.get("commands", []),
        ),
        "dependency_graph": dict(
            edges=result.get("edges", []), order=result.get("order", [])
        ),
        "validation_report": dict(
            status=result["status"],
            excluded=result.get("excluded", []),
            reviews=result.get("reviews", []),
            warnings=result.get("warnings", []),
            errors=result.get("errors", validated.get("errors", [])),
        ),
        "optimization_statistics": dict(
            region_count=len(plans),
            included_regions=result.get("included_regions", []),
            excluded=result.get("excluded", []),
            source_coverage=result.get("source_coverage", {}),
            baseline=base.get("validation"),
            optimized=validated,
        ),
        "transition_decisions": result.get("decisions", []),
    }.items():
        dump(out / (name + ".json"), data)
    by_path = {
        p["path_id"]: (plan["color"], layer["role"])
        for plan in plans
        for layer in plan["layers"]
        for p in layer["paths"]
    }
    blocks = [
        dict(color=color, paths=[k for k, r in entries])
        for color, entries in groupby(
            result.get("order", []), key=lambda item: by_path[item[0]][0]
        )
    ]
    dump(out / "color_blocks.json", blocks)
    if not commands:
        return
    points = [(0.0, 0.0)] + [c["point"] for c in commands if c["point"]]
    for p in plans:
        if p.get("compensated"):
            x, y, X, Y = shape(p["compensated"]).bounds
            points.extend([(x, y), (X, Y)])
    xmin, ymin = map(min, zip(*points))
    xmax, ymax = map(max, zip(*points))
    scale = 1200 / max(1, xmax - xmin, ymax - ymin)
    width, height = int((xmax - xmin) * scale) + 100, int((ymax - ymin) * scale) + 130
    width = max(530, width)

    def xy(p):
        return (
            round(45 + (p[0] - xmin) * scale, 2),
            round(45 + (ymax - p[1]) * scale, 2),
        )

    def rows(stream):
        pos = (0.0, 0.0)
        for c in stream:
            end = c["point"] or pos
            yield c, pos, end
            pos = end

    palette = {
        "UNDERLAY": "#e78a26",
        "TOP_STITCH": "#2662a4",
        "jump": "#c43142",
        "trim": "#b61687",
        "hidden": "#008880",
        "connector": "#008880",
        "tie_in": "#196932",
        "tie_off": "#196932",
    }
    for name in names:
        parts = []

        def line(a, b, color, dashed=False):
            x, y = xy(a)
            X, Y = xy(b)
            dash = ' stroke-dasharray="5 4"' if dashed else ""
            parts.append(
                f'<line x1="{x}" y1="{y}" x2="{X}" y2="{Y}" stroke="{color}" stroke-width="2"{dash}/>'
            )

        def label(q, txt, color="#192b3c"):
            x, y = xy(q)
            parts.append(
                f'<text x="{x}" y="{y}" fill="{color}" font-size="13">{escape(str(txt))}</text>'
            )

        if name.endswith("_geometry"):
            for p in plans:
                g = p.get(name.split("_")[0])
                if g:
                    geom = shape(g)
                    for poly in getattr(geom, "geoms", [geom]):
                        for ring in [poly.exterior, *poly.interiors]:
                            for a, b in zip(ring.coords, list(ring.coords)[1:]):
                                line(
                                    a,
                                    b,
                                    (
                                        "#888888"
                                        if name.startswith("original")
                                        else "#8145b5"
                                    ),
                                )
        elif name == "color_blocks":
            for i, block in enumerate(blocks):
                parts.append(
                    f'<text x="24" y="{24+i*18}">{i+1}. {escape(block["color"])} ({len(block["paths"])} paths)</text>'
                )
        else:
            source = (
                base if name in ("original_path_order", "baseline_sequence") else result
            )
            entries = {}
            image = (
                Image.new("RGB", (width, height), "white")
                if name == "complete_stitch_plan"
                else None
            )
            draw = ImageDraw.Draw(image) if image else None
            for c, a, b in rows(source["commands"]):
                tag = c["tag"]
                role = by_path[c["path"]][1]
                if tag == "original":
                    entries.setdefault(c["path"], [a, b])[1] = b
                color = palette.get(tag, palette[role])
                if c["op"] == "TRIM" and name == "trim_locations":
                    label(a, "×", palette["trim"])
                selected = (
                    name
                    in (
                        "baseline_sequence",
                        "optimized_sequence",
                        "complete_stitch_plan",
                    )
                    or (
                        name == "travel_paths"
                        and tag in ("jump", "hidden", "connector")
                    )
                    or (name == "jump_paths" and tag == "jump")
                    or (name == "hidden_travel" and tag == "hidden")
                    or (name == "reinforcement_stitches" and tag.startswith("tie_"))
                    or (
                        name == "underlay_sequence"
                        and role == "UNDERLAY"
                        and tag == "original"
                    )
                    or (
                        name == "top_stitch_sequence"
                        and role == "TOP_STITCH"
                        and tag == "original"
                    )
                )
                if selected and c["point"]:
                    line(a, b, color, c["op"] == "JUMP")
                    if draw:
                        draw.line([xy(a), xy(b)], fill=color, width=2)
            if name in (
                "original_path_order",
                "optimized_path_order",
                "path_entry_exit",
                "dependency_graph",
            ):
                for i, (k, (a, b)) in enumerate(entries.items()):
                    label(a, i + 1)
                    if name == "path_entry_exit":
                        label(b, f"×{i+1}")
                pairs = (
                    result["edges"]
                    if name == "dependency_graph"
                    else zip(entries, list(entries)[1:])
                )
                for a, b in pairs:
                    line(entries[a][1], entries[b][0], "#696d77", True)
            if image:
                draw.text(
                    (12, height - 55),
                    "Blue: top   Orange: underlay   Red: jump   Teal: stitched travel   Green: reinforcement",
                    fill="black",
                )
                image.save(out / (name + ".png"))
                density = Counter(
                    xy(p) for c, a, p in rows(commands) if c["op"] == "STITCH"
                )
                img = Image.new("RGB", (width, height), "white")
                d = ImageDraw.Draw(img)
                maximum = max(density.values(), default=1)
                for (x, y), count in density.items():
                    d.ellipse(
                        (x - 3, y - 3, x + 3, y + 3),
                        fill=(180, round(180 * (1 - count / maximum)), 55),
                    )
                d.text(
                    (12, height - 35),
                    f"Landings per rendered pixel | peak {maximum}",
                    fill="black",
                )
                img.save(out / "penetration_density.png")
        if parts:
            bar = min(10.0, 100 / scale)
            parts.append(
                f'<path d="M 15 {height-20} h {bar*scale}" stroke="black"/><text x="125" y="{height-16}">{bar:.2g} mm</text>'
            )
            parts.append(
                f'<text x="12" y="{height-42}" font-size="13">Blue: top | Orange: underlay | Red dashed: jump | Teal: travel | Green: reinforcement</text>'
            )
            (out / (name + ".svg")).write_text(
                f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {max(height,len(blocks)*18+90 if name=="color_blocks" else height)}">'
                + "".join(parts)
                + "</svg>"
            )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", action="append", required=True, type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--constraints", type=Path)
    parser.add_argument("--region", action="append")
    parser.add_argument("--trim-before", action="append", default=[])
    parser.add_argument("--baseline-only", action="store_true")
    for flag in ("hidden", "direct", "reinforce", "include-review", "partial", "stop"):
        parser.add_argument("--" + flag, action="store_true")
    parser.add_argument("--search", choices=["bounded", "greedy"], default="bounded")
    parser.add_argument(
        "--trim-policy",
        choices=["conservative", "distance", "explicit-only"],
        default="conservative",
    )
    defaults = SequencingConfig()
    for key in (
        "threshold",
        "travel_weight",
        "trim_weight",
        "color_weight",
        "stitched_weight",
        "reinforcement_weight",
        "max_paths",
        "max_commands",
        "max_edges",
        "candidates",
    ):
        value = getattr(defaults, key)
        parser.add_argument(
            "--" + key.replace("_", "-"), type=type(value), default=value
        )
    args = vars(parser.parse_args(argv))
    paths = args.pop("input")
    out = args.pop("output")
    selected = args.pop("region")
    constraints = args.pop("constraints")
    args["optimized"] = not args.pop("baseline_only")
    plans = [json.loads(p.read_text()) for p in paths]
    if selected:
        if set(selected) - {p["region"] for p in plans}:
            parser.error("unknown selected region")
        plans = [p for p in plans if p["region"] in selected]
    result = sequence(
        plans,
        SequencingConfig(**args),
        json.loads(constraints.read_text()) if constraints else {},
    )
    diagnostics(out, plans, result)
    print(result["status"])
    return 0 if result["status"] == "supported" else 2


if __name__ == "__main__":
    raise SystemExit(main())
