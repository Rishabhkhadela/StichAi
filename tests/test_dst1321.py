import math

import pytest
from PIL import Image
from stitchai_api.config import Design, Problem, Settings
from stitchai_api.pipeline import png, process
from stitchai_engine.compact import compact_pass
from stitchai_engine.image import load_image
from stitchai_engine.segmentation import SegmentationComplexityError, SegmentationConfig
from stitchai_engine.topology import adjacency

from services.local.standalone import limits


def islands(n):
    im = Image.new("RGBA", (160, 160))
    for i in range(n):
        x, y = 8 * (i % 20), 8 * (i // 20)
        im.paste(("red" if i % 2 else "blue"), (x, y, x + 5, y + 5))
    return im


def test_compact_lossless_budget():
    im = islands(96)
    cfg = SegmentationConfig(max_regions=64, color_merge_delta_e=0)
    pre = load_image(png(im))
    seg, info = compact_pass(pre, cfg, 50000)
    assert sum(map(len, info["color_groups"].values())) == 96
    assert info["mask_cells"] == 2400 and info["exposed_edges"] == 1920
    assert len(adjacency(seg)["nodes"]) == 96 and not adjacency(seg)["shared_edges"]
    assert compact_pass(pre, cfg, 1919) is None
    assert (
        compact_pass(
            pre, SegmentationConfig(max_regions=32, color_merge_delta_e=0), 50000
        )
        is None
    )
    assert compact_pass(pre, SegmentationConfig(max_regions=64), 50000) is None
    assert compact_pass(load_image(png(islands(64))), cfg, 50000) is None
    im.putpixel((0, 0), (1, 1, 1, 10))
    assert compact_pass(load_image(png(im)), cfg, 50000) is None
    with pytest.raises(SegmentationComplexityError):
        compact_pass(load_image(png(islands(97))), cfg, 50000)


def test_shared_edges_do_not_alias_over_64():
    im = islands(80)
    for i in range(0, 80, 2):
        x, y = 8 * (i % 20), 8 * (i // 20)
        im.paste("blue", (x + 5, y, x + 8, y + 5))
    seg, _ = compact_pass(
        load_image(png(im)),
        SegmentationConfig(max_regions=64, color_merge_delta_e=0),
        50000,
    )
    graph = adjacency(seg)
    assert len(graph["shared_edges"]) == 40 and all(
        a != b and n == 5 for a, b, n in graph["shared_edges"]
    )


def test_hosted_and_explicit_budget_unchanged():
    for s in (Settings(), limits().model_copy(update=dict(regions=32))):
        with pytest.raises(Problem, match="RESOURCE_LIMIT"):
            process(png(islands(70)), Design(merge_delta=0), s)


def test_exact_vector_and_cropped_graph():
    from stitchai_engine.compact import local_skeleton
    from stitchai_engine.satin_cli import _raster_skeleton
    from stitchai_engine.segmentation import segment_image
    from stitchai_engine.vectorization import vectorize_segmentation
    from stitchai_engine.vectorization_models import (
        VectorizationComplexityError,
        VectorizationConfig,
    )

    im = Image.new("RGBA", (80, 60))
    im.paste("red", (7, 5, 58, 50))
    im.paste((0, 0, 0, 0), (14, 12, 49, 44))
    im.paste("blue", (74, 54, 80, 60))
    seg = segment_image(im)
    with pytest.raises(VectorizationComplexityError):
        vectorize_segmentation(
            seg, VectorizationConfig(target_width_mm=30, max_vertices=30)
        )
    v = vectorize_segmentation(
        seg,
        VectorizationConfig(
            target_width_mm=30, max_vertices=30, compact_collinear=True
        ),
    )
    assert v.supported and v.validation_report.minimum_raster_reconstruction_iou == 1
    assert sum(
        r.actual_holes for r in v.validation_report.regions
    ) == 1 and v.validation_report.maximum_boundary_deviation_px <= math.ulp(80.0)
    for m in seg.color_masks:
        for r in m.regions:
            assert (
                local_skeleton(r, v.coordinate_transform)
                == _raster_skeleton(r, v.coordinate_transform)[:2]
            )
