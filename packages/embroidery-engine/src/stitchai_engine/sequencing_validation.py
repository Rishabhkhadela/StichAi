"""Replay absolute commands independently of candidate routing and command emission."""

from collections import Counter, defaultdict
from itertools import groupby
import math
from shapely.geometry import LineString


def replay(nodes, edges, commands, order, cfg, groups=()):
    try:
        return _replay(nodes, edges, commands, order, cfg, groups)
    except (TypeError, ValueError, IndexError, KeyError, OverflowError) as exc:
        return dict(errors=[f"malformed stream: {exc}"], objective=None)


def _replay(nodes, edges, commands, order, cfg, groups):
    errors = []
    originals = defaultdict(list)
    ids = [k for k, r in order]
    rank = {k: i for i, k in enumerate(ids)}
    if len(ids) != len(nodes) or set(ids) != set(nodes):
        return dict(errors=["missing or duplicate path"], objective=None)
    if any(rank[a] >= rank[b] for a, b in edges):
        errors.append("dependency violation")
    if len(commands) > cfg.max_commands:
        return dict(errors=["command limit"], objective=None)
    layers = {}
    for k in ids:
        n = nodes[k]
        if n.layer < layers.get(n.region, 0):
            errors.append("local layer precedence")
        layers[n.region] = n.layer
    for group in groups:
        if any(rank[b] != rank[a] + 1 for a, b in zip(group, group[1:])):
            errors.append("locked group order")
    expected = {}
    for k, r in order:
        n = nodes[k]
        if isinstance(r, str):
            try:
                index = int(r.removeprefix("entry:"))
                if not n.rotatable or not 0 < index < len(n.points) - 1:
                    raise ValueError()
                expected[k] = n.points[index:-1] + n.points[: index + 1]
            except ValueError:
                return dict(errors=["invalid closed entry"], objective=None)
            continue
        if not isinstance(r, bool):
            errors.append("invalid orientation")
        if r and not n.reversible:
            errors.append("illegal reversal")
        expected[k] = n.points[::-1] if r else n.points
    # Parse path boundaries independently. Nonmovement commands or additional
    # stitched movements may only occur at their documented boundary.
    cursor = 0

    def take(op, tag, k):
        nonlocal cursor
        if cursor < len(commands) and (
            commands[cursor]["op"],
            commands[cursor]["tag"],
            commands[cursor]["path"],
        ) == (op, tag, k):
            cursor += 1
            return True
        return False

    def reinforcement(tag, k, anchor):
        if take("STITCH", tag, k):
            if (
                not take("STITCH", tag, k)
                or tuple(commands[cursor - 1]["point"] or ()) != anchor
            ):
                errors.append("incomplete reinforcement")
            return True
        return False

    last = None
    for k in ids:
        node = nodes[k]
        start = expected[k][0]
        end = expected[last][-1] if last else (0.0, 0.0)
        trimmed = False
        different = bool(last and nodes[last].color != node.color)
        if last:
            tied = reinforcement("tie_off", last, end)
            trimmed = take("TRIM", "transition", last)
            if k in cfg.trim_before and not trimmed:
                errors.append("explicit trim omitted")
            if tied and not trimmed:
                errors.append("unexpected tie-off")
            if different != take("COLOR_CHANGE", "transition", k) or (
                different and not trimmed
            ):
                errors.append("invalid thread selection")
        if end != start:
            jumped = take("JUMP", "jump", k)
            hidden = not jumped and take("STITCH", "hidden", k)
            if (
                hidden
                and cfg.routed
                and tuple(commands[cursor - 1]["point"] or ()) != start
            ):
                if (
                    not take("STITCH", "hidden", k)
                    or tuple(commands[cursor - 1]["point"] or ()) != start
                ):
                    errors.append("unfinished hidden route")
            if (
                not jumped
                and not hidden
                and cfg.search
                in ("contour-3", "contour-4", "contour-5", "contour-6", "contour-7")
                and not cfg.direct
            ):
                if (
                    not last
                    or trimmed
                    or node.strategy != "tatami"
                    or nodes[last].strategy != "tatami"
                    or not cfg.routed
                    or node.role != "TOP_STITCH"
                ):
                    errors.append("invalid bridge source")
                for _ in range(4):
                    if not take("STITCH", "connector", k):
                        errors.append("incomplete bridge")
                        break
                    if tuple(commands[cursor - 1]["point"] or ()) == start:
                        break
                else:
                    errors.append("unfinished bridge")
            elif not jumped and not hidden and not take("STITCH", "connector", k):
                errors.append("missing path positioning")
            if jumped and last and not trimmed:
                guard = LineString((end, start))
                exposed = (
                    nodes[last].region != node.region
                    or not node.travel_guard.covers(guard)
                    or not nodes[last].travel_guard.covers(guard)
                )
                if (
                    cfg.trim_policy == "conservative"
                    and exposed
                    or cfg.trim_policy != "explicit-only"
                    and math.dist(end, start) > cfg.threshold
                ):
                    errors.append("required trim omitted")
        if not last or trimmed:
            reinforcement("tie_in", k, start)
        for _ in expected[k][1:]:
            if not take("STITCH", "original", k):
                errors.append("missing or reordered original movement")
                break
        last = k
    reinforcement("tie_off", last, expected[last][-1])
    if cfg.stop and not take("STOP", "requested", last):
        errors.append("missing requested stop")
    if not take("END", "terminal", last) or cursor != len(commands):
        errors.append("invalid terminal sequence")
    pos = (0.0, 0.0)
    color = nodes[ids[0]].color
    attached = False
    counts = Counter()
    tags = Counter()
    lengths = Counter()
    executed = defaultdict(list)
    path_runs = []
    penetrations = []
    original_hits = []
    longest = 0.0
    end = False
    exposures = []
    attached_jumps = []
    previous = None
    for i, c in enumerate(commands):
        op, k, tag = c["op"], c["path"], c["tag"]
        if end or i != c["id"] or k not in nodes:
            errors.append("command after END or invalid identifier")
            break
        n = nodes[k]
        if (c["region"], c["layer"], c["color"]) != (n.region, n.layer, n.color):
            errors.append("command provenance")
        counts[op] += 1
        if op not in ("COLOR_CHANGE",) and color != n.color:
            errors.append("incorrect active thread")
        if op in ("JUMP", "STITCH"):
            b = tuple(c["point"] or ())
            if len(b) != 2 or not all(math.isfinite(v) for v in b):
                errors.append("invalid movement coordinates")
                break
            d = math.dist(pos, b)
            # Group only executed originals by the exact guard object. All
            # jump, reinforcement and connector policy is checked individually.
            original = op == "STITCH" and tag == "original"
            if original:
                originals[id(n.guard)].append((pos, b))
            else:
                line = LineString((pos, b))
            if not d:
                errors.append("zero movement")
            lengths[tag] += d
            tags[tag] += 1
            if op == "JUMP":
                if tag != "jump" or b != expected[k][0]:
                    errors.append("incorrect positioning jump")
                longest = max(longest, d)
                if attached:
                    attached_jumps.append(d)
                if (
                    attached
                    and previous
                    and (previous.region != n.region or not n.guard.covers(line))
                ):
                    exposures.append(dict(path=k, length_mm=d))
            else:
                if not (
                    n.minimum - 1e-8 <= d <= n.maximum + 1e-8
                    and (original or n.guard.covers(line))
                ):
                    errors.append("stitch geometry")
                penetrations.append(b)
                if tag == "original":
                    executed[k].append((pos, b))
                    original_hits.append(b)
                    path_runs.append(k)
                    previous = n
                elif tag in ("hidden", "connector"):
                    if (
                        not previous
                        or not attached
                        or previous.region != n.region
                        or previous.layer != n.layer
                        or previous.color != n.color
                        or not previous.travel_guard.covers(line)
                        or not n.travel_guard.covers(line)
                        or (
                            b != expected[k][0]
                            and not (
                                tag == "connector"
                                and cfg.search
                                in (
                                    "contour-3",
                                    "contour-4",
                                    "contour-5",
                                    "contour-6",
                                    "contour-7",
                                )
                                and not cfg.direct
                            )
                            and not (
                                tag == "hidden"
                                and cfg.routed
                                and i + 1 < len(commands)
                                and commands[i + 1]["path"] == k
                                and commands[i + 1]["tag"] == "hidden"
                                and tuple(commands[i + 1]["point"] or ())
                                == expected[k][0]
                            )
                        )
                    ):
                        errors.append("unsafe stitched transition")
                    if tag == "hidden" and (
                        not cfg.hidden
                        or n.role != "UNDERLAY"
                        or not n.future.covers(line)
                    ):
                        errors.append("invalid hidden travel")
                    if tag == "connector" and not cfg.direct:
                        if (
                            cfg.search
                            not in (
                                "contour-3",
                                "contour-4",
                                "contour-5",
                                "contour-6",
                                "contour-7",
                            )
                            or not n.future.buffer(1e-8).covers(line)
                            or (
                                not n.holes.is_empty
                                and line.relate_pattern(n.holes, "T********")
                            )
                        ):
                            errors.append("disabled or uncovered connector")
                elif tag in ("tie_in", "tie_off"):
                    if not cfg.reinforce:
                        errors.append("disabled reinforcement")
                    pts = expected[k]
                    a, z = pts[:2] if tag == "tie_in" else pts[::-1][:2]
                    if not LineString((a, z)).buffer(1e-8).covers(line):
                        errors.append("reinforcement outside anchor segment")
                else:
                    errors.append("unknown stitch tag")
                attached = True
            pos = b
        else:
            if c["point"] is not None:
                errors.append("nonmovement command coordinates")
            if op == "TRIM":
                if not attached:
                    errors.append("trim on detached thread")
                attached = False
            elif op == "COLOR_CHANGE":
                if attached or color == n.color:
                    errors.append("invalid color change")
                color = n.color
            elif op == "END":
                end = True
            elif op != "STOP" or not cfg.stop:
                errors.append("unexpected command")
    import shapely

    for guard_id, guard in {id(n.guard): n.guard for n in nodes.values()}.items():
        segments = originals[guard_id]
        if segments:
            valid = shapely.covers(guard, shapely.linestrings(segments))
            errors.extend(["stitch geometry"] * int((~valid).sum()))
    if not end or counts["END"] != 1:
        errors.append("missing terminal END")
    if [k for k, _ in groupby(path_runs)] != ids:
        errors.append("path execution order")
    for k, pts in expected.items():
        if executed[k] != list(zip(pts, pts[1:])):
            errors.append(f"original path changed: {k}")

    def density(points):
        cells = Counter((math.floor(x / 0.5), math.floor(y / 0.5)) for x, y in points)
        micro = {}
        near = 0
        for x, y in points:
            a, b = math.floor(x / 0.05), math.floor(y / 0.05)
            if any(
                0 < math.dist((x, y), micro[k]) <= 0.05
                for k in ((a + i, b + j) for i in (-1, 0, 1) for j in (-1, 0, 1))
                if k in micro
            ):
                near += 1
            micro.setdefault((a, b), (x, y))
        return dict(
            near_duplicate_lower_bound=near,
            peak_per_half_mm_cell=max(cells.values(), default=0),
            duplicate_landings=len(points) - len(set(points)),
        )

    added = lengths["connector"] + lengths["hidden"]
    reinforce = tags["tie_in"] + tags["tie_off"]
    objective = (
        lengths["jump"] * cfg.travel_weight
        + added * cfg.stitched_weight
        + reinforce * cfg.reinforcement_weight
        + counts["COLOR_CHANGE"] * cfg.color_weight
        + counts["TRIM"] * cfg.trim_weight
    )
    underlay = sum(len(v) for k, v in executed.items() if nodes[k].role == "UNDERLAY")
    ends = defaultdict(set)
    quantize = lambda p: (math.floor(p[0] / 0.5), math.floor(p[1] / 0.5))
    for n in nodes.values():
        ends[n.strategy].update((quantize(n.points[0]), quantize(n.points[-1])))
    hits = Counter(map(quantize, penetrations))
    source_density = density(original_hits)
    endpoint_peaks = {
        s: max((hits[cell] for cell in cells), default=0) for s, cells in ends.items()
    }
    return dict(
        errors=sorted(set(errors)),
        objective=objective,
        endpoint_cell_peaks=endpoint_peaks,
        command_counts={
            op: counts[op]
            for op in ("STITCH", "JUMP", "TRIM", "COLOR_CHANGE", "STOP", "END")
        },
        total_commands=len(commands),
        executed_paths=len(executed),
        original_movements=tags["original"],
        top_movements=tags["original"] - underlay,
        underlay_movements=underlay,
        original_length_mm=lengths["original"],
        jump_mm=lengths["jump"],
        longest_jump_mm=longest,
        travel_stitches=tags["connector"] + tags["hidden"],
        stitched_travel_mm=added,
        reinforcement_stitches=reinforce,
        transition_distance_mm=lengths["jump"] + added,
        original_density=source_density,
        combined_density=dict(source_density)
        if original_hits == penetrations
        else density(penetrations),
        exposed_spans=exposures,
        untrimmed_jump_count=len(attached_jumps),
        untrimmed_jump_mm=sum(attached_jumps),
    )
