"""Millimeter-based tatami configuration, provenance and diagnostic records."""

from dataclasses import dataclass, asdict
import json
import math
from .stitch_models import StitchPath


@dataclass(frozen=True)
class TatamiFillConfig:
    row_spacing: float = 0.4
    target_length: float = 3.0
    minimum_length: float = 0.5
    maximum_length: float = 4.0
    angle: float | None = 0.0
    stagger_cycle: int = 4
    minimum_coverage: float = 0.95
    reverse: bool = False
    max_rows: int = 5000
    max_intervals: int = 20000
    max_stitches: int = 100000
    max_vertices: int = 100000

    def __post_init__(self):
        nums = (
            self.row_spacing,
            self.target_length,
            self.minimum_length,
            self.maximum_length,
            self.minimum_coverage,
        )
        if self.angle is not None:
            nums += (self.angle,)
        if any(type(v) not in (float, int) or not math.isfinite(v) for v in nums):
            raise ValueError("configuration requires finite numbers")
        if not (
            0 < self.minimum_length <= self.target_length <= self.maximum_length
            and self.row_spacing > 0
            and 0 <= self.minimum_coverage <= 1
        ):
            raise ValueError("invalid row, length or coverage constraints")
        if not isinstance(self.reverse, bool) or any(
            type(v) is not int or v < 1
            for v in (
                self.stagger_cycle,
                self.max_rows,
                self.max_intervals,
                self.max_stitches,
                self.max_vertices,
            )
        ):
            raise ValueError("invalid reversal, stagger cycle or complexity limit")


@dataclass(frozen=True)
class RowInterval:
    component: int
    row: int
    index: int
    y: float
    lo: float
    hi: float
    filled: bool
    reason: str = ""


@dataclass(frozen=True)
class FillPath:
    path: StitchPath
    component: int
    # Index into result.intervals for a fill movement. -1 denotes a connector.
    intervals: tuple[int, ...]


@dataclass(frozen=True)
class TatamiFillResult:
    source_region_id: str
    color_id: str
    config: TatamiFillConfig
    status: str
    angle: float | None
    candidates: tuple
    suitability: dict
    intervals: tuple[RowInterval, ...]
    paths: tuple[FillPath, ...]
    coverage: dict
    validation: dict
    statistics: dict

    def to_json(self):
        return json.dumps(asdict(self), sort_keys=True, allow_nan=False)
