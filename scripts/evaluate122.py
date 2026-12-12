"""One pass over the frozen splits. No tuning or profile overrides on this run."""

import hashlib
import json
import shutil
import threading
import time
from pathlib import Path

import psutil
from evaluate121 import aggregate, geometry, save
from shapely.geometry import LineString, Polygon, shape
from stitchai_api.config import Design, Problem, Settings
from stitchai_api.pipeline import process, validate
from stitchai_engine.dst_reader import decode
from stitchai_engine.export_views import render
from stitchai_engine.grid_planning import compile_planned
from stitchai_engine.machine_export import Profile
from stitchai_engine.stai import parse, verify

out = Path("outputs/phase12.2")


def assess(row, root, split):
    src = root / row["path"]
    data = src.read_bytes()
    assert hashlib.sha256(data).hexdigest() == row["sha256"]
    dest = out / split / row["id"]
    dest.mkdir(parents=True, exist_ok=False)
    shutil.copy(src, dest / ("source" + src.suffix))
    s = Settings(env="test", provider="local")
    c = Design(**row["config"])
    stage = []
    r = dict(
        id=row["id"],
        split=split,
        config=row["config"],
        native=False,
        dst=False,
        ingested=False,
        quality=None,
        reason=None,
        experimental=False,
    )
    t = time.perf_counter()
    probe = psutil.Process()
    stop = threading.Event()
    mem = [probe.memory_info().rss]

    def sample():
        while not stop.wait(0.02):
            mem[0] = max(mem[0], probe.memory_info().rss)

    th = threading.Thread(target=sample, daemon=True)
    th.start()
    try:
        validate(data, s)
        r["ingested"] = True
        report, files = process(data, c, s, stage.append)
        r.update(
            pipeline_ms=round((time.perf_counter() - t) * 1000, 2),
            native=True,
            **{
                k: report[k]
                for k in (
                    "quality",
                    "reason",
                    "machine",
                    "regions",
                    "diagnostics",
                    "stitches",
                )
            },
        )
        doc = verify(parse(files["design.stai"]))
        r.update(
            **geometry(doc),
            sequencing=doc["status"],
            trim_commands=[cmd for cmd in doc["commands"] if cmd["op"] == "TRIM"],
            hidden=sum(cmd["tag"] == "hidden" for cmd in doc["commands"]),
            preprocessing=parse(files["preprocessing.json"]),
        )
        if report["machine"] == "EXPORTED":
            cfg = Profile(width=c.hoop_width, height=c.hoop_height, records=s.records)
            binary, decoded, steps, _, stats = compile_planned(doc, cfg)
            assert (
                files["design.dst"] == binary
                and decode(binary) == decoded
                and decoded["rows"][-1][0] == "END"
                and r["quality"] == "SUPPORTED"
            )
            guards = {p["region"]: shape(p["original"]) for p in doc["plans"]}
            outside = hits = 0
            for cmd, step in zip(doc["commands"], steps, strict=True):
                if cmd["op"] != "STITCH":
                    continue
                i = step["first_record"]
                segment = LineString(
                    [(x / 10, y / 10) for x, y in decoded["points"][i : i + 2]]
                )
                g = guards[cmd["region"]]
                outside += segment.difference(g.buffer(1e-8)).length
                for p in getattr(g, "geoms", [g]):
                    for hole in p.interiors:
                        hits += int(segment.relate_pattern(Polygon(hole), "T********"))
            assert not hits and outside <= 1e-8
            r.update(
                dst=True,
                decoded_outside_mm=outside,
                decoded_hole_hits=hits,
                records=len(decoded["rows"]),
                max_grid_error_mm=max(q["error_mm"] or 0 for q in steps),
            )
            save(dest / "decoded.json", decoded)
            render(dest, doc, decoded, steps, cfg)
        else:
            assert "design.dst" not in files
        for name, b in files.items():
            if name not in (
                "artifact_manifest.json",
                "simulator.html",
                "transparent.png",
                "simulation_scene.json",
            ):
                (dest / name).write_bytes(b)
    except Problem as e:
        r.update(
            reason=e.code,
            detail=str(e.__cause__),
            stage=stage[-1] if stage else "ingestion",
        )
    finally:
        stop.set()
        th.join()
        r["sampled_process_peak_bytes"] = mem[0]
        r["elapsed_ms"] = round((time.perf_counter() - t) * 1000, 2)
    save(dest / "case.json", r)
    print(split, row["id"], r["quality"], r["dst"], r["reason"], flush=True)
    return r


if __name__ == "__main__":
    original = Path("datasets/evaluation")
    extra = Path("datasets/phase12_2")
    assert (
        hashlib.sha256((extra / "dataset_manifest.json").read_bytes()).hexdigest()
        == "489c5d8bc5cb184c1fda863d904183545c40283a64419005b8045f1d5cf0f828"
    )
    assert (
        hashlib.sha256(
            (extra / "locked_evaluation_manifest.json").read_bytes()
        ).hexdigest()
        == "816bfdafccb9622b62c3edcc7c771c91af7f456577a96bf2c3f6b441730ac75e"
    )
    new = json.loads((extra / "dataset_manifest.json").read_text())
    for path in extra.glob("*.json"):
        shutil.copy(path, out / path.name)
    for split, root, rows in [
        ("regression", original, json.loads((original / "manifest.json").read_text())),
        ("development", extra, new[:48]),
        ("locked", extra, new[48:]),
    ]:
        results = [assess(r, root, split) for r in rows]
        save(
            out / (split + "_evaluation_results.json"),
            dict(summary=aggregate(results), cases=results),
        )
