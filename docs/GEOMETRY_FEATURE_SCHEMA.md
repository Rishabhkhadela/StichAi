# Geometry schema 1

Each region carries geometry-1. area_mm2, perimeter_mm and bounds_mm use the centered physical frame. Aspect is rotated rectangle length divided by width. Orientation is its longest edge modulo 180 degrees. Compactness is 4πA/P². Convexity uses hull perimeter over perimeter and solidity uses area over hull area. Vertices include closing coordinates. Skeleton length sums graph edges in mm. Branches count graph pixels, not semantic forks. Width and absolute turn arrays give minimum, median and maximum in mm and degrees. Angles describe centerline direction changes. Narrow means estimated width below 0.5 mm. Endpoint count and suitability refer to the source and the selected planning candidate.

Undefined samples are null. Non-satin graph computation is bounded to 500,000 canvas pixels times region count and 100,000 region pixels. Raster estimates depend on resolution. They are advisory. Use the plan validation and quantization reports to decide eligibility.
