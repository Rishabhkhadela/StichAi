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
    if doc.get("engine_version") in ("0.8.0", "0.9.0", "0.10.0", "0.11.0", "0.12.0"):
        return constrained(doc, cfg)
    if len(doc["commands"]) > min(20000, cfg.records) or cfg.trim != "reject":
        raise ValueError("quantization search unavailable")
    nodes, *_ = read_inputs(
        doc["plans"], SequencingConfig(**doc["settings"]), doc["constraints"]
    )
    # Closed 0.6 paths carry their chosen first needle through the DP.
    # Up to four possible endpoints by four entry choices per layer.
    states = {((0, 0), ()): 0.0}
    closure = doc.get("engine_version") in (
        "0.6.0",
        "0.7.0",
        "0.8.0",
        "0.9.0",
        "0.10.0",
        "0.11.0",
        "0.12.0",
    )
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


def constrained(doc, cfg, *, diagnostic=False, control_grid=False):
    """Shortest feasible lattice path. Repeated source vertices share one choice.

    Diagnostic mode crosses thread-control records only to assess geometry.
    It cannot return positions to an encoder.
    """
    from collections import Counter

    # A design planned on the machine grid has one choice per point, so the search is
    # a plain walk. Every segment is still checked, and the record limit still holds.
    ready = all(
        abs(v * 10 - round(v * 10)) < 1e-9
        for c in doc["commands"]
        if c["point"] is not None
        for v in c["point"]
    )
    most = cfg.records if ready else min(20000, cfg.records)
    if cfg.trim != "reject" or len(doc["commands"]) > most:
        raise ValueError("grid command budget")
    nodes, *_ = read_inputs(
        doc["plans"], SequencingConfig(**doc["settings"]), doc["constraints"]
    )
    remaining = Counter(
        tuple(c["point"]) for c in doc["commands"] if c["point"] is not None
    )
    # The first non-positioned path can start on the hoop origin.
    states = {((0, 0), ()): 0.0}
    prior = None
    attached = False
    history = []
    edges = 0
    peak = 1
    for c in doc["commands"]:
        op = c["op"]
        if op == "END":
            break
        if op not in ("STITCH", "JUMP"):
            if not (diagnostic or control_grid) or op not in ("TRIM", "COLOR_CHANGE"):
                raise ValueError("unsupported grid transition")
            attached = False
            continue
        node = nodes[c["path"]]
        point = tuple(c["point"])
        remaining[point] -= 1
        layer = {}
        options = list(neighbors(point, cfg))
        for state, cost in states.items():
            last, live = state
            assigned = dict(live)
            for q, error in options:
                edges += 1
                if edges > 250000:
                    raise ValueError("grid edge budget")
                if (
                    q == last
                    or q != assigned.get(point, q)
                    or (point == (0, 0) and q != (0, 0))
                ):
                    continue
                a = tuple(x / 10 for x in last)
                b = tuple(x / 10 for x in q)
                if not permissible(node, prior, attached, c, a, b, cfg):
                    continue
                new = dict(assigned)
                if remaining[point] and len(options) > 1:
                    new[point] = q
                else:
                    new.pop(point, None)
                if len(new) > 8:
                    raise ValueError("grid shared vertex budget")
                key = q, tuple(sorted(new.items()))
                candidate = (cost + error**2, state)
                if key not in layer or candidate < layer[key]:
                    layer[key] = candidate
        if not layer:
            raise ValueError(f"no feasible grid path at command {c['id']}")
        peak = max(peak, len(layer))
        if peak > 64:
            raise ValueError("grid state budget")
        history.append((c["id"], layer))
        states = {k: v[0] for k, v in layer.items()}
        if op == "STITCH":
            attached = True
            if c["tag"] == "original":
                prior = node
    state = min(states, key=lambda k: (states[k], k))
    if diagnostic:
        return dict(edges=edges, peak_states=peak, error_squared_mm2=states[state])
    result = {}
    for idx, layer in reversed(history):
        result[idx] = state[0]
        state = layer[state][1]
    return result


def permissible(n, previous, attached, c, a, b, cfg):
    """All legs, including needle-up thread carried between penetrations."""
    line = LineString((a, b))
    if c["op"] == "JUMP":
        if not attached:
            return True
        return bool(
            previous
            and previous.region == n.region
            and previous.color == n.color
            and previous.travel_guard.covers(line)
            and n.travel_guard.covers(line)
            and (n.holes.is_empty or not line.relate_pattern(n.holes, "T********"))
        )
    if not safe_edge(a, b, n, cfg):
        return False
    if c["tag"] in ("hidden", "connector"):
        if (
            not previous
            or not previous.travel_guard.covers(line)
            or not n.travel_guard.covers(line)
        ):
            return False
        if c["tag"] == "hidden":
            return n.future.covers(line)
        if n.strategy == "tatami" and not n.future.is_empty:
            return n.future.buffer(1e-8).covers(line)
    return True


def audit_decoded(doc, cfg, nodes, decoded, steps):
    """Check actual split records and shared positions, independent of search."""
    from shapely.geometry import MultiLineString, Point
    from shapely import STRtree
    from collections import Counter

    bridges = []
    fills = []
    hits = []
    assigned = {(0.0, 0.0): (0, 0)}
    attached = False
    previous = None
    for c, s in zip(doc["commands"], steps, strict=True):
        if c["op"] in ("TRIM", "COLOR_CHANGE"):
            attached = False
        if c["op"] not in ("STITCH", "JUMP"):
            continue
        p = tuple(c["point"])
        end = s["position_units"]
        if assigned.setdefault(p, end) != end:
            raise ValueError("quantized shared endpoint disagreement")
        n = nodes[c["path"]]
        for i in range(s["first_record"], s["first_record"] + s["record_count"]):
            a, b = [(x / 10, y / 10) for x, y in decoded["points"][i : i + 2]]
            if not permissible(n, previous, attached, c, a, b, cfg):
                raise ValueError("quantized transfer or stitch outside guard")
        if c["op"] == "STITCH":
            if c["tag"] == "connector" and not doc["settings"]["direct"]:
                bridges.append((LineString((a, b)), n))
            else:
                fills.append((a, b))
            hits.append(b)
            attached = True
            if c["tag"] == "original":
                previous = n
    if bridges:
        tree = STRtree([Point(p) for p in hits])
        cells = Counter((math.floor(x * 2), math.floor(y * 2)) for x, y in hits)
        rows = MultiLineString(fills)
        for i, (line, n) in enumerate(bridges):
            x, y = line.coords[-1]
            if (
                cells[math.floor(2 * x), math.floor(2 * y)] > min(n.density_limit, 5)
                or len(tree.query(Point(x, y), predicate="dwithin", distance=0.17)) > 1
                or line.relate_pattern(rows, "1********")
                or any(
                    line.relate_pattern(other, "1********") for other, _ in bridges[:i]
                )
            ):
                raise ValueError("quantized connector crowding or overlap")
