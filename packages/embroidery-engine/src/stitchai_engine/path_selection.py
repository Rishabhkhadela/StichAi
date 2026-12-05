"""Explicit selectors for vector boundaries, holes, and skeleton paths."""
from __future__ import annotations
from typing import Iterable, Literal, Sequence
import numpy as np
from .geometry_analysis import zhang_suen_skeletonize
from .segmentation import SegmentationResult
from .vectorization_models import VectorizationResult
from .stitch_generation import StitchSourcePath

class UnsupportedPathSelectionError(ValueError): pass

def _ring(ring):
    pts=tuple((float(x),float(y)) for x,y in ring)
    return pts[:-1] if len(pts)>1 and pts[0]==pts[-1] else pts

def _skeleton_chains(mask):
    skeleton,_,converged=zhang_suen_skeletonize(mask)
    if not converged:raise UnsupportedPathSelectionError("skeleton thinning did not converge")
    nodes={(int(y),int(x)) for y,x in np.argwhere(skeleton)}
    if not nodes:raise UnsupportedPathSelectionError("empty skeleton")
    graph={}
    for y,x in sorted(nodes):
        ns=[]
        for dy in (-1,0,1):
            for dx in (-1,0,1):
                if not (dx or dy):continue
                q=(y+dy,x+dx)
                if q not in nodes:continue
                if dx and dy and ((y,x+dx) in nodes or (y+dy,x) in nodes):continue
                ns.append(q)
        graph[(y,x)]=tuple(sorted(ns))
    unseen=set(nodes); chains=[]
    while unseen:
        seed=min(unseen); comp=set(); stack=[seed]
        while stack:
            p=stack.pop()
            if p in comp:continue
            comp.add(p);stack.extend(graph[p])
        unseen.difference_update(comp)
        degree={p:sum(q in comp for q in graph[p]) for p in comp}
        if any(n>2 for n in degree.values()):raise UnsupportedPathSelectionError("branched skeleton is unsupported")
        ends=sorted(p for p,n in degree.items() if n==1)
        if len(ends) not in (0,2):raise UnsupportedPathSelectionError("ambiguous skeleton endpoint topology")
        is_closed=not ends
        start=ends[0] if ends else min(comp); chain=[start]; prev=None
        while True:
            options=[q for q in graph[chain[-1]] if q in comp and q!=prev]
            if is_closed and start in options and len(chain)==len(comp):break
            options=[q for q in options if q not in chain]
            if not options:break
            nxt=options[0];prev=chain[-1];chain.append(nxt)
            if len(chain)>len(comp):raise UnsupportedPathSelectionError("skeleton traversal exceeded component size")
        if len(chain)!=len(comp):raise UnsupportedPathSelectionError("skeleton component is ambiguous or branched")
        if is_closed and len(chain)<3:raise UnsupportedPathSelectionError("closed skeleton has fewer than three points")
        if not is_closed and len(chain)<2:raise UnsupportedPathSelectionError("skeleton component is too small to stitch")
        chains.append((tuple(chain),is_closed))
    return chains

def select_vector_paths(vectorization:VectorizationResult,segmentation:SegmentationResult|None,*,region_ids:Iterable[str],
                        selection:Literal["exterior","interior","all-boundaries","skeleton"]="exterior",
                        max_paths:int|None=None)->tuple[StitchSourcePath,...]:
    """Only caller-named regions are selected; all-region assignment is never implicit."""
    ids=tuple(dict.fromkeys(region_ids))
    if not ids:raise ValueError("explicit source region IDs are required")
    if selection not in ("exterior","interior","all-boundaries","skeleton"):raise ValueError("unsupported selection mode")
    byid={r.source_region_id:r for r in vectorization.regions}
    missing=sorted(set(ids)-byid.keys())
    if missing:raise ValueError("unknown source region ID(s): "+", ".join(missing))
    raster={} if segmentation is None else {r.region_id:r for cm in segmentation.color_masks for r in cm.regions}
    out=[]
    def append(item):
        out.append(item)
        if max_paths is not None and len(out)>max_paths:raise ValueError(f"selection exceeds max_paths={max_paths}")
    for rid in ids:
        region=byid[rid]
        if region.validation_status=="invalid" or not region.geometry.valid:raise UnsupportedPathSelectionError(f"{rid} has invalid vector geometry")
        if selection!="skeleton":
            for ci,part in enumerate(region.geometry.components):
                rings=[]
                if selection in ("exterior","all-boundaries"):rings.append((f"component-{ci}-exterior",part.exterior_mm))
                if selection in ("interior","all-boundaries"):rings.extend((f"component-{ci}-hole-{hi}",h) for hi,h in enumerate(part.interior_rings_mm))
                for name,ring in rings:
                    append(StitchSourcePath(_ring(ring),True,f"vector:{selection}:{name}",rid,region.color_id))
            continue
        if segmentation is None:raise UnsupportedPathSelectionError("skeleton selection requires raster segmentation")
        source=raster.get(rid)
        if source is None:raise UnsupportedPathSelectionError(f"{rid} source mask unavailable")
        x0,y0,_,_=source.bbox_xywh
        for ci,(chain,closed) in enumerate(_skeleton_chains(source.mask)):
            mm=tuple(vectorization.coordinate_transform.image_to_mm((x0+x+0.5,y0+y+0.5)) for y,x in chain)
            append(StitchSourcePath(mm,closed,f"skeleton:component-{ci}",rid,region.color_id))
    if not out:raise UnsupportedPathSelectionError(f"selection '{selection}' produced no stitch paths")
    return tuple(out)

def user_polyline_path(points_mm:Sequence[Sequence[float]],*,closed=False,color_id=None,source_region_id=None):
    for p in points_mm:
        if len(p)!=2 or any(isinstance(x,bool) for x in p):raise ValueError("user points must be numeric pairs")
    return StitchSourcePath(tuple((float(x),float(y)) for x,y in points_mm),closed,"user-polyline",source_region_id,color_id)
