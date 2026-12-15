"""Offline GPU lab handoff, limited to explicitly authorized test artwork."""

import argparse
import hashlib
import json
import time
from pathlib import Path

from stitchai_api.config import Design
from stitchai_api.pipeline import process
from stitchai_engine.dst_reader import decode
from stitchai_engine.grid_planning import compile_planned
from stitchai_engine.machine_export import Profile
from stitchai_engine.stai import parse, verify

from services.generation.server import MODEL, REVISION
from services.local.creative import assessment
from services.local.standalone import limits


def evaluate(folder, authorized):
    row = json.loads((folder / "request.json").read_bytes())
    row["conversion"] = "not attempted"
    if not (folder / "result.json").exists():
        return row
    result = json.loads((folder / "result.json").read_bytes())
    row.update(result)
    if row["state"] != "completed":
        return row
    start = time.perf_counter()
    try:
        file = folder / "original.png"
        if file.is_symlink() or file.stat().st_size > 10 * 1024**2:
            raise ValueError
        data = file.read_bytes()
        if (row["model"], row["revision"], row["sha256"]) != (
            MODEL,
            REVISION,
            hashlib.sha256(data).hexdigest(),
        ):
            raise ValueError
        row.update(
            assessment=assessment(data, row["brief"], limits),
            preparation=[],
            test_authorized=authorized,
        )
        row["preparation_s"] = time.perf_counter() - start
        if authorized:
            start = time.perf_counter()
            report, files = process(
                data, Design(width_mm=row["brief"]["width_mm"]), limits()
            )
            row.update(
                conversion=report,
                conversion_s=time.perf_counter() - start,
                native=json.loads(files["design.stai"])["status"],
            )
            if report["machine"] == "EXPORTED":
                decoded = decode(files["design.dst"])
                binary, expected, *_ = compile_planned(
                    verify(parse(files["design.stai"])), Profile()
                )
                if decoded != expected or binary != files["design.dst"]:
                    raise ValueError
                row["independent_rows"] = len(decoded["rows"])
            elif "design.dst" in files:
                raise ValueError
    except Exception as exc:
        row["evaluation_error"] = getattr(exc, "code", type(exc).__name__)
    return row


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("--authorize-test-conversion", action="store_true")
    args = parser.parse_args()
    with (args.directory / "evaluated.jsonl").open("x") as stream:
        for folder in sorted(args.directory.glob("[0-9][0-9][0-9]")):
            try:
                row = evaluate(folder, args.authorize_test_conversion)
            except Exception as exc:
                row = dict(folder=folder.name, error=type(exc).__name__)
            stream.write(json.dumps(row) + "\n")
            stream.flush()
