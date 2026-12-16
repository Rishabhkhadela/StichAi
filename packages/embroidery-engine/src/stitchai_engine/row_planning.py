"""A second continuous plan, before any machine rounding. Never change export tolerance."""

import math
from dataclasses import replace

from shapely.geometry import LineString

from .tatami import components, feasible, make_path, rotate, subdivide
from .tatami_validation import assess


def guarded_span(g, s, angle, cfg):
    """Keep the same row and interval. Fit both native and rounded full chords."""
    from .machine_export import grid

    y = grid(s.y) / 10
    lo = math.ceil(10 * s.lo)
    hi = math.floor(10 * s.hi)
    for loss in range(7):
        for dl in range(max(0, loss - 3), min(3, loss) + 1):
            a, b = (lo + dl) / 10, (hi - loss + dl) / 10
            if not feasible(b - a, cfg) or max(a - s.lo, s.hi - b) > cfg.row_spacing:
                continue
            if all(
                g.covers(LineString((rotate(a, v, angle), rotate(b, v, angle))))
                for v in (s.y, y)
            ):
                return a, b


def recover_grid_sequence(doc, g, profile, stitch_limit):
    """Rebuild and replay one cut-free fill when ordinary grid planning failed."""
    from .decomposition import cuts
    from .grid_planning import compile_planned
    from .layered import Settings, plan
    from .recovery import exact_segments
    from .stai import make_document

    info = dict(chosen=False)
    if (
        doc["status"] != "supported"
        or len(doc["plans"]) != 1
        or cuts(doc)
        or doc["constraints"]
        or doc["settings"]["trim_before"]
        or profile.trim != "reject"
        or not 0 < len(doc["commands"]) <= 3000
    ):
        return doc, info
    p = doc["plans"][0]
    cfg = Settings(**p["profile"])
    from shapely.geometry import shape

    if (
        not g.equals(shape(p["original"]))
        or p["strategy"] != "tatami"
        or len(p["layers"]) != 1
        or cfg.left
        or cfg.right
        or cfg.top_angle not in (0, 90)
    ):
        return doc, info
    try:
        compile_planned(doc, profile)
        return doc, info
    except ValueError as err:
        info["before"] = str(err)
        if "quantized" not in str(err):
            return doc, info
    q = plan(
        g,
        "tatami",
        cfg=cfg,
        region=p["region"],
        color=p["color"],
        neighbors=[],
        underlays=["NONE"],
        grid_rows="guarded",
    )
    if (
        q["status"] != "supported"
        or q["issues"]
        or q["coverage"]["top"]["area_ratio"] < 0.95
        or not exact_segments(g, q)
        or len(q["layers"][-1]["paths"]) > 180
    ):
        return doc, dict(
            info, declined=q["issues"] or "coverage, containment or path budget"
        )
    candidate = make_document(
        doc["name"],
        [q],
        doc["settings"],
        threads=doc["threads"],
        artwork=doc["artwork"],
    )
    if (
        candidate["status"] != "supported"
        or cuts(candidate)
        or not 0 < len(candidate["commands"]) <= min(stitch_limit, 3000)
    ):
        return doc, dict(info, declined="sequence, trim or command budget")
    try:
        compile_planned(candidate, profile)
    except ValueError as err:
        return doc, dict(info, declined=str(err))
    return candidate, dict(
        info, chosen=True, coverage=q["coverage"]["top"]["area_ratio"]
    )


def fitted_rows(g, t, *, lattice=False, guarded=False):
    """Preserve all previously validated scan stations. Move only exposed row ends inward."""
    if (
        t.status != "supported"
        or t.angle not in (0, 90)
        or g.geom_type != "Polygon"
        or not 1 <= len(t.intervals) <= 180
    ):
        return
    cfg = t.config
    spans = []
    paths = []
    changes = []
    guard = g.buffer(1e-8)
    for index, s in enumerate(t.intervals):
        y = round(s.y * 10) / 10
        # First try the actual nearest grid endpoints, then one inside each edge.
        low, high = math.ceil(s.lo * 10 - 1e-8) / 10, math.floor(s.hi * 10 + 1e-8) / 10
        if (
            not s.filled
            or not feasible(high - low, cfg)
            or not guarded
            and not guard.covers(
                LineString((rotate(low, y, t.angle), rotate(high, y, t.angle)))
            )
        ):
            return
        # Native ends can lie between grid coordinates. Bias the closest point
        # toward the interior while keeping native station and source containment.
        left = max(s.lo, low - 0.048)
        right = min(s.hi, high + 0.048)
        if guarded:
            pair = guarded_span(g, s, t.angle, cfg)
            if pair is None:
                return
            left, right = pair
        elif lattice:
            # Tight endpoint candidate. Keep every station and its original
            # interval identity. Never collapse a short span or cross a hole.
            left, right = low, high
        if not feasible(right - left, cfg):
            return
        clipped = replace(s, lo=left, hi=right)
        xs = subdivide(clipped, cfg, cfg.max_stitches)
        if s.row % 2:
            xs.reverse()
        coords = [rotate(x, s.y, t.angle) if t.angle else (x, s.y) for x in xs]
        spans.append(clipped)
        paths.append(
            make_path(
                coords,
                [index] * (len(xs) - 1),
                s.component,
                t.source_region_id,
                t.color_id,
            )
        )
        changes.append([s.lo - left, right - s.hi])
    paths.sort(
        key=lambda p: (
            spans[p.intervals[0]].row,
            (-1 if spans[p.intervals[0]].row % 2 else 1) * spans[p.intervals[0]].index,
        )
    )
    coverage, validation, stats = assess(
        components(g), paths, spans, cfg, t.angle, t.source_region_id, t.color_id
    )
    if validation["errors"] or validation["warnings"]:
        return
    coverage.update(
        original_ratio=t.coverage["area_ratio"],
        native_end_offsets_mm=changes,
        original_intervals=len(t.intervals),
    )
    return replace(
        t,
        intervals=tuple(spans),
        paths=tuple(paths),
        coverage=coverage,
        validation=validation,
        statistics=stats,
    )


def alternative(doc, g, profile):
    from .grid_planning import compile_planned
    from .layered import Settings, plan
    from .stai import make_document

    def rank(d):
        cuts = sum(c["op"] == "TRIM" for c in d["commands"])
        if not cuts:
            try:
                compile_planned(d, profile)
                return (0, 0)
            except ValueError:
                pass
        return (1, cuts)

    before = rank(doc)
    report = dict(before=before, chosen=False)
    if not before[0]:
        return doc, report
    p = doc["plans"][0]
    q = plan(
        g,
        "tatami",
        cfg=Settings(**p["profile"]),
        region=p["region"],
        color=p["color"],
        neighbors=[],
        underlays=["NONE"],
        grid_rows=True,
    )
    if q["status"] != "supported":
        return doc, dict(report, reason=q["issues"])
    new = make_document(
        doc["name"],
        [q],
        settings=doc["settings"],
        threads=doc["threads"],
        artwork=doc["artwork"],
    )
    if new["status"] != "supported":
        return doc, dict(report, reason=new["reasons"])
    after = rank(new)
    report.update(after=after, chosen=after < before)
    return (new if after < before else doc), report


def split_banks(paths, region, color):
    """Expose existing central vertices at bridge rows. Preserve the directed edge multiset."""
    from collections import Counter

    rows = Counter(round(p.source_polyline_mm[0][1], 7) for p in paths)
    if max(rows.values(), default=0) != 2 or len(paths) > 160:
        return paths
    pieces = []
    for p in paths:
        pts = p.source_polyline_mm
        if (
            rows[round(pts[0][1], 7)] == 1
            and len(pts) > 2
            and abs(pts[-1][0] - pts[0][0]) >= 4
        ):
            mid = (pts[0][0] + pts[-1][0]) / 2
            i = min(range(1, len(pts) - 1), key=lambda i: abs(pts[i][0] - mid))
            pieces.extend(
                make_path(part, [], 0, region, color).path
                for part in [pts[: i + 1], pts[i:]]
            )
        else:
            pieces.append(p)
    return tuple(pieces) if len(pieces) <= 180 else paths


def retry_route(doc, shapes, profile, stitch_limit, *, lattice=False):
    """Keep any eligible legacy stream. Retry only cut-bearing auto fills."""
    from .decomposition import cuts
    from .grid_planning import compile_planned, constrained
    from .layered import Settings, plan
    from .stai import make_document

    old = doc["plans"]
    report = dict(chosen=False, before=len(cuts(doc)))

    def grid_ok(d):
        try:
            constrained(d, profile, diagnostic=True)
            return True
        except ValueError:
            return False

    def build(plans):
        return make_document(
            doc["name"],
            plans,
            settings=dict(
                doc["settings"], search="contour-5" if lattice else "contour-4"
            ),
            constraints=doc["constraints"],
            threads=doc["threads"],
            artwork=doc["artwork"],
        )

    def check(new):
        if new["status"] != "supported":
            return False
        num = len(cuts(new))
        report.update(candidate_cuts=num)
        if num > report["before"]:
            return False
        if not num:
            try:
                compile_planned(new, profile)
                return True
            except ValueError as e:
                report["declined"] = str(e)
                return False
        return grid_ok(new) and (num < report["before"] or not grid_ok(doc))

    if not lattice and len(old) == 1 and old[0]["strategy"] == "tatami":
        candidate = build(old)
        if check(candidate):
            return candidate, dict(report, chosen=True)
    if not lattice and grid_ok(doc):
        return doc, report

    # Independent second proposal on the identical region geometry, preserving
    # neighbors, provenance and fill angle. Keep tapered and narrow satin intact.
    plans = []
    for i, (p, g) in enumerate(zip(old, shapes, strict=True)):
        if p["strategy"] != "tatami" and not (
            p["strategy"] == "satin"
            and g.equals(g.envelope)
            and min(g.bounds[2] - g.bounds[0], g.bounds[3] - g.bounds[1]) >= 2
        ):
            return doc, report
        q = plan(
            g,
            "tatami",
            cfg=Settings(**p["profile"]),
            region=p["region"],
            color=p["color"],
            neighbors=shapes[:i] + shapes[i + 1 :],
            underlays=["NONE"],
            grid_rows="lattice" if lattice else True,
        )
        if (
            q["status"] != "supported"
            or q["issues"]
            or q["coverage"]["top"]["area_ratio"] < 0.95
        ):
            return doc, report
        plans.append(q)
    if (
        sum(
            len(path["commands"])
            for p in plans
            for layer in p["layers"]
            for path in layer["paths"]
        )
        > stitch_limit
    ):
        return doc, report
    candidate = build(plans)
    if check(candidate):
        return candidate, dict(report, chosen=True, refit=True, lattice=lattice)
    if not lattice and len(old) > 1:
        return retry_route(doc, shapes, profile, stitch_limit, lattice=True)
    return doc, report


def split_wide(paths, region, color):
    """Expose a central seam without creating a single extra needle location."""
    parts = []
    budget = max(0, 180 - len(paths))
    for path in paths:
        pts = path.source_polyline_mm
        if not budget or len(pts) < 3 or abs(pts[-1][0] - pts[0][0]) < 5:
            parts.append(path)
            continue
        mid = (pts[0][0] + pts[-1][0]) / 2
        k = min(range(1, len(pts) - 1), key=lambda i: abs(pts[i][0] - mid))
        for half in (pts[: k + 1], pts[k:]):
            parts.append(make_path(half, [], 0, region, color).path)
        budget -= 1
    return tuple(parts)


def replan_fill(doc, g, profile, study, *, fallback=False):
    """Bounded alternate for one automatic unlayered source with unresolved cuts."""
    from .decomposition import cuts
    from .grid_planning import compile_planned, constrained
    from .layered import Settings, plan
    from .stai import make_document

    p = doc["plans"][0]
    count = len(cuts(doc))
    if (not fallback and (not count or p["strategy"] != "tatami")) or len(
        doc["plans"]
    ) != 1:
        return doc
    if (
        p["profile"]["left"]
        or p["profile"]["right"]
        or p["profile"]["top_angle"] != 0
        or doc["constraints"]
        or doc["settings"]["trim_before"]
    ):
        return doc
    choices = (
        ["standard", "grid", "lattice"]
        if fallback
        else ["reorder", "lattice", "orthogonal"]
    )
    best = doc
    for kind in choices:
        if g.geom_type != "Polygon" and kind in ("grid", "lattice"):
            continue
        # Test the other principal axis only after all existing candidates.
        # Preserve pitch, layer constraints and every component of the source.
        if kind == "orthogonal" and (
            g.geom_type != "Polygon" or len(g.exterior.coords) > 512
        ):
            study["attempts"].append(
                dict(candidate=kind, rejected="orthogonal polygon budget")
            )
            continue
        record = dict(candidate=kind)
        study["attempts"].append(record)
        q = (
            p
            if kind == "reorder"
            else plan(
                g,
                "tatami",
                cfg=Settings(
                    **dict(
                        p["profile"],
                        top_angle=90
                        if kind == "orthogonal"
                        else p["profile"]["top_angle"],
                    )
                ),
                region=p["region"],
                color=p["color"],
                neighbors=[],
                underlays=["NONE"],
                grid_rows={
                    "standard": False,
                    "grid": True,
                    "lattice": "lattice",
                    "orthogonal": True,
                }[kind],
            )
        )
        if (
            q["status"] != "supported"
            or q["issues"]
            or q["coverage"]["top"]["area_ratio"] < 0.95
        ):
            record["rejected"] = q["issues"] or q["status"]
            if kind == "standard":
                break
            continue
        if len(q["layers"][-1]["paths"]) > 180:
            record["rejected"] = "path budget"
            continue
        record["coverage"] = q["coverage"]["top"]["area_ratio"]
        candidate = make_document(
            doc["name"],
            [q],
            dict(doc["settings"], search="contour-5"),
            threads=doc["threads"],
            artwork=doc["artwork"],
        )
        if candidate["status"] != "supported":
            record["rejected"] = candidate["status"]
            continue
        n = len(cuts(candidate))
        record["cuts"] = n
        if n and (fallback or n >= count):
            record["rejected"] = "unresolved transfer"
            continue
        try:
            if n:
                constrained(candidate, profile, diagnostic=True)
            else:
                compile_planned(candidate, profile)
        except ValueError as exc:
            record["rejected"] = str(exc)
            continue
        if study["chosen"]:
            for earlier in study["attempts"][:-1]:
                if earlier["candidate"] == study["chosen"]:
                    earlier["superseded_by"] = kind
        study["chosen"] = kind
        best = candidate
        count = n
        if not n:
            break
    return best
