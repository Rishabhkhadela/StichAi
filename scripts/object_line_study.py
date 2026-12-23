"""Compare one, two and three passes for the lines of one disclosed design.

python scripts/object_line_study.py MANIFEST CASE OUTPUT.json

The same objects are sewn with each technique and compared with the same picture. The
symmetry number compares each half with the mirrored other half, in the picture and in
the thread. It is only measured. No half is ever copied or forced to match.
"""

import json
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np
from design_modes import case_of
from stitchai_engine import fidelity, imaging
from stitchai_engine.interpret import InterpretConfig, interpret
from stitchai_engine.object_conversion import differences
from stitchai_engine.object_digitizer import LINES, digitize
from stitchai_engine.object_graph import apply_edits
from stitchai_engine.source_audit import scene


def mirror_axis(mask):
    """Column around which the drawing matches its mirror image best."""
    ys, xs = np.nonzero(mask)
    small = imaging.dilate(mask, 2)
    best = (-1.0, 0.0)
    middle = (xs.min() + xs.max()) / 2
    reach = max(4, int(0.03 * mask.shape[1]))
    for twice in range(int(2 * middle) - 2 * reach, int(2 * middle) + 2 * reach + 1):
        other = twice - xs
        ok = (other >= 0) & (other < mask.shape[1])
        score = float(small[ys[ok], other[ok]].sum() / len(xs))
        best = max(best, (score, twice / 2))
    return best[1]


def symmetry(mask, axis, near):
    """Share of the drawing with a counterpart within `near` samples."""
    ys, xs = np.nonzero(mask)
    wide = imaging.dilate(mask, near)
    other = np.round(2 * axis - xs).astype(int)
    ok = (other >= 0) & (other < mask.shape[1])
    return round(float(wide[ys[ok], other[ok]].sum() / len(xs)), 4)


def run(manifest, key):
    case, raw = case_of(manifest, key)
    cfg = InterpretConfig(
        width_mm=case.get("width_mm") or case["config"]["width_mm"],
        crop=tuple(case["crop"]) if case.get("crop") else None,
        exclude=tuple(map(tuple, case.get("exclude", ()))),
    )
    graph = interpret(raw, cfg)
    lines = [o.id for o in graph.active if o.intent.technique in LINES]
    if not lines:
        raise SystemExit("this design has no line drawing")
    out = dict(case=key, lines=len(lines), techniques={})
    for technique in ("running", "double_running", "bean"):
        start = time.perf_counter()
        edits = [
            dict(op="set_technique", object=k, technique=technique)
            for k in lines
            if graph.get(k).intent.technique != technique
        ]
        variant = apply_edits(graph, edits) if edits else graph
        document, travel = digitize(variant)
        measures, found = fidelity.measure(raw, variant, document)
        view = scene(raw, variant, document)
        if "axis" not in out:
            out["axis"] = mirror_axis(view.ink)
            out["symmetry_of_picture"] = symmetry(
                view.ink, out["axis"], 0.3 / view.unit
            )
        spots = Counter(
            tuple(c["point"]) for c in document["commands"] if c["op"] == "STITCH"
        )
        ops = Counter(c["op"] for c in document["commands"])
        out["techniques"][technique] = dict(
            state=document["status"],
            held_by=differences(found),
            stitches=ops["STITCH"],
            cuts=ops["TRIM"],
            longest_move_mm=travel and travel["longest_move_mm"],
            missing_share=measures["missing_share"],
            centerline=measures["centerline"],
            openings=measures["openings"]["in_picture"],
            stitch_mm=measures["stitch_mm"],
            most_penetrations_in_one_point=max(spots.values()),
            symmetry_of_thread=symmetry(view.sewn, out["axis"], 0.3 / view.unit),
            seconds=round(time.perf_counter() - start, 1),
        )
        print(technique, json.dumps(out["techniques"][technique]), flush=True)
    return out


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    result = run(sys.argv[1], sys.argv[2])
    with Path(sys.argv[3]).open("x", encoding="utf-8", newline="\n") as f:
        json.dump(result, f, indent=1)
    print("symmetry of the picture", result["symmetry_of_picture"])
