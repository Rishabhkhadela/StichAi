"""The web container gets every shared file that the web app and its tests use."""

import re
from pathlib import Path

ROOT = Path(__file__).parents[1]
WEB = ROOT / "apps" / "web"


def test_the_web_container_copies_each_shared_file():
    used = set()
    for folder in ("app", "src", "tests"):
        for path in (WEB / folder).rglob("*.ts*"):
            text = path.read_text(encoding="utf-8")
            for name in re.findall(r'"((?:\.\./)+[^"]+)"', text):
                target = (path.parent / name).resolve()
                if not target.is_relative_to(WEB.resolve()):
                    found = target if target.suffix else target.with_suffix(".ts")
                    used.add(found.relative_to(ROOT.resolve()).as_posix())
    assert {"apps/local/areas.js", "apps/simulator/playback.ts"} <= used
    recipe = (WEB / "Dockerfile").read_text(encoding="utf-8").split()
    allowed = (WEB / "Dockerfile.dockerignore").read_text(encoding="utf-8").split()
    for name in sorted(used):
        assert name in recipe, f"{name} is not copied by apps/web/Dockerfile"
        assert f"!{name}" in allowed, f"{name} is hidden by Dockerfile.dockerignore"
