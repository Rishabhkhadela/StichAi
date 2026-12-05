import json
from pathlib import Path
from PIL import Image,ImageDraw
import pytest

from stitchai_engine.segmentation import SegmentationConfig,segment_image
from stitchai_engine.vectorization import vectorize_segmentation
from stitchai_engine.vectorization_models import VectorizationConfig
from stitchai_engine.path_selection import UnsupportedPathSelectionError,select_vector_paths
from stitchai_engine.path_geometry import simplify_polyline
from stitchai_engine.stitch_generation import generate_running_stitches
from stitchai_engine.stitch_models import RunningStitchConfig
from stitchai_engine.running_cli import main

def artwork(kind="ring",size=(32,24)):
    im=Image.new("RGBA",size,(0,0,0,0));d=ImageDraw.Draw(im)
    if kind=="ring":
        d.rectangle((3,3,28,20),fill=(255,255,255,255));d.rectangle((10,8,20,15),fill=(0,0,0,0))
    elif kind=="disconnected":
        d.rectangle((2,4,8,11),fill=(255,255,255,255));d.rectangle((21,4,27,11),fill=(255,255,255,255))
    elif kind=="line":
        d.rectangle((4,9,27,14),fill=(255,255,255,255))
    elif kind=="concave":
        d.polygon(((3,3),(27,3),(27,10),(12,10),(12,20),(3,20)),fill=(255,255,255,255))
    elif kind=="branch":
        d.rectangle((13,2,18,21),fill=(255,255,255,255));d.rectangle((4,9,27,14),fill=(255,255,255,255))
    return im

def pipeline(image):
    seg=segment_image(image,SegmentationConfig(max_colors=4,color_merge_delta_e=0))
    vec=vectorize_segmentation(seg,VectorizationConfig(target_width_mm=float(image.width),max_regions=100))
    return seg,vec

def test_polygon_exterior_and_hole_boundaries_are_explicit_paths():
    seg,vec=pipeline(artwork())
    region=vec.regions[0]
    assert region.metrics.hole_count==1
    paths=select_vector_paths(vec,seg,region_ids=[region.source_region_id],selection="all-boundaries")
    assert len(paths)==2 and all(p.closed for p in paths)
    assert len(paths)==2
    assert any("exterior" in p.provenance for p in paths)
    assert any("hole-" in p.provenance for p in paths)
    generated=generate_running_stitches(paths,RunningStitchConfig(max_paths=4))
    assert generated.validation.passed and len(generated.paths)==2

def test_disconnected_same_color_regions_remain_separate_paths():
    seg,vec=pipeline(artwork("disconnected"))
    assert len(vec.regions)==2
    selected=select_vector_paths(vec,seg,region_ids=[r.source_region_id for r in vec.regions])
    assert len(selected)==2
    result=generate_running_stitches(selected)
    assert len(result.paths)==2
    assert len({p.source_region_id for p in result.paths})==2
    assert all(p.statistics.stitch_movement_count>0 for p in result.paths)

def test_region_selection_requires_known_explicit_ids():
    seg,vec=pipeline(artwork())
    with pytest.raises(ValueError,match="explicit"):
        select_vector_paths(vec,seg,region_ids=[])
    with pytest.raises(ValueError,match="unknown"):
        select_vector_paths(vec,seg,region_ids=["region-does-not-exist"])

def test_unbranched_skeleton_selection_creates_real_centerline():
    seg,vec=pipeline(artwork("line"))
    region=vec.regions[0]
    paths=select_vector_paths(vec,seg,region_ids=[region.source_region_id],selection="skeleton")
    assert paths and all("skeleton" in p.provenance for p in paths)
    assert len(paths[0].points_mm)>=2
    assert generate_running_stitches(paths).validation.passed

def test_branched_skeleton_is_rejected_instead_of_fabricated():
    seg,vec=pipeline(artwork("branch"))
    with pytest.raises(UnsupportedPathSelectionError,match="branched|ambiguous"):
        select_vector_paths(vec,seg,region_ids=[vec.regions[0].source_region_id],selection="skeleton")

def test_cli_writes_actual_diagnostics_and_repeat_cleanup_is_scoped(tmp_path):
    image_path=tmp_path/"counter.png";artwork().save(image_path)
    seg,vec=pipeline(artwork());rid=vec.regions[0].source_region_id
    out=tmp_path/"diagnostics"
    args=["--input",str(image_path),"--region-id",rid,"--path-selection","all-boundaries",
          "--width-mm","32","--output",str(out)]
    assert main(args)==0
    required=("original.png","vector_preview.svg","selected_paths.svg","running_stitches.svg",
      "needle_points.png","stitch_directions.png","stitch_length_heatmap.png","stitch_paths.json",
      "stitch_statistics.json","validation_report.json")
    assert all((out/name).is_file() for name in required)
    data=json.loads((out/"stitch_paths.json").read_text(encoding="utf-8"))
    assert data["validation"]["passed"] and len(data["paths"])==2
    svg=(out/"running_stitches.svg").read_text(encoding="utf-8")
    assert "<path" in svg and " L " in svg
    stale=out/"stale.local";stale.write_text("old")
    outside=tmp_path/"outside.local";outside.write_text("keep")
    (out/".stitchai_phase4_manifest.json").write_text(json.dumps({"artifacts":["stale.local","..\\outside.local"]}),encoding="utf-8")
    assert main(args)==0
    assert not stale.exists() and outside.read_text()=="keep"


def test_concave_polygon_boundary_keeps_reentrant_corner():
    seg,vec=pipeline(artwork("concave"))
    region=vec.regions[0]
    paths=select_vector_paths(vec,seg,region_ids=[region.source_region_id],selection="exterior")
    assert len(paths)==1 and paths[0].closed
    points=paths[0].points_mm
    assert len(points)>=6
    result=generate_running_stitches(paths,RunningStitchConfig(maximum_length_mm=4))
    assert result.validation.passed
    assert result.paths[0].statistics.maximum_geometry_deviation_mm<=.25

def test_cli_accepts_user_authored_polyline_json(tmp_path):
    polyline=tmp_path/"path.json"
    polyline.write_text(json.dumps({"points_mm":[[0,0],[10,0],[10,5]],"closed":False}),encoding="utf-8")
    out=tmp_path/"user-path"
    assert main(["--polyline-json",str(polyline),"--path-selection","polyline","--strategy","double_running",
                 "--output",str(out)])==0
    data=json.loads((out/"stitch_paths.json").read_text(encoding="utf-8"))
    assert data["validation"]["passed"]
    assert data["paths"][0]["source_region_id"] is None
    assert data["paths"][0]["statistics"]["exit_point"]==data["paths"][0]["statistics"]["entry_point"]


def test_cli_consumes_existing_phase3_vector_json(tmp_path):
    image_path=tmp_path/"logo.png";artwork().save(image_path)
    seg,vec=pipeline(artwork());rid=vec.regions[0].source_region_id
    vector_path=tmp_path/"vector.json";vector_path.write_text(vec.to_json(),encoding="utf-8")
    out=tmp_path/"from-vector-json"
    assert main(["--input",str(image_path),"--vector-json",str(vector_path),"--region-id",rid,
                 "--path-selection","all-boundaries","--output",str(out)])==0
    data=json.loads((out/"stitch_paths.json").read_text(encoding="utf-8"))
    assert data["validation"]["passed"] and len(data["paths"])==2
    svg=(out/"vector_preview.svg").read_text(encoding="utf-8")
    assert "<path" in svg and 'fill="none"' in svg

def test_closed_simplification_keeps_threshold_corners():
    ring=((0,0),(1,0),(2,0),(2,1),(2,2),(1,2),(0,2),(0,1))
    simplified=simplify_polyline(ring,1.0,closed=True,preserve_corners=True)
    assert all(p in simplified for p in ((0,0),(2,0),(2,2),(0,2)))
