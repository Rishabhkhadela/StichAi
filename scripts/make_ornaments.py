"""Draw three original ornaments for tests, examples and test sew-outs.

python scripts/make_ornaments.py OUTPUT

Everything is generated from the shapes below. No outside artwork is used, so the
pictures may be shared with the project. They copy no reference design.
"""

import json
import math
import sys
from hashlib import sha256
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

OVER = 4
CLOTH = (244, 241, 234)
NAVY, GOLD = (28, 48, 104), (201, 164, 98)
BLACK, ROSE, TEAL = (30, 28, 30), (176, 30, 96), (20, 130, 168)
LIME, AMBER, PLUM = (132, 192, 60), (240, 128, 30), (92, 44, 128)


def curve(f, a, b, n=80):
    return [f(a + (b - a) * k / n) for k in range(n + 1)]


def spiral(cx, cy, r, turns, start, way=1, tail=0.18):
    def at(t):
        size = r * (1 - (1 - tail) * t)
        turn = start + way * turns * 2 * math.pi * t
        return cx + size * math.cos(turn), cy + size * math.sin(turn)

    return curve(at, 0, 1)


def taper(points, first, last):
    """A stroke whose width changes from one end to the other."""
    n = len(points)
    parts = []
    for k, (p, q) in enumerate(zip(points, points[1:])):
        wide = first + (last - first) * k / (n - 1)
        parts.append(LineString([p, q]).buffer(wide / 2, quad_segs=8))
    return unary_union(parts)


def leaf(x, y, length, width, turn):
    side = curve(
        lambda t: (length * t, width / 2 * math.sin(math.pi * t**0.8)), 0, 1, 24
    )
    shape = Polygon(side + [(px, -py) for px, py in reversed(side[1:-1])])
    shape = affinity.rotate(shape, turn, origin=(0, 0))
    return affinity.translate(shape, x, y)


def flower(x, y, r, petals=5):
    parts = [Point(x, y).buffer(0.45 * r)]
    for k in range(petals):
        a = 2 * math.pi * k / petals - math.pi / 2
        parts.append(
            Point(x + 0.6 * r * math.cos(a), y + 0.6 * r * math.sin(a)).buffer(0.42 * r)
        )
    return unary_union(parts)


def lattice(panel, pitch, width):
    x0, y0, x1, y1 = panel.bounds
    size = (x1 - x0) + (y1 - y0)
    bars = []
    for k in range(-int(size / pitch) - 1, int(size / pitch) + 2):
        c = k * pitch
        bars.append(LineString([(x0 + c, y0), (x0 + c + size, y0 + size)]))
        bars.append(LineString([(x0 + c, y0), (x0 + c - size, y0 + size)]))
    return unary_union([b.buffer(width / 2) for b in bars]).intersection(panel)


def monogram():
    """An H with open lattice panels, scroll ends and a gold vine on top."""
    solid, open_ = [], []
    for x in (20, 60):
        panel = box(x - 4.6, 16, x + 4.6, 84)
        solid.append(panel.buffer(4.2, join_style="mitre").difference(panel))
        open_.append(lattice(panel, 4.6, 0.7))
    bar = box(28.8, 45, 51.2, 55)
    solid.append(bar.buffer(3.6, join_style="mitre").difference(bar))
    open_.append(lattice(bar, 4.6, 0.7))
    for x, way in ((13, 1), (67, -1)):
        for y, up in ((12, 1), (88, -1)):
            start = math.pi / 2 * up
            path = spiral(x - way * 1.5, y - up * 3.6, 6.2, 1.15, start, way * up)
            solid.append(taper(path, 3.4, 1.8))
    navy = unary_union(solid + open_)
    vine = curve(
        lambda t: (12 + 56 * t, 66 - 34 * t + 7 * math.sin(2 * math.pi * t)), 0, 1
    )
    gold = [LineString(vine).buffer(0.9)]
    for k, turn in zip(range(8, 80, 12), (70, -110, 60, -120, 75, -100), strict=False):
        x, y = vine[k]
        gold.append(leaf(x, y, 12, 5.2, turn))
    gold += [flower(*vine[0], 5.2), flower(*vine[-1], 5.6)]
    gold = unary_union(gold)
    # The vine lies on top, and a narrow cloth gap sets it apart.
    navy = navy.difference(gold.buffer(0.35))
    return (80, 100), [(NAVY, navy), (GOLD, gold)]


def geometric():
    """Outlined triangles, rings around one center, a grid and a framed diamond."""
    line = 0.9
    fills, lines = [], []

    def cell(points, color):
        shape = Polygon(points)
        if color:
            fills.append((color, shape))
        lines.append(shape.exterior)

    a = [(4, 4), (22, 4), (44, 4), (4, 26), (24, 22), (44, 24), (4, 44), (20, 44)]
    a.append((44, 44))
    cell([a[0], a[1], a[4]], LIME)
    cell([a[1], a[2], a[4]], None)
    cell([a[2], a[5], a[4]], TEAL)
    cell([a[0], a[4], a[3]], ROSE)
    cell([a[3], a[4], a[7]], None)
    cell([a[3], a[7], a[6]], PLUM)
    cell([a[4], a[5], a[8]], AMBER)
    cell([a[4], a[8], a[7]], LIME)
    lines.append(box(52, 4, 92, 44).exterior)
    diamond = Polygon([(72, 8), (88, 24), (72, 40), (56, 24)])
    lines.append(diamond.exterior)
    inner = affinity.scale(diamond, 0.5, 0.5)
    fills.append((AMBER, inner))
    lines.append(inner.exterior)
    lines.append(box(4, 52, 44, 92).exterior)
    rings = [
        (ROSE, Point(24, 72).buffer(r, quad_segs=48).exterior.buffer(0.45))
        for r in (17, 14.4, 11.8)
    ]
    fills.append((TEAL, Point(24, 72).buffer(8.6, quad_segs=48)))
    lines.append(Point(24, 72).buffer(8.6, quad_segs=48).exterior)
    grid = [LineString([(56 + 4.6 * k, 56), (56 + 4.6 * k, 88)]) for k in range(8)]
    grid += [LineString([(56, 56 + 4.6 * k), (88.2, 56 + 4.6 * k)]) for k in range(8)]
    rings.append((PLUM, unary_union([g.buffer(0.4) for g in grid])))
    lines.append(box(52, 52, 92, 92).exterior)
    black = unary_union([g.buffer(line / 2, join_style="mitre") for g in lines])
    return (96, 96), [*fills, *rings, (BLACK, black)]


def linework():
    """A mirrored moth with curls, loops and toothed leaves, in one thin line."""
    half = []

    def add(points):
        half.append(LineString(points))

    # Upper and lower wing, each with two inner lines.
    for s in (1.0, 0.8, 0.6):
        add(
            curve(
                lambda t, s=s: (
                    2.5 + 38 * s * math.sin(math.pi * t) ** 0.8 * (1 - 0.25 * t),
                    34 - 26 * s * math.cos(math.pi * t) * (1 - 0.35 * t) + 2 * t,
                ),
                0.04,
                0.93,
            )
        )
    for s in (1.0, 0.72):
        add(
            curve(
                lambda t, s=s: (
                    2.5 + 27 * s * math.sin(math.pi * t),
                    46 + 34 * s * t - 7 * s * math.sin(math.pi * t),
                ),
                0.05,
                0.97,
            )
        )
    add(spiral(21, 31, 6.0, 1.6, math.pi, 1, 0.2))
    add(spiral(14, 63, 4.4, 1.4, 0, -1, 0.22))
    # A feeler that ends in a curl.
    add(curve(lambda t: (1.2 + 11 * t, 18 - 12 * t**0.7), 0, 1))
    add(spiral(12.2, 8.6, 2.6, 1.1, -math.pi / 2, 1, 0.3))
    # A twig with toothed leaves.
    add(curve(lambda t: (3 + 34 * t, 94 - 8 * math.sin(math.pi * t / 1.4)), 0, 1))
    for x, y, turn in ((12, 90.9, -62), (21, 88, -50), (30, 86.4, -38)):
        size, teeth = 9.5, 5
        edge = []
        for k in range(2 * teeth + 1):
            t = k / (2 * teeth)
            wide = 2.6 * math.sin(math.pi * min(1, 0.06 + 0.94 * t) ** 0.85)
            edge.append((size * t, wide + (0.55 if k % 2 else 0) * (t < 0.95)))
        shape = LineString(edge + [(px, -py) for px, py in reversed(edge[:-1])])
        shape = affinity.rotate(shape, turn, origin=(0, 0))
        add(affinity.translate(shape, x, y).coords)
    parts = [g.buffer(0.35) for g in half]
    parts += [affinity.scale(g, -1, 1, origin=(0, 0)) for g in parts]
    body = Polygon(curve(lambda t: (3 * math.cos(t), 42 + 24 * math.sin(t)), 0, 6.2832))
    parts.append(body.exterior.buffer(0.35))
    parts += [LineString([(-2.7, y), (2.7, y)]).buffer(0.35) for y in range(32, 60, 5)]
    shape = affinity.translate(unary_union(parts), 44, 2)
    return (88, 100), [(BLACK, shape)]


def paint(size, layers, scale, *, soft=0.0, grain=0.0):
    """Render to pixels. `soft` and `grain` imitate a photo of cloth."""
    w, h = (round(v * scale) for v in size)
    im = Image.new("RGB", (w * OVER, h * OVER), CLOTH if grain else "white")
    k = scale * OVER
    for color, shape in layers:
        mask = Image.new("L", im.size)
        pen = ImageDraw.Draw(mask)
        for part in getattr(shape, "geoms", [shape]):
            if part.geom_type != "Polygon":
                continue
            pen.polygon([(x * k, y * k) for x, y in part.exterior.coords], fill=255)
            for hole in part.interiors:
                # Draw what lies in the hole again later. Layers are drawn in order.
                pen.polygon([(x * k, y * k) for x, y in hole.coords], fill=0)
        im.paste(color, mask=mask)
    im = im.resize((w, h), Image.Resampling.BOX)
    if not grain:
        return im
    rng = np.random.default_rng(20261223)
    a = np.asarray(im, dtype=np.float32)
    wide = np.pad(a, ((2, 2), (2, 2), (0, 0)), mode="edge")
    taps = np.exp(-0.5 * (np.arange(-2, 3) / soft) ** 2)
    taps /= taps.sum()
    wide = sum(t * wide[i : i + h] for i, t in enumerate(taps))
    a = sum(t * wide[:, i : i + w] for i, t in enumerate(taps))
    yy, xx = np.mgrid[:h, :w]
    weave = np.sin(xx * 2.1) * np.sin(yy * 2.1) + rng.normal(0, 0.6, (h, w))
    return Image.fromarray(
        np.clip(a + grain * weave[..., None], 0, 255).round().astype(np.uint8)
    )


def main(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    cases = []
    for name, draw, title, look in (
        ("lattice-monogram", monogram, "Lattice monogram", dict(soft=0.7, grain=2.5)),
        (
            "geometric-sampler",
            geometric,
            "Geometric sampler",
            dict(soft=0.7, grain=2.5),
        ),
        ("mirrored-moth", linework, "Mirrored moth linework", {}),
    ):
        size, layers = draw()
        path = out / f"{name}.png"
        paint(size, layers, 6, **look).save(path, optimize=False, compress_level=9)
        cases.append(
            dict(
                id=name,
                title=title,
                file=path.as_posix(),
                sha256=sha256(path.read_bytes()).hexdigest(),
                width_mm=float(size[0] - 6),
                hoop_mm=[130, 130],
                license="Original artwork generated by scripts/make_ornaments.py",
            )
        )
    (out / "manifest.json").write_text(
        json.dumps(dict(cases=cases), indent=1) + "\n", encoding="utf-8", newline="\n"
    )


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "datasets/ornaments")
