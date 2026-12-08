"""Shared, validated machine-independent stitch models."""
from __future__ import annotations
from dataclasses import asdict, dataclass
from typing import Any, Literal
import json, math

StitchType = Literal["running", "double_running", "bean", "satin", "tatami"]
CommandType = Literal["STITCH", "JUMP", "TRIM", "COLOR_CHANGE", "STOP", "END"]

@dataclass(frozen=True)
class StitchPoint:
    x_mm: float
    y_mm: float
    def __post_init__(self):
        if any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) for v in (self.x_mm,self.y_mm)):
            raise ValueError("stitch coordinates must be finite millimeter values")
    def as_tuple(self): return float(self.x_mm),float(self.y_mm)

@dataclass(frozen=True)
class StitchCommand:
    command_type: CommandType
    point: StitchPoint|None=None
    source_region_id: str|None=None
    color_id: str|None=None
    def __post_init__(self):
        if self.command_type not in ("STITCH","JUMP","TRIM","COLOR_CHANGE","STOP","END"): raise ValueError("unsupported command type")
        if self.command_type in ("STITCH","JUMP") and self.point is None: raise ValueError("movement needs a destination")
        if self.source_region_id is not None and not self.source_region_id.startswith("region-"): raise ValueError("invalid source region ID")
        if self.color_id is not None and not self.color_id.startswith("color-"): raise ValueError("invalid thread color ID")

@dataclass(frozen=True)
class StitchPathStatistics:
    needle_position_count: int
    stitch_movement_count: int
    total_stitched_length_mm: float
    minimum_stitch_length_mm: float
    maximum_stitch_length_mm: float
    mean_stitch_length_mm: float
    median_stitch_length_mm: float
    length_distribution: tuple[tuple[str,int],...]
    short_stitch_count: int
    long_stitch_count: int
    zero_length_movement_count: int
    maximum_geometry_deviation_mm: float
    closed: bool
    entry_point: StitchPoint
    exit_point: StitchPoint
    def __post_init__(self):
        counts=(self.needle_position_count,self.stitch_movement_count,self.short_stitch_count,self.long_stitch_count,self.zero_length_movement_count)
        if any(isinstance(n,bool) or not isinstance(n,int) or n<0 for n in counts): raise ValueError("statistics counts must be non-negative integers")
        nums=(self.total_stitched_length_mm,self.minimum_stitch_length_mm,self.maximum_stitch_length_mm,self.mean_stitch_length_mm,self.median_stitch_length_mm,self.maximum_geometry_deviation_mm)
        if any(not math.isfinite(x) or x<0 for x in nums): raise ValueError("statistics must be finite and non-negative")
        if self.stitch_movement_count and self.needle_position_count!=self.stitch_movement_count+1: raise ValueError("positions must include entry plus each movement")

@dataclass(frozen=True)
class StitchGenerationWarning:
    code: str
    message: str
    severity: Literal["info","warning","error"]="warning"
    affected_path_ids: tuple[str,...]=()
    def __post_init__(self):
        if not self.code.strip() or not self.message.strip(): raise ValueError("warning code and message required")
        if self.severity not in ("info","warning","error"): raise ValueError("invalid warning severity")

@dataclass(frozen=True)
class StitchValidationResult:
    passed: bool
    errors: tuple[str,...]=()
    warnings: tuple[str,...]=()
    maximum_geometry_deviation_mm: float=0.0
    validated_path_count: int=0
    validated_stitch_count: int=0
    def __post_init__(self):
        if not math.isfinite(self.maximum_geometry_deviation_mm) or self.maximum_geometry_deviation_mm<0: raise ValueError("invalid maximum deviation")
        if min(self.validated_path_count,self.validated_stitch_count)<0: raise ValueError("negative validation counts")
        if self.passed and self.errors: raise ValueError("passing validation cannot have errors")

@dataclass(frozen=True)
class StitchPath:
    path_id: str
    stitch_type: StitchType
    source_region_id: str|None
    color_id: str|None
    provenance: str
    source_polyline_mm: tuple[tuple[float,float],...]
    closed: bool
    needle_positions: tuple[StitchPoint,...]
    commands: tuple[StitchCommand,...]
    statistics: StitchPathStatistics
    def __post_init__(self):
        if not self.path_id.startswith("stitchpath-"): raise ValueError("invalid path ID")
        if self.stitch_type not in ("running","double_running","bean","satin","tatami"): raise ValueError("invalid strategy")
        if not self.provenance.strip(): raise ValueError("path provenance required")
        if self.source_region_id is not None and not self.source_region_id.startswith("region-"): raise ValueError("invalid region ID")
        if self.color_id is not None and not self.color_id.startswith("color-"): raise ValueError("invalid color ID")
        if len(self.needle_positions)<2 or not self.commands: raise ValueError("path needs entry and movement")
        if any(c.command_type!="STITCH" for c in self.commands): raise ValueError("local running paths only contain STITCH movements")
        if len(self.commands)!=self.statistics.stitch_movement_count: raise ValueError("movement count mismatch")
        if any(not math.isfinite(v) for p in self.source_polyline_mm for v in p): raise ValueError("source points must be finite")

@dataclass(frozen=True)
class RunningStitchConfig:
    strategy: StitchType="running"
    target_length_mm: float=2.5
    minimum_length_mm: float=0.5
    maximum_length_mm: float=4.0
    preserve_corners: bool=True
    corner_threshold_degrees: float=45.0
    simplify_tolerance_mm: float=0.2
    path_deviation_tolerance_mm: float=0.25
    reverse_path: bool=False
    max_paths: int=100
    max_stitches: int=100_000
    max_vertices: int=250_000
    def __post_init__(self):
        if self.strategy not in ("running","double_running","bean"): raise ValueError("strategy must be running, double_running, or bean")
        for name in ("target_length_mm","minimum_length_mm","maximum_length_mm","corner_threshold_degrees","simplify_tolerance_mm","path_deviation_tolerance_mm"):
            v=getattr(self,name)
            if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v): raise ValueError(f"{name} must be finite")
        if self.target_length_mm<=0 or self.minimum_length_mm<0 or self.maximum_length_mm<=0 or self.minimum_length_mm>self.maximum_length_mm: raise ValueError("invalid stitch length constraints")
        if not 0<=self.corner_threshold_degrees<=180 or self.simplify_tolerance_mm<0 or self.path_deviation_tolerance_mm<0: raise ValueError("invalid corner/deviation setting")
        for name in ("max_paths","max_stitches","max_vertices"):
            v=getattr(self,name)
            if isinstance(v,bool) or not isinstance(v,int) or v<1: raise ValueError(f"{name} must be positive")
        if not isinstance(self.preserve_corners,bool) or not isinstance(self.reverse_path,bool): raise ValueError("boolean settings must be boolean")

@dataclass(frozen=True)
class RunningStitchResult:
    paths: tuple[StitchPath,...]
    warnings: tuple[StitchGenerationWarning,...]
    validation: StitchValidationResult
    strategy: StitchType
    config: RunningStitchConfig
    def __post_init__(self):
        if self.strategy!=self.config.strategy: raise ValueError("result strategy must match config")
        if len(self.paths)>self.config.max_paths: raise ValueError("path limit exceeded")
    @property
    def total_stitch_count(self): return sum(p.statistics.stitch_movement_count for p in self.paths)
    @property
    def total_stitched_length_mm(self): return math.fsum(p.statistics.total_stitched_length_mm for p in self.paths)
    def to_dict(self): return asdict(self)
    def to_json(self,*,indent=2): return json.dumps(self.to_dict(),sort_keys=True,indent=indent,allow_nan=False)
    @classmethod
    def from_dict(cls,payload:dict[str,Any]):
        d=dict(payload); d["config"]=RunningStitchConfig(**d["config"])
        d["warnings"]=tuple(StitchGenerationWarning(**{**x,"affected_path_ids":tuple(x.get("affected_path_ids",()))}) for x in d["warnings"])
        paths=[]
        for raw in d["paths"]:
            x=dict(raw); x["needle_positions"]=tuple(StitchPoint(**p) for p in x["needle_positions"])
            x["commands"]=tuple(StitchCommand(c["command_type"],None if c["point"] is None else StitchPoint(**c["point"]),c.get("source_region_id"),c.get("color_id")) for c in x["commands"])
            s=dict(x["statistics"]); s["entry_point"]=StitchPoint(**s["entry_point"]); s["exit_point"]=StitchPoint(**s["exit_point"])
            s["length_distribution"]=tuple(tuple(v) for v in s["length_distribution"]); x["statistics"]=StitchPathStatistics(**s)
            x["source_polyline_mm"]=tuple(tuple(p) for p in x["source_polyline_mm"]); paths.append(StitchPath(**x))
        d["paths"]=tuple(paths); v=dict(d["validation"]); v["errors"]=tuple(v.get("errors",())); v["warnings"]=tuple(v.get("warnings",())); d["validation"]=StitchValidationResult(**v)
        return cls(**d)
