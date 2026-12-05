"""CLI and coordinate-accurate diagnostics for running stitch paths."""
from __future__ import annotations
import argparse,json,math,time,tracemalloc
from dataclasses import asdict,replace
from pathlib import Path
from PIL import Image,ImageDraw
from .image import load_image
from .models import PreprocessConfig
from .segmentation import SegmentationConfig,segment_image
from .vectorization import vectorize_segmentation
from .vectorization_models import VectorizationConfig,VectorizationResult
from .path_selection import select_vector_paths,user_polyline_path
from .stitch_generation import StitchComplexityError,generate_running_stitches
from .stitch_models import RunningStitchConfig
from .stitch_validation import validate_stitch_paths
from .vectorization_cli import _process_peak_working_set
_MANIFEST=".stitchai_phase4_manifest.json"
_ARTIFACTS=("original.png","vector_preview.svg","selected_paths.svg","running_stitches.svg","needle_points.png",
"stitch_directions.png","stitch_length_heatmap.png","stitch_paths.json","stitch_statistics.json","validation_report.json")

def build_parser():
    p=argparse.ArgumentParser(description="Generate deterministic local running-stitch paths.")
    p.add_argument("--input",type=Path,help="PNG/JPEG artwork; required as source preview for vector JSON")
    p.add_argument("--vector-json",type=Path,help="existing Phase 3 vectorization result JSON")
    p.add_argument("--polyline-json",type=Path,help="explicit JSON points_mm path")
    g=p.add_mutually_exclusive_group()
    g.add_argument("--region-id",action="append",help="explicit vector source region ID; repeat or comma-separate")
    g.add_argument("--all-regions",action="store_true",help="explicitly select all vector regions, subject to limits")
    p.add_argument("--list-regions",action="store_true",help="list IDs and exit without stitch generation")
    p.add_argument("--path-selection",choices=("exterior","interior","all-boundaries","skeleton","polyline"),default="exterior")
    p.add_argument("--strategy",choices=("running","double_running","bean"),default="running")
    p.add_argument("--segmentation-profile",choices=("phase2","vectorization"),default="phase2")
    p.add_argument("--max-colors",type=int);p.add_argument("--merge-delta-e",type=float);p.add_argument("--seed",type=int,default=0)
    p.add_argument("--alpha-threshold",type=int,default=0);p.add_argument("--width-mm",type=float);p.add_argument("--height-mm",type=float)
    p.add_argument("--bounds-mode",choices=("artwork","canvas"),default="artwork")
    p.add_argument("--target-stitch-mm",type=float,default=2.5);p.add_argument("--min-stitch-mm",type=float,default=0.5)
    p.add_argument("--max-stitch-mm",type=float,default=4.0);p.add_argument("--corner-threshold-deg",type=float,default=45.0)
    p.add_argument("--simplify-tolerance-mm",type=float,default=0.2);p.add_argument("--deviation-tolerance-mm",type=float,default=0.25);p.add_argument("--reverse-path",action="store_true")
    p.add_argument("--max-paths",type=int,default=100);p.add_argument("--max-stitches",type=int,default=100_000)
    p.add_argument("--max-vertices",type=int,default=250_000);p.add_argument("--max-regions",type=int,default=1_000)
    p.add_argument("--max-pixels",type=int,default=40_000_000);p.add_argument("--output",type=Path,default=Path("outputs/phase4"))
    return p

def _json(path,data): path.write_text(json.dumps(data,indent=2,sort_keys=True,allow_nan=False)+"\n",encoding="utf-8")

def _cleanup(directory):
    manifest=directory/_MANIFEST
    if not manifest.is_file():return
    try:names=json.loads(manifest.read_text(encoding="utf-8")).get("artifacts",[])
    except (OSError,ValueError,AttributeError):return
    for name in names:
        if isinstance(name,str) and Path(name).name==name and name!=_MANIFEST:
            target=directory/name
            if target.is_file():target.unlink()

def _xyxy_from_transform(transform):
    l,b,w,h=transform.source_bounds_mm
    return l,b,l+w,b+h

def _svg_bounds(xyxy):
    l,b,r,t=xyxy
    return l,b,max(r-l,1e-6),max(t-b,1e-6)

def _svg_header(bounds,title):
    l,b,w,h=bounds
    return ['<svg xmlns="http://www.w3.org/2000/svg" version="1.1"',f' viewBox="{l:.6f} {-b-h:.6f} {w:.6f} {h:.6f}"',
        f' role="img" aria-label="{title}">']

def _write_vector_svg(path,vectors,segmentation):
    palette={} if segmentation is None else {c.candidate.color_id:c.candidate.rgb for c in segmentation.color_masks}
    lines=_svg_header(vectors.coordinate_transform.source_bounds_mm,"Vectorized artwork")
    for region in vectors.regions:
        cmds=[]
        for part in region.geometry.components:
            for ring in (part.exterior_mm,*part.interior_rings_mm):
                pts=" L ".join(f"{x:.6f} {-y:.6f}" for x,y in ring);cmds.append(f"M {pts} Z")
        d=" ".join(cmds)
        if segmentation is None:
            lines.append(f'<path data-region="{region.source_region_id}" d="{d}" fill="none" stroke="#4c6a86" stroke-width="0.12"/>')
        else:
            rgb=palette[region.color_id];fill="#%02x%02x%02x"%tuple(rgb)
            lines.append(f'<path data-region="{region.source_region_id}" d="{d}" fill="{fill}" fill-rule="evenodd"/>')
    lines.append("</svg>");path.write_text("\n".join(lines)+"\n",encoding="utf-8")

def _write_paths_svg(path,sources,bounds,*,stitch_paths=None):
    lines=_svg_header(bounds,"Selected embroidery paths")
    if stitch_paths is None:
        for i,src in enumerate(sources):
            xy=" L ".join(f"{x:.6f} {-y:.6f}" for x,y in src.points_mm)
            lines.append(f'<path data-source="{i}" d="M {xy}{" Z" if src.closed else ""}" fill="none" stroke="#315efb" stroke-width="0.12"/>')
    else:
        for item in stitch_paths:
            xy=" L ".join(f"{p.x_mm:.6f} {-p.y_mm:.6f}" for p in item.needle_positions)
            lines.append(f'<path data-path="{item.path_id}" data-strategy="{item.stitch_type}" d="M {xy}" fill="none" stroke="#d12d65" stroke-width="0.12"/>')
    lines.append("</svg>");path.write_text("\n".join(lines)+"\n",encoding="utf-8")

def _view(paths):
    pts=[p for path in paths for p in path]
    xs=[p[0] for p in pts];ys=[p[1] for p in pts]
    span=max(max(xs)-min(xs),max(ys)-min(ys),1e-6);pad=span*.06
    return min(xs)-pad,min(ys)-pad,max(xs)+pad,max(ys)+pad

def _render(directory,result,cfg):
    positions=[[p.as_tuple() for p in path.needle_positions] for path in result.paths]
    left,bottom,right,top=_view(positions);w=h=1200;margin=40
    scale=min((w-2*margin)/(right-left),(h-2*margin)/(top-bottom))
    def xy(p):return margin+(p[0]-left)*scale,h-margin-(p[1]-bottom)*scale
    images=[Image.new("RGB",(w,h),"white") for _ in range(3)]
    draws=[ImageDraw.Draw(im) for im in images];palette=((38,110,190),(220,55,85),(20,145,105),(135,80,190))
    for pi,path in enumerate(result.paths):
        color=palette[pi%len(palette)];ps=[p.as_tuple() for p in path.needle_positions]
        for i,(a,b) in enumerate(zip(ps,ps[1:])):
            aa,bb=xy(a),xy(b);draws[1].line((aa,bb),fill=color,width=2)
            if i%max(1,len(ps)//80)==0:
                dx,dy=bb[0]-aa[0],bb[1]-aa[1];norm=max(math.hypot(dx,dy),1e-9);ux,uy=dx/norm,dy/norm
                tip=(aa[0]*.35+bb[0]*.65,aa[1]*.35+bb[1]*.65);base=(tip[0]-ux*7,tip[1]-uy*7)
                draws[1].polygon((tip,(base[0]-uy*3,base[1]+ux*3),(base[0]+uy*3,base[1]-ux*3)),fill=color)
            length=math.dist(a,b)
            heat=(35,160,80) if cfg.minimum_length_mm<=length<=cfg.maximum_length_mm else ((235,145,25) if length<cfg.minimum_length_mm else (205,35,35))
            draws[2].line((aa,bb),fill=heat,width=3)
        rad=2 if len(ps)>2000 else 4
        for p in ps:
            x,y=xy(p);draws[0].ellipse((x-rad,y-rad,x+rad,y+rad),fill=color)
    for image,name in zip(images,("needle_points.png","stitch_directions.png","stitch_length_heatmap.png")):image.save(directory/name)

def _ids(args,vectors):
    if args.region_id:return tuple(dict.fromkeys(x.strip() for raw in args.region_id for x in raw.split(",") if x.strip()))
    if args.all_regions:return tuple(r.source_region_id for r in vectors.regions)
    return ()

def _segmentation_config(args):
    colors,delta=(8,10.0) if args.segmentation_profile=="phase2" else (16,0.0)
    return SegmentationConfig(max_colors=colors if args.max_colors is None else args.max_colors,
        color_merge_delta_e=delta if args.merge_delta_e is None else args.merge_delta_e,
        random_seed=args.seed,alpha_threshold=args.alpha_threshold,max_pixels=args.max_pixels)

def _run(args):
    out=args.output.expanduser().resolve();out.mkdir(parents=True,exist_ok=True);_cleanup(out)
    vectors=segmentation=None
    if args.polyline_json:
        if args.input is not None or args.vector_json is not None:raise ValueError("--polyline-json cannot be combined with image/vector input")
        payload=json.loads(args.polyline_json.read_text(encoding="utf-8"))
        if args.path_selection!="polyline":raise ValueError("--polyline-json requires --path-selection polyline")
        pts=payload["points_mm"] if isinstance(payload,dict) else payload
        sources=(user_polyline_path(pts,closed=bool(payload.get("closed",False)) if isinstance(payload,dict) else False,
            color_id=payload.get("color_id") if isinstance(payload,dict) else None,
            source_region_id=payload.get("source_region_id") if isinstance(payload,dict) else None),)
        original=Image.new("RGBA",(1,1),(255,255,255,0));bounds=_svg_bounds(_view([sources[0].points_mm]))
    elif args.vector_json:
        if args.input is None:raise ValueError("--vector-json requires --input for source artwork preview")
        if args.path_selection=="polyline":raise ValueError("--path-selection polyline requires --polyline-json")
        if args.path_selection=="skeleton":raise ValueError("skeleton selection needs raster segmentation; omit --vector-json")
        if args.width_mm is not None or args.height_mm is not None:raise ValueError("vector JSON already stores physical coordinates")
        pre=load_image(args.input,PreprocessConfig(max_pixels=args.max_pixels));original=pre.image.copy()
        vectors=VectorizationResult.from_dict(json.loads(args.vector_json.read_text(encoding="utf-8")))
        if len(vectors.regions)>args.max_regions:raise StitchComplexityError(f"vector JSON has {len(vectors.regions)} regions; limit is {args.max_regions}")
        if args.list_regions:
            for r in vectors.regions:print(f"{r.source_region_id}\t{r.color_id}\t{r.geometry.geometry_type}\t{r.metrics.hole_count} holes")
            return 0
        ids=_ids(args,vectors)
        if not ids:raise ValueError("explicitly select --region-id or --all-regions")
        if len(ids)>args.max_paths:raise StitchComplexityError(f"selected {len(ids)} regions; --max-paths={args.max_paths}")
        sources=select_vector_paths(vectors,None,region_ids=ids,selection=args.path_selection,max_paths=args.max_paths)
        bounds=vectors.coordinate_transform.source_bounds_mm
    else:
        if args.input is None:raise ValueError("--input is required unless --polyline-json is used")
        if args.path_selection=="polyline":raise ValueError("--path-selection polyline requires --polyline-json")
        pre=load_image(args.input,PreprocessConfig(max_pixels=args.max_pixels));original=pre.image.copy()
        segmentation=segment_image(pre,_segmentation_config(args))
        vectors=vectorize_segmentation(segmentation,VectorizationConfig(target_width_mm=args.width_mm,target_height_mm=args.height_mm,
            bounds_mode=args.bounds_mode,max_pixels=args.max_pixels,max_regions=args.max_regions))
        if args.list_regions:
            for r in vectors.regions:print(f"{r.source_region_id}\t{r.color_id}\t{r.geometry.geometry_type}\t{r.metrics.hole_count} holes")
            return 0
        ids=_ids(args,vectors)
        if not ids:raise ValueError("explicitly select --region-id or --all-regions")
        if len(ids)>args.max_paths:raise StitchComplexityError(f"selected {len(ids)} regions; --max-paths={args.max_paths}")
        sources=select_vector_paths(vectors,segmentation,region_ids=ids,selection=args.path_selection,max_paths=args.max_paths)
        bounds=vectors.coordinate_transform.source_bounds_mm
    if len(sources)>args.max_paths:raise StitchComplexityError(f"selected paths exceed --max-paths={args.max_paths}")
    original.save(out/"original.png")
    _write_vector_svg(out/"vector_preview.svg",vectors,segmentation) if vectors is not None else _write_paths_svg(out/"vector_preview.svg",sources,bounds)
    _write_paths_svg(out/"selected_paths.svg",sources,bounds)
    cfg=RunningStitchConfig(strategy=args.strategy,target_length_mm=args.target_stitch_mm,minimum_length_mm=args.min_stitch_mm,
        maximum_length_mm=args.max_stitch_mm,corner_threshold_degrees=args.corner_threshold_deg,
        simplify_tolerance_mm=args.simplify_tolerance_mm,path_deviation_tolerance_mm=args.deviation_tolerance_mm,reverse_path=args.reverse_path,
        max_paths=args.max_paths,max_stitches=args.max_stitches,max_vertices=args.max_vertices)
    tracemalloc.start();start=time.perf_counter()
    generated=generate_running_stitches(sources,cfg);runtime=time.perf_counter()-start
    _,peak=tracemalloc.get_traced_memory();tracemalloc.stop()
    xyxy=_view([[p.as_tuple() for p in item.needle_positions] for item in generated.paths]) if vectors is None else _xyxy_from_transform(vectors.coordinate_transform)
    validation=validate_stitch_paths(generated.paths,cfg,bounds_mm=xyxy)
    generated=replace(generated,validation=validation)
    _write_paths_svg(out/"running_stitches.svg",sources,_svg_bounds(xyxy),stitch_paths=generated.paths)
    _render(out,generated,cfg);_json(out/"stitch_paths.json",generated.to_dict());_json(out/"validation_report.json",asdict(validation))
    _json(out/"stitch_statistics.json",{"strategy":cfg.strategy,"segmentation_profile":args.segmentation_profile if segmentation is not None else None,
        "source_path_count":len(sources),"generated_path_count":len(generated.paths),"stitch_movement_count":generated.total_stitch_count,
        "total_stitched_length_mm":generated.total_stitched_length_mm,"generation_runtime_seconds":runtime,
        "python_tracemalloc_peak_bytes":peak,"process_peak_working_set_bytes":_process_peak_working_set(),
        "memory_scope":"Windows whole-process peak working set plus Python-traced generation allocation; tracemalloc excludes native buffers",
        "configuration":asdict(cfg),"paths":[{"path_id":p.path_id,"source_region_id":p.source_region_id,"color_id":p.color_id,
        "provenance":p.provenance,"statistics":asdict(p.statistics)} for p in generated.paths],
        "validation_passed":validation.passed,"warnings":[asdict(w) for w in generated.warnings]})
    _json(out/_MANIFEST,{"artifacts":list(_ARTIFACTS)})
    print(f"{'PASS' if validation.passed else 'REVIEW'}: {len(sources)} paths, {generated.total_stitch_count} movements, {generated.total_stitched_length_mm:.3f} mm; {out}")
    return 0 if validation.passed else 2

def main(argv=None):
    args=build_parser().parse_args(argv)
    try:return _run(args)
    except (OSError,ValueError,KeyError,TypeError) as exc:
        print(f"ERROR: {exc}");return 1

if __name__=="__main__":raise SystemExit(main())
