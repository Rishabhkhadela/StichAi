# Third-party notices and license review

This file records direct runtime dependencies used by the standalone engine. It is not a substitute for reviewing exact distribution artifacts and transitive dependency notices before commercial release.

| Dependency | Usage | License record | Distribution follow-up |
|---|---|---|---|
| Pillow | PNG/JPEG decoding, EXIF normalization, raster output | Existing dependency; exact installed distribution metadata must be checked at release | Preserve its license and notices in packaged distributions |
| NumPy | Raster arrays, Lab math, deterministic clustering | Existing dependency; BSD-family licensing recorded in prior research; verify exact bundled notices at release | Preserve required notices for the selected wheel/build |
| Shapely `>=2.0,<3` | Validity, repair, simplification, spatial index, geometric measurements | BSD 3-Clause; official docs: https://shapely.readthedocs.io/en/latest/ | Include license text and notices when distributing |
| GEOS | Native geometry library used by Shapely | LGPL; official project license page: https://libgeos.org/ | Inspect whether the chosen Shapely wheel bundles GEOS and satisfy applicable LGPL notice/source/relinking terms for the distribution model |

Phase 3 adds Shapely as the only new runtime dependency. It does not add OpenCV, SciPy, scikit-image, a third-party embroidery engine, a paid API, or a hosted service. The pixel edge tracer, coordinate conventions, raster reconstruction, quality policy, and all stitch planning remain project-owned. This is an engineering record, not legal advice; obtain a distribution-specific license review before shipping commercial binaries.

Phase 5 adds no runtime dependency. It reuses Pillow, NumPy, and Shapely/GEOS already declared for raster work and planar geometry. Shapely `intersection`, `covers`, and STRtree support polygon intervals, containment, and candidate crossing checks; the skeleton graph, cross-section policy, rail correspondence, stitch sequence, and acceptance rules remain project code. The existing Shapely/GEOS commercial-distribution review remains applicable.

## Phase 9

Phase 9 adds no production dependency. The optional benchmark uses pyembroidery 1.5.1 (MIT) as an external reader. Its source and package are excluded from distribution. The DST implementation is project-owned. Public technical notes and the Tajima manual are referenced in DST_FORMAT_SPECIFICATION.md.

## Phase 10 simulation

Simulation reuses Pillow and Shapely. The shipped viewer uses browser Canvas and project-owned TypeScript with no runtime JavaScript dependency or third-party fabric assets. Development measurements used Playwright (Apache-2.0), Chromium (BSD and bundled third-party licenses), and Node type stripping. Browser binaries and development tool packages are excluded from the archives.
