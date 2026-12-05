# StitchAI

StitchAI is an AI-first embroidery digitizing SaaS planned around a proprietary deterministic engine. Current implementation covers PNG/JPEG preprocessing and deterministic color segmentation. It does not generate stitches or machine files.

## Windows PowerShell setup

Python 3.11+ works for development. Python 3.12 is the target and remains unverified on this host.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
python -m pip install -e .\packages\embroidery-engine
python -m pip install -e .\packages\shared-schemas
pytest
uvicorn stitchai_api.main:app --reload --app-dir services/api
```

If Python 3.12 is unavailable, create the environment with `python -m venv .venv`. Engine example:

```python
from stitchai_engine import ImagePreprocessor, ColorSegmenter, SegmentationConfig

prepared = ImagePreprocessor().process("logo.png")
segmentation = ColorSegmenter(SegmentationConfig()).segment(prepared)
```

See [docs/ENGINE_SPECIFICATION.md](docs/ENGINE_SPECIFICATION.md), [docs/ROADMAP.md](docs/ROADMAP.md), and [docs/TASKS.md](docs/TASKS.md). No paid API is required.

## Phase 2 segmentation audit

The engine package includes a command-line batch segmenter and deterministic debug images. After installing the engine, run this in PowerShell:

    python -m stitchai_engine.segmentation_cli --input datasets\synthetic --output outputs\phase2 --recursive

The CLI also installs as stitchai-segment. Each image gets an output directory containing an exact copy of the input, normalized RGBA, quantized preview, individual binary masks, connected-region visualization, palette preview, and statistics.json with warnings and CIE76 threshold comparisons (5, 10, 15 by default). The merge threshold, maximum colors, alpha threshold, minimum color coverage, and minimum component area are configurable. Output is local and ignored by Git.

The default cap is 8 colors and the default CIE76 merge threshold is 10. These are starting values, not thread or fabric calibration. JPEG artifacts can still create extra islands. See docs/PHASE2_AUDIT.md for measured fixture results and limitations.
