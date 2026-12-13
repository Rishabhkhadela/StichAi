"""A second continuous plan, before any machine rounding. Never change export tolerance."""

import math
from dataclasses import replace

from shapely.geometry import LineString
from .tatami import components, make_path, subdivide, feasible
from .tatami_validation import assess


def fitted_rows(g, t):
    """Preserve all previously validated scan stations. Move only exposed row ends inward."""
    if (
        t.status != "supported"
        or t.angle != 0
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
            or not guard.covers(LineString(((low, y), (high, y))))
        ):
            return
        # Native ends can lie between grid coordinates. Bias the closest point
        # toward the interior while keeping native station and source containment.
        left = max(s.lo, low - 0.048)
        right = min(s.hi, high + 0.048)
        if not feasible(right - left, cfg):
            return
        clipped = replace(s, lo=left, hi=right)
        xs = subdivide(clipped, cfg, cfg.max_stitches)
        if s.row % 2:
            xs.reverse()
        coords = [(x, s.y) for x in xs]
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
        components(g), paths, spans, cfg, 0, t.source_region_id, t.color_id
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
    from .layered import plan, Settings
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
