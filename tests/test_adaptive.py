import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image
from shapely.geometry import box
from stitchai_api.config import Design
from stitchai_api.pipeline import png, process
from stitchai_engine.adaptive_fill import bands
from stitchai_engine.adaptive_ink import classify
from stitchai_engine.compact import compact_pass
from stitchai_engine.image import load_image
from stitchai_engine.segmentation import SegmentationComplexityError, SegmentationConfig
from stitchai_engine.stai import verify
from stitchai_engine.tatami_models import TatamiFillConfig
from stitchai_engine.topology import adjacency

from services.local.standalone import limits


def test_expanded_stage_remains_bounded():
    im = Image.new("RGBA", (400, 128))
    for i in range(500):
        x, y = 16 * (i % 25), 6 * (i // 25)
        im.paste("blue" if i % 2 else "red", (x, y, x + 13, y + 4))
    cfg = SegmentationConfig(max_regions=64, color_merge_delta_e=0)
    pre = load_image(png(im))
    with pytest.raises(SegmentationComplexityError):
        compact_pass(pre, cfg, 50000)
    seg, meta = compact_pass(pre, cfg, 50000, staged=True)
    assert meta["regions"] == 500 and not adjacency(seg)["shared_edges"]
    assert compact_pass(pre, cfg, 500, staged=True) is None
    im.paste("blue", (5, 121, 10, 126))
    with pytest.raises(SegmentationComplexityError):
        compact_pass(load_image(png(im)), cfg, 50000, staged=True)


def source(key):
    return next(
        c
        for c in json.loads(
            Path("datasets/release_candidates/challenge.json").read_text()
        )
        if c["id"] == key
    )


@pytest.mark.parametrize(
    "name,count,review",
    [("hibiscus", 6, False), ("fishpatch", 8, False), ("diya", 12, True)],
)
def test_ink_preserves_alpha_and_flags_conflicts(name, count, review):
    c = source(name)
    pre = load_image(Path(c["file"]).read_bytes())
    original = pre.image.tobytes()
    cfg = SegmentationConfig(
        max_regions=64, color_merge_delta_e=0, max_colors=c["config"]["max_colors"]
    )
    seg, info = classify(pre, cfg)
    assert pre.image.tobytes() == original
    assert np.array_equal(np.asarray(pre.image)[:, :, 3] > 0, seg.foreground_mask)
    assert seg.statistics.region_count == count and bool(info["ambiguous"]) == review


def test_counter_bands():
    g = box(0, 0, 12, 8) - box(4, 2, 8, 6)
    _, area, metrics = bands(g, TatamiFillConfig(angle=0), "region-a", "color-b")
    assert area.symmetric_difference(g).area < 1e-8
    assert metrics["area_ratio"] == pytest.approx(1)
    with pytest.raises(ValueError):
        bands(box(0, 0, 0.45, 6), TatamiFillConfig(angle=0), "region-a", "color-b")


def test_rk_cuts_preserved_in_native_and_strict_blocked():
    c = source("rk")
    r, files = process(
        Path(c["file"]).read_bytes(), Design(**c["config"]), limits(), recovery=True
    )
    d = verify(json.loads(files["design.stai"]))
    assert (
        r["quality"] == "SUPPORTED" and d["validation"]["command_counts"]["TRIM"] == 1
    )
    assert not d["excluded"] and "design.dst" not in files


@pytest.mark.parametrize("key", ["fishpatch", "diya"])
def test_no_uncertain_or_unstitchable_exports(key):
    c = source(key)
    r, files = process(
        Path(c["file"]).read_bytes(), Design(**c["config"]), limits(), recovery=True
    )
    d = verify(json.loads(files["design.stai"]))
    assert (
        r["quality"] != "SUPPORTED"
        and d["status"] != "supported"
        and "design.dst" not in files
    )
    if key == "fishpatch":
        assert any("0.5 mm stitch" in a.get("size_advice", "") for a in r["regions"])
    else:
        assert any(
            issue["code"] == "pigment" for p in d["plans"] for issue in p["issues"]
        )
