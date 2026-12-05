"""Independent structural, geometric, and complexity validation."""
from __future__ import annotations
import math
from typing import Iterable
from .path_geometry import corner_indices,path_deviation_mm,point_polyline_distance_mm,stable_path_id
from .stitch_models import RunningStitchConfig,StitchPath,StitchValidationResult

def validate_stitch_paths(paths:Iterable[StitchPath],config:RunningStitchConfig,*,bounds_mm=None)->StitchValidationResult:
    items=tuple(paths);errors=[];warnings=[];total=sum(len(p.commands) for p in items);maxdev=0.0
    if len(items)>config.max_paths:errors.append(f"path count exceeds {config.max_paths}")
    if total>config.max_stitches:errors.append(f"stitch count exceeds {config.max_stitches}")
    if bounds_mm is not None:
        if len(bounds_mm)!=4 or any(not math.isfinite(x) for x in bounds_mm):raise ValueError("bounds require four finite values")
        if bounds_mm[0]>bounds_mm[2] or bounds_mm[1]>bounds_mm[3]:raise ValueError("invalid bounds order")
    seen=set()
    for path in items:
        pid=path.path_id
        if pid in seen:errors.append(f"{pid}: duplicate path ID")
        seen.add(pid);positions=[p.as_tuple() for p in path.needle_positions]
        if not path.source_region_id:warnings.append(f"{pid}: user path has no vector-region association")
        if len(positions)!=len(path.commands)+1:errors.append(f"{pid}: positions and commands are discontinuous");continue
        lens=[];current=positions[0]
        for i,cmd in enumerate(path.commands):
            if cmd.command_type!="STITCH":errors.append(f"{pid}: unsupported local command {cmd.command_type}")
            if cmd.point is None:errors.append(f"{pid}: movement has no destination");continue
            dest=cmd.point.as_tuple()
            if dest!=positions[i+1]:errors.append(f"{pid}: command destination mismatch")
            lens.append(math.dist(current,dest));current=dest
        z=sum(v<=1e-12 for v in lens);short=sum(v+1e-9<config.minimum_length_mm for v in lens);long=sum(v>config.maximum_length_mm+1e-9 for v in lens)
        if z:errors.append(f"{pid}: {z} zero-length movements")
        if short:errors.append(f"{pid}: {short} movements below minimum")
        if long:errors.append(f"{pid}: {long} movements above maximum")
        try:deviation=path_deviation_mm(path.source_polyline_mm,positions,closed=path.closed)
        except (ValueError,TypeError) as exc:errors.append(f"{pid}: deviation unavailable ({exc})");deviation=0.0
        maxdev=max(maxdev,deviation)
        if deviation>config.path_deviation_tolerance_mm+1e-9:errors.append(f"{pid}: deviation {deviation:.6f} mm exceeds tolerance")
        if config.preserve_corners:
            for i in corner_indices(path.source_polyline_mm,closed=path.closed,minimum_turn_degrees=config.corner_threshold_degrees):
                corner=path.source_polyline_mm[i]
                if not any(math.dist(corner,p)<=1e-8 for p in positions) and point_polyline_distance_mm(corner,positions,closed=path.closed)>config.path_deviation_tolerance_mm+1e-9:errors.append(f"{pid}: required corner exceeded deviation tolerance")
        expected_id=stable_path_id(path.source_polyline_mm,closed=path.closed,source_region_id=path.source_region_id,
            color_id=path.color_id,provenance=f"{path.provenance}:{config.strategy}:reverse={int(config.reverse_path)}")
        if expected_id!=pid:errors.append(f"{pid}: path ID is not source/provenance stable")
        if path.closed and math.dist(positions[0],positions[-1])>1e-9:errors.append(f"{pid}: closed path misses closure")
        if not path.closed:
            if config.strategy=="double_running":
                if math.dist(positions[0],positions[-1])>1e-9:errors.append(f"{pid}: double path does not exit at entry")
            else:
                end=path.source_polyline_mm[0] if config.reverse_path else path.source_polyline_mm[-1]
                if math.dist(positions[-1],end)>1e-8:errors.append(f"{pid}: open endpoint is not preserved")
        if bounds_mm is not None:
            l,b,r,t=bounds_mm
            if any(not (l-1e-9<=x<=r+1e-9 and b-1e-9<=y<=t+1e-9) for x,y in positions):errors.append(f"{pid}: needle point outside bounds")
        stat=path.statistics
        if len(lens)!=stat.stitch_movement_count or len(positions)!=stat.needle_position_count:errors.append(f"{pid}: movement/position statistics mismatch")
        if not math.isclose(math.fsum(lens),stat.total_stitched_length_mm,rel_tol=1e-9,abs_tol=1e-8):errors.append(f"{pid}: total-length statistics mismatch")
    return StitchValidationResult(not errors,tuple(errors),tuple(warnings),maxdev,len(items),total)
