# StitchAI
AI-first embroidery digitizing SaaS with an in-house deterministic engine. Implemented now: Phase 1 preprocessing foundation only. Digitizing, previews and export are planned.

## Windows PowerShell
Requires Python 3.12 target (3.11+ currently supported), Git.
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
If 3.12 is unavailable use `python -m venv .venv`. Engine import: `from stitchai_engine import ImagePreprocessor, PreprocessConfig`. Settings in `.env.example`. No paid API required. See docs/ROADMAP.md and docs/TASKS.md.
