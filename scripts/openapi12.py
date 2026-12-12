import json
from pathlib import Path

from stitchai_api.main import app

Path("packages/shared-schemas/openapi.json").write_text(
    json.dumps(app.openapi(), indent=2) + "\n"
)
