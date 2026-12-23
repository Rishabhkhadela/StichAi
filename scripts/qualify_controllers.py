"""Digital interoperability and raw-grid comparison on the locked development set."""

import sys
from collections import Counter
from pathlib import Path
from time import perf_counter

from benchmark_phase9 import external
from dst1321 import read, sha, write
from dst1321_metrics import evaluate, movement_plate, raster_guards
from shapely.geometry import LineString
from stitchai_engine.controller import PROFILES, prepare
from stitchai_engine.controller_cli import save
from stitchai_engine.dst_reader import decode
from stitchai_engine.grid_planning import compile_planned
from stitchai_engine.machine_export import Profile
from stitchai_engine.stai import verification_scope, verify


def check(data, doc, steps, source, limits):
    decoded = decode(data)
    match = external(data, decoded)
    if match != "matched":
        raise ValueError("independent pyembroidery reader " + match)
    guards, scale = raster_guards(read(source / "vectors.json"))
    outside = holes = hoop = invalid = 0
    points = decoded["points"]
    rows = decoded["rows"]
    transfers = []
    for c, step in zip(doc["commands"], steps, strict=True):
        if c["op"] in ("JUMP", "TRIM", "COLOR_CHANGE"):
            transfers.append(
                dict(
                    command=c["id"],
                    op=c["op"],
                    first=step["first_record"],
                    records=step["record_count"],
                    region=c["region"],
                    color=c["color"],
                    end=step["position_units"],
                )
            )
        for j in range(
            step["first_record"], step["first_record"] + step["record_count"]
        ):
            op, x, y = rows[j]
            a, b = points[j : j + 2]
            hoop += int(
                abs(b[0] / 10) > limits.width / 2 or abs(b[1] / 10) > limits.height / 2
            )
            invalid += int(
                max(abs(x), abs(y)) > 121 or (op in ("STITCH", "JUMP") and a == b)
            )
            if op == "STITCH":
                g = guards[c["region"]]
                leg = LineString([(u * scale, v * scale) for u, v in (a, b)])
                outside += int(not g.covers(leg))
                for polygon in getattr(g, "geoms", [g]):
                    from shapely.geometry import Polygon

                    holes += sum(
                        leg.relate_pattern(Polygon(h), "T********")
                        for h in polygon.interiors
                    )
    if outside or holes or hoop or invalid:
        raise ValueError(f"raw guard violation {outside=} {holes=} {hoop=} {invalid=}")
    return dict(
        sha256=sha(data),
        interop=match,
        ops=Counter(op for op, _, _ in rows),
        records=len(rows),
        outside=outside,
        holes=holes,
        hoop=hoop,
        invalid=invalid,
    ), transfers


def run(previous, current, out):
    manifest = Path("datasets/dst1321/development.json")
    if (
        sha(manifest.read_bytes().replace(b"\r\n", b"\n"))
        != "59cdcd1109c2038724c0418cc45423599ec166c4534711581c4bf076b304edfd"
    ):
        raise ValueError("development manifest changed")
    out.mkdir(parents=True, exist_ok=False)
    cases = []
    for case in read(manifest):
        key = case["id"]
        dest = current / key
        old = previous / key
        r = read(dest / "result.json")
        if (
            any(r[k] != case[k] for k in ("sha256", "config", "id"))
            or sha(Path(case["file"]).read_bytes()) != case["sha256"]
        ):
            raise ValueError("source mismatch")
        cfg = read(dest / "configuration.json")
        if cfg != read(old / "configuration.json"):
            raise ValueError("settings differ")
        limits = Profile(width=cfg["hoop_width"], height=cfg["hoop_height"])
        if (old / "design.stai").read_bytes() != (dest / "design.stai").read_bytes():
            raise ValueError("native regression " + key)
        if (old / "design.dst").exists() and (old / "design.dst").read_bytes() != (
            dest / "design.dst"
        ).read_bytes():
            raise ValueError("legacy export changed " + key)
        with verification_scope():
            doc = verify(read(dest / "design.stai"))
            row = dict(
                id=key,
                sha256=case["sha256"],
                native=doc["status"],
                strict=r["machine"],
                reason=r["reason"],
                native_s=r["duration_s"],
                profiles={},
            )
            if doc["status"] == "supported":
                row.update(
                    cuts=doc["validation"]["command_counts"]["TRIM"],
                    jump_mm=doc["validation"]["jump_mm"],
                )
            if r["machine"] == "EXPORTED":
                data, actual, steps, *_ = compile_planned(doc, limits)
                if data != (dest / "design.dst").read_bytes():
                    raise ValueError("default mismatch")
                row["default"], _ = check(data, doc, steps, dest, limits)
                row["default"]["coverage"] = evaluate(dest)["decoded"]["coverage"]
            for profile in PROFILES:
                start = perf_counter()
                try:
                    candidate = prepare(doc, profile, limits, allow_replan=True)
                except ValueError as exc:
                    row["profiles"][profile] = dict(
                        error=str(exc), seconds=perf_counter() - start
                    )
                    continue
                elapsed = perf_counter() - start
                test, changes, (data, actual, steps, chart, report) = candidate
                result, transfers = check(data, test, steps, dest, limits)
                result.update(
                    seconds=elapsed,
                    cut_count=len(report["cut_starts"]),
                    coverage=report["coverage"],
                    changes=len(changes),
                    jump_mm=report["jump_mm"],
                    byte_identical_to_default=data == (dest / "design.dst").read_bytes()
                    if r["machine"] == "EXPORTED"
                    else False,
                )
                row["profiles"][profile] = result
                if r["machine"] != "EXPORTED":
                    path = out / profile / key
                    save(path, doc, profile, limits, candidate)
                    write(path / "independent_check.json", result)
                    write(path / "transfers.json", transfers)
                    movement_plate(path, test, actual, steps, 0.4)
                    (path / "source.png").write_bytes(Path(case["file"]).read_bytes())
            cases.append(row)
            print(
                key,
                row["strict"],
                [(k, v.get("error", "ok")) for k, v in row["profiles"].items()],
                flush=True,
            )
    write(
        out / "qualification.json",
        dict(
            attempted=len(cases),
            fixed_slots=18,
            unavailable=["four-color", "version6"],
            physical=False,
            windows=False,
            cases=cases,
        ),
    )


if __name__ == "__main__":
    run(*(Path(i) for i in sys.argv[1:]))
