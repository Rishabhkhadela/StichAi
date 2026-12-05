"""Deterministic single, double-running, and bean stitch generation."""
from __future__ import annotations
from dataclasses import dataclass
import math
from statistics import median
from typing import Iterable
from .path_geometry import clean_polyline,path_deviation_mm,path_length,resample_polyline,reverse_polyline,simplify_polyline,stable_path_id
from .stitch_models import *

@dataclass(frozen=True)
class StitchSourcePath:
    points_mm: tuple[tuple[float,float],...]
    closed: bool
    provenance: str
    source_region_id: str|None=None
    color_id: str|None=None
    def __post_init__(self):
        clean_polyline(self.points_mm,closed=self.closed)
        if not self.provenance.strip(): raise ValueError("path provenance required")
        if self.source_region_id is not None and not self.source_region_id.startswith("region-"): raise ValueError("invalid source region ID")
        if self.color_id is not None and not self.color_id.startswith("color-"): raise ValueError("invalid thread color ID")

class StitchComplexityError(ValueError): pass

def _distribution(lengths,cfg):
    bins=((f"<{cfg.minimum_length_mm:.3f} mm",lambda x:x+1e-9<cfg.minimum_length_mm),
          (f"[{cfg.minimum_length_mm:.3f}, {cfg.target_length_mm:.3f}) mm",lambda x:cfg.minimum_length_mm-1e-9<=x<cfg.target_length_mm),
          (f"[{cfg.target_length_mm:.3f}, {cfg.maximum_length_mm:.3f}] mm",lambda x:cfg.target_length_mm<=x<=cfg.maximum_length_mm+1e-9),
          (f">{cfg.maximum_length_mm:.3f} mm",lambda x:x>cfg.maximum_length_mm+1e-9))
    return tuple((label,sum(bool(test(v)) for v in lengths)) for label,test in bins)

def _generate_one(src,cfg):
    original=clean_polyline(src.points_mm,closed=src.closed)
    multiplier={"running":1,"double_running":2,"bean":3}[cfg.strategy]
    lower_bound=max(1,math.ceil(path_length(original,closed=src.closed)/cfg.maximum_length_mm-1e-12))
    if lower_bound*multiplier>cfg.max_stitches:
        raise StitchComplexityError(f"path requires at least {lower_bound*multiplier} movements; limit is {cfg.max_stitches}")
    working=original
    simplify_tol=min(cfg.simplify_tolerance_mm,cfg.path_deviation_tolerance_mm)
    if simplify_tol>0:
        candidate=simplify_polyline(original,simplify_tol,closed=src.closed,preserve_corners=False)
        if len(candidate)>=(3 if src.closed else 2) and path_deviation_mm(original,candidate,closed=src.closed)<=cfg.path_deviation_tolerance_mm+1e-9:
            working=candidate
    base=resample_polyline(working,target_length_mm=cfg.target_length_mm,minimum_length_mm=cfg.minimum_length_mm,
        maximum_length_mm=cfg.maximum_length_mm,closed=src.closed,preserve_corners=cfg.preserve_corners,
        corner_threshold_degrees=cfg.corner_threshold_degrees)
    if cfg.reverse_path: base=reverse_polyline(base,closed=src.closed)
    forward=list(base[1:])
    if src.closed: forward.append(base[0])
    if cfg.strategy=="running": dest=forward
    elif cfg.strategy=="double_running":
        back=(list(reversed(base[1:]))+[base[0]]) if src.closed else list(reversed(base[:-1]))
        dest=forward+back
    else:
        edges=list(zip(base,base[1:]))
        if src.closed: edges.append((base[-1],base[0]))
        dest=[p for a,b in edges for p in (b,a,b)]
    if not dest: raise ValueError("source generated no movements")
    if len(dest)>cfg.max_stitches: raise StitchComplexityError(f"path needs {len(dest)} movements; limit {cfg.max_stitches}")
    entry=StitchPoint(*base[0]); positions=[entry]; commands=[]
    for xy in dest:
        point=StitchPoint(*xy); positions.append(point)
        commands.append(StitchCommand("STITCH",point,src.source_region_id,src.color_id))
    lens=[math.dist(a.as_tuple(),b.as_tuple()) for a,b in zip(positions,positions[1:])]
    deviation=path_deviation_mm(original,base,closed=src.closed)
    zero=sum(d<=1e-12 for d in lens); short=sum(d+1e-9<cfg.minimum_length_mm for d in lens); long=sum(d>cfg.maximum_length_mm+1e-9 for d in lens)
    errors=[]
    if zero:errors.append(f"{zero} zero-length movement(s)")
    if short:errors.append(f"{short} movement(s) shorter than configured minimum")
    if long:errors.append(f"{long} movement(s) longer than configured maximum")
    if deviation>cfg.path_deviation_tolerance_mm+1e-9:errors.append(f"geometry deviation {deviation:.6f} mm exceeds tolerance")
    if src.closed and positions[-1].as_tuple()!=entry.as_tuple():errors.append("closed path did not return to entry")
    if not src.closed and cfg.strategy=="double_running" and positions[-1].as_tuple()!=entry.as_tuple():errors.append("double path did not return to entry")
    expected_end=base[0] if (src.closed or cfg.strategy=="double_running") else base[-1]
    if not src.closed and cfg.strategy!="double_running" and positions[-1].as_tuple()!=expected_end:errors.append("open endpoint was not preserved")
    n=len(lens)
    stats=StitchPathStatistics(len(positions),n,math.fsum(lens),min(lens),max(lens),math.fsum(lens)/n,
        float(median(lens)),_distribution(lens,cfg),short,long,zero,deviation,src.closed,entry,positions[-1])
    provenance=f"{src.provenance}:{cfg.strategy}:reverse={int(cfg.reverse_path)}"
    pid=stable_path_id(original,closed=src.closed,source_region_id=src.source_region_id,color_id=src.color_id,provenance=provenance)
    path=StitchPath(pid,cfg.strategy,src.source_region_id,src.color_id,src.provenance,original,src.closed,
        tuple(positions),tuple(commands),stats)
    return path,tuple(errors)

def generate_running_stitches(paths:Iterable[StitchSourcePath],config:RunningStitchConfig|None=None)->RunningStitchResult:
    """Generate local movement paths; no inter-path travel or encoder commands."""
    cfg=config or RunningStitchConfig(); sources=tuple(paths)
    if not sources:raise ValueError("at least one explicitly selected source path is required")
    if len(sources)>cfg.max_paths:raise StitchComplexityError(f"{len(sources)} paths exceed limit {cfg.max_paths}")
    vertices=sum(len(p.points_mm) for p in sources)
    if vertices>cfg.max_vertices:raise StitchComplexityError(f"{vertices} vertices exceed limit {cfg.max_vertices}")
    result=[]; warnings=[]; errors=[]; total=0; maxdev=0.0
    for src in sources:
        path,problems=_generate_one(src,cfg); total+=path.statistics.stitch_movement_count
        if total>cfg.max_stitches:raise StitchComplexityError(f"movement count exceeds limit {cfg.max_stitches}")
        result.append(path); maxdev=max(maxdev,path.statistics.maximum_geometry_deviation_mm)
        if problems:
            errors.extend(f"{path.path_id}: {x}" for x in problems)
            warnings.append(StitchGenerationWarning("path_validation_failed","; ".join(problems),"error",(path.path_id,)))
    validation=StitchValidationResult(not errors,tuple(errors),(),maxdev,len(result),total)
    return RunningStitchResult(tuple(result),tuple(warnings),validation,cfg.strategy,cfg)
