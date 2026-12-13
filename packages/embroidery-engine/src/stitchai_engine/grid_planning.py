"""Strict-grid path search. Every branch is checked again by normalize and decode."""

import math
from dataclasses import asdict
from itertools import product

from shapely.geometry import LineString

from .sequencing import SequencingConfig, read_inputs


def capability(profile):
    return dict(
        version="generic-dst-1",
        machine_id="generic",
        verification="digitally checked per file",
        physical="unverified",
        evidence=["DST_FORMAT_SPECIFICATION.md", "independent record comparison"],
        resolution_mm=0.1,
        max_axis_units=121,
        controls=["JUMP", "COLOR_CHANGE", "END"],
        color_change="stationary",
        experimental=profile.trim != "reject",
        limits=asdict(profile),
    )


def neighbors(p, cfg):
    if not all(map(math.isfinite, p)):
        raise ValueError("nonfinite coordinate")
    for q in product(*[sorted({math.floor(x * 10), math.ceil(x * 10)}) for x in p]):
        x, y = q[0] / 10, q[1] / 10
        e = math.dist(p, (x, y))
        if (
            e <= cfg.tolerance + 1e-12
            and abs(x + cfg.origin_x) <= cfg.width / 2 - cfg.margin + 1e-9
            and abs(y + cfg.origin_y) <= cfg.height / 2 - cfg.margin + 1e-9
        ):
            yield q, e


def safe_edge(a, b, n, cfg):
    line = LineString((a, b))
    return (
        max(n.minimum, cfg.minimum) - 1e-8
        <= line.length
        <= min(n.maximum, cfg.maximum) + 1e-8
        and max(abs(a[0] - b[0]), abs(a[1] - b[1])) <= 12.1 + 1e-9
        and n.guard.covers(line)
        and (n.holes.is_empty or not line.relate_pattern(n.holes, "T********"))
    )


def search(doc, cfg):
    if len(doc["commands"]) > min(20000, cfg.records) or cfg.trim != "reject":
        raise ValueError("quantization search unavailable")
    nodes, *_ = read_inputs(
        doc["plans"], SequencingConfig(**doc["settings"]), doc["constraints"]
    )
    # Closed 0.6 paths carry their chosen first needle through the DP.
    # Up to four possible endpoints by four entry choices per layer.
    states = {((0, 0), ()): 0.0}
    closure = doc.get("engine_version") in ("0.6.0", "0.7.0")
    remaining = {
        k: len(v.points) - 1
        for k, v in nodes.items()
        if closure and v.points[0] == v.points[-1]
    }
    history = []
    previous = None
    for c in doc["commands"]:
        if c["op"] == "END":
            break
        if c["op"] not in ("STITCH", "JUMP"):
            raise ValueError("unsupported grid transition")
        n = nodes[c["path"]]
        cycle = c["tag"] == "original" and c["path"] in remaining
        if cycle:
            remaining[c["path"]] -= 1
        best = {}
        for q, e in neighbors(c["point"], cfg):
            for state, cost in states.items():
                last, anchor = state
                if cycle:
                    anchor = anchor or last
                    if remaining[c["path"]] == 0:
                        if q != anchor:
                            continue
                        anchor = ()
                if last == q:
                    continue
                a = tuple(v / 10 for v in last)
                b = tuple(v / 10 for v in q)
                if c["op"] == "STITCH":
                    if not safe_edge(a, b, n, cfg):
                        continue
                    if c["tag"] in ("hidden", "connector"):
                        line = LineString((a, b))
                        if (
                            not previous
                            or not previous.travel_guard.covers(line)
                            or not n.travel_guard.covers(line)
                            or (c["tag"] == "hidden" and not n.future.covers(line))
                        ):
                            continue
                item = (cost + e * e, state)
                endpoint = (q, anchor)
                if endpoint not in best or item < best[endpoint]:
                    best[endpoint] = item
        if not best:
            raise ValueError("no feasible strict grid candidate")
        history.append((c["id"], best))
        states = {q: v[0] for q, v in best.items()}
        if c["tag"] == "original":
            previous = n
    q = min(states, key=lambda q: (states[q], q))
    chosen = {}
    for index, layer in reversed(history):
        chosen[index] = q[0]
        q = layer[q][1]
    return chosen


def compile_planned(doc, cfg):
    from .machine_export import compile_export

    try:
        return compile_export(doc, cfg)
    except ValueError as original:
        if "quantized" not in str(original):
            raise
        try:
            chosen = search(doc, cfg)
            return compile_export(doc, cfg, positions=chosen)
        except ValueError:
            raise original from None
