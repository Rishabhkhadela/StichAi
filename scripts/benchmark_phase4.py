"""Run Phase 4 geometry benchmarks on project-owned synthetic artwork."""
from __future__ import annotations
import json,os,subprocess,sys
from pathlib import Path
from PIL import Image,ImageDraw
from stitchai_engine.image import load_image
from stitchai_engine.segmentation import SegmentationConfig,segment_image
from stitchai_engine.vectorization import vectorize_segmentation
from stitchai_engine.vectorization_models import VectorizationConfig

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"outputs"/"phase4"
FIXTURES=ROOT/"datasets"/"synthetic"/"phase3"

def circle_fixture(path:Path):
    path.parent.mkdir(parents=True,exist_ok=True)
    im=Image.new("RGBA",(256,256),(0,0,0,0))
    ImageDraw.Draw(im).ellipse((26,26,230,230),outline=(255,255,255,255),width=12)
    im.save(path)

def ids_for(image:Path,mode:str):
    pre=load_image(image)
    seg=segment_image(pre,SegmentationConfig(max_colors=16,color_merge_delta_e=0))
    vec=vectorize_segmentation(seg,VectorizationConfig(target_width_mm=40,max_regions=1000))
    if mode=="largest":
        selected=[max(vec.regions,key=lambda r:(r.metrics.pixel_area,r.source_region_id)).source_region_id]
    elif mode=="holes":
        selected=[r.source_region_id for r in vec.regions if r.metrics.hole_count]
        if not selected:selected=[r.source_region_id for r in vec.regions]
    else:
        selected=[r.source_region_id for r in vec.regions]
    return selected,seg.statistics.region_count,len(vec.regions),sum(r.metrics.hole_count for r in vec.regions),vec.statistics.geometry_vertex_count

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    circle=OUT/"benchmark_inputs"/"circle_outline.png";circle_fixture(circle)
    cases=[
        ("simple_concave_logo",FIXTURES/"concave_L_shape.png","all","exterior"),
        ("lettering_with_holes",FIXTURES/"letters_A_B_O_P_R_holes.png","holes","all-boundaries"),
        ("curved_outline",circle,"all","all-boundaries"),
        ("disconnected_shapes",FIXTURES/"disconnected_same_color.png","all","exterior"),
        ("jpeg_fragmented_largest_region",FIXTURES/"jpeg_compression_artifacts.jpg","largest","exterior"),
    ]
    rows=[];env=os.environ.copy()
    src=str(ROOT/"packages"/"embroidery-engine"/"src")
    env["PYTHONPATH"]=src+(os.pathsep+env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    for name,image,selection,mode in cases:
        selected,source_regions,vector_regions,holes,vertices=ids_for(image,selection)
        directory=OUT/name
        cmd=[sys.executable,"-m","stitchai_engine.running_cli","--input",str(image),
             "--strategy","running","--segmentation-profile","vectorization","--width-mm","40",
             "--path-selection",mode,"--target-stitch-mm","2.5","--min-stitch-mm","0.25",
             "--max-stitch-mm","4","--simplify-tolerance-mm","0.2","--deviation-tolerance-mm","0.25",
             "--max-paths","100","--max-stitches","100000","--max-regions","1000",
             "--output",str(directory)]
        if selection=="all":cmd.append("--all-regions")
        else:
            for region_id in selected:cmd.extend(("--region-id",region_id))
        completed=subprocess.run(cmd,cwd=ROOT,env=env,text=True,capture_output=True)
        stats_path=directory/"stitch_statistics.json";validation_path=directory/"validation_report.json"
        stats=json.loads(stats_path.read_text(encoding="utf-8")) if stats_path.exists() else {}
        validation=json.loads(validation_path.read_text(encoding="utf-8")) if validation_path.exists() else {}
        rows.append({
            "case":name,"input":str(image.relative_to(ROOT)),"selection_mode":mode,
            "explicit_region_ids":selected,"segmentation_region_count":source_regions,
            "vector_region_count":vector_regions,"vector_hole_count":holes,"vector_vertex_count":vertices,
            "cli_return_code":completed.returncode,"cli_output":completed.stdout.strip(),
            "cli_error":completed.stderr.strip(),"generated_path_count":stats.get("generated_path_count",0),
            "stitch_movement_count":stats.get("stitch_movement_count",0),
            "total_stitched_length_mm":stats.get("total_stitched_length_mm",0),
            "generation_runtime_seconds":stats.get("generation_runtime_seconds"),
            "python_tracemalloc_peak_bytes":stats.get("python_tracemalloc_peak_bytes"),
            "process_peak_working_set_bytes":stats.get("process_peak_working_set_bytes"),
            "validation_passed":validation.get("passed",False),"validation_errors":validation.get("errors",[]),
            "artifact_directory":str(directory.relative_to(ROOT)),
        })
    report={"python":sys.version.split()[0],"segmentation_profile":{"name":"vectorization","max_colors":16,"cie76_delta_e":0},
            "physical_width_mm":40,"cases":rows,
            "limitations":["Synthetic diagnostic only; not a production-quality measure or sew-out.",
                           "Windows process high-water working set includes preprocessing/vectorization and the current CLI process.",
                           "JPEG case explicitly selects only the largest region; no unrestricted fragmented-region stitch generation."]}
    report_path=OUT/"benchmark_report.json";report_path.write_text(json.dumps(report,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    for row in rows:
        print(f"{row['case']}: rc={row['cli_return_code']} paths={row['generated_path_count']} stitches={row['stitch_movement_count']} valid={row['validation_passed']} time={row['generation_runtime_seconds']}")
    print(f"Report: {report_path}")
    return 0 if all(row["cli_return_code"] in (0,2) for row in rows) else 1

if __name__=="__main__":raise SystemExit(main())
