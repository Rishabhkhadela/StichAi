"""Reproducibly create non-customer satin-specific raster fixtures."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

OUTPUT = Path(__file__).resolve().parents[1] / "datasets" / "synthetic" / "phase5"


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    red = (210, 28, 42, 255)
    fixtures = {}

    image = Image.new("RGBA", (180, 80), (255, 255, 255, 0))
    ImageDraw.Draw(image).rounded_rectangle((15, 30, 165, 50), radius=6, fill=red)
    fixtures["straight_column.png"] = image

    image = Image.new("RGBA", (180, 150), (255, 255, 255, 0))
    ImageDraw.Draw(image).arc((22, 12, 158, 148), 195, 345, fill=red, width=10)
    fixtures["curved_border.png"] = image

    image = Image.new("RGBA", (180, 80), (255, 255, 255, 0))
    ImageDraw.Draw(image).polygon(((14, 30), (166, 30), (166, 42), (90, 54), (14, 42)), fill=red)
    fixtures["tapered_variable_column.png"] = image

    image = Image.new("RGBA", (100, 100), (255, 255, 255, 0))
    draw = ImageDraw.Draw(image); draw.rectangle((38, 14, 62, 86), fill=red)
    fixtures["simple_letter_stroke_I.png"] = image

    image = Image.new("RGBA", (100, 100), (255, 255, 255, 0))
    draw = ImageDraw.Draw(image); draw.polygon(((18, 84), (50, 15), (82, 84)), fill=red)
    draw.polygon(((50, 40), (38, 70), (62, 70)), fill=(255, 255, 255, 0))
    fixtures["branched_letter_A.png"] = image

    image = Image.new("RGBA", (100, 100), (255, 255, 255, 0))
    draw = ImageDraw.Draw(image); draw.ellipse((14, 18, 86, 82), fill=red); draw.ellipse((32, 34, 68, 66), fill=(255, 255, 255, 0))
    fixtures["letter_O_hole.png"] = image

    image = Image.new("RGBA", (180, 100), (255, 255, 255, 0))
    ImageDraw.Draw(image).rectangle((12, 16, 168, 84), fill=red)
    fixtures["wide_region.png"] = image

    image = Image.new("RGB", (220, 110), (255, 255, 255))
    draw = ImageDraw.Draw(image); draw.rectangle((24, 32, 196, 78), fill=(210, 28, 42))
    draw.ellipse((80, 20, 140, 90), fill=(25, 55, 165)); draw.rectangle((106, 40, 178, 65), fill=(255, 205, 10))
    image.save(OUTPUT / "fragmented_jpeg.jpg", quality=24, optimize=False)
    for name, fixture in fixtures.items():
        fixture.save(OUTPUT / name, optimize=False)
    print(f"Generated {len(fixtures) + 1} Phase 5 raster fixtures in {OUTPUT}")


if __name__ == "__main__":
    main()
