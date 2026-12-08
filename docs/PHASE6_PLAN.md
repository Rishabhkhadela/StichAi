# Phase 6 implementation plan

1. Use the verified 158-test baseline at 92af89e. Keep previous diagnostic folders intact.
2. Extend the common stitch type and reuse existing path and command records. Preserve component, row and interval identity for each movement.
3. Clip component-centered scanlines in rotated coordinates, rank bounded angle candidates, subdivide feasible intervals with a staggered lattice, and validate local routing.
4. Independently validate emitted positions and movements and measure raw flat-ended row bands, including overflow and per-component gaps.
5. Expose the engine through a selected-region CLI. Test exact rectangles, defects, topology, resource limits, deterministic output and diagnostic cleanup.
6. Benchmark labeled synthetic cases, compare coverage-union implementations, document evidence, then commit locally after verification.
