"""Independent background-component audit and two-state overlays from stored movements."""

import json

from evaluate121 import save
from evaluate128 import ROOT
from shapely.geometry import LineString, shape
from stitchai_engine.dst_reader import decode
from stitchai_engine.feasibility import counters


def panel(folder, doc, offset):
    x, y, r, t = doc["source_bounds_mm"]
    s = min(440 / (r - x), 415 / (t - y))
    u = offset + 258 - (r + x) * s / 2
    v = 308 + (t + y) * s / 2
    chunks = [f'<g transform="translate({u} {v}) scale({s} {-s})">']
    for p in doc["plans"]:
        g = shape(p["original"])
        for poly in getattr(g, "geoms", [g]):
            d = " ".join(
                "M" + " ".join(f"{x},{y}" for x, y in ring.coords) + "Z"
                for ring in [poly.exterior, *poly.interiors]
            )
            chunks.append(
                f'<path fill="#dce4e8" stroke="#465866" stroke-width=".045" fill-rule="evenodd" d="{d}"/>'
            )
    a = (0, 0)
    cut = False
    for c in doc["commands"]:
        if c["op"] == "TRIM":
            cut = True
        if not c["point"]:
            continue
        b = c["point"]
        if c["op"] == "STITCH" or cut:
            color = (
                "#b1284b"
                if cut
                else "#00826b"
                if c["tag"] == "connector"
                else "#3e628a"
            )
            w = 0.15 if cut or c["tag"] == "connector" else 0.035
            dash = 'stroke-dasharray=".26 .2"' if cut else ""
            chunks.append(
                f'<path d="M{a[0]} {a[1]}L{b[0]} {b[1]}" stroke="{color}" stroke-width="{w}" {dash}/>'
            )
        cut = False
        a = b
    chunks.append("</g>")
    v = doc["validation"]
    if "command_counts" not in v:
        chunks.append(
            f'<text x="{offset + 258}" y="68" text-anchor="middle">No stitch path · {doc["status"]}</text>'
        )
        return "".join(chunks)
    chunks.append(
        f'<text x="{offset + 258}" y="68" text-anchor="middle">Engine {doc["engine_version"]} · {v["command_counts"]["TRIM"]} cuts · {v["travel_stitches"]} connector stitches</text>'
    )
    return "".join(chunks)


def check(folder):
    doc = json.loads((folder / "design.stai").read_bytes())
    guards = {p["region"]: shape(p["original"]) for p in doc["plans"]}
    holes = {k: counters(g) for k, g in guards.items()}
    result = dict(
        case=folder.relative_to(ROOT).as_posix(),
        bounded_voids={k: [h.area for h in v] for k, v in holes.items()},
    )
    if (folder / "design.dst").exists():
        raw = decode((folder / "design.dst").read_bytes())
        steps = json.loads((folder / "quantization.json").read_bytes())
        held = False
        stitches = travels = 0
        for c, q in zip(doc["commands"], steps, strict=True):
            if c["op"] not in ("STITCH", "JUMP"):
                continue
            k = c["region"]
            for i in range(q["first_record"], q["first_record"] + q["record_count"]):
                if held or c["op"] == "STITCH":
                    segment = LineString(
                        [(x / 10, y / 10) for x, y in raw["points"][i : i + 2]]
                    )
                    assert segment.length and guards[k].buffer(1e-8).covers(segment)
                    assert all(
                        not segment.relate_pattern(h, "T********") for h in holes[k]
                    )
                    if c["op"] == "STITCH":
                        stitches += 1
                    else:
                        travels += 1
            held = held or c["op"] == "STITCH"
        result.update(
            checked_stitches=stitches, attached_jump_records=travels, void_hits=0
        )
    return result


if __name__ == "__main__":
    checked = []
    for f in sorted(ROOT.glob("*/*/case.json")):
        folder = f.parent
        if not (folder / "design.stai").exists():
            continue
        checked.append(check(folder))
        other = ROOT.parent / "before" / folder.relative_to(ROOT) / "design.stai"
        if not other.exists() or not (folder / "design.dst").exists():
            continue
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" width="1050" height="580" viewBox="0 0 1050 580" font-family="sans-serif" font-size="17" fill="#1a324a"><rect width="1050" height="580" fill="white"/><text x="525" y="31" text-anchor="middle" font-size="22">'
            + folder.name
            + " · native paths</text>"
        )
        for i, p in enumerate([other, folder / "design.stai"]):
            svg += panel(folder, json.loads(p.read_bytes()), 520 * i)
        svg += '<text x="525" y="553" text-anchor="middle">Blue · fill or outline     Green · visible connector     Dashed red · transfer after cut     Units · mm</text></svg>'
        (folder / "route_comparison.svg").write_text(svg)
    save(ROOT / "counter_integrity.json", checked)
