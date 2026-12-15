"""Create the synthetic challenge once. Distribute rasters with provenance, no font binaries."""

import hashlib
import json
import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont


def freeze(root):
    root.mkdir(exist_ok=False)
    font = Path("/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf")
    (root / "LICENSE.txt").write_bytes(
        Path("/usr/share/doc/fonts-noto-core/copyright").read_bytes()
    )
    rows = []
    ink = "#203452"
    gold = "#de8429"
    for name, width in zip(
        "I P g R w ampersand JO eight crescent badge links kite signal crown skyline petals lattice fish planet flag seal gears tower river".split(),
        [
            12,
            26,
            18,
            28,
            34,
            24,
            44,
            16,
            35,
            40,
            52,
            36,
            36,
            50,
            64,
            44,
            60,
            50,
            62,
            38,
            60,
            70,
            36,
            54,
        ],
        strict=True,
    ):
        im = Image.new("RGBA", (144, 144))
        d = ImageDraw.Draw(im)
        source = "StitchAI original geometric fixture"
        if len(rows) < 8:
            symbol = {"ampersand": "&", "eight": "8"}.get(name, name)
            face = ImageFont.truetype(str(font), 95 if len(symbol) == 1 else 80)
            d.text((72, 72), symbol, anchor="mm", fill=ink, font=face)
            source = (
                f"Noto Sans Bold {symbol} OFL LICENSE.txt "
                + hashlib.sha256(font.read_bytes()).hexdigest()
            )
            category = "lettering"
        else:
            category = "logo"
            if name == "crescent":
                d.ellipse((10, 10, 134, 134), ink)
                d.ellipse((40, 2, 145, 121), (0, 0, 0, 0))
            elif name == "badge":
                d.rounded_rectangle((14, 35, 130, 109), 16, ink)
            elif name == "links":
                d.rounded_rectangle((8, 41, 136, 103), 24, outline=ink, width=12)
                category = "outline / protected hole"
            elif name == "kite":
                d.polygon([(12, 65), (75, 17), (132, 65), (75, 130)], ink)
            elif name == "signal":
                for i in range(4):
                    d.rectangle(
                        (17 + 29 * i, 98 - 26 * i, 38 + 29 * i, 120),
                        gold if i == 3 else ink,
                    )
                category = "multicolor"
            elif name == "crown":
                d.polygon(
                    [
                        (13, 34),
                        (43, 75),
                        (72, 21),
                        (98, 76),
                        (130, 34),
                        (115, 119),
                        (28, 119),
                    ],
                    ink,
                )
            elif name == "skyline":
                for i in range(6):
                    d.rectangle((13 + 20 * i, 24 + 23 * (i % 4), 33 + 20 * i, 122), ink)
                    for j in range(3):
                        d.rectangle(
                            (
                                19 + 20 * i,
                                34 + 23 * (i % 4) + 8 * j,
                                25 + 20 * i,
                                38 + 23 * (i % 4) + 8 * j,
                            ),
                            gold,
                        )
                category = "illustration"
            elif name == "petals":
                for i in range(7):
                    x, y = (
                        72 + round(42 * f(i * math.tau / 7))
                        for f in (math.cos, math.sin)
                    )
                    d.ellipse((x - 18, y - 18, x + 18, y + 18), ink)
                d.ellipse((52, 52, 92, 92), gold)
                category = "multicolor"
            elif name == "lattice":
                for i in range(144):
                    x, y = 12 + i % 12 * 10, 12 + i // 12 * 10
                    d.rectangle((x, y, x + 6, y + 6), ink)
                category = "many regions"
            elif name == "fish":
                d.ellipse((11, 34, 105, 110), ink)
                d.polygon([(88, 72), (130, 32), (130, 112)], ink)
                d.ellipse((32, 54, 44, 66), (0, 0, 0, 0))
                category = "counter"
            elif name == "planet":
                d.ellipse((31, 31, 113, 113), ink)
                d.ellipse((6, 55, 138, 89), outline=gold, width=3)
                category = "narrow"
            elif name == "flag":
                d.rectangle((21, 20, 124, 123), ink)
                d.rectangle((21, 20, 124, 71), gold)
            elif name == "seal":
                d.regular_polygon((72, 72, 62), 8, fill=ink)
                d.regular_polygon((72, 72, 48), 8, fill=(0, 0, 0, 0))
            elif name == "gears":
                for x, y in [(45, 45), (93, 94)]:
                    d.regular_polygon((x, y, 36), 9, fill=ink)
                    d.ellipse((x - 16, y - 16, x + 16, y + 16), (0, 0, 0, 0))
                category = "illustration"
            elif name == "tower":
                d.polygon(
                    [
                        (66, 16),
                        (78, 16),
                        (113, 124),
                        (97, 124),
                        (72, 60),
                        (47, 124),
                        (31, 124),
                    ],
                    ink,
                )
                d.rectangle((47, 90, 97, 94), ink)
            else:
                d.line(
                    [(x, 72 + int(36 * math.sin(x / 18))) for x in range(12, 131)],
                    ink,
                    9,
                )
            if len(rows) >= 20:
                category += " JPEG"
                canvas = Image.new("RGB", im.size, "white")
                canvas.paste(im, mask=im.getchannel("A"))
                im = canvas
        dest = root / (name + (".jpg" if im.mode == "RGB" else ".png"))
        im.save(dest, quality=84)
        rows.append(
            dict(
                id=name,
                path=dest.name,
                category=category,
                source=source,
                sha256=hashlib.sha256(dest.read_bytes()).hexdigest(),
                config=dict(width_mm=width, size=192),
            )
        )
    (root / "manifest.json").write_text(json.dumps(rows, indent=2) + "\n")


if __name__ == "__main__":
    freeze(Path("datasets/phase12_6"))
