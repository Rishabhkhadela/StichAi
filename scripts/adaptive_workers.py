"""Exercise the real disposable, resource-limited Studio worker and measure its RSS."""

import json
import multiprocessing as mp
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

import psutil
from PIL import Image
from stitchai_api.pipeline import png

from services.local.standalone import Design, convert, digest


def islands(n):
    im = Image.new("RGBA", (400, 120))
    for i in range(n):
        x, y = 16 * (i % 25), 6 * (i // 25)
        im.paste("blue" if i % 2 else "red", (x, y, x + 13, y + 4))
    return png(im)


def exercise(raw, cfg, cancel_at=None):
    ctx = mp.get_context("spawn")
    with TemporaryDirectory() as temp:
        root = Path(temp)
        (root / "trial.src").write_bytes(raw)
        rx, tx = ctx.Pipe(False)
        event = ctx.Event()
        proc = ctx.Process(
            target=convert,
            args=(root, "trial", cfg.model_dump_json(), tx, event, digest(raw)),
        )
        start = monotonic()
        proc.start()
        tx.close()
        watch = psutil.Process(proc.pid)
        peak = 0
        stages = []
        result = {}
        at = None
        try:
            while monotonic() - start < 180:
                try:
                    peak = max(peak, watch.memory_info().rss)
                except psutil.NoSuchProcess:
                    break
                if rx.poll(0.02):
                    try:
                        kind, value = rx.recv()
                    except EOFError:
                        break
                    if kind == "stage":
                        stages.append(value)
                        if cancel_at == value and at is None:
                            at = monotonic()
                            event.set()
                    elif kind == "error":
                        result["error"] = value
                    elif kind == "ready":
                        obj = json.loads(value)
                        for name, expected in obj["files"].items():
                            if (
                                digest((root / "trial.part" / name).read_bytes())
                                != expected
                            ):
                                raise ValueError("staging mismatch")
                        result.update(
                            quality=obj["quality"],
                            machine=obj["machine"],
                            checked_files=len(obj["files"]),
                        )
            proc.join(5)
        finally:
            rx.close()
            if proc.is_alive():
                proc.kill()
                proc.join()
        result.update(
            seconds=monotonic() - start,
            rss_sampled_bytes=peak,
            exitcode=proc.exitcode,
            stage_events=len(stages),
            cancellation_seconds=None if at is None else monotonic() - at,
            staged=(root / "trial.part").exists(),
        )
        return result


def run(target):
    target.mkdir(parents=True, exist_ok=False)
    cases = [
        (str(n), islands(n), Design(width_mm=79.4, size=128), None)
        for n in (64, 100, 200, 500)
    ]
    cases.append(("cancel-500", *cases[-1][1:3], "selecting_strategies"))
    for row in json.loads(
        Path("datasets/release_candidates/challenge.json").read_bytes()
    ):
        data = Path(row["file"]).read_bytes()
        if digest(data) != row["sha256"]:
            raise ValueError("changed artwork")
        cases.append((row["id"], data, Design(**row["config"]), None))
    for key, data, cfg, cancel in cases:
        result = exercise(data, cfg, cancel)
        print(key, result, flush=True)
        (target / (key + ".json")).write_text(json.dumps(result, indent=2))


if __name__ == "__main__":
    run(Path(sys.argv[1]))
