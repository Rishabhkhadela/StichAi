import json
import math
import pytest

from stitchai_engine.path_geometry import (
    clean_polyline, corner_indices, cumulative_lengths, interpolate_at, path_deviation_mm,
    path_length, resample_polyline, reverse_polyline, simplify_polyline,
)
from stitchai_engine.stitch_generation import StitchComplexityError, StitchSourcePath, generate_running_stitches
from stitchai_engine.stitch_models import RunningStitchConfig, RunningStitchResult, StitchPoint
from stitchai_engine.stitch_validation import validate_stitch_paths


def src(points=((0.0,0.0),(40.0,0.0)),closed=False,region="region-test"):
    return StitchSourcePath(tuple(points),closed,"unit-test",region,"color-test")


@pytest.mark.parametrize(("strategy","count","travel"),[
    ("running",16,40.0),("double_running",32,80.0),("bean",48,120.0)])
def test_40mm_straight_strategy_counts_and_travel(strategy,count,travel):
    result=generate_running_stitches([src()],RunningStitchConfig(strategy=strategy))
    path=result.paths[0]
    assert result.validation.passed
    assert result.total_stitch_count==count
    assert result.total_stitched_length_mm==pytest.approx(travel)
    assert path.statistics.needle_position_count==count+1
    assert path.statistics.zero_length_movement_count==0
    assert path.statistics.minimum_stitch_length_mm==pytest.approx(2.5)
    assert path.statistics.maximum_stitch_length_mm==pytest.approx(2.5)


def test_bean_bounces_on_each_base_segment_not_three_whole_traversals():
    path=generate_running_stitches([src(((0,0),(5,0)))],RunningStitchConfig(strategy="bean")).paths[0]
    coords=[p.as_tuple() for p in path.needle_positions[:7]]
    assert coords==[(0,0),(2.5,0),(0,0),(2.5,0),(5,0),(2.5,0),(5,0)]


def test_open_double_running_exits_at_entry_and_has_continuous_reversal():
    path=generate_running_stitches([src()],RunningStitchConfig(strategy="double_running")).paths[0]
    assert path.statistics.entry_point==path.statistics.exit_point
    assert path.needle_positions[16].as_tuple()==(40.0,0.0)
    assert path.needle_positions[17].as_tuple()==pytest.approx((37.5,0.0))


def test_arc_length_resampling_is_uniform_and_preserves_endpoints():
    points=resample_polyline(((0,0),(40,0)),target_length_mm=2.5,minimum_length_mm=.5,maximum_length_mm=4)
    assert len(points)==17
    assert [b[0]-a[0] for a,b in zip(points,points[1:])]==pytest.approx([2.5]*16)
    assert points[0]==(0.0,0.0) and points[-1]==(40.0,0.0)
    assert cumulative_lengths(points)[-1]==pytest.approx(40)


def test_vertical_and_diagonal_paths_have_expected_length():
    vertical=generate_running_stitches([src(((0,0),(0,10)))])
    diagonal=generate_running_stitches([src(((0,0),(3,4)))])
    assert vertical.paths[0].statistics.total_stitched_length_mm==pytest.approx(10)
    assert diagonal.paths[0].statistics.total_stitched_length_mm==pytest.approx(5)


def test_multi_segment_corner_is_a_needle_penetration():
    points=((0,0),(5,0),(5,5))
    result=generate_running_stitches([src(points)],RunningStitchConfig(target_length_mm=1,minimum_length_mm=.25,maximum_length_mm=2))
    assert (5.0,0.0) in [p.as_tuple() for p in result.paths[0].needle_positions]
    assert result.validation.passed
    assert result.validation.maximum_geometry_deviation_mm==pytest.approx(0)


def test_acute_corner_detection_and_path_geometry_utilities():
    points=((0,0),(2,0),(2.1,2))
    assert 1 in corner_indices(points,minimum_turn_degrees=45)
    assert path_length(points)==pytest.approx(4.00249843945)
    assert interpolate_at(((0,0),(3,4)),2.5)==pytest.approx((1.5,2))
    assert reverse_polyline(((0,0),(1,0),(1,1)))==((1,1),(1,0),(0,0))


def test_closed_rectangle_returns_to_start_without_zero_movements():
    outline=((0,0),(10,0),(10,10),(0,10))
    result=generate_running_stitches([src(outline,True)])
    path=result.paths[0]
    assert path.closed and path.needle_positions[0]==path.needle_positions[-1]
    assert path.statistics.stitch_movement_count==16
    assert path.statistics.total_stitched_length_mm==pytest.approx(40)
    assert path.statistics.zero_length_movement_count==0
    assert result.validation.passed


def test_closed_circle_uses_arc_length_and_stays_on_source():
    circle=tuple((10*math.cos(i*math.tau/32),10*math.sin(i*math.tau/32)) for i in range(32))
    result=generate_running_stitches([src(circle,True)],RunningStitchConfig(target_length_mm=2,minimum_length_mm=.5,maximum_length_mm=3))
    assert result.paths[0].statistics.closed
    assert result.paths[0].statistics.maximum_geometry_deviation_mm<0.25
    assert result.validation.passed


def test_duplicate_vertices_are_removed_and_geometry_is_preserved():
    points=clean_polyline(((0,0),(0,0),(5,0),(5,0),(10,0)))
    assert points==((0.0,0.0),(5.0,0.0),(10.0,0.0))
    assert generate_running_stitches([src(points)]).validation.passed


def test_degenerate_and_nonfinite_paths_are_rejected():
    with pytest.raises(ValueError): clean_polyline(((0,0),(0,0)))
    with pytest.raises(ValueError): StitchPoint(float("nan"),0)
    with pytest.raises(ValueError): src(((0,0),(math.inf,1)))


def test_short_path_below_minimum_is_reported_invalid_not_distorted():
    result=generate_running_stitches([src(((0,0),(.2,0)))])
    assert not result.validation.passed
    assert result.paths[0].statistics.short_stitch_count==1
    assert result.paths[0].needle_positions[-1].as_tuple()==(.2,0)
    assert any("shorter" in w.message for w in result.warnings)


def test_corner_length_conflict_is_reported_and_corner_remains():
    points=((0,0),(.2,0),(.2,3))
    result=generate_running_stitches([src(points)],RunningStitchConfig(target_length_mm=1,minimum_length_mm=.5,maximum_length_mm=2,simplify_tolerance_mm=0))
    assert not result.validation.passed
    assert (.2,0) in [p.as_tuple() for p in result.paths[0].needle_positions]
    assert result.paths[0].statistics.maximum_geometry_deviation_mm==pytest.approx(0)


@pytest.mark.parametrize("kwargs",[
    {"target_length_mm":0},{"minimum_length_mm":-1},{"minimum_length_mm":3,"maximum_length_mm":2},
    {"corner_threshold_degrees":181},{"max_stitches":0},{"path_deviation_tolerance_mm":float("nan")}])
def test_invalid_configuration_is_rejected(kwargs):
    with pytest.raises(ValueError):RunningStitchConfig(**kwargs)


def test_stitch_and_vertex_complexity_limits_reject_instead_of_truncating():
    with pytest.raises(StitchComplexityError):
        generate_running_stitches([src()],RunningStitchConfig(max_stitches=10))
    with pytest.raises(StitchComplexityError):
        generate_running_stitches([src(((0,0),(1,0),(2,0)))],RunningStitchConfig(max_vertices=2))


def test_stable_identifiers_and_repeat_generation_are_deterministic():
    first=generate_running_stitches([src()])
    second=generate_running_stitches([src()])
    reverse=generate_running_stitches([src()],RunningStitchConfig(reverse_path=True))
    assert first.to_json()==second.to_json()
    assert first.paths[0].path_id==second.paths[0].path_id
    assert first.paths[0].path_id!=reverse.paths[0].path_id


def test_json_round_trip_preserves_stitch_result():
    result=generate_running_stitches([src()],RunningStitchConfig(strategy="bean"))
    restored=RunningStitchResult.from_dict(json.loads(result.to_json()))
    assert restored==result


def test_independent_validator_checks_bounds_and_corner_coverage():
    result=generate_running_stitches([src()])
    check=validate_stitch_paths(result.paths,result.config,bounds_mm=(1,-1,41,1))
    assert not check.passed
    assert any("outside bounds" in item for item in check.errors)


def test_simplification_and_deviation_are_bounded():
    dense=((0,0),(1,.01),(2,0),(3,5),(4,5.01),(5,5))
    simple=simplify_polyline(dense,.02,preserve_corners=False)
    assert len(simple)<len(dense)
    assert path_deviation_mm(dense,simple)<.02

def test_dense_raster_steps_are_simplified_within_configured_deviation():
    points=tuple((i*.16,0.0 if i%2==0 else .08) for i in range(11))
    cfg=RunningStitchConfig(target_length_mm=2,minimum_length_mm=.5,maximum_length_mm=3,
                            simplify_tolerance_mm=.1,path_deviation_tolerance_mm=.1)
    result=generate_running_stitches([src(points)],cfg)
    assert result.validation.passed
    assert result.validation.maximum_geometry_deviation_mm<=.1
    assert result.total_stitch_count < len(points)-1

def test_single_point_and_extremely_long_path_fail_safely():
    with pytest.raises(ValueError):
        clean_polyline(((1,1),))
    with pytest.raises(StitchComplexityError,match="at least"):
        generate_running_stitches([src(((0,0),(1_000_000,0)))],
                                  RunningStitchConfig(max_stitches=1000))

def test_deviation_tolerance_failure_is_not_marked_valid():
    circle=tuple((10*math.cos(i*math.tau/16),10*math.sin(i*math.tau/16)) for i in range(16))
    result=generate_running_stitches([src(circle,True)],
       RunningStitchConfig(target_length_mm=3,minimum_length_mm=.1,maximum_length_mm=5,
                           simplify_tolerance_mm=0,path_deviation_tolerance_mm=.001))
    assert not result.validation.passed
    assert result.paths[0].statistics.maximum_geometry_deviation_mm>.001


@pytest.mark.parametrize(("strategy","count","travel"),[
    ("running",16,40.0),("double_running",32,80.0),("bean",48,120.0)])
def test_closed_rectangle_strategies_preserve_closure(strategy,count,travel):
    outline=((0,0),(10,0),(10,10),(0,10))
    result=generate_running_stitches([src(outline,True)],RunningStitchConfig(strategy=strategy))
    path=result.paths[0]
    assert result.validation.passed
    assert path.statistics.stitch_movement_count==count
    assert path.statistics.total_stitched_length_mm==pytest.approx(travel)
    assert path.needle_positions[0]==path.needle_positions[-1]
    assert path.statistics.zero_length_movement_count==0
