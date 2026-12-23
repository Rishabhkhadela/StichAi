"""Run a clean installation and supervised smoke check outside the owner's tree."""

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def copy_runtime(source, dest):
    for part in (
        "apps/local",
        "packages/embroidery-engine/src",
        "packages/shared-schemas/src",
        "services/local",
        "services/api/stitchai_api",
    ):
        shutil.copytree(
            source / part,
            dest / part,
            ignore=shutil.ignore_patterns(
                "node_modules",
                "__pycache__",
                "*.pyc",
                ".env*",
                "*.sqlite*",
                "*.src",
                "playback.js",
            ),
        )
    for name in (
        "scripts/local.py",
        "scripts/windows_smoke.py",
        "apps/simulator/playback.ts",
        "BUILD_COMMIT",
    ):
        path = source / name
        if name == "BUILD_COMMIT" and not path.exists():
            continue
        target = dest / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8877)
    args = parser.parse_args()
    source = Path(__file__).resolve().parents[1]
    base = Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir()))
    folder = Path(tempfile.mkdtemp(prefix="StitchAI-check-", dir=base))
    app = folder / "app"
    root = folder / "data"
    result = folder / "smoke.json"
    summary = folder / "verification.json"
    info = dict(
        system=platform.system(),
        python=platform.python_version(),
        step="copy",
        status="FAILED",
    )
    print("New diagnostic directory", folder, flush=True)
    try:
        copy_runtime(source, app)
        for step in ("doctor", "setup", "smoke"):
            info["step"] = step
            command = [sys.executable, "-I"]
            if step == "smoke":
                command += ["scripts/windows_smoke.py", "--report", str(result)]
            else:
                command += ["scripts/local.py", step]
            command += ["--root", str(root), "--port", str(args.port)]
            subprocess.run(command, cwd=app, check=True)
        observed = json.loads(result.read_bytes())
        if (
            observed["system"] != info["system"]
            or observed["status"] != "PASS"
            or observed["shutdowns"] != 2
            or observed["decoded_movements"] <= 1
        ):
            raise RuntimeError("incomplete verification")
        info.update(
            status="PASS",
            step="complete",
            windows_verified=observed["system"] == "Windows",
        )
    except (
        OSError,
        RuntimeError,
        subprocess.CalledProcessError,
        ValueError,
        KeyError,
    ) as exc:
        info.update(
            error=type(exc).__name__, exit_code=getattr(exc, "returncode", None)
        )
    finally:
        summary.write_text(json.dumps(info, indent=2), encoding="utf-8")
        print(info["status"], info["step"], summary)
        if result.exists():
            print("Worker report", result)
    return int(info["status"] != "PASS")


if __name__ == "__main__":
    raise SystemExit(main())
