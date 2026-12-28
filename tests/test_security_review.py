"""What docs/SECURITY_REVIEW.md says about the picture library stays true."""

import io
import re
from pathlib import Path

import pytest
from PIL import Image
from stitchai_api.config import Problem, Settings
from stitchai_api.pipeline import validate

ROOT = Path(__file__).resolve().parents[1]


def sources():
    for folder in ("packages", "services", "scripts"):
        for path in (ROOT / folder).rglob("*.py"):
            if not {"node_modules", ".venv", "build"} & set(path.parts):
                yield path


def test_no_code_uses_the_faulty_part_of_the_picture_library():
    found = [p for p in sources() if "ImageMath" in p.read_text(encoding="utf8")]
    assert found == []


def test_services_name_the_formats_they_open():
    """A decoder that nobody needs is never offered a stranger's file."""
    for path in sources():
        if "services" not in path.relative_to(ROOT).parts[0]:
            continue
        for call in re.findall(r"Image\.open\([^\n]*", path.read_text(encoding="utf8")):
            assert "formats=" in call, f"{path.name}: {call}"


@pytest.mark.parametrize("kind", ["TIFF", "BMP", "GIF", "WEBP"])
def test_other_picture_formats_are_refused(kind):
    out = io.BytesIO()
    Image.new("RGB", (40, 40), "red").save(out, kind)
    with pytest.raises(Problem, match="INVALID_IMAGE"):
        validate(out.getvalue(), Settings(env="test"))


def test_a_32_bit_tiff_with_the_smallest_number_is_refused():
    out = io.BytesIO()
    Image.new("I", (8, 8), -(2**31)).save(out, "TIFF")
    with pytest.raises(Problem, match="INVALID_IMAGE"):
        validate(out.getvalue(), Settings(env="test"))
