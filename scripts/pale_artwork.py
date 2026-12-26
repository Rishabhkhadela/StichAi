"""A drawn test picture in which pale paint is hardly brighter than its cloth."""

import io

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


def pale():
    """A shaded bar and leaf, and a petal that is hardly brighter than its cloth."""
    im = Image.new("RGB", (480, 280), (220, 208, 176))
    pen = ImageDraw.Draw(im)
    pen.rectangle([40, 30, 440, 80], fill=(30, 45, 105))
    pen.ellipse([60, 130, 210, 250], fill=(190, 25, 49))
    pen.ellipse([270, 130, 420, 250], fill=(238, 234, 214))
    rgb = np.asarray(im, dtype=np.float32).copy()
    y, x = np.mgrid[0:280, 0:480]
    leaf = ((x - 135) / 75) ** 2 + ((y - 190) / 60) ** 2 < 1
    bar = (y >= 30) & (y <= 80) & (x >= 40) & (x <= 440)
    rgb[leaf] += (0.7 * (x - 135)[leaf])[:, None] * np.array([1, 0.8, 0.6])
    rgb[bar] += (0.25 * (x - 240)[bar])[:, None] * np.array([0.6, 0.8, 1])
    im = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8))
    soft = np.asarray(im.filter(ImageFilter.GaussianBlur(0.7)), dtype=np.float32)
    grain = np.random.default_rng(5).normal(0, 3.0, (280, 480, 1))
    out = io.BytesIO()
    Image.fromarray(np.clip(soft + grain, 0, 255).astype(np.uint8)).save(out, "PNG")
    return out.getvalue()
