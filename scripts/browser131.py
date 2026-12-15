"""Cross-platform browser smoke. Run with the test virtualenv and source PYTHONPATH."""

import os
import sys
import tempfile
from pathlib import Path

if __name__ == "__main__":
    os.environ.pop("STITCHAI_SKETCH_PROVIDER", None)
    if len(sys.argv) > 2:
        import local

        root = Path(sys.argv[3])
        if sys.argv[1] == "start":
            with local.exclusive(root):
                local.serve(root, int(sys.argv[5]), 1, False)
        else:
            local.main()
    else:
        from product_browser129 import run

        from services.local.standalone import Store

        out = Path(sys.argv[1])
        out.mkdir(parents=True, exist_ok=False)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            Store(root)
            run(root, out, [sys.executable, str(Path(__file__).resolve())])
