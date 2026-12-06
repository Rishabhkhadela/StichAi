from .image import ImagePreprocessor, ImageValidationError, load_image
from .models import BackgroundMode, ImageFormat, PreprocessConfig, PreprocessResult
from .segmentation import (
    ColorMask, ColorSegmenter, ConnectedRegion, SegmentationComplexityError,
    SegmentationConfig, SegmentationResult, SegmentationStatistics,
    SegmentationWarning, ThreadColorCandidate, rgb_to_lab, segment_image,
)
from .debug import write_debug_artifacts
from .coordinates import BoundsMode, CoordinateTransform
from .geometry_analysis import (
    SkeletonWidthAnalysis, analyze_skeleton_widths, distance_to_pixel_boundary,
    zhang_suen_skeletonize,
)
from .vector_geometry import (
    GeometryConstructionError, PolygonPixelComponent, build_pixel_geometry,
    rasterize_pixel_geometry, trace_pixel_boundary_rings, validate_or_repair_geometry,
)
from .vectorization import vectorize_segmentation
from .vectorization_models import (
    GeometryMetrics, GeometryValidationReport, GeometryWarning, PolygonComponent,
    PolygonGeometry, RegionQualityAssessment, RegionValidation, VectorRegion,
    VectorizationComplexityError, VectorizationConfig, VectorizationGeometryError,
    VectorizationResult, VectorizationStatistics,
)

from .path_geometry import (
    clean_polyline, corner_indices, cumulative_lengths, interpolate_at, path_bounds,
    path_deviation_mm, path_length, point_polyline_distance_mm, resample_polyline, reverse_polyline,
    segment_lengths, simplify_polyline, stable_path_id,
)
from .stitch_models import (
    RunningStitchConfig, RunningStitchResult, StitchCommand, StitchGenerationWarning,
    StitchPath, StitchPathStatistics, StitchPoint, StitchValidationResult,
)
from .stitch_generation import StitchComplexityError, StitchSourcePath, generate_running_stitches
from .path_selection import UnsupportedPathSelectionError, select_vector_paths, user_polyline_path
from .stitch_validation import validate_stitch_paths
from .satin_models import (
    RailCorrespondence, SatinColumn, SatinCrossSection, SatinGenerationWarning, SatinRail,
    SatinStitchConfig, SatinStitchResult, SatinStitchStatistics, SatinSuitabilityAssessment,
    SatinValidationReport,
)
from .satin_centerline import SkeletonComponent, SkeletonGraph, build_skeleton_graph, maximum_turn_degrees, smooth_centerline, tangents_and_normals
from .satin_analysis import assess_satin_suitability
from .satin_geometry import UnsupportedSatinGeometry, automatic_rail_correspondence, explicit_rail_correspondence, polygon_from_components
from .satin_generation import generate_satin_for_region, generate_satin_from_centerline, generate_satin_from_explicit_rails
from .satin_validation import validate_satin_paths

__all__ = [
    "ImagePreprocessor", "ImageValidationError", "load_image", "BackgroundMode",
    "ImageFormat", "PreprocessConfig", "PreprocessResult", "ColorMask",
    "ColorSegmenter", "ConnectedRegion", "SegmentationComplexityError",
    "SegmentationConfig", "SegmentationResult", "SegmentationStatistics",
    "SegmentationWarning", "ThreadColorCandidate", "rgb_to_lab", "segment_image",
    "write_debug_artifacts", "BoundsMode", "CoordinateTransform",
    "SkeletonWidthAnalysis", "analyze_skeleton_widths", "distance_to_pixel_boundary",
    "zhang_suen_skeletonize", "GeometryConstructionError", "PolygonPixelComponent",
    "build_pixel_geometry", "rasterize_pixel_geometry", "trace_pixel_boundary_rings",
    "validate_or_repair_geometry", "vectorize_segmentation", "GeometryMetrics",
    "GeometryValidationReport", "GeometryWarning", "PolygonComponent", "PolygonGeometry",
    "RegionQualityAssessment", "RegionValidation", "VectorRegion",
    "VectorizationComplexityError", "VectorizationConfig", "VectorizationGeometryError",
    "VectorizationResult", "VectorizationStatistics",
    "clean_polyline", "corner_indices", "cumulative_lengths", "interpolate_at",
    "path_bounds", "path_deviation_mm", "path_length", "point_polyline_distance_mm", "resample_polyline",
    "reverse_polyline", "segment_lengths", "simplify_polyline", "stable_path_id",
    "RunningStitchConfig", "RunningStitchResult", "StitchCommand",
    "StitchGenerationWarning", "StitchPath", "StitchPathStatistics", "StitchPoint",
    "StitchValidationResult", "StitchComplexityError", "StitchSourcePath",
    "generate_running_stitches", "UnsupportedPathSelectionError", "select_vector_paths",
    "user_polyline_path", "validate_stitch_paths",
    "RailCorrespondence", "SatinColumn", "SatinCrossSection", "SatinGenerationWarning",
    "SatinRail", "SatinStitchConfig", "SatinStitchResult", "SatinStitchStatistics",
    "SatinSuitabilityAssessment", "SatinValidationReport", "SkeletonComponent", "SkeletonGraph",
    "build_skeleton_graph", "maximum_turn_degrees", "smooth_centerline", "tangents_and_normals",
    "assess_satin_suitability", "UnsupportedSatinGeometry", "automatic_rail_correspondence",
    "explicit_rail_correspondence", "polygon_from_components", "generate_satin_for_region",
    "generate_satin_from_centerline", "generate_satin_from_explicit_rails", "validate_satin_paths",
]
