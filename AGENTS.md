# StitchAI instructions

- Build the proprietary deterministic embroidery engine. Never use another embroidery engine or paid digitizing API as its core.
- AI may recommend stitch strategies; deterministic geometry generates needle paths.
- Keep the engine independent of FastAPI and the frontend.
- Geometry uses millimeters, centered origin, positive Y up; preserve polygon holes and topology.
- Never emit fake outputs or claim planned features work. Never claim production readiness without physical sew-outs.
- Keep secrets out of source control. Do not push to GitHub without explicit owner approval.
- Review and record third-party licenses before introducing dependencies.
- Maintain Windows PowerShell compatibility. Python 3.12 is the target; Python 3.11.7 is acceptable for development, but 3.12 compatibility remains unverified.
- Unit-test every implemented algorithm. Do not train ML before a deterministic baseline exists.
- Keep docs/TASKS.md truthful and distinguish implemented from planned features.
- Current implemented scope: image preprocessing, deterministic raster color segmentation, a segmentation CLI and debug artifact generation. Stitch geometry, frontend, billing, persistence, ML, STAI editing, preview, and machine encoders remain planned.
