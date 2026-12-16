"""Run one digitizing evaluation in a fresh process, without publishing to Studio."""

import collections
import hashlib
import json
import os
import sys
import time
from pathlib import Path

import psutil
from PIL import Image, ImageDraw, ImageFont
from stitchai_api import pipeline as pl
from stitchai_api.config import Design, Problem
from stitchai_engine.dst_reader import decode

from services.local.standalone import limits


def write(path, value):
    path.write_text(
        json.dumps(value, indent=2, ensure_ascii=True, default=str, allow_nan=False)
        + "\n",
        encoding="utf8",
    )


def read(path):
    return json.loads(path.read_bytes())


def sha(b):
    return hashlib.sha256(b).hexdigest()


def trace(raw, c, s, dest, result, files):
    pre, _ = pl.preprocess(pl.validate(raw, s))
    seg = pl.segment_image(
        pre,
        pl.SegmentationConfig(
            max_colors=c.max_colors,
            color_merge_delta_e=c.merge_delta,
            max_regions=128,
            max_pixels=s.max_pixels,
        ),
    )
    regions = [r for m in seg.color_masks for r in m.regions]
    report = read(dest / "validation.json") if "validation.json" in files else {}
    choices = {r["region"]: r for r in report.get("regions", [])}
    doc = json.loads(files.get("design.stai", b"{}"))
    plans = {p["region"]: p for p in doc.get("plans", [])}
    w, h = pre.image.size
    factor = 3
    img = Image.new(
        "RGB", (w * factor + 630, max(h * factor, 110 + len(regions) * 26)), "#fcfbf9"
    )
    art = pre.image.convert("RGBA")
    bg = Image.new("RGBA", art.size, "white")
    bg.alpha_composite(art)
    img.paste(
        bg.convert("RGB").resize((w * factor, h * factor), Image.Resampling.NEAREST)
    )
    d = ImageDraw.Draw(img)
    font = (
        ImageFont.truetype("consola.ttf", 16)
        if os.name == "nt"
        else ImageFont.load_default()
    )
    d.text(
        (w * factor + 10, 12), "Regions / " + result["id"], fill="#172132", font=font
    )
    d.text(
        (w * factor + 10, 40),
        "ID   size px    strategy / status / first issue",
        fill="#172132",
        font=font,
    )
    rows = []
    for no, r in enumerate(regions, 1):
        x, y, bw, bh = r.bbox_xywh
        label = r.region_id
        q = choices.get(label, {})
        plan = plans.get(label, {})
        status = plan.get("status", "budget")
        reason = next(
            (t["message"] for t in plan.get("issues", [])),
            q.get("reason", "segmentation cap - no strategy assigned"),
        )
        color = {
            "unsupported": "#9e1547",
            "review": "#974300",
            "supported": "#046654",
        }.get(status, "#273a72")
        d.rectangle(
            (factor * x, factor * y, factor * (x + bw) - 1, factor * (y + bh) - 1),
            outline=color,
            width=1,
        )
        d.text(
            (x * factor, y * factor),
            str(no),
            font=font,
            fill=color,
            stroke_width=2,
            stroke_fill="white",
        )
        d.text(
            (w * factor + 10, 66 + 26 * (no - 1)),
            f"{no:2} {bw:3}x{bh:<3} {q.get('strategy', '-'):11} {status:11} {reason[:30]}",
            font=font,
            fill=color,
        )
        rows.append(
            dict(
                index=no,
                id=label,
                color=r.color_id,
                box_px=r.bbox_xywh,
                pixels=r.pixel_count,
                holes=r.hole_count,
                status=status,
                reason=reason,
                choice=q,
                issues=plan.get("issues", []),
                candidate_paths=len(plan.get("original_paths", [])),
                statistics=plan.get("statistics"),
                path_source="design.stai/plans by region" if plan else None,
            )
        )
    img.save(dest / "regions.png")
    write(dest / "regions.json", rows)
    result["regions"] = len(rows)
    result["strategies"] = collections.Counter(
        r["choice"].get("strategy", "not reached") for r in rows
    )
    result["statuses"] = collections.Counter(r["status"] for r in rows)


def run(case, dest, *, recovery=False):
    dest.mkdir(parents=True, exist_ok=False)
    raw = Path(case["file"]).read_bytes()
    assert sha(raw) == case["sha256"]
    c = Design(**case["config"])
    s = limits()
    if "approval" in case:
        decision = read(Path(case["approval"]))["decision"]
        assert (
            decision["action"] == "approve"
            and decision["hash"] == sha(raw)
            and decision["concept"] == case["revision"]
        )
        assert json.loads(decision["assessment"])["width_mm"] == c.width_mm
    result = dict(
        **case,
        stage_ms={},
        per_region_ms={},
        machine="BLOCKED",
        quality=None,
        stitches=0,
        decode=None,
    )
    original = pl.plan

    def timed(*args, **kwargs):
        begin = time.perf_counter()
        try:
            return original(*args, **kwargs)
        finally:
            result["per_region_ms"].setdefault(kwargs["region"], []).append(
                round((time.perf_counter() - begin) * 1000, 3)
            )

    pl.plan = timed
    times = []

    def stage(name):
        times.append((name, time.perf_counter()))

    proc = psutil.Process()
    start = time.perf_counter()
    files = {}
    try:
        report, files = pl.process(
            raw, c, s, stage, **({"recovery": True} if recovery else {})
        )
        result.update(
            {k: report[k] for k in ["quality", "machine", "stitches", "reason"]}
        )
    except Problem as e:
        result.update(
            reason=e.code,
            detail=str(e.__cause__),
            last_stage=times[-1][0] if times else None,
        )
    finally:
        pl.plan = original
        end = time.perf_counter()
        result["duration_s"] = round(end - start, 5)
        mem = proc.memory_info()
        result["peak_working_set_bytes"] = getattr(mem, "peak_wset", None)
        result["rss_bytes"] = mem.rss
        result["stage_ms"] = {
            name: round(1000 * (stop - at), 3)
            for (name, at), (_, stop) in zip(times, times[1:] + [("end", end)])
        }
        write(dest / "result.json", result)
    for name, b in files.items():
        if name in {
            "design.stai",
            "design.dst",
            "validation.json",
            "quantization.json",
            "thread_chart.csv",
            "technical.png",
            "simulation_scene.json",
            "segmented.png",
            "preprocessing.json",
            "configuration.json",
            "vectors.json",
            "roundtrip.json",
            "realistic.png",
            "simulator.html",
        }:
            (dest / name).write_bytes(b)
    if "design.stai" in files:
        doc = pl.verify(pl.parse(files["design.stai"]))
        result.update(
            native_sha256=sha(files["design.stai"]),
            commands=len(doc["commands"]),
            excluded=len(doc["excluded"]),
        )
    if result["machine"] == "EXPORTED":
        actual = decode(files["design.dst"])
        check = pl.compile_planned(
            doc, pl.Profile(width=c.hoop_width, height=c.hoop_height, records=s.records)
        )
        assert (
            actual == check[1]
            and check[0] == files["design.dst"]
            and result["stitches"] > 0
            and result["quality"] == "SUPPORTED"
        )
        result.update(decode=True, dst_sha256=sha(files["design.dst"]))
    else:
        assert "design.dst" not in files
    if "approval" in case:
        trace(raw, c, s, dest, result, files)
    write(dest / "result.json", result)
    print(
        case["id"],
        result["quality"],
        result["machine"],
        result["reason"],
        result["duration_s"],
        result["peak_working_set_bytes"],
        flush=True,
    )


if __name__ == "__main__":
    cases = read(Path(sys.argv[1]))
    case = next(r for r in cases if r["id"] == sys.argv[2])
    run(case, Path(sys.argv[3]) / case["id"], recovery="--recovery" in sys.argv[4:])
