# StitchAI

## Object digitizing · experimental

Studio can read artwork as lines, columns, fills and layers instead of color regions. Automatic mode keeps every result the region path already completes. [How it works, results and limits](docs/OBJECT_DIGITIZING.md). Nothing has been sewn yet.

## 13.2.2 release qualification · launch blocked

[Release measurements and limitations](docs/RELEASE_1322.md) · [Windows verification](docs/WINDOWS_VERIFY_1322.md) · [Private beta checks](docs/PRIVATE_STAGING_GUIDE.md) · [Frozen evaluation protocol](docs/RELEASE_PROTOCOL.md). The existing sketch and approval workflow remains in place. Studio keeps strict DST compatibility checks. Controller experiments require separate supervision.

## Phase 12.9 · Creative workspace

Start with an idea, save a brief, compare sketches, refine one and explicitly approve it before digitizing. Direct import remains available. Use the [Windows setup and interruption guide](docs/WINDOWS_TROUBLESHOOTING.md) in a new folder. Native Windows acceptance is blocked. Real generation requires a separately installed provider. The local dashboard and existing embroidery editor share the same strict engine. Hosted creative projects remain planned.

[Workflow](docs/CREATIVE_DESIGN_WORKFLOW.md) · [Vision](docs/PRODUCT_VISION.md) · [Architecture](docs/SAAS_ARCHITECTURE.md) · [Engineering audit](docs/PHASE12_9_AUDIT.md) · [Next steps](docs/UPDATED_DEVELOPMENT_ROADMAP.md)

The earlier release instructions below are historical.

## Phase 12.5 · Local Studio

[Engineering audit](docs/PHASE12_5_AUDIT.md) · [Windows execution gate](docs/WINDOWS_RUNTIME_VALIDATION.md) · [Strict grid planning](docs/GLOBAL_MACHINE_GRID_PLANNING.md)

The fixed study yielded 52/144 strict exports. Physical approval and native Windows validation are pending.

Start with [Windows local setup](docs/WINDOWS_LOCAL_SETUP.md) or [Docker-free setup](docs/DOCKER_FREE_SETUP.md). Use Python 3.12 and Node 22 or 24. The standalone app uses SQLite and the same strict conversion pipeline as the hosted Studio. Run the following in PowerShell from the project root.

~~~powershell
.\scripts\doctor-local.ps1
.\scripts\setup-local.ps1
.\scripts\start-local.ps1
~~~

Use .\scripts\stop-local.ps1 in a second shell to stop. Windows execution, hosted infrastructure and physical sew-outs remain unverified. Read [the 12.3 audit](docs/PHASE12_3_AUDIT.md) before evaluating the results. Earlier sections below describe historical milestones.

## Phase 12.1

Use [Windows laptop setup](docs/WINDOWS_SETUP_GUIDE.md) and the [engineering audit](docs/PHASE12_1_AUDIT.md). The current local milestone adds safer private infrastructure, recovery drills, bounded simulation checkpoints and a 20-case artwork baseline. Hosted operation remains pending.

**Phase 12 adds StitchAI Studio.** Use the [setup instructions](docs/LOCAL_DEVELOPMENT_GUIDE.md), [operator guide](docs/STITCHAI_USER_GUIDE.md) and [verification report](docs/PHASE12_AUDIT.md). The private web app connects to the existing engine through FastAPI. Use Node 24 and the supplied lockfile. Hosted services and physical output remain unverified.

StitchAI converts clean PNG and JPEG logos into inspectable embroidery designs using the project’s deterministic engine. Phase 11 adds a private FastAPI workflow, PostgreSQL versions, Redis/Celery workers, verified STAI, strict DST eligibility and offline simulation.

Start with the [local guide](docs/LOCAL_DEVELOPMENT_GUIDE.md), [API examples](docs/API_SPECIFICATION.md) and [Phase 11 audit](docs/PHASE11_AUDIT.md). This is an engineering build. Physical quality, hosted integration and Windows execution still need verification.

## Windows PowerShell setup

Phase 5 was tested on Windows with Python 3.11.7. Phase 5.1 was tested on Linux with Python 3.12.16.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e .\packages\embroidery-engine
python -m pip install -e .\packages\shared-schemas
python -m pip install -e .\services\api
python -m pip install pytest==8.4.2 psutil==7.2.2
python -m pytest -q
```

For development on Python 3.11, replace `py -3.12` with `python`. The engine is independently installable and imports as `stitchai_engine`.

## Phase 2 color segmentation

```powershell
stitchai-segment --input datasets\synthetic --output outputs\phase2 --recursive
```

The segmenter creates per-image preprocessing, quantization, masks, connected-region, palette, and statistics artifacts. Its default color cap is 8 and CIE76 merge threshold is 10; exact settings are configurable.

## Phase 3 vectorization and geometry audit

```powershell
stitchai-vectorize --input datasets\synthetic --output outputs\phase3 --width-mm 80
```

The vectorizer keeps nearby exact colors by default (`--merge-delta-e 0`), derives millimeter coordinates from the selected artwork or canvas bounds, and writes SVG paths plus geometry, topology, quality, and validation reports. Simplification is off by default. `--trace-python-memory` adds Python allocation tracing and runtime overhead. Output is local and Git-ignored.

For a quick single-image run:

```powershell
stitchai-vectorize --input datasets\synthetic\phase3\letters_A_B_O_P_R_holes.png --output outputs\phase3
```

The SVG is a vector diagnostic artifact. It is not an STAI document and contains no needle paths.

## Tests

```powershell
python -m pytest -q
```

See [docs/ENGINE_SPECIFICATION.md](docs/ENGINE_SPECIFICATION.md), [docs/PHASE3_AUDIT.md](docs/PHASE3_AUDIT.md), [docs/ROADMAP.md](docs/ROADMAP.md), and [docs/TASKS.md](docs/TASKS.md) for implemented scope, measured results, and remaining work. No paid API is required. The project is not production-ready; no physical sew-out has been performed.

## Phase 4 running-stitch paths

Install the engine to expose `stitchai-running`:

```powershell
python -m pip install -e .\packages\embroidery-engine
stitchai-running --input datasets\synthetic\phase3\concave_L_shape.png --list-regions
stitchai-running --input datasets\synthetic\phase3\concave_L_shape.png --region-id region-... --path-selection exterior --strategy running --width-mm 80 --output outputs\phase4\my-design
stitchai-running --input datasets\synthetic\phase3\concave_L_shape.png --vector-json outputs\phase3\concave_L_shape\vector_regions.json --region-id region-... --path-selection exterior --output outputs\phase4\from-vectors
```

Use `--list-regions` to inspect stable IDs. Existing Phase 3 vector result JSON can be used with `--vector-json` and its source `--input`; stored physical coordinates are reused, and skeleton mode requires raster segmentation. Selection is explicit: pass `--region-id` values or opt in to bounded `--all-regions`. Modes are exterior, interior, all polygon boundaries, and supported unbranched skeletons. User-authored millimeter paths use `--polyline-json file.json --path-selection polyline`. Branched skeletons are rejected.

Strategies are `running`, `double_running`, and `bean`. Provisional defaults are target/minimum/maximum 2.5/0.5/4.0 mm, simplify 0.2 mm, and maximum deviation 0.25 mm. Infeasible constraints produce a failed report and exit code 2; review artifacts are still written. These are not universal machine settings.

Artifacts under `outputs/phase4/` include the original, vector and selected path SVGs, actual stitch SVG, needle-point/direction/length PNGs, stitch JSON/statistics, and validation report. Paths remain separate; no global order/travel, tie-in/out, trims, or machine encoding are added. Geometric travel is not thread consumption.

Profiles are recorded and explicit: `phase2` uses 8 colors/CIE76 10; `vectorization` uses 16 colors/CIE76 0. Existing CLIs are unchanged. See `docs/PHASE4_AUDIT.md`.

## Phase 5 satin-column generation

Install the engine (the package now exposes `stitchai-satin`) and inspect stable vector-region IDs:

```powershell
python -m pip install -e .\packages\embroidery-engine
stitchai-satin --input datasets\synthetic\phase5\straight_column.png --list-regions --width-mm 30
stitchai-satin --input datasets\synthetic\phase5\straight_column.png --region-id <region-id> --width-mm 30 --output outputs\phase5_1\straight_column
```

Use `--mode automatic` for conservative centerline-normal rail extraction. Existing vector JSON is accepted with its source raster; select the matching segmentation profile (`phase2` or `vectorization`) so source-region IDs match. Explicit millimeter rails can be supplied with `--mode explicit --rails-json file.json`; the file uses `rail_a_mm`, `rail_b_mm`, and can include `polygon: {exterior_mm, holes_mm}`. When a vector region is selected, its polygon is used for containment.

Same-rail spacing defaults to 0.4 mm and alternating progression to 0.2 mm. Stitch lengths default to 0.5–7.0 mm; candidate column width defaults to 1.0–7.0 mm. These are configurable engineering test values. Incompatible widths, stitch lengths, rail correspondence, and containment are reported instead of clamping geometry. Automatic mode rejects branched/closed centerlines, holes, disconnected polygons, ambiguous sections, and over-wide regions. Some curved raster boundaries also fail review because pixel stair-steps create discontinuous rails. Explicit rails remain subject to full segment containment.

`outputs/phase5/` contains the original normalized artwork, actual vector paths, suitability and skeleton views, rails and cross-sections, computed satin stitches, needle points, length/spacing heatmaps, unsupported-region view, columns/paths JSON, statistics, and validation report. Repeated runs remove only manifest-owned artifacts. `python scripts\benchmark_phase5.py` writes the synthetic report and a complete CLI artifact set. Generated outputs are Git-ignored.

The common stitch model now permits `stitch_type: satin` and reuses `STITCH` movements. This does not implement tie-ins, global sequencing/travel, trims, machine encoding, STAI editing, or production validation. See `docs/PHASE5_AUDIT.md` for measured outcomes and remaining limitations.

## Phase 5.1 satin coverage

Run the 30 mm regression with the installed engine from the repository root.

```powershell
stitchai-satin --input datasets/synthetic/phase5/straight_column.png --region-id region-1cb8ea1b4729-00001e-00000f-00000c3b --width-mm 30 --segmentation-profile vectorization --output outputs/phase5_1/straight_column
python -m pytest -q
```

Inspect `coverage_statistics.json` and `coverage_overlay.svg` in the output directory. The CLI returns 0 for supported, 2 for review or unsupported, and 1 for a processing error. A valid path can require review for a terminal gap. The default area target is 0.95 and can be set with `--minimum-coverage`. See [the Phase 5.1 audit](docs/PHASE5_1_AUDIT.md) for all benchmark cases, observed limits, and reproduction commands.

## Phase 6 tatami fill

Install the engine package, then use the following commands from the repository root. Listing regions prints the selection IDs. The CLI accepts multiple selections by repeating `--region-id`.

```sh
python -m pip install -e packages/embroidery-engine
stitchai-tatami --input datasets/synthetic/phase6/rectangle_with_hole.png --width-mm 30 --list-regions
```

Use `--angle 0` for horizontal rows or `--auto-angle` for a bounded candidate search. Results appear under `outputs/phase6/`. Exit 0 indicates all selected regions are supported, 2 indicates review or unsupported regions, and 1 indicates an input or processing error. See [the Phase 6 audit](docs/PHASE6_AUDIT.md) for reproduction commands, analytical results and limitations.

## Phase 7 local layered plans

Install the engine from `packages/embroidery-engine` to register `stitchai-underlay`. The planner retains source polygons and original needle paths, generates a compensated top and orders selected foundation layers beneath it. See [the Phase 7 audit](docs/PHASE7_AUDIT.md) for measured references, profile settings and CLI examples.

## Global stitch sequencing

Install the engine with `python -m pip install -e packages/embroidery-engine`. Pass one or more Phase 7 layered plans to `stitchai-sequence` using a separate `--input` for each file. The output contains source-order and optimized command streams, travel decisions, independent replay results and geometry previews.

```sh
stitchai-sequence --input outputs/phase7/center/layered_stitch_plan.json --output outputs/phase8/cli-center
```

See [the Phase 8 audit](docs/PHASE8_AUDIT.md) for analytical measurements, benchmark results, scope and reproduction.

## Native documents and DST export

Install the engine and run the following from the extracted project root.

```sh
python -m pip install -e packages/embroidery-engine
stitchai-export --stai outputs/phase9/basic/design.stai --output outputs/phase9/my-export
stitchai-inspect-dst outputs/phase9/my-export/design.dst
```

For an existing Phase 8 job, supply the original layered plan alongside its command stream. Use the same settings and constraints as the original run. The default profile rejects logical trims. The opt-in three-jump profile requires physical verification.

```sh
stitchai-export --layer outputs/phase7/center/layered_stitch_plan.json --commands outputs/phase8/cli-center/command_stream.json --validation outputs/phase8/cli-center/validation_report.json --trim three-jump --output outputs/phase9/rebuilt-center
```

See [the Phase 9 audit](docs/PHASE9_AUDIT.md) for benchmark results, sample files and sew-out limitations.

## Phase 10 simulation

Open an offline viewer from outputs/phase10 or use the installed stitchai-simulate CLI to load STAI and actual DST files. See [the simulator guide](docs/SIMULATOR_USER_GUIDE.md) and [the Phase 10 audit](docs/PHASE10_AUDIT.md).


## Phase 12.2

See [the audit](docs/PHASE12_2_AUDIT.md) and [strict grid planning](docs/MACHINE_GRID_PLANNING.md). The original regression set yielded 6 of 20 strict files. Held-back drawings yielded 2 of 16. Physical approval and operational acceptance are pending.

## Phase 12.4 local engineering checkpoint

Start with [Windows setup](docs/WINDOWS_LOCAL_SETUP.md) or [Docker-free setup](docs/DOCKER_FREE_SETUP.md). Standalone Studio uses SQLite and a local worker. The hosted stack is optional for this workflow. See the [current audit](docs/PHASE12_4_AUDIT.md) for digital conversion rates, setup verification and open issues. Native Windows and physical sewing remain unverified. Keep rejected jobs in review.

## Phase 12.7 local evaluation

See [Windows setup](docs/WINDOWS_USER_GUIDE.md) for the lightweight download, full checkout, ordinary PowerShell commands and private data directory. A new installation requires Python 3.12 x64, Node 22 or 24 and npm. Docker and cloud accounts are optional for standalone use. The hosted system retains its original requirements.

The fixed synthetic regression set produced 77 strict exports from 144 inputs. The [audit](docs/PHASE12_7_AUDIT.md) distinguishes these from the 11 of 24 new challenge cases. Native Windows validation and physical approval remain outstanding. See [digital export gates](docs/MACHINE_EXPORT_VALIDATION.md).

## Phase 12.8 local Studio

Select regions across source, segmentation, vector and stitch views. Adjust stitch type, physical settings, underlay and thread color in a new immutable version. Inspect the [region guide](docs/REGION_EDITING_GUIDE.md), [Windows instructions](docs/WINDOWS_USER_GUIDE.md) and [12.8 audit](docs/PHASE12_8_AUDIT.md). The local Studio runs without Docker or hosted credentials. Windows acceptance and physical trials remain outstanding.

### Adaptive digitizing checkpoint

See [adaptive results and reproduction](docs/ADAPTIVE_RECOVERY.md) for development coverage, limitations and the experimental controller split. The strict export profile remains the default.
