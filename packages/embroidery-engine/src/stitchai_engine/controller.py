"""Opt-in controller import experiments. Never called by the production exporter."""

import hashlib
import math
from dataclasses import replace
from itertools import pairwise

from shapely import union_all
from shapely.geometry import LineString, shape

from .dst import encode
from .dst_reader import decode
from .grid_planning import compile_planned, constrained
from .machine_export import Profile, compile_export
from .stai import verify

PROFILES = {
    "brother-pr1050x-j5": (
        5,
        "Jumpstitch trimming ON, DST jump count 5. Assign spools in chart order.",
    ),
    "melco-summit-j4": (
        4,
        "Convert Jumps to Trim ON, Count to Convert 4. Disable Optimize Ties and reload.",
    ),
    "brother-pr1050x-j8": (
        8,
        "Jumpstitch trimming ON, DST jump count 8. Assign spools in chart order.",
    ),
}
# The Melco SUMMIT manual converts a run that "meets or exceeds" the count. The jumps
# of a long move may therefore follow the marker in the same run. Brother documents
# only an equal number, so a longer run stays forbidden there.
AT_LEAST = {"melco-summit-j4"}
# A cut code needs two of its own jumps. The rest of the count can carry the needle.
CARRY = {
    key: math.inf if key in AT_LEAST else 12.1 * (count - 2)
    for key, (count, _) in PROFILES.items()
}
WARNING = (
    "Experimental digital check only. Confirm count support, no filtered jumps, "
    "movement after each cut, color order, tie settings and hoop clearance "
    "in the target controller. Stop on any mismatch. Physical behavior unverified."
)


def interpret(rows, count, *, at_least=False):
    """Parse all maximal runs from raw decoded records, without using source markers.

    With `at_least`, a run of `count` or more jumps is one cut at its first record.
    """
    cuts = []
    colors = []
    runs = []
    i = 0
    while i < len(rows):
        if rows[i][0] == "COLOR_CHANGE":
            colors.append(i)
        if rows[i][0] != "JUMP":
            i += 1
            continue
        start = i
        while i < len(rows) and rows[i][0] == "JUMP":
            i += 1
        size = i - start
        if size > count and not at_least:
            raise ValueError("ambiguous long jump run")
        if size >= count:
            cuts.append(start)
        runs.append((start, size))
    return cuts, colors, runs


def pattern(n):
    # Each prefix returns to the exact cut site. Travel records complete
    # the controller run. Never add a needle penetration or zero displacement.
    if n == 2:
        return [(1, 0), (-1, 0)]
    if n == 3:
        return [(1, 0), (-1, 1), (0, -1)]
    if n == 4:
        return [(1, 0), (0, 1), (-1, 0), (0, -1)]
    if n == 5:
        return [(1, 0), (0, 1), (-1, 0), (-1, -1), (1, 0)]
    if 6 <= n <= 8:
        # Two closed loops, one after the other.
        return pattern(4) + pattern(n - 4)
    raise ValueError("insufficient marker capacity before long travel")


def audit(data, doc, steps, profile, limits):
    count, _ = PROFILES[profile]
    decoded = decode(data, limits.records)
    rows, pts = decoded["rows"], decoded["points"]
    cuts, colors, runs = interpret(rows, count, at_least=profile in AT_LEAST)
    expected = []
    changes = []
    strips = {p["region"]: [] for p in doc["plans"]}
    cursor = 0
    for c, s in zip(doc["commands"], steps, strict=True):
        op = c["op"]
        end = cursor + s["record_count"]
        if (
            s["command"] != c["id"]
            or cursor != s["first_record"]
            or end > len(rows)
            or end <= cursor
            or pts[end] != tuple(s["position_units"])
        ):
            raise ValueError("controller record mapping")
        if op == "TRIM":
            expected.append(cursor)
            if pts[cursor] != pts[end]:
                raise ValueError("cut displaced")
        elif op == "COLOR_CHANGE":
            changes.append(cursor)
            if not c["id"] or doc["commands"][c["id"] - 1]["op"] != "TRIM":
                raise ValueError("untrimmed color change")
        if op not in ("JUMP", "TRIM") and end - cursor != 1:
            raise ValueError("unexpected control or penetration")
        for i in range(cursor, end):
            code, dx, dy = rows[i]
            if code != ("JUMP" if op == "TRIM" else op):
                raise ValueError("changed operation")
            if code == "JUMP" and not 0 < max(abs(dx), abs(dy)) <= limits.jump_limit:
                raise ValueError("invalid controller jump")
            x, y = pts[i + 1]
            if (
                abs(x / 10 + limits.origin_x) > limits.width / 2 - limits.margin + 1e-9
                or abs(y / 10 + limits.origin_y)
                > limits.height / 2 - limits.margin + 1e-9
            ):
                raise ValueError("controller jump outside hoop")
            if op == "STITCH" and c["tag"] == "original" and c["layer"] >= 0:
                strips[c["region"]].append(
                    LineString([(u / 10, v / 10) for u, v in pts[i : i + 2]])
                )
        cursor = end
    if cursor != len(rows) or cuts != expected or changes != colors:
        raise ValueError("missing or unintended controller cut or color change")
    ratios = {}
    for plan in doc["plans"]:
        if plan["strategy"] == "running":
            continue
        g = shape(plan["original"])
        strokes = strips[plan["region"]]
        footprint = union_all([line.buffer(0.2, cap_style="flat") for line in strokes])
        ratio = g.intersection(footprint).area / g.area
        if ratio < 0.95:
            raise ValueError(
                f"decoded coverage below target {plan['region']} {ratio:.6f}"
            )
        ratios[plan["region"]] = ratio
    return decoded, dict(
        cut_starts=cuts, color_records=colors, jump_runs=runs, coverage=ratios
    )


def _travel_first(commands, steps, count):
    """Order of records in which long travel comes before the color change.

    Only for a controller that reads a run of `count` or more jumps as one trim. After
    a color change, such a run would ask for a second trim. In front of it, the marker
    and the travel are the same single run: cut, move, then change the thread. Cuts,
    colors, their order and every needle point stay the same.
    """
    order = list(range(len(commands)))
    for i in range(1, len(commands) - 1):
        if (
            commands[i]["op"] == "COLOR_CHANGE"
            and commands[i - 1]["op"] == "TRIM"
            and commands[i + 1]["op"] == "JUMP"
            and steps[i + 1]["record_count"] >= count
            and commands[i + 2]["op"] == "STITCH"
        ):
            order[i], order[i + 1] = i + 1, i
    return order


def compile_controller(doc, profile, limits=Profile()):
    if profile not in PROFILES or limits.trim != "reject":
        raise ValueError("explicit experimental controller required")
    count, settings = PROFILES[profile]
    verify(doc)
    if (
        doc["status"] != "supported"
        or doc["excluded"]
        or not doc["commands"]
        or doc["engine_version"] not in ("0.8.0", "0.9.0", "0.10.0", "0.11.0", "0.12.0")
        or any(
            p["strategies"] != ["NONE"] or p["profile"]["left"] or p["profile"]["right"]
            for p in doc["plans"]
        )
    ):
        raise ValueError("requires complete uncompensated top-only design")
    if any(c["op"] == "TRIM" for c in doc["commands"]):
        positions = constrained(doc, limits, control_grid=True)
        _, reference, steps, chart, _ = compile_export(
            doc, replace(limits, trim="three-jump"), positions=positions
        )
    else:
        # No special controls. Retain already valid rounding before trying
        # a lattice search. The decoded run audit still checks for false cuts.
        _, reference, steps, chart, _ = compile_planned(doc, limits)
    rows = []
    adjusted = []
    moved = 0
    if profile in AT_LEAST:
        order = _travel_first(doc["commands"], steps, count)
        moved = sum(a > b for a, b in pairwise(order))
        if moved:
            doc = dict(doc, commands=[doc["commands"][i] for i in order])
            steps = [steps[i] for i in order]
            for i, s in enumerate(steps):
                if order[i] < i:
                    # The thread changes where the travel ended.
                    steps[i] = dict(s, position_units=steps[i - 1]["position_units"])
    for i, (c, s) in enumerate(zip(doc["commands"], steps, strict=True)):
        start = s["first_record"]
        fragment = reference["rows"][start : start + s["record_count"]]
        if c["op"] == "TRIM":
            following = (
                steps[i + 1]["record_count"]
                if doc["commands"][i + 1]["op"] == "JUMP"
                else 0
            )
            size = count - following
            if profile in AT_LEAST:
                # The needle must return to the cut site before it travels.
                size = max(2, size)
            fragment = [("JUMP", x, y) for x, y in pattern(size)]
        adjusted.append(dict(s, first_record=len(rows), record_count=len(fragment)))
        rows.extend(fragment)
    if len(rows) > limits.records:
        raise ValueError("controller record budget")
    data = encode(doc["name"], rows)
    decoded, analysis = audit(data, doc, adjusted, profile, limits)
    if decoded["rows"] != rows:
        raise ValueError("controller binary mismatch")
    from .grid_planning import audit_decoded
    from .sequencing import SequencingConfig, read_inputs

    nodes, *_ = read_inputs(
        doc["plans"], SequencingConfig(**doc["settings"]), doc["constraints"]
    )
    audit_decoded(doc, limits, nodes, decoded, adjusted)
    return (
        data,
        decoded,
        adjusted,
        chart,
        dict(
            analysis,
            profile=profile,
            settings=settings,
            travel_before_color_change=moved,
            experimental=True,
            production_eligible=False,
            warning=WARNING,
            sha256=hashlib.sha256(data).hexdigest(),
            records=len(rows),
            jump_mm=sum(math.hypot(x, y) / 10 for op, x, y in rows if op == "JUMP"),
        ),
    )


def replan(doc):
    """Separate opt-in alternate native plan. Do not edit the input document."""
    from .layered import Settings, plan
    from .machine_export import grid
    from .object_planner import build

    verify(doc)
    if (
        doc["status"] != "supported"
        or doc["excluded"]
        or doc["constraints"]
        or doc["settings"]["trim_before"]
        or doc["settings"]["reinforce"]
        or doc["settings"]["trim_policy"] != "conservative"
        or len(doc["threads"]) < 2
        or len(doc["plans"]) > 8
        or len(doc["commands"]) > 3000
    ):
        raise ValueError("ineligible for automatic grid replanning")
    plans = doc["plans"].copy()
    shapes = [shape(p["original"]) for p in plans]
    changes = []
    for i, (g, p) in enumerate(zip(shapes, plans, strict=True)):
        cfg = Settings(**p["profile"])
        if (
            p["strategies"] != ["NONE"]
            or cfg.left
            or cfg.right
            or len(p["layers"]) != 1
            or any(path.get("locked") for path in p["layers"][0]["paths"])
        ):
            raise ValueError("locked or configured layers")
        if g.geom_type != "Polygon" or p["strategy"] == "running":
            continue
        method = (
            "neck"
            if p["strategy"] == "mixed" and p["coverage"]["top"].get("tip_covered")
            else "variable"
        )
        if method == "variable" and g.area > 40:
            continue
        legs = []
        for path in p["layers"][0]["paths"]:
            points = [
                (grid(v["x_mm"]) / 10, grid(v["y_mm"]) / 10)
                for v in path["needle_positions"]
            ]
            legs.extend(LineString(pair) for pair in pairwise(points))
        prior = (
            g.intersection(
                union_all([s.buffer(0.2, cap_style="flat") for s in legs])
            ).area
            / g.area
        )
        if prior >= 0.95 and all(
            g.covers(s) and cfg.minimum - 1e-8 <= s.length <= cfg.maximum + 1e-8
            for s in legs
        ):
            continue
        choices = []
        for angle in (0, 90):
            q = plan(
                g,
                "tatami",
                cfg=replace(cfg, top_angle=angle),
                region=p["region"],
                color=p["color"],
                neighbors=shapes[:i] + shapes[i + 1 :],
                underlays=["NONE"],
                grid_rows=method,
            )
            if q["status"] == "supported" and not q["issues"]:
                choices.append(q)
        if choices:
            q = max(choices, key=lambda r: r["coverage"]["top"]["area_ratio"])
            plans[i] = q
            changes.append(
                dict(
                    region=p["region"],
                    previous=p["strategy"],
                    previous_nearest_ratio=prior,
                    replacement=q["coverage"]["top"],
                )
            )
    if not changes:
        raise ValueError("no eligible row replacement")
    result = build(dict(doc, settings=dict(doc["settings"], search="contour-6")), plans)

    def threads(d):
        return [d["commands"][0]["color"]] + [
            c["color"] for c in d["commands"] if c["op"] == "COLOR_CHANGE"
        ]

    if (
        result["status"] != "supported"
        or result["excluded"]
        or threads(result) != threads(doc)
        or result["validation"]["command_counts"]["TRIM"]
        > doc["validation"]["command_counts"]["TRIM"]
    ):
        raise ValueError("replan changed thread order, increased cuts or failed replay")
    return result, changes


def prepare(doc, profile, limits=Profile(), *, allow_replan=False):
    """A marker or compatibility failure never causes a change of geometry."""
    if profile not in PROFILES:
        raise ValueError("unknown controller")
    changes = []
    try:
        compiled = compile_controller(doc, profile, limits)
    except ValueError as exc:
        if not allow_replan or not str(exc).startswith(
            ("no feasible grid path", "decoded coverage below target")
        ):
            raise
        doc, changes = replan(doc)
        compiled = compile_controller(doc, profile, limits)
    return doc, changes, compiled
