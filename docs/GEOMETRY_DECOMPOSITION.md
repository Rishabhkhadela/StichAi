# Geometry decomposition

The slabs-1 algorithm accepts a single valid polygon of up to 512 coordinates. It cuts at distinct x and y vertex coordinates and considers at most 48 cells per axis. A component with many edges or disconnected pieces can be declined. For a small diagonal analytical polygon whose cuts lose exact incidence, the optional constrained triangulation fallback uses existing vertices with compatible Shapely and GEOS. The evidence reports the chosen axis or null for triangulation.

Each proposed piece needs positive area, validity and full source containment. The sum of all piece areas must equal source area within 1e-8 mm² and their union must be topologically equal to the source. Thus a missing counter, an uncovered strip and a compensating overlap cannot cancel unnoticed. Shared edges define adjacency. The smaller valid partition wins with a stable axis tie-break. No piece becomes an independent color or layer.

Diagnostics retain source, color, piece IDs, area, bounds, exterior, neighbors, proposed strategy and actual source strategy. Candidate widths use the narrow axis of each slab. They are conservative hypotheses. A single production fill over the same source avoids double sewing junctions. The engine can mix methods across source regions. Independent mixed-strategy emission inside a single partition remains deferred.

Inspect decomposition.svg next to a case. Gray shows artwork, colored boundaries show validated pieces, magenta outlines mark protected counters, purple edges show bounded skeleton graphs and red dots indicate cuts. Missing graphs or partitions are unmeasured. See geometry_decomposition_report.json and skeleton_graph_report.json.
