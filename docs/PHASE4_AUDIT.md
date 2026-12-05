# Phase 4 audit: running-stitch generation

Updated 2026-12-05. Workspace: Windows, Python 3.11.7, Shapely 2.1.2. Python 3.12 is unverified. This is a deterministic geometry milestone, not a sew-out or production-readiness claim.

## Baseline and implementation

- Phase 3 was committed at `f6e55ae feat(engine): implement vectorization and geometry analysis`; the checkout was clean at that checkpoint.
- Baseline full suite: 73 passed with one pre-existing Starlette/AnyIO BlockingPortal deprecation warning.
- Phase 4 adds shared stitch models, polyline operations, single/double/bean generation, explicit vector selectors, independent validation, and the installed `stitchai-running` CLI.
- Package version is 0.3.0. No runtime dependency, paid API, or third-party embroidery engine was added. The engine has no FastAPI/frontend dependency.
- Phase 2 defaults remain 8 colors/CIE76 10; Phase 3 vectorization remains 16 colors/CIE76 0. The Phase 4 CLI selects and records a profile explicitly.

## Algorithms and contracts

Coordinates are finite absolute millimeters, centered on selected geometry bounds with positive Y up. Source vector rings use Phase 3 pixel-cell boundaries and transforms. Stable path IDs include source geometry, closure, region/color and provenance.

Continuous arc-length resampling chooses integer counts near target, with open endpoints and retained corners as anchors. Defaults: target/min/max 2.5/0.5/4.0 mm, 45-degree corner threshold, 0.2 mm simplification, and 0.25 mm maximum sampled deviation. These are provisional test settings, not universal machine settings. If stitch-length and geometry constraints conflict, source shape is retained and validation fails.

Simplification uses Douglas-Peucker bounded by its tolerance. Deviation is a Shapely line Hausdorff estimate over quarter-segment samples, implemented without a Shapely-version-specific optional method parameter. It is a useful engineering estimate, not an exact continuous Hausdorff proof. Zero simplification preserves source vertices but can retain pixel-scale micro-stitches.

- Single running traverses each base segment once.
- Double running makes a forward pass and a reverse pass. An open path exits at entry; a closed path returns to its entry after both passes. Reversal adds no zero movement.
- Bean expands each base edge as A-to-B, B-to-A, A-to-B; it does not traverse the whole outline three times.
- A 40 mm straight path at 2.5 mm produces 16/32/48 movements and 40/80/120 mm geometric travel for single/double/bean.
- Entry is stored separately from movement destinations. This phase emits STITCH commands only; JUMP/TRIM/COLOR_CHANGE/STOP/END are reserved in the common vocabulary for later work.
- Explicit selectors cover exterior rings, interior rings, all boundaries, user polylines and supported unbranched skeletons. Existing Phase 3 vector result JSON is accepted with its source image; stored physical coordinates are reused and skeleton mode remains raster-dependent. Holes and disconnected components remain separate. Branched or ambiguous skeletons are rejected. Regions are never selected implicitly.
- Validation recomputes movement constraints, continuity, endpoints/closure, corner proximity, deviation, optional bounds, provenance and complexity. Failed paths remain failed; stitch-count limits are checked before large resampling.

## CLI and artifacts

```powershell
python -m pip install -e .\packages\embroidery-engine
stitchai-running --input datasets\synthetic\phase3\concave_L_shape.png --list-regions
stitchai-running --input datasets\synthetic\phase3\concave_L_shape.png --region-id region-... --path-selection exterior --strategy running --width-mm 80 --output outputs\phase4\my-design
python scripts\benchmark_phase4.py
```

Use explicit `--region-id` values, or opt in to bounded `--all-regions`. Existing vector data is supplied with `--vector-json outputs\phase3\<design>\vector_regions.json` plus the source `--input`; vector-only previews use a neutral outline because the Phase 3 vector result does not carry its palette. The fragmented JPEG benchmark selected one largest region; it did not generate stitches for all noisy components.

Per-case artifacts under Git-ignored `outputs/phase4/`: `original.png`, `vector_preview.svg`, `selected_paths.svg`, `running_stitches.svg`, `needle_points.png`, `stitch_directions.png`, `stitch_length_heatmap.png`, `stitch_paths.json`, `stitch_statistics.json`, and `validation_report.json`. Visuals use actual source/generation coordinates. Failed validation returns exit 2 but writes review artifacts. The manifest only removes prior CLI-owned safe basenames.

## Test results

Complete pytest suite: 115 passed, one pre-existing Starlette/AnyIO BlockingPortal deprecation warning on Python 3.11.7. The 42 focused Phase 4 tests pass; the pre-Phase-4 baseline was 73 passed.

## Synthetic benchmark results

Command: `python scripts\benchmark_phase4.py`. The CLI cases use width 40 mm, vectorization profile (16 colors/CIE76 0), target 2.5 mm, minimum 0.25 mm, maximum 4 mm, simplification 0.2 mm and deviation tolerance 0.25 mm. Runtime is generation only. Process memory is Windows whole-process peak working set; Python peak is generation-only tracemalloc and excludes native buffers.

| Case | Segmentation/vector regions | Paths | Movements | Geometric travel (mm) | Runtime (s) | Python peak (B) | Process peak (B) | Validation |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| Concave L logo | 1 / 1 | 1 | 58 | 146.462 | 0.0373 | 269,237 | 60,977,152 | Pass |
| A/B/O/P/R counters | 5 / 5 | 12 | 94 | 195.202 | 0.2886 | 476,705 | 63,053,824 | Review |
| Curved circle outline | 1 / 1 | 2 | 116 | 238.272 | 0.3144 | 895,405 | 63,873,024 | Pass |
| Disconnected same-color shapes | 3 / 3 | 3 | 93 | 138.332 | 0.1165 | 252,655 | 61,816,832 | Review |
| Fragmented JPEG, largest region selected | 560 / 560 | 2 | 59 | 1,344.167 | 0.0902 | 700,069 | 75,239,424 | Review |

The circle's measured maximum deviation was 0.223 mm and it passed. Lettering reached 0.682 mm deviation and failed length/deviation checks. Disconnected artwork reached 0.344 mm deviation. The selected JPEG path had four movements below the 0.25 mm minimum (shortest 0.208 mm). These paths remain visible as invalid review data; defaults are not claimed to suit every logo.

The JSON report is `outputs/phase4/benchmark_report.json`; per-case artifacts are in sibling folders. Numbers are synthetic diagnostics, not customer-quality or service-level guarantees.

## Acceptance and limitations

Implemented and tested: actual coordinates for three strategies, closed/open paths, endpoints, holes, disconnected paths, skeleton branch rejection, explicit selection, complexity rejection, JSON/SVG/PNG outputs, deterministic repeated runs, and scoped repeat cleanup.

Still planned: satin/tatami/underlay, pull compensation, global sequencing/travel, tie-in/out, hoop/machine limits, STAI archive, stitch-accurate preview, DST/PES/EXP/JEF, API integration, customer-logo evaluation, Python 3.12 verification and physical sew-outs. Geometric path length is not thread consumption. No machine-format validity or production readiness is claimed.

Phase 4 is ready for Phase 5 algorithm design. Commercial release remains gated on licensed artwork, machine/material constraints and physical sew-outs.
