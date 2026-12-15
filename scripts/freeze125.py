"""Freeze a source-separated set of Liberation Sans glyphs before assessment."""

import hashlib
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

if __name__ == "__main__":
    root = Path("datasets/phase12_5")
    root.mkdir(exist_ok=False)
    path = Path("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf")
    font = ImageFont.truetype(path, 88)
    copyright_text = Path("/usr/share/doc/fonts-liberation/copyright").read_text()
    (root / "LICENSE.txt").write_text(
        copyright_text.split("Files: debian/")[0].rstrip() + "\n"
    )
    rows = []
    for name, symbol in zip(
        "upper-Q upper-G upper-U upper-J lower-a lower-g lower-e lower-o lower-s lower-d number6 number9".split(),
        "QGUJageosd69",
        strict=True,
    ):
        a = Image.new("L", (112, 112))
        ImageDraw.Draw(a).text((56, 56), symbol, font=font, anchor="mm", fill=255)
        assert a.getbbox() and all(0 < v < 112 for v in a.getbbox())
        im = Image.new("RGBA", a.size, "#183548")
        im.putalpha(a)
        file = root / (name + ".png")
        im.save(file)
        rows.append(
            dict(
                id=name,
                path=file.name,
                category="curved glyph / " + name,
                source=f"Liberation Sans Bold U+{ord(symbol):04X}",
                license="LICENSE.txt",
                font_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                sha256=hashlib.sha256(file.read_bytes()).hexdigest(),
                config=dict(width_mm=22, size=192),
            )
        )
    assert len({r["sha256"] for r in rows}) == len(rows)
    (root / "manifest.json").write_text(json.dumps(rows, indent=2) + "\n")
