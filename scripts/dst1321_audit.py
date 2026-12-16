import ast
import hashlib
import math
from pathlib import Path

from dst1321 import read, write
from shapely import prepare
from shapely.geometry import LineString, shape
from stitchai_engine.tatami import components, scan
from stitchai_engine.tatami_models import TatamiFillConfig


def inventory(out):
    inventory = {}
    for path in sorted(
        list(Path("packages/embroidery-engine/src/stitchai_engine").glob("*.py"))
        + [
            Path("services/api/stitchai_api/pipeline.py"),
            Path("services/local/standalone.py"),
        ]
    ):
        src = path.read_bytes()
        tree = ast.parse(src)
        inventory[str(path)] = dict(
            sha256=hashlib.sha256(src).hexdigest(),
            lines=len(src.splitlines()),
            dependencies=sorted(
                set(
                    ast.unparse(n)
                    for n in ast.walk(tree)
                    if isinstance(n, (ast.Import, ast.ImportFrom))
                )
            ),
            symbols={
                n.name: [n.lineno, n.end_lineno]
                for n in tree.body
                if isinstance(n, (ast.FunctionDef, ast.ClassDef))
            },
        )
    write(out / "sources.json", inventory)


def inspect(d):
    doc = read(d / "design.stai")
    details = []
    for p, r in zip(doc["plans"], read(d / "regions.json"), strict=True):
        assert p["region"] == r["id"]
        g = shape(p["original"])
        prepare(g)
        rect = g.minimum_rotated_rectangle
        w = min(
            map(math.dist, list(rect.exterior.coords), list(rect.exterior.coords)[1:])
        )
        a = dict(
            index=r["index"],
            region=r["id"],
            color=r["color"],
            strategy=p["strategy"],
            width=w,
            area=g.area,
            packing=g.area / rect.area,
            components=len(components(g)),
            holes=sum(len(o.interiors) for o in components(g)),
            valid=g.is_valid,
            positions=0,
            segments=0,
            outside=[],
            issues=p["issues"],
            paths=0,
        )
        if p["strategy"] == "tatami":
            intervals, stats = scan(
                components(g), p["profile"]["top_angle"], TatamiFillConfig()
            )
            a.update(
                scan=stats,
                short=[
                    vars(s) if hasattr(s, "__dict__") else str(s)
                    for s in intervals
                    if not s.filled
                ],
            )
        for layer in p["layers"]:
            for path in layer["paths"]:
                pts = [
                    (t["point"]["x_mm"], t["point"]["y_mm"])
                    for t in path["commands"]
                    if t["command_type"] == "STITCH"
                ]
                a["paths"] += 1
                a["positions"] += len(pts)
                for i, (x, y) in enumerate(zip(pts, pts[1:])):
                    seg = LineString([x, y])
                    a["segments"] += 1
                    if not g.covers(seg):
                        a["outside"].append(
                            dict(
                                path=a["paths"],
                                leg=i,
                                start=x,
                                end=y,
                                outside_mm=seg.difference(g).length,
                            )
                        )
        details.append(a)
    write(d / "forensics.json", details)
    print(
        "paths/positions/segments",
        *(sum(a[k] for a in details) for k in ["paths", "positions", "segments"]),
    )
    for a in details:
        print(
            a["index"],
            a["strategy"],
            round(a["width"], 2),
            round(a["area"], 1),
            round(a["packing"], 3),
            a["components"],
            a["holes"],
            len(a.get("short", [])),
            a["outside"],
        )


if __name__ == "__main__":
    import sys

    d = Path(sys.argv[1])
    inventory(d)
    for job in d.glob("*/regions.json"):
        if (job.parent / "design.stai").exists():
            inspect(job.parent)
