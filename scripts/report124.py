"""Compare original splits to a fresh verified replay. Never publish missing movements."""

import hashlib, json
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from evaluate124 import splits, root
from stitchai_engine.palette_review import analyze
from stitchai_engine.image import load_image
from stitchai_engine.reliability import preprocess
from stitchai_engine.segmentation import _hole_count, _label_runs
from stitchai_engine.machine_export import Profile
from stitchai_engine.grid_planning import compile_planned
from stitchai_engine.stai import verify, parse
from stitchai_engine.dst_reader import decode
from stitchai_api.config import Design


def save(name, data):
    (root / (name + ".json")).write_text(
        json.dumps(data, indent=2, allow_nan=False) + "\n"
    )


def read(p):
    return json.loads(p.read_bytes())


def failure(r):
    if r["dst"]:
        return "strict"
    reason = r["reason"] or ""
    if "RESOURCE" in reason:
        return (
            "component budget"
            if "connected regions" in r.get("detail", "")
            else "resource"
        )
    if "trim" in reason:
        return "required cut"
    if "hoop" in reason:
        return "hoop"
    if "quantiz" in reason:
        return "grid"
    if any(q.get("tip") for q in r.get("regions", [])):
        return "narrow terminal"
    if r["quality"] == "REVIEW":
        return "review"
    return "unsupported topology"


def details(r):
    parts = r.get("regions", [])
    return dict(
        native=r["native"],
        strict=r["dst"],
        quality=r["quality"],
        stage=r.get("stage")
        or (
            "export"
            if r["quality"] == "SUPPORTED" and not r["dst"]
            else "geometry"
            if not r["dst"]
            else "complete"
        ),
        classification=failure(r),
        reason=r["reason"],
        detail=r.get("detail"),
        trims=len(r["trim_commands"]) if r.get("sequencing") == "supported" else None,
        grid="passed"
        if r["dst"]
        else "failed"
        if failure(r) == "grid"
        else "not certified",
        hoop="passed"
        if r["dst"]
        else "failed"
        if failure(r) == "hoop"
        else "not certified",
        features=[q["features"] for q in parts],
        strategy=[q["strategy"] for q in parts],
        issues=[q.get("issues") for q in parts],
        coverage=[
            dict(
                region=q["region"],
                ratio=q.get("coverage"),
                residual_mm2=q.get("residual"),
            )
            for q in parts
        ],
        regions=len(parts) if r["native"] else None,
        elapsed_ms=r["elapsed_ms"],
        peak_bytes=r["sampled_process_peak_bytes"],
        hole_hits=r.get("decoded_hole_hits"),
        outside_mm=r.get("decoded_outside_mm"),
        stitches=r.get("stitches"),
        max_error=r.get("max_grid_error_mm"),
    )


def compare(d):
    names = ["normalized", "processed", "segmented", "technical"]
    panel = Image.new("RGB", (1088, 294), "#f1f3f6")
    draw = ImageDraw.Draw(panel)
    for j, key in enumerate(names):
        im = Image.open(d / (key + ".png")).convert("RGBA")
        im.thumbnail((260, 256))
        panel.paste(
            im, (j * 272 + (272 - im.width) // 2, 32 + (256 - im.height) // 2), im
        )
        draw.text((12 + j * 272, 8), key.title(), fill="#192859")
    panel.save(d / "comparison.png")


def inspect(src, row, split):
    d = root / split / row["id"]
    art = next(d.glob("source.*"))
    assert hashlib.sha256(art.read_bytes()).hexdigest() == row["sha256"]
    cfg = Design(**row["config"])
    r = read(d / "case.json")
    base = root / "baseline/eval" / split / row["id"] / "case.json"
    old = read(base) if base.exists() else None
    if old:
        assert old["config"] == r["config"] == row["config"] and (
            not old["dst"] or r["dst"]
        )
    raw = load_image(art.read_bytes())
    image = raw.image
    alpha = np.array(image.getchannel("A")) > 0
    x, y, u, v = image.getbbox()
    ratio = image.height / image.width if cfg.bounds == "canvas" else (v - y) / (u - x)
    if r["native"]:
        assert np.array_equal(
            np.array(Image.open(d / "processed.png").getchannel("A")),
            np.array(image.getchannel("A")),
        )
        assert np.array_equal(
            np.array(Image.open(d / "segmented.png").getchannel("A")) > 0, alpha
        )
        compare(d)
    raw_stat = dict(
        width=image.width,
        height=image.height,
        unique_rgb=int(len(np.unique(np.array(image)[:, :, :3][alpha], axis=0))),
        islands=len(_label_runs(alpha, 8)),
        holes=_hole_count(alpha),
        alpha_edges=int(
            np.abs(np.diff(np.pad(alpha.astype(int), 1), axis=0)).sum()
            + np.abs(np.diff(np.pad(alpha.astype(int), 1), axis=1)).sum()
        ),
    )
    alternate = []
    if not r["native"] or (old and not old["native"]) or art.suffix == ".jpg":
        for item in analyze(preprocess(raw)[0].image, cfg.max_colors, cfg.merge_delta):
            item.pop("preview").save(d / f"palette-{item['max_colors']}.png")
            alternate.append(item)
    assert (d / "design.dst").exists() == r["dst"]
    if r["dst"]:
        b = (d / "design.dst").read_bytes()
        doc = verify(parse((d / "design.stai").read_bytes()))
        blob, parsed, *_ = compile_planned(
            doc, Profile(width=cfg.hoop_width, height=cfg.hoop_height)
        )
        assert (
            blob == b
            and decode(b) == parsed
            and r["decoded_hole_hits"] == 0
            and r["decoded_outside_mm"] <= 1e-8
        )
    before = details(old) if old else None
    now = details(r)
    action = {
        "strict": "reproduced strict",
        "grid": "replan stations with full containment",
        "required cut": "operator-specific cut handling or safe ordering",
        "hoop": "resize with approval or use another verified hoop",
        "component budget": "review source and palette",
        "review": "inspect local errors and coverage",
        "narrow terminal": "resize or preserve rejection",
    }.get(failure(r), "manual topology review")
    return dict(
        id=r["id"],
        split=split,
        family=row.get("category"),
        source=row.get("source"),
        license=row.get("license"),
        source_hash=row["sha256"],
        input=raw_stat,
        target_mm=[cfg.width_mm, cfg.width_mm * ratio],
        config=cfg.model_dump(),
        baseline=before,
        current=now,
        action=action,
        demonstrated_recovery=bool(old and not old["dst"] and r["dst"]),
        baseline_masks=alternate[0]["regions"]
        if alternate
        else before["regions"]
        if before
        else None,
        preprocessing=r.get("preprocessing"),
        palette_trials=alternate,
        partition=[q["partition"] for q in r.get("regions", []) if q.get("partition")],
        mixed=[q["mixed_trial"] for q in r.get("regions", []) if q.get("mixed_trial")],
        grid_trials=[
            q["row_trial"] for q in r.get("regions", []) if q.get("row_trial")
        ],
        tips=[q["tip"] for q in r.get("regions", []) if q.get("tip")],
    )


def summary(items):
    return dict(
        total=len(items),
        native=sum(x["native"] for x in items),
        strict=sum(x["strict"] for x in items),
        failures=Counter(x["classification"] for x in items),
        quality=Counter(x["quality"] or "resource" for x in items),
        elapsed_s=round(sum(x["elapsed_ms"] for x in items) / 1000, 2),
        peak_bytes=max(x["peak_bytes"] for x in items),
        decoded_hole_hits=sum(x["hole_hits"] or 0 for x in items),
        decoded_outside_mm=sum(x["outside_mm"] or 0 for x in items),
    )


if __name__ == "__main__":
    rows = []
    stats = {}
    for split, src, cases in splits():
        data = [inspect(src, row, split) for row in cases]
        stats[split] = {
            s: summary([r[s] for r in data]) for s in ("baseline", "current")
        }
        rows.extend(data)
    assert len(rows) == 144
    for count in [84, 144]:
        stats[str(count)] = {
            s: summary([r[s] for r in rows[:count]]) for s in ("baseline", "current")
        }
    src = Path("datasets/phase12_4")
    extra = [inspect(src, row, "pictographs") for row in read(src / "manifest.json")]
    stats["pictographs"] = summary([r["current"] for r in extra])
    save("independent_detail", extra)
    save("root_cause_analysis_144", rows)
    save("benchmark_summary", stats)
    for name, keys in [
        ("conversion_before_after", ["baseline", "current", "action"]),
        ("topology_preservation_report", ["input", "preprocessing"]),
        ("segmentation_complexity_report", ["input", "baseline_masks", "current"]),
        ("geometry_decomposition_report", ["partition"]),
        ("mixed_strategy_report", ["mixed"]),
        ("pointed_geometry_report", ["tips"]),
        ("palette_fidelity_report", ["palette_trials"]),
        ("machine_grid_report", ["grid_trials", "baseline", "current"]),
        ("trim_sequencing_report", ["baseline", "current"]),
    ]:
        save(
            name,
            [
                dict(id=r["id"], split=r["split"], **{k: r[k] for k in keys})
                for r in rows
                if any(r[k] for k in keys)
            ],
        )
    letters = []
    for key, split in [(12, "letters-12"), (20, "new_development"), (28, "letters-28")]:
        for f in sorted((root / split).glob("glyph-*/case.json")):
            r = read(f)
            letters.append(dict(id=r["id"], width_mm=key, **details(r)))
    assert len(letters) == 60
    save("lettering_results", letters)
    print(stats["144"])
