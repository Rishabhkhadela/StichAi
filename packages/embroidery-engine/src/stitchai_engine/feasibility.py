"""Diagnostic only. No encoding, state mutation, or trim omission."""

from math import dist

from shapely.geometry import LineString

from .grid_planning import constrained
from .sequencing import SequencingConfig, hidden_bend, read_inputs, transition


def certificates(doc):
    cfg = SequencingConfig(**doc["settings"])
    nodes, _, _, _ = read_inputs(doc["plans"], cfg, doc["constraints"])
    stream = doc["commands"]
    rows = []
    for i, c in enumerate(stream):
        if c["op"] != "TRIM":
            continue
        left = nodes[c["path"]]
        j = i + 1
        if stream[j]["op"] == "COLOR_CHANGE":
            j += 1
        nxt = stream[j]
        right = nodes[nxt["path"]]
        a = tuple(stream[i - 1]["point"])
        b = tuple(nxt["point"]) if nxt["op"] == "JUMP" else a
        local = left.region == right.region and left.layer == right.layer
        t = transition(left, right, a, b, cfg)
        future = bool(a != b and right.future.covers(LineString((a, b))))
        why = []
        if t["color_change"]:
            why.append("thread change")
        if t["changes_region"]:
            why.append("separate source regions")
        if left.layer != right.layer:
            why.append("layer precedence")
        if right.id in cfg.trim_before:
            why.append("explicit trim")
        if t["potential_exposure"]:
            why.append("outside travel guard")
        if dist(a, b) > cfg.threshold:
            why.append("jump distance")
        bend = (
            hidden_bend(left, right, a, b)
            if local and cfg.routed and cfg.hidden
            else None
        )
        rows.append(
            dict(
                command=i,
                previous=left.id,
                next=right.id,
                regions=[left.region, right.region],
                thread=[left.color, right.color],
                state="attached to detached",
                layers=[left.layer, right.layer],
                roles=[left.role, right.role],
                start=a,
                end=b,
                distance_mm=dist(a, b),
                future_footprint_covers_chord=future,
                exposed=t["potential_exposure"],
                reasons=why,
                alternatives=dict(
                    direct="blocked by " + ", ".join(why)
                    if why
                    else "retained by replay",
                    hidden="no eligible covered underlay bend"
                    if not bend
                    else "geometry candidate only, density and replay still required",
                    visible="retained after bounded ordering and bridge selection"
                    if local and left.strategy == right.strategy == "tatami"
                    else "not a local tatami transfer",
                ),
            )
        )
    return rows


def inspect_plan(doc, profile):
    cmds = doc["commands"]
    colors = sum(c["op"] == "COLOR_CHANGE" for c in cmds)
    cuts = certificates(doc) if cmds else []
    if doc["status"] != "supported" or not cmds:
        return dict(
            grid=None,
            hoop=None,
            cuts=None,
            color_changes=None,
            blockers=[doc["status"]],
        ), cuts
    issues = []
    if cuts:
        issues.append("required cuts")
    if colors:
        issues.append("color changes")
    if any(c["op"] == "STOP" for c in cmds):
        issues.append("STOP")
    hoop = all(
        abs(x + profile.origin_x) <= profile.width / 2 - profile.margin + 1e-9
        and abs(y + profile.origin_y) <= profile.height / 2 - profile.margin + 1e-9
        for x, y in [(0, 0)] + [c["point"] for c in cmds if c["point"] is not None]
    )
    if not hoop:
        issues.append("hoop")
    try:
        details = constrained(doc, profile, diagnostic=True)
        grid = True
    except ValueError as err:
        details = str(err)
        grid = None if "budget" in details or not hoop else False
        issues.append("grid budget" if "budget" in details else "grid within profile")
    return dict(
        grid=grid,
        grid_detail=details,
        hoop=hoop,
        cuts=len(cuts),
        color_changes=colors,
        blockers=issues,
        connectors=doc["validation"]["travel_stitches"],
        travel_mm=doc["validation"]["transition_distance_mm"],
    ), cuts


def counters(geometry):
    """Bounded voids, including those enclosed by several point-touching parts."""
    frame = geometry.envelope.buffer(1)
    background = frame.difference(geometry)
    return [
        p
        for p in getattr(background, "geoms", [background])
        if not p.intersects(frame.boundary)
    ]
