# StitchAI

StitchAI is an AI-first embroidery digitizing SaaS built around a proprietary deterministic engine. Implemented scope is safe PNG/JPEG intake, deterministic color segmentation, raster-to-polygon vectorization, coordinate transforms, geometry diagnostics, and local debug artifacts. Stitch paths, stitch previews, editable STAI documents, machine encoders, and SaaS product flows remain planned.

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
