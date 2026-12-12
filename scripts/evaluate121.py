"""Evaluate the predeclared images. There is no training or tuning pass."""

import hashlib
import json
import shutil
from pathlib import Path
from time import perf_counter

from shapely.geometry import LineString, Polygon, shape
from shapely.ops import unary_union
from stitchai_api.config import Design, Problem, Settings
from stitchai_api.pipeline import process, validate
from stitchai_engine.dst_reader import decode
from stitchai_engine.machine_export import Profile, compile_export
from stitchai_engine.stai import parse, verify

root = Path("datasets/evaluation")
out = Path("outputs/phase12.1")
out.mkdir(parents=True, exist_ok=True)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def save(p, x):
    p.write_text(json.dumps(x, indent=2) + "\n")


def geometry(doc):
    shapes = {p["region"]: shape(p["original"]) for p in doc["plans"]}
    holes = []
    coverage = []
    for p in doc["plans"]:
        g = shapes[p["region"]]
        for poly in [g] if g.geom_type == "Polygon" else g.geoms:
            holes.extend(Polygon(r) for r in poly.interiors)
        c = (p.get("coverage") or {}).get("original") or {}
        coverage.append(
            dict(
                region=p["region"],
                modeled_ratio=c.get(
                    "area_ratio", c.get("geometric_area_coverage_ratio")
                ),
                raw_band_overflow_mm2=c.get("overflow_area_mm2"),
                envelope_overflow_mm2=c.get("envelope_overflow_area_mm2"),
            )
        )
    union = unary_union(list(shapes.values()))
    void = unary_union(holes).difference(union)
    allowed = union.buffer(1e-7)
    last = (0.0, 0.0)
    overflow = 0.0
    hole_crossings = 0
    n = 0
    for cmd in doc["commands"]:
        point = cmd.get("point") or last
        if cmd["op"] == "STITCH":
            n += 1
            line = LineString([last, point])
            overflow += line.difference(allowed).length
            if not void.is_empty and line.relate_pattern(void, "T********"):
                hole_crossings += 1
        last = point
    return dict(
        coverage=coverage,
        modeled_holes=len(holes),
        hole_crossings=hole_crossings if n and holes else None,
        stitch_outside_union_mm=overflow if n else None,
    )


def evaluate(row, s):
    path = (root / row["path"]).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError("untrusted path")
    data = path.read_bytes()
    assert sha(data) == row["sha256"]
    result = dict(
        id=row["id"],
        split=row["split"],
        ingested=False,
        native=False,
        dst=False,
        quality=None,
        reason=None,
        stitches=None,
        known_holes=row["known_holes"],
    )
    t = perf_counter()
    try:
        validate(data, s)
        result["ingested"] = True
        t = perf_counter()
        cfg = Design(**row["config"])
        report, files = process(data, cfg, s)
        result["pipeline_ms"] = round((perf_counter() - t) * 1000, 2)
        doc = verify(parse(files["design.stai"]))
        result.update(
            quality=report["quality"],
            machine=report["machine"],
            native=True,
            stitches=report["stitches"],
            reason=report["reason"],
            **geometry(doc),
        )
        if report["machine"] == "EXPORTED":
            assert report["quality"] == "SUPPORTED"
            dst = files["design.dst"]
            profile = Profile(
                width=cfg.hoop_width, height=cfg.hoop_height, records=s.records
            )
            assert (
                decode(dst)["rows"][-1][0] == "END"
                and compile_export(doc, profile)[0] == dst
            )
            result["dst"] = True
            if row["id"] in ("single", "straight", "running"):
                dest = out / "sewout" / row["id"]
                dest.mkdir(parents=True, exist_ok=True)
                for k in (
                    "design.stai",
                    "design.dst",
                    "thread_chart.csv",
                    "thread_chart.json",
                    "validation.json",
                    "export_validation.json",
                    "configuration.json",
                    "realistic.png",
                    "technical.png",
                    "roundtrip.json",
                ):
                    (dest / k).write_bytes(files[k])
                b = doc["source_bounds_mm"]
                save(
                    dest / "operator_record.json",
                    dict(
                        physical_status="PENDING",
                        source_dimensions_mm=[b[2] - b[0], b[3] - b[1]],
                        profile_hoop_mm=[cfg.hoop_width, cfg.hoop_height],
                        native_stitches=report["stitches"],
                        decoded_stitches=sum(
                            r[0] == "STITCH" for r in decode(dst)["rows"]
                        ),
                        dst_sha256=sha(dst),
                        operator=None,
                        machine=None,
                        firmware=None,
                        material=None,
                        stabilizer=None,
                        needle=None,
                        thread=None,
                        observed_defects=[],
                        photographs=[],
                        approval=None,
                    ),
                )
                shutil.copy("docs/PHYSICAL_SEWOUT_TEST_PLAN.md", dest / "checklist.md")
        else:
            assert "design.dst" not in files
    except Problem as e:
        result.update(reason=e.code, pipeline_ms=round((perf_counter() - t) * 1000, 2))
    except Exception as e:
        result.update(
            unexpected=type(e).__name__,
            pipeline_ms=round((perf_counter() - t) * 1000, 2),
        )
    return result


def aggregate(rows):
    def count(pred):
        return sum(bool(pred(r)) for r in rows)

    counts = {k: count(lambda r: r[k]) for k in ("ingested", "native", "dst")}
    counts.update(
        {
            k: count(lambda r: r["quality"] == k)
            for k in ("SUPPORTED", "REVIEW", "UNSUPPORTED")
        }
    )
    counts["UNSUPPORTED"] += count(lambda r: r["reason"] == "UNSUPPORTED_GEOMETRY")
    for k, token in [
        ("resource", "resource_limit"),
        ("strict_trim", "trim"),
        ("quantization", "quantiz"),
        ("hoop", "hoop"),
    ]:
        counts[k] = count(lambda r: token in str(r["reason"]).lower())
    counts["unexpected"] = count(lambda r: r.get("unexpected"))
    return dict(
        total=len(rows),
        counts=counts,
        rates={k: round(n / len(rows), 4) for k, n in counts.items()},
    )


if __name__ == "__main__":
    source = root / "manifest.json"
    rows = json.loads(source.read_text())
    assert len(set(r["sha256"] for r in rows)) == len(rows)
    shutil.copy(source, out / "artwork_dataset_manifest.json")
    s = Settings(env="test", provider="local")
    results = []
    for row in rows:
        r = evaluate(row, s)
        results.append(r)
        print(row["id"], r["quality"], r.get("unexpected"), r.get("reason"), flush=True)
    save(
        out / "conversion_baseline.json",
        dict(
            manifest_sha256=sha(source.read_bytes()),
            all=aggregate(results),
            development=aggregate([r for r in results if r["split"] == "development"]),
            locked=aggregate([r for r in results if r["split"] == "locked"]),
            cases=results,
        ),
    )
    assert not any(r.get("unexpected") for r in results)
