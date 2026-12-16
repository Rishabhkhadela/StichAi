"""Bounded whole-source alternatives. Never patch or discard individual intervals."""

from dataclasses import replace

from shapely import get_num_coordinates
from shapely.geometry import LineString

from .tatami import Limit, components, scan
from .tatami_models import TatamiFillConfig


def shortlist(g, kind, cfg):
    if (
        kind not in {"tatami", "satin", "unsupported"}
        or cfg.top_angle
        or cfg.left
        or cfg.right
        or g.area < 8
        or get_num_coordinates(g) > min(cfg.max_vertices, 4096)
    ):
        return []
    parts = components(g)
    if not 1 <= len(parts) <= 8 or any(p.area < 4 for p in parts):
        return []
    results = []
    # Quarter turn uses exact coordinate exchange and preserves the configured pitch.
    for angle in [90] if kind == "tatami" else [0, 90]:
        try:
            _, details = scan(
                parts,
                angle,
                TatamiFillConfig(
                    row_spacing=cfg.fill_pitch,
                    angle=angle,
                    max_rows=256,
                    max_intervals=512,
                    max_stitches=cfg.max_stitches,
                ),
            )
        except Limit as err:
            results.append(dict(angle=angle, error=str(err)))
        else:
            results.append(details)
    return results


def exact_segments(g, trial):
    for layer in trial["layers"]:
        for path in layer["paths"]:
            pts = [(c["x_mm"], c["y_mm"]) for c in path["needle_positions"]]
            if len(pts) < 2 or not g.covers(LineString(pts)):
                return False
    return bool(trial["layers"])


def full_fill(g, original, cfg, neighbors, planner):
    study = dict(
        prior=original["issues"],
        strategy=original["strategy"],
        angles=shortlist(g, original["strategy"], cfg),
        chosen=None,
    )
    valid = sorted(
        (s for s in study["angles"] if s.get("short") == 0), key=lambda s: s["score"]
    )
    for score in valid:
        trial = planner(
            g,
            "tatami",
            cfg=replace(cfg, top_angle=score["angle"]),
            region=original["region"],
            color=original["color"],
            neighbors=neighbors,
            underlays=["NONE"],
        )
        score.update(status=trial["status"], issues=trial["issues"])
        if trial["status"] != "supported" or trial["issues"]:
            continue
        cov = trial["coverage"]["top"]["area_ratio"]
        score.update(coverage=cov, contained=exact_segments(g, trial))
        if cov >= max(0.95, cfg.coverage) and score["contained"]:
            study["chosen"] = score["angle"]
            return trial, study
    return original, study
