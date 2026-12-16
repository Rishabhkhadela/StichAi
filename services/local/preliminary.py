"""Deterministic review edits only. Never plans stitches or changes approval policy."""

import hashlib
import io
import json
import zipfile

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

# One documented owner-supplied historical artifact. No generic legacy ZIP fallback.
ARCHIVE = "380d0c102ef73f71e2c053e9a6ff5f206d95bf9ba713885e69dc2f0ec5c652a8"
IMAGE = "cd8369dba4d54268e9af8e5ed31f77bbe0026e640499f2b7f8408b2fcf5d54aa"


def unpack(raw):
    if len(raw) != 1118768 or hashlib.sha256(raw).hexdigest() != ARCHIVE:
        raise ValueError("Unrecognized preliminary archive")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if (
            sorted(z.namelist())
            != ["generation_report.json", "stitchai_first_sketch.png"]
            or z.testzip() is not None
        ):
            raise ValueError("Invalid preliminary files")
        report = json.loads(z.read("generation_report.json"))
        data = z.read("stitchai_first_sketch.png")
    if report["sha256"] != IMAGE or hashlib.sha256(data).hexdigest() != IMAGE:
        raise ValueError("Unexpected image")
    return data, dict(
        kind="Preliminary GPU import",
        attestation="owner supplied",
        package_sha256=ARCHIVE,
        revision=report["model_revision"],
        **report,
    )


def separate(im, colors, points, radius, minimum=0):
    """Classify pixels by nearest RGB swatch. Index 0 represents the substrate."""
    if im.width * im.height > 1024**2 or len(colors) < 2 or radius not in (0, 1, 2, 3):
        raise ValueError("Use up to one megapixel, 2-9 swatches and radius 0-3")
    rgb = np.asarray(im.convert("RGB"), dtype=np.int32)
    palette = np.asarray(colors, dtype=np.uint8)
    if len(np.unique(palette, axis=0)) != len(colors):
        raise ValueError("Use distinct swatches")
    labels = np.zeros(rgb.shape[:2], dtype=np.uint8)
    best = np.full(labels.shape, 2**30, dtype=np.int32)
    for index, color in enumerate(palette):
        distance = ((rgb - color) ** 2).sum(axis=-1, dtype=np.int32)
        select = distance < best
        labels[select] = index
        best[select] = distance[select]
    if radius:
        # ModeFilter only replaces a center when one label has sufficient support.
        labels = np.array(
            Image.fromarray(labels).filter(ImageFilter.ModeFilter(2 * radius + 1))
        )
    keep = np.asarray(im.getchannel("A")) >= 128
    if points:
        if len(points) < 3 or any(x >= im.width or y >= im.height for x, y in points):
            raise ValueError("Invalid selection")
        mask = Image.new("L", im.size)
        ImageDraw.Draw(mask).polygon([tuple(p) for p in points], fill=255)
        keep &= np.asarray(mask) > 0
    labels[~keep] = 0
    if minimum:
        if __package__:
            from .color_regions import tidy
        else:
            from color_regions import tidy
        labels = tidy(labels, minimum)
    if not labels.any():
        raise ValueError("No artwork remains")
    pixels = palette[labels]
    pixels[labels == 0] = 0
    result = Image.fromarray(pixels)
    result.putalpha(Image.fromarray((labels > 0).astype(np.uint8) * 255))
    return result.crop(result.getbbox()) if points else result
