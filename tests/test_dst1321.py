import math

import pytest
from PIL import Image
from shapely.geometry import LineString, Point, box
from stitchai_api.config import Design, Problem, Settings
from stitchai_api.pipeline import png, process
from stitchai_engine.compact import compact_pass
from stitchai_engine.decomposition import column, partition
from stitchai_engine.image import load_image
from stitchai_engine.layered import Settings as Layer
from stitchai_engine.layered import plan, walk
from stitchai_engine.recovery import exact_segments, full_fill, shortlist
from stitchai_engine.satin_models import SatinStitchConfig
from stitchai_engine.segmentation import SegmentationComplexityError, SegmentationConfig
from stitchai_engine.tatami import generate_tatami, rotate, route
from stitchai_engine.tatami_models import RowInterval, TatamiFillConfig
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


def test_perpendicular_full_fill_keeps_counter_and_rows():
    g = box(0, 0, 12, 10).difference(box(3, 3, 7, 6))
    p = plan(g, "tatami", region="region-a", color="color-b", neighbors=[])
    trial, study = full_fill(g, p, Layer(), [], plan)
    assert study["chosen"] == 90 and trial["coverage"]["top"]["area_ratio"] >= 0.95
    assert exact_segments(g, trial) and trial["profile"]["top_angle"] == 90
    assert rotate(0.3, 0.5, 90) == (-0.5, 0.3)
    assert not shortlist(g, "tatami", Layer(top_angle=15))
    assert not shortlist(g, "tatami", Layer(right=0.1))
    assert not shortlist(box(0, 0, 0.3, 2), "unsupported", Layer())
    assert (
        shortlist(box(0, 0, 140, 12), "tatami", Layer())[0]["error"] == "scanline limit"
    )


def test_near_hole_connector_no_buffer_exception():
    # Row ends flank a slot. Even a one-ULP intrusion forbids the optional leg.
    end = math.nextafter(2, math.inf)
    g = box(0, 0, 6, 6).difference(box(2, 2, 4, 4))
    intervals = [
        RowInterval(0, 0, 0, 1.9, 0, end, True),
        RowInterval(0, 1, 0, 4.1, 0, end, True),
    ]
    line = LineString([(end, 1.9), (end, 4.1)])
    assert not g.covers(line) and g.buffer(1e-9).covers(line)
    assert len(route(intervals, [g], 0, TatamiFillConfig(), "region-a", "color-a")) == 2


def test_vertical_variable_satin_and_hole():
    g = box(0, 0, 3, 20).union(box(3, 4, 3.2, 18))
    result = column(g, "region-a", "color-a", SatinStitchConfig())
    assert result.status == "supported" and result.validation.passed
    assert g.covers(
        LineString([p.as_tuple() for p in result.stitch_paths[0].needle_positions])
    )
    assert (
        column(
            g.difference(box(1, 9, 2, 10)), "region-a", "color-a", SatinStitchConfig()
        )
        is None
    )


def test_running_curvature_retry_and_short_failure():
    ring = Point(0, 0).buffer(1, quad_segs=32).exterior
    p = walk([ring], Layer(), "region-a", "color-a", "running-top")[0]
    assert (
        p.needle_positions[0] == p.needle_positions[-1]
        and p.statistics.maximum_geometry_deviation_mm <= 0.25
    )
    assert all(
        0.5 <= math.dist(a.as_tuple(), b.as_tuple()) <= 7
        for a, b in zip(p.needle_positions, p.needle_positions[1:])
    )
    with pytest.raises(ValueError):
        walk(
            [LineString([(0, 0), (0.1, 0)])],
            Layer(),
            "region-a",
            "color-a",
            "running-top",
        )


def test_pitch_constraints_and_branched_ownership():
    g = box(0, 6, 14, 10).union(box(5, 0, 9, 6))
    assert partition(g, "region-a", "color-a")["verified"]
    p = plan(
        g,
        "tatami",
        cfg=Layer(fill_pitch=0.5, fill_length=2),
        region="region-a",
        color="color-a",
        neighbors=[],
    )
    assert p["status"] == "supported" and exact_segments(g, p)
    with pytest.raises(ValueError):
        Layer(fill_pitch=0.1)
    for c in [Layer(left=0.2, right=0.2), Layer()]:
        q = plan(
            g,
            "tatami",
            cfg=c,
            underlays=["EDGE_WALK"],
            region="region-a",
            color="color-a",
            neighbors=[],
        )
        assert q["neighbor_check"] == "checked"
        assert q["status"] != "supported" or not q["issues"]


def test_infeasible_sliver_keeps_all_source():
    g = box(0, 0, 8, 8).union(box(3, 8, 3.2, 13)).difference(box(3, 2, 6, 6))
    trial = generate_tatami(
        g, TatamiFillConfig(), source_region_id="region-a", color_id="color-a"
    )
    assert trial.status != "supported" and any(not s.filled for s in trial.intervals)
    assert len({i.index for i in trial.intervals}) > 1


def test_guarded_counter_compiles_and_decodes_real_bytes():
    import json
    from pathlib import Path

    from shapely.geometry import shape
    from stitchai_engine.dst_reader import decode
    from stitchai_engine.stai import parse, verify

    raw = Path("datasets/dst1321/development/counter.png").read_bytes()
    report, files = process(raw, Design(width_mm=20, size=256), limits())
    assert (
        report["machine"] == "EXPORTED"
        and report["regions"][0]["guarded_grid"]["chosen"]
    )
    doc = verify(parse(files["design.stai"]))
    g = shape(doc["plans"][0]["original"])
    decoded = decode(files["design.dst"])
    assert decoded["rows"][-1][0] == "END" and len(g.interiors) == 1
    for c, s in zip(
        doc["commands"], json.loads(files["quantization.json"]), strict=True
    ):
        i = s["first_record"]
        assert list(decoded["points"][i + s["record_count"]]) == s["position_units"]
        if c["op"] == "STITCH":
            assert g.covers(
                LineString([(x / 10, y / 10) for x, y in decoded["points"][i : i + 2]])
            )
    with pytest.raises(ValueError):
        decode(files["design.dst"][:-3])


def test_required_color_trim_still_rejected():
    from pathlib import Path

    raw = Path("datasets/dst1321/development/ribbon.png").read_bytes()
    report, files = process(raw, Design(width_mm=22, size=256), limits())
    assert (
        report["quality"] == "SUPPORTED"
        and "trim" in report["reason"]
        and "design.dst" not in files
    )


@pytest.mark.parametrize(
    "file,digest,n,accepted",
    [
        (
            "alternative/four-color.png",
            "c69616939ca2e4c2fcb3a5788654ca667b48ce2c1d7b6972571e4f84f7403409",
            36,
            5,
        ),
        (
            "review-final/candidate.png",
            "6eda24761c286551e6dc35245b339aa35f268de9a5aa80a4082566f8c979f36d",
            69,
            2,
        ),
    ],
)
def test_approved_botanical_bytes_stay_fail_closed(file, digest, n, accepted):
    import hashlib
    import os
    from pathlib import Path

    from stitchai_engine.stai import parse, verify

    root = Path(os.getenv("STITCH1321_ART", "outputs/phase13.2/preliminary_gpu"))
    if not (root / file).is_file():
        pytest.skip("Private owner-approved PNG required")
    raw = (root / file).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == digest
    report, files = process(raw, Design(width_mm=90), limits())
    doc = verify(parse(files["design.stai"]))
    assert report["quality"] == "UNSUPPORTED" and report["machine"] == "REJECTED"
    assert not doc["commands"] and "design.dst" not in files
    assert len(doc["plans"]) == len(report["regions"]) == n
    assert sum(p["status"] == "supported" for p in doc["plans"]) == accepted
    from shapely.geometry import shape

    for p in doc["plans"]:
        if p["layers"]:
            assert exact_segments(shape(p["original"]), p)
