"""Fabric preparation on object graphs. A digital study only, never a machine file.

python scripts/object_fabric_study.py OUTPUT [CASE ...]

Same 14 designs, four materials and two arms as docs/ADAPTIVE_RECOVERY.md. A trial
passes only when the whole design stays supported, every original shape is still 95%
covered, no two shapes overlap without a layer order, every opening survives and every
filled object has a foundation. A design of lines alone has nothing to prepare. It is
listed as not applicable and does not count as a success.
"""

import json
import sys
import time
from collections import Counter
from itertools import combinations
from pathlib import Path

from shapely.geometry import Polygon
from stitchai_engine import linework
from stitchai_engine.fabric import FABRICS, prepare
from stitchai_engine.interpret import InterpretConfig, interpret
from stitchai_engine.object_digitizer import LINES, digitize

MANIFEST = Path("datasets/dst1321/development.json")
CASES = (
    "blossom bracket capital counter disc fish leaf monogram panel peak rib ribbon "
    "rule toran"
).split()


def needles(plan):
    return [
        (p["x_mm"], p["y_mm"])
        for p in plan["layers"][0]["paths"][0]["needle_positions"]
    ]


def trial(graph, name, widen):
    filled = [o for o in graph.active if o.polygon is not None]
    row = dict(reasons=[])
    if all(o.intent.technique in LINES for o in graph.active):
        return dict(row, status="not applicable", reasons=["lines keep thread width"])
    ready = prepare(graph, name, widen=widen)
    document, travel = digitize(ready)
    reasons = row["reasons"]
    if document["status"] != "supported":
        reasons.append("not supported: " + "; ".join(document["reasons"])[:200])
    plans = {p["object"]["id"]: p for p in document["plans"]}
    lowest, open_share, gained = 1.0, 1.0, []
    after = {o.id: o for o in ready.active}
    for o in filled:
        p = plans[o.id]
        if not p["layers"]:
            reasons.append(f"{o.id} has no stitches")
            continue
        thread = linework.imprint(needles(p))
        lowest = min(lowest, thread.intersection(o.polygon).area / o.polygon.area)
        if p["strategy"] != "running":
            if not p["object"]["report"].get("fabric_foundation"):
                reasons.append(f"{o.id} has no foundation")
        for ring in o.polygon.interiors:
            hole = Polygon(ring)
            share = hole.difference(after[o.id].polygon).area / hole.area
            open_share = min(open_share, share)
        if widen:
            gained.append(ready.metrics["fabric"]["widened"][o.id]["share"])
    if lowest < 0.95 - 1e-8:
        reasons.append(f"original shape covered {lowest:.1%}")
    if open_share < 0.6 - 1e-6:
        reasons.append("an opening closed")
    if widen and min(gained) <= 0.02:
        reasons.append("no free cloth to widen into")
    ordered = {frozenset((r.a, r.b)) for r in ready.relations if r.kind == "above"}
    before = {o.id: o.polygon for o in filled}
    overlap = sum(
        after[a].polygon.intersection(after[b].polygon).area
        - before[a].intersection(before[b]).area
        for a, b in combinations(before, 2)
        if frozenset((a, b)) not in ordered
    )
    if overlap > 1e-6:
        reasons.append(f"new overlap {overlap:.4f} mm2")
    counts = [c["op"] for c in document["commands"]]
    return dict(
        row,
        status="blocked" if reasons else "passed",
        lowest_original_coverage=round(lowest, 4),
        lowest_opening_share=round(open_share, 4),
        lowest_widened_share=min(gained, default=None),
        proposed_orders=len(ready.relations) - len(graph.relations),
        stitches=counts.count("STITCH"),
        cuts=counts.count("TRIM"),
        longest_move_mm=travel and travel["longest_move_mm"],
        foundations=sorted(
            {
                str(p["object"].get("report", {}).get("fabric_foundation"))
                for p in document["plans"]
            }
        ),
        native_sha256=document["sha256"],
    )


def main(out, chosen):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    cases = {c["id"]: c for c in json.loads(MANIFEST.read_text(encoding="utf-8"))}
    for key in chosen or CASES:
        case, rows = cases[key], []
        raw = Path(case["file"]).read_bytes()
        graph = interpret(
            raw, InterpretConfig(width_mm=case["config"]["width_mm"]), name=key
        )
        for name in FABRICS:
            for widen in (False, True):
                start = time.perf_counter()
                row = trial(graph, name, widen)
                row.update(
                    design=key,
                    fabric=name,
                    arm="combined" if widen else "foundation",
                    seconds=round(time.perf_counter() - start, 2),
                )
                rows.append(row)
                print(key, name, row["arm"], row["status"], row["reasons"][:2])
        (out / f"{key}.json").write_text(
            json.dumps(rows, indent=1), encoding="utf-8", newline="\n"
        )
    rows = [r for f in sorted(out.glob("*.json")) for r in json.loads(f.read_text())]
    summary = {}
    for arm in ("foundation", "combined"):
        for name in FABRICS:
            part = [r for r in rows if r["arm"] == arm and r["fabric"] == name]
            count = Counter(r["status"] for r in part)
            summary.setdefault(arm, {})[name] = dict(
                passed=count["passed"],
                failed=count["blocked"],
                not_applicable=count["not applicable"],
                trials=len(part),
            )
            print(arm, name, summary[arm][name])
    folder = out / "summary"
    folder.mkdir(exist_ok=True)
    (folder / "summary.json").write_text(
        json.dumps(summary, indent=1), encoding="utf-8", newline="\n"
    )


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
