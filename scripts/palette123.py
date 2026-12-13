"""Separate alternative configuration study. Never counted as strict baseline gains."""

import json
import threading
import time
from pathlib import Path

import psutil
from PIL import Image
from stitchai_api.config import Design, Problem, Settings
from stitchai_api.pipeline import process
from stitchai_engine.palette_review import analyze

out = Path("outputs/phase12.3")
data = []


def study(f):
    raw = f.read_bytes()
    config = json.loads((f.parent / "case.json").read_text())["config"]
    proc = psutil.Process()
    stop = threading.Event()
    rss = [proc.memory_info().rss]

    def sample():
        while not stop.wait(0.02):
            rss[0] = max(rss[0], proc.memory_info().rss)

    t = threading.Thread(target=sample)
    t.start()
    start = time.perf_counter()
    try:
        with Image.open(f) as image:
            rows = analyze(image, 8)
        elapsed = time.perf_counter() - start
        for item in rows:
            n = item["max_colors"]
            item.pop("preview").save(f.parent / ("diagnostic-palette-%d.png" % n))
            if n == 8:
                continue
            c = Design(**dict(config, max_colors=n))
            try:
                r, files = process(raw, c, Settings())
                item.update(
                    quality=r["quality"],
                    machine=r["machine"],
                    reason=r["reason"],
                    trims=len(r["diagnostics"]["trims"]),
                    stitches=r["stitches"],
                )
                assert "design.dst" not in files or r["machine"] == "EXPORTED"
            except Problem as exc:
                item.update(quality=None, reason=exc.code, machine="unavailable")
    finally:
        stop.set()
        t.join()
    return dict(
        id=f.parent.name,
        settings=config,
        candidates=rows,
        analysis_seconds=elapsed,
        total_seconds=time.perf_counter() - start,
        sampled_peak_bytes=rss[0],
        note="Alpha IoU includes all opaque pixels, including background in a JPEG. Color topology can change. Delta E measures source color error.",
    )


for name in ["fragmented*", "gradient*", "low-resolution", "noisy-weave"]:
    for p in sorted(out.glob("*/" + name + "/source.*")):
        row = study(p)
        data.append(row)
        print(p, [r["regions"] for r in row["candidates"]], flush=True)
for filename, rows in [
    ("palette_optimization_report", data),
    (
        "jpeg_preprocessing_report",
        [x for x in data if x["id"].startswith(("fragmented", "noisy"))],
    ),
]:
    (out / (filename + ".json")).write_text(json.dumps(rows, indent=2))
