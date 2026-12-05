"""Generate deterministic, synthetic Phase 2 color-segmentation fixtures."""
from pathlib import Path

from PIL import Image, ImageDraw


ROOT = Path(__file__).resolve().parents[1] / "datasets" / "synthetic" / "phase2"
ROOT.mkdir(parents=True, exist_ok=True)


def save_png(name, image):
    image.save(ROOT / name, format="PNG", optimize=False)


def transparent_artwork():
    image = Image.new("RGBA", (128, 96), (231, 17, 199, 0))
    draw = ImageDraw.Draw(image)
    draw.rectangle((12, 18, 48, 78), fill=(255, 255, 255, 255))
    draw.ellipse((66, 16, 116, 66), fill=(28, 85, 205, 255))
    draw.ellipse((79, 29, 103, 53), fill=(231, 17, 199, 0))
    return image


def letters_with_holes():
    image = Image.new("RGBA", (180, 110), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    ink = (25, 35, 55, 255)
    # A: outer polygon, counter, and crossbar.
    draw.polygon([(12, 96), (48, 12), (84, 96)], fill=ink)
    draw.polygon([(33, 67), (48, 33), (63, 67)], fill=(0, 0, 0, 0))
    draw.rectangle((29, 70, 67, 78), fill=ink)
    # O: same thread color, separate component and counter.
    draw.ellipse((102, 16, 170, 96), fill=ink)
    draw.ellipse((117, 32, 155, 80), fill=(0, 0, 0, 0))
    return image


def disconnected_same_color():
    image = Image.new("RGBA", (160, 96), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    thread = (20, 145, 82, 255)
    draw.rectangle((12, 12, 43, 43), fill=thread)
    draw.ellipse((65, 18, 105, 58), fill=thread)
    draw.polygon([(126, 15), (150, 52), (118, 70)], fill=thread)
    return image


def similar_intentional_colors():
    image = Image.new("RGBA", (160, 72), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rectangle((8, 8, 75, 63), fill=(150, 35, 40, 255))
    draw.rectangle((84, 8, 151, 63), fill=(190, 45, 52, 255))
    return image


def jpeg_artifacts():
    image = Image.new("RGB", (192, 128), (250, 250, 248))
    draw = ImageDraw.Draw(image)
    draw.rectangle((8, 10, 66, 116), fill=(190, 35, 48))
    draw.ellipse((63, 22, 132, 91), fill=(22, 145, 72))
    draw.polygon([(133, 112), (157, 20), (184, 112)], fill=(37, 76, 190))
    image.save(ROOT / "jpeg_compression_artifacts.jpg", format="JPEG", quality=34, subsampling=2, optimize=False)


save_png("transparent_artwork.png", transparent_artwork())
save_png("letters_with_holes.png", letters_with_holes())
save_png("disconnected_same_color.png", disconnected_same_color())
save_png("similar_intentional_colors.png", similar_intentional_colors())
jpeg_artifacts()
print(f"Generated five deterministic fixtures in {ROOT}")
