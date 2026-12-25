"""Controlled timing of single conversions: stages, functions, memory, document size.

    complex_profile.py OUT.json CASE WIDTH_MM [--manifest FILE]

One process converts one design and measures nothing else at the same time. A thread
looks at the running function every 20 ms, so that the time is hardly changed by looking.
Results of runs beside other work are not comparable. The load is therefore recorded.
"""

import argparse
import hashlib
import json
import sys
import threading
import time
from collections import Counter
from pathlib import Path

import numpy as np
import psutil
from complex_challenge import MANIFEST, cases, opened, sha
from stitchai_engine.interpret import InterpretConfig
from stitchai_engine.object_conversion import convert
from stitchai_engine.stai import canonical, parse, stored, verify

STEP_S = 0.02


def speed():
    """Seconds for a fixed piece of work, the middle one of five tries.

    Other programs slow this computer down by up to a factor of two. Two timings may
    only be compared after dividing each of them by this number.
    """
    a = np.random.default_rng(1).random((300, 300))
    took = []
    for _ in range(5):
        start = time.perf_counter()
        for _ in range(12):
            np.minimum(a[:, None, :40], a[None, :, :40]).max(axis=2)
        sum(k * k % 7 for k in range(600_000))
        took.append(time.perf_counter() - start)
    return round(sorted(took)[len(took) // 2], 4)


class Watch:
    """Samples the main thread. `own` counts the innermost frame, `within` all of them."""

    def __init__(self):
        self.stage, self.stop = "reading artwork", False
        self.stages, self.own, self.within = Counter(), Counter(), Counter()
        self.main = threading.main_thread().ident
        self.thread = threading.Thread(target=self.run, daemon=True)

    def run(self):
        last = time.perf_counter()
        while not self.stop:
            time.sleep(STEP_S)
            now = time.perf_counter()
            took, last = now - last, now
            frame, seen = sys._current_frames().get(self.main), set()
            self.stages[self.stage] += took
            first = True
            while frame:
                code = frame.f_code
                if "stitchai_engine" in code.co_filename:
                    name = f"{Path(code.co_filename).stem}.{code.co_name}"
                    if first:
                        self.own[name] += took
                        first = False
                    if name not in seen:
                        seen.add(name)
                        self.within[name] += took
                frame = frame.f_back

    def progress(self, text):
        name = text.split(" object")[0]
        self.stage = name.split("-")[0] if "-" in name else name


def rounded(counter, n):
    return {k: round(v, 2) for k, v in counter.most_common(n)}


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("out", type=Path)
    p.add_argument("case")
    p.add_argument("width", type=float)
    p.add_argument("--manifest", default=str(MANIFEST))
    a = p.parse_args()
    if not opened(a.manifest, a.out.parent):
        raise SystemExit("this set is locked")
    case = next(c for c in cases(a.manifest) if c["id"] == a.case)
    raw = Path(case["file"]).read_bytes()
    if sha(raw) != case["sha256"]:
        raise SystemExit("the artwork file has changed")
    measure(raw, a.case, a.width, tuple(case["crop"]), a.out)


def measure(raw, name, width, crop, out):
    """Convert one picture, and write its times, memory and sizes into `out`."""
    me, watch = psutil.Process(), Watch()
    row = dict(id=name, width_mm=width, load_before=psutil.cpu_percent(1), error=None)
    row["speed_before"] = speed()
    watch.thread.start()
    wall, cpu = time.perf_counter(), time.process_time()
    cfg = InterpretConfig(width_mm=width, crop=crop)
    try:
        result = convert(raw, cfg, name=name, progress=watch.progress)
    except (ValueError, RecursionError, MemoryError) as error:
        row["error"] = f"{type(error).__name__}: {error}"
        result = None
    row.update(
        seconds=round(time.perf_counter() - wall, 1),
        cpu_seconds=round(time.process_time() - cpu, 1),
    )
    watch.stop = True
    watch.thread.join()
    row["speed_after"] = speed()
    if result:
        doc = result.document
        start = time.perf_counter()
        native = stored(doc)
        middle = time.perf_counter()
        verify(parse(native))
        row.update(
            serialize_seconds=round(middle - start, 2),
            verify_seconds=round(time.perf_counter() - middle, 2),
            objects=len(result.graph.objects),
            stitches=sum(c["op"] == "STITCH" for c in doc["commands"]),
            commands_sha256=hashlib.sha256(canonical(doc["commands"])).hexdigest(),
            native_sha256=sha(native),
            document_mb=round(len(canonical(doc)) / 2**20, 2),
            stored_mb=round(len(native) / 2**20, 2),
            document_parts_mb={
                k: round(len(canonical(v)) / 2**20, 2) for k, v in doc.items()
            },
            status=doc["status"],
        )
    memory = me.memory_info()
    row.update(
        peak_memory_mb=getattr(memory, "peak_wset", memory.rss) // 2**20,
        stages=rounded(watch.stages, 14),
        own_seconds=rounded(watch.own, 22),
        within_seconds=rounded(watch.within, 60),
    )
    out.write_text(json.dumps(row, indent=1), encoding="utf-8", newline="\n")
    print(row["id"], row["width_mm"], row["seconds"], "s", row["cpu_seconds"], "cpu s")


if __name__ == "__main__":
    main()
