"""Draw artwork with a known number of objects, for tests of large designs.

    stress_objects.py FOLDER 500 1000 1500 2000
    stress_objects.py FOLDER 2000 --time

Every motif holds a leaf, a petal that touches it, a flower middle inside the petal and
a stem apart from them: four objects that differ in kind, color and neighbors. Shapes,
turns and tones vary from motif to motif, and the paper has grain. The picture is drawn
here from numbers, so there are no rights to clear, and what must be found is known.
Writes one PNG for each count and a manifest with the counts. With `--time`, one picture
is also converted and measured as in complex_profile.py. That script opens only known
sets, so it cannot read a list that was made here.
"""

import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

GROUND = (222, 211, 190)
LEAF = ((72, 104, 58), (108, 130, 60), (44, 82, 78))
PETAL = ((186, 52, 62), (206, 118, 138), (96, 74, 140), (54, 98, 156))
MIDDLE = ((222, 172, 48), (250, 246, 240))
STEM = ((58, 46, 38),)
# Drawn four times larger and then reduced, as a scanner would see it.
FINE, CELL = 4, 60
# At this size leaves are satin, petals rings, stems lines and middles small marks.
MM_PER_PIXEL = 0.16


def _oval(cx, cy, a, b, turn, n=36):
    for i in range(n):
        t = 2 * math.pi * i / n
        x, y = a * math.cos(t), b * math.sin(t)
        c, s = math.cos(turn), math.sin(turn)
        yield cx + c * x - s * y, cy + s * x + c * y


def artwork(objects, seed=7, grain=3.0):
    """Returns (picture, number of objects drawn). Four objects belong to a motif."""
    motifs = math.ceil(objects / 4)
    wide = math.ceil(math.sqrt(motifs))
    high = math.ceil(motifs / wide)
    rng = np.random.default_rng(seed)
    size = wide * CELL, high * CELL
    im = Image.new("RGB", (size[0] * FINE, size[1] * FINE), GROUND)
    pen = ImageDraw.Draw(im)

    def fill(points, tone):
        pen.polygon([(x * FINE, y * FINE) for x, y in points], fill=tone)

    def one(tones):
        return tones[int(rng.integers(len(tones)))]

    for k in range(motifs):
        cx, cy = (k % wide + 0.5) * CELL, (k // wide + 0.5) * CELL
        turn = float(rng.uniform(-0.5, 0.5))
        grow = float(rng.uniform(0.9, 1.1))
        fill(_oval(cx - 12, cy - 6, 13 * grow, 6.5, turn + 0.6), one(LEAF))
        fill(_oval(cx + 6, cy - 8, 12, 11 * grow, turn), one(PETAL))
        fill(_oval(cx + 6, cy - 8, 4.5, 4.5, 0), one(MIDDLE))
        y, bend = cy + 14, float(rng.uniform(-5, 5))
        line = [
            ((cx - 20 + 4 * i) * FINE, (y + bend * math.sin(i / 3)) * FINE)
            for i in range(11)
        ]
        pen.line(line, fill=one(STEM), width=round(3.6 * FINE), joint="curve")
    im = im.resize(size, Image.Resampling.LANCZOS).filter(ImageFilter.GaussianBlur(0.5))
    a = np.asarray(im).astype(float)
    a += rng.normal(0, grain, (size[1], size[0], 1))
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)), 4 * motifs


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("folder", type=Path)
    p.add_argument("objects", type=int, nargs="+")
    p.add_argument("--time", action="store_true", help="convert the last picture")
    a = p.parse_args()
    a.folder.mkdir(parents=True, exist_ok=True)
    rows = []
    for n in a.objects:
        im, drawn = artwork(n)
        file = a.folder / f"stress-{n}.png"
        im.save(file)
        rows.append(
            dict(
                id=f"stress-{n}",
                file=str(file.resolve()),
                sha256=hashlib.sha256(file.read_bytes()).hexdigest(),
                crop=[0, 0, im.width, im.height],
                # The same size for each motif, whatever their number is.
                width_mm=round(im.width * MM_PER_PIXEL, 1),
                objects=drawn,
            )
        )
        print(rows[-1]["id"], im.size, f"{rows[-1]['width_mm']} mm", drawn, "objects")
    text = json.dumps(dict(cases=rows), indent=1)
    (a.folder / "manifest.json").write_text(text, encoding="utf-8")
    if a.time:
        from complex_profile import measure

        last = rows[-1]
        raw = Path(last["file"]).read_bytes()
        saved = a.folder / f"{last['id']}.json"
        measure(raw, last["id"], last["width_mm"], tuple(last["crop"]), saved)


if __name__ == "__main__":
    main()
