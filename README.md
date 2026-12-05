# StitchAI

StitchAI is an AI-first embroidery digitizing SaaS built around a proprietary deterministic engine. Implemented scope is safe PNG/JPEG intake, deterministic color segmentation, raster-to-polygon vectorization, geometry diagnostics, and explicit single/double/bean running-stitch paths with local diagnostics. Satin/tatami fills, sequencing, editable STAI, machine encoders, and SaaS product flows remain planned.

## Windows PowerShell setup

Python 3.11.7 is used for development in this workspace. Python 3.12 is the target but has not been verified.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e .\packages\embroidery-engine
python -m pip install -e .\packages\shared-schemas
python -m pip install -e .\services\api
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
