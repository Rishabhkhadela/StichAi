"""Generate once. Release the original raster inputs and license with verified hashes."""

import hashlib
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def freeze(out):
    out.mkdir(exist_ok=False)
    face = Path("/usr/share/fonts/truetype/open-sans/OpenSans-ExtraBold.ttf")
    (out / "LICENSE.txt").write_text(
        Path("/usr/share/doc/fonts-open-sans/copyright").read_text()
        + Path("/usr/share/common-licenses/Apache-2.0").read_text()
    )
    specs = [
        ("B", 24),
        ("D", 32),
        ("q", 17),
        ("S", 18),
        ("two", 16),
        ("r", 11),
        ("GO", 45),
        ("at", 30),
        ("tab", 38),
        ("ticket", 42),
        ("bracket", 29),
        ("zig", 30),
        ("frame", 33),
        ("eclipse", 22),
        ("target", 42),
        ("barrier", 38),
        ("tree", 49),
        ("bicycle", 65),
        ("boat", 50),
        ("windows", 42),
        ("stripe", 31),
        ("stair", 52),
        ("garden", 62),
        ("web", 45),
    ]
    rows = []
    for i, (name, width) in enumerate(specs):
        ink, light = "#29356a", "#f19c38"
        clear = (0, 0, 0, 0)
        im = Image.new("RGBA", (160, 128))
        d = ImageDraw.Draw(im)
        source = "StitchAI original synthetic artwork"
        license = "Original geometric test fixture, dedicated to the public domain under CC0-1.0"
        category = "symbol"
        if i < 8:
            symbol = {"two": "2", "at": "@"}.get(name, name)
            font = ImageFont.truetype(str(face), 76 if name == "GO" else 95)
            d.text((80, 61), symbol, fill=ink, anchor="mm", font=font)
            source = "Open Sans ExtraBold " + symbol + " " + sha(face)
            category = "lettering"
            license = "Apache-2.0, see LICENSE.txt"
        elif name == "tab":
            d.rounded_rectangle((14, 21, 145, 107), 9, ink)
            d.rectangle((14, 77, 145, 107), ink)
            category = "logo"
        elif name == "ticket":
            d.rectangle((10, 26, 150, 102), ink)
            for x in (10, 150):
                d.ellipse((x - 12, 52, x + 12, 76), clear)
            category = "logo"
        elif name == "bracket":
            d.line([(118, 20), (52, 20), (52, 108), (118, 108)], ink, 16)
        elif name == "zig":
            d.line([(21, 99), (58, 35), (101, 93), (142, 28)], ink, 17, joint="curve")
        elif name == "frame":
            d.rounded_rectangle((15, 13, 145, 115), 14, outline=ink, width=18)
            category = "closed contour"
        elif name == "eclipse":
            d.ellipse((22, 8, 134, 120), ink)
            d.ellipse((57, 32, 119, 94), clear)
            category = "protected counter"
        elif name == "target":
            for radius, color in [(54, ink), (37, clear), (24, light)]:
                d.ellipse((80 - radius, 64 - radius, 80 + radius, 64 + radius), color)
            category = "multicolor"
        elif name == "barrier":
            for j in range(4):
                d.polygon(
                    [
                        (12 + j * 31, 101),
                        (39 + j * 31, 27),
                        (58 + j * 31, 27),
                        (31 + j * 31, 101),
                    ],
                    ink if j % 2 else light,
                )
            category = "multicolor"
        elif name == "tree":
            d.rectangle((72, 52, 88, 116), ink)
            for x, y in [(47, 65), (110, 65), (80, 37)]:
                d.ellipse((x - 29, y - 29, x + 29, y + 29), ink)
        elif name == "bicycle":
            for x in (38, 122):
                d.ellipse((x - 26, 56, x + 26, 108), outline=ink, width=5)
            d.line(
                [(38, 82), (92, 43), (122, 82), (78, 82), (64, 34), (94, 34)], ink, 5
            )
            category = "illustration"
        elif name == "boat":
            d.polygon([(11, 84), (149, 84), (127, 109), (37, 109)], ink)
            d.polygon([(75, 12), (75, 77), (20, 77)], light)
            d.polygon([(83, 27), (83, 77), (132, 77)], ink)
            category = "illustration"
        elif name == "windows":
            d.rectangle((18, 20, 142, 108), ink)
            for j in range(10):
                for k in range(6):
                    x, y = 27 + 12 * j, 30 + 12 * k
                    d.rectangle((x, y, x + 3, y + 3), clear)
            category = "small details"
        elif name == "stripe":
            d.rectangle((14, 40, 147, 88), ink)
        elif name == "stair":
            for k in range(5):
                d.rectangle((13 + k * 27, 84 - 16 * k, 40 + k * 27, 107), ink)
        elif name == "garden":
            for j in range(10):
                for k in range(8):
                    x, y = 10 + j * 14, 10 + k * 14
                    d.ellipse((x, y, x + 10, y + 10), ink if (k + j) % 2 else light)
        else:
            for j in range(10):
                d.line([(10, 12 + j * 11), (148 - 13 * j, 112)], ink, 3)
        if i >= 20:
            canvas = Image.new("RGB", im.size, "white")
            canvas.paste(im, mask=im.getchannel("A"))
            im = canvas
            category = "JPEG / " + name
        dest = out / (name + (".jpg" if i >= 20 else ".png"))
        im.save(dest, quality=79)
        rows.append(
            dict(
                id=name,
                path=dest.name,
                category=category,
                source=source,
                license=license,
                dimensions_px=list(im.size),
                sha256=sha(dest),
                config=dict(width_mm=width, size=192),
            )
        )
    assert len(set(a["sha256"] for a in rows)) == 24
    (out / "manifest.json").write_text(json.dumps(rows, indent=2) + "\n")


if __name__ == "__main__":
    freeze(Path("datasets/phase12_7"))
