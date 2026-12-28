"""Rings around one center, colored grids, lost lines and joints of one thread."""

import io
import math

import numpy as np
import pytest
from PIL import Image, ImageDraw
from shapely.geometry import LineString
from stitchai_engine import (
    grids,
    hidden_travel,
    imaging,
    interpret,
    rings,
    stroke_graph,
)
from stitchai_engine.object_digitizer import digitize
from stitchai_engine.object_graph import EmbroideryObject, Evidence, Intent, Stroke

UP = interpret.UP
CLOTH = (232, 230, 226)
BLACK, RED, YELLOW = (45, 42, 44), (176, 34, 24), (232, 176, 24)
GREEN, VIOLET, TEAL = (120, 180, 50), (92, 40, 120), (18, 120, 150)
OVER = 6


def picture(size, paint, blur=0.7):
    im = Image.new("RGB", (size[0] * OVER, size[1] * OVER), CLOTH)
    paint(ImageDraw.Draw(im), OVER)
    im = im.resize(size, Image.Resampling.BOX)
    a = np.asarray(im, dtype=np.float32)
    a = np.stack([imaging.gaussian(a[..., k], blur) for k in range(3)], axis=-1)
    grain = np.random.default_rng(7).normal(0, 1.5, a.shape)
    return Image.fromarray(np.clip(a + grain, 0, 255).astype(np.uint8))


def oval(d, k, c, rx, ry, color, width=None):
    box_ = [(c[0] - rx) * k, (c[1] - ry) * k, (c[0] + rx) * k, (c[1] + ry) * k]
    if width is None:
        d.ellipse(box_, fill=color)
    else:
        d.ellipse(box_, outline=color, width=round(width * k))


def target(d, k, c=(80, 80), squeeze=1.0, spokes=True):
    """Yellow area, two red lines and black spokes over them."""
    oval(d, k, c, 26, 26 * squeeze, YELLOW)
    oval(d, k, c, 12, 12 * squeeze, CLOTH)
    for r in (34, 42):
        oval(d, k, c, r, r * squeeze, RED, 2.4)
    if spokes:
        for angle in (20, 140, 260):
            t = math.radians(angle)
            far = c[0] + 60 * math.cos(t), c[1] + 60 * math.sin(t)
            d.line(
                [c[0] * k, c[1] * k, far[0] * k, far[1] * k],
                fill=BLACK,
                width=round(2.4 * k),
            )


def read(im):
    """Absorbance, enlarged owner map and hues, in the way interpret prepares them."""
    field = imaging.ink_field(im)
    inks = imaging.separate_inks(field, max_inks=8)
    _, _, owner, names = interpret._masks(field, inks)
    hues = {k: inks[i].hue for k, i in enumerate(names) if inks[i].hue is not None}
    black = next((k for k, i in enumerate(names) if inks[i].hue is None), -2)
    return field.absorbance, owner, black, hues, [inks[i] for i in names]


def families(im, line=2.4):
    absorbance, owner, black, hues, inks = read(im)
    small = owner[UP // 2 :: UP, UP // 2 :: UP]
    found = rings.read(absorbance, small, black, hues, 1.0, line_mm=line)
    return found, absorbance, owner, black, hues, inks


# --- rings -------------------------------------------------------------------


@pytest.mark.parametrize("squeeze", [1.0, 0.97])
def test_rings_are_complete_below_black_spokes(squeeze):
    found, *_ = families(
        picture((160, 160), lambda d, k: target(d, k, squeeze=squeeze))
    )
    assert len(found) == 1
    family = found[0]
    areas = [b for b in family.bands if not b.line]
    lines = [b for b in family.bands if b.line]
    assert len(areas) == 1 and len(lines) == 2
    assert all(b.closed for b in family.bands)
    # Every point of a ring line lies on the drawn oval.
    turn = np.arange(rings.ANGLES) * 2 * np.pi / rings.ANGLES
    for band, r in zip(lines, (32.8, 40.8)):
        far = band.radius * family.stretch
        x = family.center[0] - 79.5 + far * np.cos(turn)
        y = (family.center[1] - 79.5 + far * np.sin(turn)) / squeeze
        assert np.abs(np.hypot(x, y) - r).max() < 0.9


def test_an_interrupted_ring_stays_interrupted():
    def paint(d, k):
        target(d, k, spokes=False)
        # Bare cloth covers a quarter of the rings.
        d.rectangle([80 * k, 0, 160 * k, 80 * k], fill=CLOTH)

    found, *_ = families(picture((160, 160), paint))
    for family in found:
        for band in family.bands:
            assert not band.closed
            assert 0.68 < band.present.mean() < 0.82


def test_grids_and_parallel_curves_are_no_rings():
    def paint(d, k):
        for v in range(30, 140, 12):
            d.line([30 * k, v * k, 130 * k, v * k], fill=VIOLET, width=3 * k)
            d.line([v * k, 30 * k, v * k, 130 * k], fill=GREEN, width=3 * k)

    found, *_ = families(picture((160, 160), paint))
    assert found == []


def test_a_shape_on_a_ring_keeps_its_pixels():
    def paint(d, k):
        target(d, k, spokes=False)
        oval(d, k, (118, 80), 8, 8, GREEN)

    found, _, owner, black, hues, inks = families(picture((160, 160), paint))
    assert len(found) == 1
    left = rings.clear(owner, found, black, hues, UP, 2.4)
    green = next(k for k, i in enumerate(inks) if i.hue and 60 < i.hue < 140)
    assert (left == green).sum() > 0.9 * (owner == green).sum() > 0
    others = (left >= 0) & (left != green)
    assert others.sum() < 0.02 * (owner >= 0).sum()


def test_ring_lines_join_only_below_black():
    found, *_ = families(picture((160, 160), target))
    lines = [b for b in found[0].bands if b.line]
    angles = [
        k * 360 / rings.ANGLES
        for k in rings.spokes(found[0], lines[0].radius, lines[1].radius)
    ]
    assert len(angles) == 3
    for want in (20, 140, 260):
        assert min(abs(a - want) for a in angles) < 3
    bare, *_ = families(picture((160, 160), lambda d, k: target(d, k, spokes=False)))
    lines = [b for b in bare[0].bands if b.line]
    assert rings.spokes(bare[0], lines[0].radius, lines[1].radius) == []


def test_arcs_cover_a_ring_exactly_once():
    whole = rings.Band(0, 9, 11, True, np.ones(rings.ANGLES, dtype=bool))
    assert rings.arcs(whole) == [(0, rings.ANGLES)]
    cut = rings.arcs(whole, [100, 500])
    assert cut == [(100, 500), (500, 100 + rings.ANGLES)]
    part = np.zeros(rings.ANGLES, dtype=bool)
    part[700:] = part[:41] = True
    runs = rings.arcs(rings.Band(0, 9, 11, True, part), [10])
    assert sum(b - a for a, b in runs) == 60
    assert all(part[k % rings.ANGLES] for a, b in runs for k in range(a, b))


def test_rings_become_few_objects_with_black_on_top():
    im = picture((160, 160), target)
    raw = io.BytesIO()
    im.save(raw, "PNG")
    graph = interpret.interpret(
        raw.getvalue(), interpret.InterpretConfig(width_mm=48, detect_frames=False)
    )
    # Too wide for one satin column, so the complete ring is filled in rows.
    area = [o for o in graph.active if o.label == "ring"]
    assert [o.kind for o in area] == ["fill"]
    assert len(area[0].polygon.interiors) == 1
    byid = {o.id: o for o in graph.active}
    ring_lines = [o for o in graph.active if o.label == "ring lines"]
    assert len(ring_lines) == 1
    black = min(graph.colors, key=lambda c: sum(graph.colors[c]))
    joints = [s for s in ring_lines[0].strokes if s.widths == (0.4,) * len(s.widths)]
    assert len(joints) == 1
    cover = [
        LineString(s.points).buffer(0.5)
        for o in graph.active
        if o.color == black
        for s in o.strokes
    ]
    assert any(c.buffer(0.3).covers(LineString(joints[0].points)) for c in cover)
    above = {(r.a, r.b) for r in graph.relations if r.kind == "above"}
    for o in graph.active:
        if o.color == black:
            for name, other in byid.items():
                assert (name, o.id) not in above or other.color == black
    document, _ = digitize(graph)
    done = {p["object"]["id"]: p["status"] for p in document["plans"]}
    assert set(done.values()) == {"supported"}
    order = [c["color"] for c in document["commands"] if c["op"] == "STITCH"]
    assert order[-1] == f"color-{black}"


# --- grids -------------------------------------------------------------------


def checked(d, k, turn=0.0, diagonal=False, gap=9, count=6):
    c, s = math.cos(turn), math.sin(turn)

    def spot(x, y):
        x, y = x - 40, y - 40
        return (80 + x * c - y * s) * k, (80 + x * s + y * c) * k

    far = gap * count
    for i in range(1, count):
        for a, b in (((i * gap, 0), (i * gap, far)), ((0, i * gap), (far, i * gap))):
            d.line([*spot(*a), *spot(*b)], fill=VIOLET, width=round(2.6 * k))
    rim = [(0, 0), (far, 0), (far, far), (0, far), (0, 0)]
    for a, b in zip(rim, rim[1:]):
        d.line([*spot(*a), *spot(*b)], fill=RED, width=round(2.6 * k))
    if diagonal:
        a, b = spot(-12, -12), spot(far + 12, far + 12)
        d.line([*a, *b], fill=BLACK, width=round(2.6 * k))


@pytest.mark.parametrize("turn, diagonal", [(0, False), (0, True), (0.3, False)])
def test_a_melted_grid_gives_every_line(turn, diagonal):
    im = picture((160, 160), lambda d, k: checked(d, k, turn, diagonal))
    absorbance, owner, black, hues, _ = read(im)
    found = grids.read(absorbance, owner, black, hues, UP, 2.4)
    assert len(found) == 1
    lines = found[0].lines
    assert len(lines) == 14
    inner = {v.slot for v in lines if 0 < v.at < 4.9}
    rim = {v.slot for v in lines if v.at < 0 or v.at > 4.9}
    assert len(inner) == len(rim) == 1 and inner != rim
    for v in lines:
        assert math.dist(v.start, v.stop) == pytest.approx(54, abs=1.5)
    net = grids.strokes(found[0], inner.pop())
    # Five by five crossings, and one open end on each side of every line.
    assert len(net) == 2 * 5 * 6
    border = grids.strokes(found[0], rim.pop())
    assert len(border) == 4
    assert len({k for a, b, *_ in border for k in (a, b)}) == 4
    left = grids.clear(owner, absorbance, found, black, UP, 2.4)
    colored = (left >= 0) & (left != black)
    assert colored.sum() < 0.02 * (owner >= 0).sum()
    if diagonal:
        assert (left == black).sum() > 0.4 * 70 * 2.4 * UP**2


def test_scattered_openings_are_no_grid():
    rng = np.random.default_rng(3)
    owner = np.zeros((480, 480), dtype=int)
    for x, y in rng.uniform(30, 440, (30, 2)):
        yy, xx = np.mgrid[:480, :480]
        owner[np.hypot(xx - x, yy - y) < 11] = -1
    ink = np.full((120, 120, 3), 0.6, dtype=np.float32)
    ink[..., 1] = 0.2
    assert grids.read(ink, owner, -2, {0: 300.0}, UP, 2.4) == []


# --- lines that thinning eats --------------------------------------------------


def test_slanted_lines_keep_their_length():
    worst = 0.0
    for wide in np.arange(5, 14, 0.5):
        for shift in (0.0, 0.25, 0.5, 0.75):
            yy, xx = np.mgrid[:200, :200] + 0.5
            along = (xx + yy) / math.sqrt(2)
            away = np.abs(xx - yy + shift) / math.sqrt(2)
            mask = (away < wide / 2) & (along > 60) & (along < 220)
            graph = stroke_graph.build(mask)
            length = sum(s.length for s in graph.strokes)
            worst = max(worst, 160 - wide - length)
    assert worst < 6


def test_repair_leaves_healthy_drawings_alone():
    im = Image.new("L", (300, 200))
    d = ImageDraw.Draw(im)
    d.rectangle([20, 20, 120, 90], fill=255)
    d.ellipse([150, 20, 260, 130], fill=255)
    d.line([20, 150, 280, 170], fill=255, width=9)
    d.polygon([(30, 110), (60, 140), (140, 100)], fill=255)
    mask = np.asarray(im) > 0
    skeleton, _, _ = stroke_graph.thin(np.pad(mask, 2))
    skeleton = skeleton[2:-2, 2:-2]
    same, count = stroke_graph.restore(skeleton, mask, imaging.distance(mask))
    assert count == 0 and same is skeleton


# --- corners and joints --------------------------------------------------------


@pytest.mark.parametrize("corners", [False, True])
def test_a_hidden_corner_closes_only_when_asked(corners):
    mask = np.zeros((120, 120), dtype=bool)
    mask[20:26, 40:100] = True
    mask[40:100, 20:26] = True
    covered = mask.copy()
    covered[18:42, 18:42] = True
    graph = stroke_graph.build(mask)
    done = stroke_graph.link_ends(graph, covered, 40, corners=corners)
    assert len(done.strokes) == (1 if corners else 2)
    if corners:
        assert (
            LineString(done.strokes[0].points).distance(
                LineString([(22, 22), (24, 24)])
            )
            < 2
        )
    bare = stroke_graph.link_ends(graph, mask, 40, corners=True)
    assert len(bare.strokes) == 2


def line(name, points, color="ink-00", spread=0.0, width=0.5):
    dense = LineString(points).segmentize(0.4).coords
    return EmbroideryObject(
        name,
        name,
        "line_drawing",
        color,
        None,
        (Stroke(0, 1, tuple(map(tuple, dense)), (width,) * len(dense)),),
        Evidence(1.0),
        Intent("double_running", spread_mm=spread),
    )


def test_touching_lines_of_one_thread_become_one_drawing():
    a = line("a", [(0, 0), (10, 0)])
    b = line("b", [(5, 0.25), (5, 8)])
    done, _, report = hidden_travel.join([a, b], [])
    assert len(done) == 1 and report["touching_joined"] == 2
    ends = {n for s in done[0].strokes for n in (s.a, s.b)}
    # Four ends or crossings, and one connected drawing.
    assert len(ends) >= 4
    parent = {n: n for n in ends}

    def root(n):
        while parent[n] != n:
            n = parent[n]
        return n

    for s in done[0].strokes:
        parent[root(s.a)] = root(s.b)
    assert len({root(n) for n in ends}) == 1


@pytest.mark.parametrize(
    "b",
    [
        line("b", [(5, 0.45), (5, 8)]),
        line("b", [(5, 0.1), (5, 8)], color="ink-01"),
    ],
)
def test_a_gap_or_another_thread_is_never_joined(b):
    a = line("a", [(0, 0), (10, 0)])
    done, _, report = hidden_travel.join([a, b], [])
    assert len(done) == 2 and report["touching_joined"] == 0


@pytest.mark.parametrize("drawn", [False, True])
def test_only_a_pale_field_with_a_drawing_is_an_artwork_card(drawn):
    im = Image.new("RGB", (600, 600), "white")
    d = ImageDraw.Draw(im)
    d.rectangle((100, 100, 380, 380), fill=(235, 150, 150))
    if drawn:
        d.ellipse((200, 200, 260, 260), fill=(20, 20, 20))
    else:
        d.rectangle((420, 100, 520, 380), fill=(40, 70, 160))
    assert len(imaging.find_panels(im)) == drawn
    if not drawn:
        out = io.BytesIO()
        im.save(out, "PNG")
        graph = interpret.interpret(
            out.getvalue(), interpret.InterpretConfig(width_mm=42.0)
        )
        # The pale field belongs to the artwork, beside the blue one.
        assert len(graph.colors) == 2 and len(graph.active) == 2
