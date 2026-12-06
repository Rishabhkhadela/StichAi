# Phase 5 audit: proprietary satin-column generation

Audit date: 2026-12-06. Workspace: Windows, Python 3.11.7, Shapely 2.1.2. Python 3.12 remains unverified. Baseline before edits was commit `918192e`, clean working tree, and 115 passing tests. The implementation plan is in `docs/PHASE5_PLAN.md`.

This is a bounded deterministic geometry milestone. It is not universal logo decomposition, a machine file, or production readiness. No physical sew-out was performed.

## Implemented architecture

- `satin_models.py` defines validated configuration, suitability, rail, cross-section, correspondence, column, warning, statistics, validation, and result models. Satin paths reuse the common `StitchPath`, `StitchPoint`, and `STITCH` command system with `stitch_type="satin"`; the running-stitch config remains restricted to its three existing strategies.
- `satin_centerline.py` converts the existing Zhang–Suen skeleton into a deterministic graph, suppresses diagonal shortcuts when orthogonal skeleton links exist, orders simple chains, and identifies endpoints, branches and cycles. Tangents/normals are deterministic. Optional smoothing is accepted only when sampled deviation and source-polygon containment pass; otherwise the unsmoothed path is retained.
- `satin_analysis.py` uses ordered rules and existing approximate raster widths. It emits explicit categories and reasons without inventing confidence. Compression labels remain advisory.
- Explicit rails are oriented by endpoint-cost comparison and paired monotonically by normalized arc length through a midpoint station. Different vertex counts and rail lengths are supported.
- Automatic rails intersect centerline-normal sections with the polygon. A section is accepted only when exactly one connected interior interval contains the validated centerline. Interior gaps, invalid tangents, discontinuities, crossing rails, ambiguous intervals, holes, and unsupported topology are rejected. Ambiguous terminal sections may be trimmed inward and the distance is recorded.
- Needle positions include both progression endpoints and alternate rails. The 0.4 mm same-rail setting is checked between every second needle position; the 0.2 mm alternating progression is the longitudinal section spacing. Sampling adapts to observed rail length. No geometry is clamped.
- Independent validation checks the entire stitch segment and needle point against the source polygon, hole intersection, width/length limits, rail and non-adjacent stitch crossings, same-rail spacing, continuity, and configured complexity. Invalid generated review data stays marked review; unsupported inputs produce structured reasons without a needle path.
- The engine adds no runtime dependency or paid service. It uses the existing Pillow, NumPy, Shapely/GEOS stack. Engine code remains independent of FastAPI and the frontend.

## Numerical reference

Fixture: `datasets/synthetic/phase5/straight_reference.json`.

For a 30 mm straight column with 4 mm width, 0.4 mm same-rail spacing, and 0.2 mm alternating progression, the endpoint-inclusive path contains **151 needle positions** and **150 movements**. Each diagonal movement is `sqrt(4^2 + 0.2^2) = 4.0049969 mm`; measured same-rail spacing is 0.400 mm. Every complete segment is covered by the source rectangle. The full JSON result round-trips and repeated results have identical design JSON; runtime/memory observations stay outside the deterministic design result.

The tapered explicit fixture supports unequal rail vertex counts. Its measured widths were 1.000–1.993 mm and its 151 movements passed validation. The exact sinusoidal centerline fixture generated 172 movements, measured mean same-rail spacing 0.399 mm, and passed full-segment containment.

## Synthetic benchmark

Command: `python scripts\benchmark_phase5.py`. Detailed JSON: `outputs/phase5/benchmark_report.json`. The benchmark reports all 12 cases, including unsupported outcomes.

| Case | Mode | Runtime (s) | Movements | Path length (mm) | Result |
|---|---|---:|---:|---:|---|
| Straight 30 × 4 reference | Explicit | 0.126 | 150 | 600.750 | Pass |
| Tapered variable-width rails | Explicit | 0.119 | 151 | 228.552 | Pass |
| Hole-crossing rails | Explicit | 0.125 | 150 | 600.750 | Review; segments cross hole/outside polygon |
| Exact sinusoidal centerline | Automatic centerline | 0.403 | 172 | 688.804 | Pass |
| Straight raster column | Automatic raster | 2.374 | 162 | 901.771 | Pass |
| Curved raster border | Automatic raster | 3.429 | 0 | — | Unsupported; estimated narrow section below 1 mm |
| Tapered raster column | Automatic raster | 2.334 | 0 | — | Unsupported; internal rail discontinuity at 3.384 mm |
| Simple I stroke | Automatic raster | 1.436 | 0 | — | Unsupported; estimated width exceeds 7 mm |
| Branched A artwork | Automatic raster | 1.748 | 0 | — | Unsupported; skeleton branch point |
| O with counter | Automatic raster | 1.914 | 0 | — | Unsupported; closed-loop/hole topology |
| Wide region | Automatic raster | 4.186 | 0 | — | Unsupported; estimated width exceeds 7 mm |
| Fragmented JPEG, one region selected | Automatic raster | 21.150 | 0 | — | Unsupported; complex component/hole geometry |

The straight raster benchmark's stage times were 0.046 s suitability, 0.271 s rail extraction, 0.003 s stitch generation, and 0.126 s validation; full benchmark runtime also includes preprocessing/vectorization and analysis. For the exact sinusoidal curve, rail extraction took 0.254 s, stitch generation 0.003 s, and validation 0.138 s. Explicit straight correspondence took 0.020 s, path generation 0.003 s, and validation 0.097 s. These are one synthetic run on this Windows development host, not latency promises.

Python `tracemalloc` peaks ranged from about 0.17 MB for explicit cases to 19.75 MB for fragmented JPEG analysis. The maximum observed Windows process working-set high-water mark was 67,272,704 bytes (about 64.1 MiB). The process metric is cumulative/high-water, not isolated per-case memory; Python tracing excludes native buffers.

Four of the twelve cases passed validation; eight were review/unsupported and retained in the report. This ratio is a fixture result, not a general success rate. Fragmented JPEG analysis saw 197 vector regions for the selected profile; only one region was evaluated and no attempt was made to create stitches for all fragments.

## CLI and generated artifacts

The package is installed editable as `stitchai-engine 0.4.0`; `stitchai-satin --help` was executed successfully. Example PowerShell commands:

```powershell
stitchai-satin --input datasets\synthetic\phase5\straight_column.png --list-regions --width-mm 30
stitchai-satin --input datasets\synthetic\phase5\straight_column.png --region-id <region-id> --width-mm 30 --output outputs\phase5\straight_column
stitchai-satin --input artwork.png --vector-json outputs\phase3\job\vector_regions.json --region-id <region-id> --mode automatic --output outputs\phase5\job
stitchai-satin --input artwork.png --rails-json rails.json --mode explicit --region-id <region-id> --output outputs\phase5\explicit
```

The straight-column CLI run returned exit code 0 and generated all 18 requested artifacts in `outputs/phase5/straight_column/`: `original.png`, `vector_preview.svg`, `satin_suitability.png`, `centerlines.svg`, `skeleton_graph.png`, `boundary_rails.svg`, `cross_sections.svg`, `rail_correspondence.svg`, `satin_stitches.svg`, `needle_points.png`, `stitch_directions.png`, `stitch_length_heatmap.png`, `rail_spacing_heatmap.png`, `unsupported_regions.png`, `satin_columns.json`, `stitch_paths.json`, `stitch_statistics.json`, and `validation_report.json`. A manifest file is also present. Visuals use actual computed coordinates; output cleanup preserves unrelated files. `outputs/` is ignored by Git.

Synthetic source fixtures are reproducible with `python scripts\generate_phase5_fixtures.py` and stored under `datasets/synthetic/phase5/`. They include straight/curved/tapered columns, a simple I, branched A, O counter, a wide region and fragmented JPEG, plus JSON rail/hole/reference geometry fixtures.

## Acceptance review

| Requirement | Evidence | Result |
|---|---|---|
| Preserve the existing 115-test baseline | Full suite after implementation: 137 passed | Pass; one pre-existing AnyIO deprecation warning |
| Models, JSON, IDs and common stitch system | 14 focused tests; result serialization round trip; stable repeated JSON | Pass |
| Explicit straight and variable-width rails | Straight and taper benchmark cases | Pass |
| Automatic straight and curved supported examples | Straight raster and exact sinusoidal centerline cases | Pass for those documented shapes |
| Unsupported/branched/hole/wide geometry remains explicit | Curved/tapered raster, A, O, wide and JPEG report rows | Pass as safe rejection/review behavior; these cases do not sew |
| Alternating penetrations and spacing | 151/150 analytical reference; 0.400 mm mean same-rail spacing | Pass |
| Full segment containment and hole detection | Straight rectangle pass; hole-crossing fixture fails validation | Pass |
| Rail and stitch crossing checks | Dedicated rejection and non-adjacent-crossing tests | Pass |
| CLI, SVG/PNG/JSON diagnostics and repeat cleanup | Installed entry point; 18 artifacts; CLI repeat test preserves unrelated user file | Pass |
| No new external digitizing API/dependency; engine remains independent | Package and imports reviewed; no dependency added | Pass |
| Production readiness | No sew-outs or machine encoder | Not claimed; future work |

## Limitations and next work

- Raster skeletons, local widths and quality labels are approximate. Pixel stair-steps and caps can create ambiguous or discontinuous rails; the engine rejects those cases rather than smoothing them into plausible-looking output.
- Automatic mode currently supports only a selected simple region with a single ordered open centerline and uniquely valid sections. It does not merge components, split glyphs into columns, or decompose arbitrary concavities. Hole-bearing shapes require explicit rails and still fail if any stitch segment crosses the hole.
- Some SVG diagnostic output may be empty for unsupported geometry; the status/report contains the reason. No satin preview conceals invalid paths.
- Provisional test defaults are not machine/material standards. No tie-ins, tie-offs, travel, sequencing, trims, pull compensation, underlay, tatami, STAI document, DST/PES/EXP/JEF encoder, or physical sew-out is implemented.
- Python 3.12, licensed customer artwork, hoop/machine behavior, and physical sew-outs are unverified.

The bounded Phase 5 implementation is ready for Phase 6 algorithm design, while commercial or production release still requires broader licensed artwork evaluation and physical sew-outs.
