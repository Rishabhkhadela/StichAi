"""Original block drawings and separate licensed icons. No embroidery labels."""

import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

root = Path("datasets/phase12_3")
root.mkdir(exist_ok=False)
rows = []
ink = "#00536a"


def save(name, img, category, locked=False):
    dest = root / (name + (".jpg" if img.mode == "RGB" else ".png"))
    if not locked:
        img.save(dest, quality=40)
    rows.append(
        dict(
            id=name,
            path=dest.name,
            category=category,
            split="independent" if locked else "new_development",
            config=dict(width_mm=24 if locked else 20, size=192),
            source="lucide-react 0.577.0, " + name
            if locked
            else "StitchAI original drawn in freeze123.py",
            license="LUCIDE-LICENSE.txt"
            if locked
            else "Project-owned internal evaluation",
            reference_digitization=False,
            sha256=hashlib.sha256(dest.read_bytes()).hexdigest(),
        )
    )


glyphs = dict(
    A="0e11111f111111",
    B="1e11111e11111e",
    C="0f10101010100f",
    D="1e11111111111e",
    E="1f10101e10101f",
    H="1111111f111111",
    I="1f04040404041f",
    O="1f11111111111f",
    P="1f11111f101010",
    R="1e11111e141211",
    S="0f10100e01011e",
    T="1f040404040404",
    X="11110a040a1111",
    Y="11110a04040404",
    zero="0e11131519110e",
    eight="0e11110e11110e",
    lower_i="04000404040404",
    lower_b="1010101e11111e",
    lower_n="00001e11111111",
    lower_a="00000e011f111f",
)
for name, pattern in glyphs.items():
    im = Image.new("RGBA", (40, 56))
    d = ImageDraw.Draw(im)
    for y, row in enumerate(bytes.fromhex(pattern)):
        for x in range(5):
            if row & (16 >> x):
                d.rectangle((x * 8, y * 8, x * 8 + 7, y * 8 + 7), ink)
    save("glyph-" + name, im, "lettering")
for i, name in enumerate(
    "plus fork comb badge twin-annulus kite wave crescent tricolor stars thin-stripe gradient-stair small-cross noisy-weave shield circular-seal".split()
):
    im = Image.new("RGBA", (96, 72))
    d = ImageDraw.Draw(im)
    if i == 0:
        d.rectangle((37, 0, 58, 71), ink)
        d.rectangle((0, 25, 95, 46), ink)
    if i == 1:
        d.line([(5, 6), (48, 33), (90, 6)], ink, 12)
        d.line([(48, 33), (48, 70)], ink, 12)
    if i == 2:
        d.rectangle((0, 0, 95, 15), ink)
        for x in range(0, 92, 20):
            d.rectangle((x, 15, x + 10, 69), ink)
    if i == 3:
        d.regular_polygon((48, 36, 34), 6, fill=ink)
    if i == 4:
        for x in [0, 52]:
            d.ellipse((x, 13, x + 42, 55), outline=ink, width=9)
    if i == 5:
        d.polygon([(0, 30), (48, 1), (95, 30), (48, 71)], ink)
    if i == 6:
        d.arc((1, 10, 52, 60), 180, 360, ink, 9)
        d.arc((44, 10, 95, 60), 0, 180, ink, 9)
    if i == 7:
        d.ellipse((5, 0, 75, 70), ink)
        d.ellipse((21, 1, 83, 60), 0)
    if i == 8:
        for x, c in enumerate((ink, "orange", ink)):
            d.rectangle((32 * x, 0, 32 * x + 31, 71), c)
    if i == 9:
        for x, y in [(20, 20), (69, 41), (24, 56)]:
            d.regular_polygon((x, y, 12), 5, fill=ink)
    if i == 10:
        d.rectangle((1, 15, 94, 17), ink)
    if i == 11:
        for x in range(96):
            d.line((x, 7, x, 70), (20, x * 2, 60, 255))
    if i == 12:
        d.rectangle((12, 32, 80, 40), ink)
        d.rectangle((41, 0, 51, 71), ink)
        im = im.resize((12, 9), Image.Resampling.NEAREST)
    if i == 13:
        d.rectangle((0, 0, 95, 71), "navy")
        for y in range(0, 71, 6):
            d.line((0, y, 95, y + 4), "orange", 2)
        im = im.convert("RGB")
    if i == 14:
        d.polygon([(0, 0), (95, 0), (85, 46), (48, 71), (12, 46)], ink)
        d.rectangle((27, 14, 68, 30), 0)
    if i == 15:
        d.ellipse((10, 0, 80, 70), outline=ink, width=11)
    save(name, im, name)
icons = "Anchor Award Bell BookOpen Butterfly Cloud Crown Diamond Eye Feather Fish Flame Flower Heart Key Leaf Moon Music Rocket Scissors Snowflake Sun TreePine Umbrella".replace(
    "Butterfly", "Bird"
).split()
code = """const icons=require('lucide-react'),r=require('react'),s=require('react-dom/server');console.log(JSON.stringify(process.argv.slice(1).map(k=>s.renderToStaticMarkup(r.createElement(icons[k],{size:96,color:'#00536a',strokeWidth:2.5})))));"""
svgs = json.loads(subprocess.check_output(["node", "-e", code, *icons], cwd="apps/web"))
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.getenv("STITCHAI_CHROMIUM"))
    page = browser.new_page(viewport=dict(width=96, height=96))
    for name, svg in zip(icons, svgs, strict=True):
        page.set_content("<style>body{margin:0}</style>" + svg)
        page.screenshot(path=str(root / (name + ".png")), omit_background=True)
        save(name, Image.new("RGBA", (96, 96)), "licensed illustration", True)
    browser.close()
shutil.copy("datasets/evaluation/LUCIDE-LICENSE.txt", root)
assert len({r["sha256"] for r in rows}) == 60
for file, items in [
    ("dataset_manifest", rows),
    ("locked_evaluation_manifest", rows[-24:]),
]:
    dest = root / (file + ".json")
    dest.write_text(json.dumps(items, indent=2) + "\n")
    print(file, hashlib.sha256(dest.read_bytes()).hexdigest())
