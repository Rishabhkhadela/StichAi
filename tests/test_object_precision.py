"""Folds, open grids, arcs, corners, hidden joins, close hues and fidelity."""

import hashlib
import importlib.util
import io
import json
import math
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFilter
from shapely.geometry import LineString, Point, Polygon, box
from stitchai_engine import (
    fidelity,
    folds,
    hidden_travel,
    imaging,
    interpret,
    mesh,
    object_conversion,
    ruling,
    source_audit,
    stroke_graph,
)
from stitchai_engine.object_digitizer import digitize
from stitchai_engine.object_graph import (
    EmbroideryObject,
    Evidence,
    Intent,
    ObjectGraph,
    Stroke,
    polygon_record,
)

ROOT = Path(__file__).resolve().parents[1]
UP = interpret.UP


def drawn(size, paint, over=4):
    im = Image.new("L", (size[0] * over, size[1] * over))
    paint(ImageDraw.Draw(im), over)
    return np.asarray(im.resize(size, Image.Resampling.BOX), dtype=np.float32) / 255


# --- exact helpers -----------------------------------------------------------


def slow_distance(mask):
    h, w = mask.shape
    wide = np.pad(mask, 1)
    ys, xs = np.nonzero(~wide)
    yy, xx = np.mgrid[1 : h + 1, 1 : w + 1]
    gap = (yy[..., None] - ys) ** 2 + (xx[..., None] - xs) ** 2
    return np.sqrt(gap.min(axis=2).astype(np.float32))


@pytest.mark.parametrize("seed", range(6))
def test_distance_matches_a_direct_search(seed):
    rng = np.random.default_rng(seed)
    h, w = rng.integers(3, 70, 2)
    field = imaging.gaussian(rng.random((h, w)), 1 + seed)
    mask = field > np.quantile(field, 0.1 + 0.15 * seed)
    assert np.array_equal(imaging.distance(mask), slow_distance(mask))
    near = imaging.distance(mask, limit=3)
    assert np.array_equal(near, np.minimum(slow_distance(mask), 4))


def test_blur_keeps_a_constant_and_the_total():
    flat = np.full((120, 70), 0.25, dtype=np.float32)
    assert np.allclose(imaging.gaussian(flat, 3), 0.25, atol=1e-6)
    spot = np.zeros((151, 151), dtype=np.float32)
    spot[75, 75] = 1
    out = imaging.gaussian(spot, 4)
    assert out.sum() == pytest.approx(1, abs=1e-5)
    assert np.allclose(out, out.T, atol=1e-7)


@pytest.mark.parametrize(
    "size", [(512, 512), (600, 600), (601, 600), (700, 374), (900, 880), (3000, 2990)]
)
def test_every_picture_size_fits_the_tracing_budget(size):
    im, k = interpret._reduce(Image.new("RGB", size), [])
    assert im.width * im.height * UP**2 <= imaging.MAX_PIXELS
    assert max(im.size) <= 700 and k <= 1
    # Work that fits is never reduced.
    if size in ((512, 512), (600, 600), (700, 374)):
        assert im.size == size


# --- grooves -----------------------------------------------------------------


def test_a_groove_divides_two_columns_of_one_color():
    tone = np.full((60, 90, 3), (0.9, 0.7, 0.3), dtype=np.float32)
    tone[:6] = tone[-6:] = 0
    tone[:, :6] = tone[:, -6:] = 0
    tone[6:-6, 44:46] += 0.09
    owner = np.kron(tone.max(axis=2) > 0.1, np.ones((UP, UP), dtype=int)) - 1
    found = folds.grooves(tone, owner, UP)
    assert list(found) == [0] and len(found[0]) == 1
    line = found[0][0]
    assert np.abs(line.points[:, 0] / UP - 45).max() < 1.0
    assert line.length > 40 * UP
    area = Polygon([(6 * UP, 6 * UP), (84 * UP, 6 * UP), (84 * UP, 54 * UP)])
    area = area.union(box(6 * UP, 6 * UP, 84 * UP, 54 * UP))
    parts = folds.carve(area, [line.points], 2.0)
    assert len(parts) == 2 and parts[0].area == pytest.approx(parts[1].area, rel=0.1)


def test_parts_joined_by_less_than_a_thread_are_separate():
    left, right = box(0, 0, 10, 10), box(10.4, 0, 20, 10)
    sliver, bridge = box(9, 4.9, 11, 5.1), box(9, 4, 11, 6)
    parts = folds.part(left.union(right).union(sliver), 0.2, 1.5)
    assert [round(p.area) for p in parts] == [100, 96]
    assert parts[0].intersection(parts[1]).area < 1e-9
    assert len(folds.part(left.union(right).union(bridge), 0.2, 1.5)) == 1


def test_wide_satin_needs_a_visible_fold():
    cfg = interpret.InterpretConfig()
    plain = SimpleNamespace(cfg=cfg, cuts=None)
    folded = SimpleNamespace(cfg=cfg, cuts=box(0, 0, 1, 9))
    assert interpret._Builder.satin_limit(plain) == 6.6
    assert interpret._Builder.satin_limit(folded) == 12.0


def test_satin_of_ten_millimeters_has_only_safe_stitches():
    bar = box(-20, -5, 20, 5)
    points = tuple((float(x), 0.0) for x in range(-19, 20))
    column = EmbroideryObject(
        "column-001",
        "satin shape",
        "column",
        "ink-00",
        polygon_record(bar),
        (Stroke(0, 1, points, (10.0,) * len(points)),),
        Evidence(bar.area),
        Intent("satin"),
    )
    graph = ObjectGraph("bar", 40.0, 10.0, {}, {"ink-00": [30, 40, 90]}, (column,))
    document = digitize(graph)[0]
    plan = document["plans"][0]
    assert plan["object"]["technique"] == "satin" and plan["status"] == "supported"
    seen = [c["point"] for c in document["commands"] if c["op"] == "STITCH"]
    sizes = [math.dist(a, b) for a, b in zip(seen, seen[1:])]
    assert 0.5 - 1e-9 <= min(sizes) and max(sizes) <= 7
    # Landings inside the wide throws alternate between two rows on each side.
    inside = {round(p[1], 1) for p in seen if 0.5 < abs(p[1]) < 4}
    assert sum(y > 0 for y in inside) >= 2 and sum(y < 0 for y in inside) >= 2


def test_slow_shade_is_not_a_groove():
    x = np.linspace(-1, 1, 90, dtype=np.float32)
    tone = np.repeat(np.repeat((0.6 + 0.2 * x**2)[None], 60, 0)[..., None], 3, 2)
    owner = np.zeros((60 * UP, 90 * UP), dtype=int)
    assert folds.grooves(tone, owner, UP) == {}


# --- open grids --------------------------------------------------------------


def grid_mask(cover=None):
    def paint(pen, k):
        pen.rectangle([10 * k, 10 * k, 190 * k, 150 * k], outline=255, width=8 * k)
        for c in range(-150, 330, 24):
            pen.line([(c * k, 0), ((c + 160) * k, 160 * k)], fill=255, width=4 * k)
            pen.line([(c * k, 0), ((c - 160) * k, 160 * k)], fill=255, width=4 * k)

    mask = drawn((200, 160), paint) > 0.5
    keep = np.zeros_like(mask)
    keep[10:151, 10:191] = True
    mask &= keep
    if cover:
        x0, x1 = cover
        mask[:, x0:x1] = True
    return mask


def test_grid_cells_give_every_bar():
    mask = grid_mask()
    cells = mesh.find_cells(~mask, mask, largest=900)
    grids = mesh.fit(cells)
    assert len(grids) == 1
    grid = grids[0]
    assert grid.pitch == pytest.approx(24 / math.sqrt(2), rel=0.03)
    assert grid.residual < 0.05
    room = np.zeros_like(mask)
    room[18:143, 18:183] = True
    pieces = mesh.bars(grid, room, mask, mask, hidden=10, reach=4)
    points, edges = mesh.network(grid, pieces)
    # Every bar must lie on drawn thread.
    for a, b in edges:
        way = np.linspace(points[a], points[b], 12)[1:-1]
        x, y = way[:, 0].astype(int), way[:, 1].astype(int)
        near = mesh._near(mask, x, y)
        assert near.mean() >= 0.8
    total = sum(math.dist(points[a], points[b]) for a, b in edges)
    assert total == pytest.approx(2 * 165 * 125 / grid.pitch, rel=0.15)


def test_a_grid_continues_in_step_below_a_leaf():
    mask = grid_mask(cover=(90, 112))
    grids = mesh.fit(mesh.find_cells(~mask, mask, largest=900))
    assert len(grids) == 1
    cells = np.array(list(grids[0].index.values()))
    assert np.ptp(cells.sum(axis=1)) + np.ptp(cells @ [1, -1]) > 8


def test_random_holes_are_not_a_grid():
    rng = np.random.default_rng(4)

    def paint(pen, k):
        pen.rectangle([0, 0, 220 * k, 160 * k], fill=255)
        for _ in range(26):
            x, y = rng.integers(14, 200), rng.integers(14, 145)
            r = rng.integers(4, 9)
            pen.ellipse([(x - r) * k, (y - r) * k, (x + r) * k, (y + r) * k], fill=0)

    mask = drawn((220, 160), paint) > 0.5
    cells = mesh.find_cells(~mask, mask, largest=900)
    assert cells is None or not mesh.fit(cells)


# --- lines -------------------------------------------------------------------


def crossing(gap):
    def paint(pen, k):
        pen.line([(5 * k, 40 * k), (60 * k, 40 * k)], fill=255, width=4 * k)
        pen.line([((60 + gap) * k, 40 * k), (150 * k, 40 * k)], fill=255, width=4 * k)

    return stroke_graph.build(drawn((160, 80), paint) > 0.5, minimum_pixels=6)


def test_line_ends_join_only_below_something_drawn():
    graph = crossing(20)
    assert len(graph.strokes) == 2
    bare = np.zeros((80, 160), dtype=bool)
    assert stroke_graph.link_ends(graph, bare, 30) is graph
    cover = bare.copy()
    cover[:, 52:90] = True
    joined = stroke_graph.link_ends(graph, cover, 30)
    assert len(joined.strokes) == 1 and len(joined.bridges) == 1
    assert np.abs(np.array(joined.strokes[0].points)[:, 1] - 40).max() < 1.0
    # Too far apart stays apart.
    assert stroke_graph.link_ends(graph, cover, 10) is graph


def ring(center, r, start, stop, wobble=0.0, seed=0):
    t = np.radians(np.linspace(start, stop, 60))
    off = np.random.default_rng(seed).normal(0, wobble, 60)
    off = np.convolve(np.pad(off, 4, mode="edge"), np.ones(9) / 9, mode="valid")
    p = np.array(center) + (r + off)[:, None] * np.stack([np.cos(t), np.sin(t)], 1)
    return tuple(map(tuple, p.tolist()))


def test_rings_share_one_center_and_become_true_arcs():
    strokes = [
        Stroke(
            2 * k, 2 * k + 1, ring((3 + 0.1 * k, -2), r, 10, 330, 0.12, k), (0.5,) * 60
        )
        for k, r in enumerate((8.0, 11.0, 14.0))
    ]
    out, report = ruling.straighten(strokes, 0.4, arcs=True)
    assert report["circle_strokes"] == 3
    fits = [ruling._circle(np.array(s.points)[8:-8]) for s in out]
    centers = np.array([c for c, _ in fits])
    assert np.ptp(centers, axis=0).max() < 0.02
    for s, (c, r) in zip(out, fits, strict=True):
        far = np.hypot(*(np.array(s.points)[8:-8] - c).T)
        assert np.abs(far - r).max() < 0.02
    # Without `arcs`, a curve keeps its drawn shape.
    same, _ = ruling.straighten(strokes, 0.4)
    assert [s.points for s in same] == [s.points for s in strokes]


def test_corners_return_to_a_worn_triangle():
    true = Polygon([(0, 0), (90, 0), (40, 80)])
    worn = true.buffer(-5).buffer(4)
    fixed = interpret._corners(worn)
    assert len(fixed.exterior.coords) == 4
    assert fixed.symmetric_difference(true.buffer(-1, join_style="mitre")).area < 60
    assert interpret._corners(Point(0, 0).buffer(40)) is None
    # A corner worn down to a short flat piece is still one corner.
    flat = true.difference(box(-5, -5, 7, 7))
    assert len(interpret._corners(flat).exterior.coords) == 4
    # A real short side stays.
    cut = Polygon([(0, 0), (120, 0), (120, 50), (90, 80), (0, 80)])
    assert len(interpret._corners(cut).exterior.coords) == 6


# --- thread colors -----------------------------------------------------------


def photo(colors, noise=0.0):
    """Two squares beside each other on pale cloth."""
    a = np.full((90, 170, 3), 244.0)
    a[20:70, 20:80], a[20:70, 90:150] = colors
    a += np.random.default_rng(1).normal(0, 2 + noise, a.shape)
    for axis in (0, 1):
        a = (np.roll(a, 1, axis) + 2 * a + np.roll(a, -1, axis)) / 4
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def test_two_close_hues_in_separate_places_stay_two_threads():
    field = imaging.ink_field(photo([(240, 170, 20), (236, 118, 20)]))
    reading = []
    inks = imaging.separate_inks(field, reading=reading)
    assert len(inks) == 2 and len(reading) >= 1
    one = imaging.ink_field(photo([(236, 118, 20), (228, 112, 24)]))
    assert len(imaging.separate_inks(one)) == 1


# --- hidden joins ------------------------------------------------------------


def thing(key, kind, *, area=None, lines=(), technique="satin", color="navy"):
    strokes = tuple(
        Stroke(2 * i, 2 * i + 1, tuple(p), (0.4,) * len(p)) for i, p in enumerate(lines)
    )
    return EmbroideryObject(
        id=key,
        label=key,
        kind=kind,
        color=color,
        geometry=polygon_record(area) if area is not None else None,
        strokes=strokes,
        evidence=Evidence(5.0),
        intent=Intent(technique, alternatives=()),
    )


def bars_and_border(gap=0.0, color="navy"):
    left = thing(
        "bars-1",
        "line_drawing",
        lines=[[(-8, 0), (0.0, 0)]],
        technique="double_running",
    )
    right = thing(
        "bars-2",
        "line_drawing",
        lines=[[(3.0, 1.0), (11, 1)]],
        technique="double_running",
    )
    border = thing("border", "column", area=box(-1, -6, 4 - gap, 6), color=color)
    return [left, right, border]


def test_bars_join_below_the_later_border():
    objects, relations, report = hidden_travel.join(bars_and_border(), [])
    assert report["joints"] == 1 and report["pieces_joined"] == 2
    assert [o.id for o in objects] == ["bars-1", "border"]
    whole = objects[0]
    # The joint lies below the border with its complete thread width.
    joint = LineString(whole.strokes[-1].points)
    assert box(-1, -6, 4, 6).covers(joint.buffer(0.2))
    assert whole.evidence.inferred_area_mm2 > 0
    assert [(r.kind, r.a, r.b) for r in relations] == [("above", "border", "bars-1")]
    # The joint connects all bars, so one path can sew them.
    nodes = {n for s in whole.strokes for n in (s.a, s.b)}
    assert len(nodes) == 4 and len(whole.strokes) == 3


@pytest.mark.parametrize("change", [dict(gap=1.2), dict(color="gold")])
def test_a_visible_or_foreign_joint_is_never_made(change):
    given = bars_and_border(**change)
    objects, relations, report = hidden_travel.join(given, [])
    assert objects == given and relations == [] and report["joints"] == 0


# --- complete pictures -------------------------------------------------------


def ornament(name, scale, part=1.0):
    spec = importlib.util.spec_from_file_location(
        "make_ornaments", ROOT / "scripts" / "make_ornaments.py"
    )
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    size, layers = getattr(tool, name)()
    data = io.BytesIO()
    look = {} if name == "linework" else dict(soft=0.7, grain=2.5)
    im = tool.paint(size, layers, scale, **look)
    im.crop((0, 0, im.width, round(part * im.height))).save(data, "PNG")
    return data.getvalue(), float(size[0] - 6)


def sewn(name, scale, part=1.0):
    raw, width = ornament(name, scale, part)
    graph = interpret.interpret(raw, interpret.InterpretConfig(width_mm=width))
    document, _ = digitize(graph)
    result, audit = fidelity.measure(raw, graph, document)
    return graph, document, result, audit


def test_lattice_monogram_keeps_its_openings():
    # The upper part has a panel, a crossing vine and both scrolls.
    graph, document, result, audit = sewn("monogram", 3.5, 0.5)
    kinds = [o.kind for o in graph.active]
    assert kinds.count("lattice") >= 2
    assert len(graph.colors) == 2
    found = result["openings"]
    assert found["found"] >= 50
    assert found["kept"] >= 0.93 * found["found"]
    assert result["missing_share"] < 0.02
    assert result["wrong_color_share"] < 0.05
    # Nothing is dropped without being listed.
    listed = result["objects"]
    assert listed["refused"] == 0
    assert all(o.reasons for o in graph.active if o.kind == "mark")


def test_geometric_sampler_keeps_colors_corners_and_rings():
    graph, document, result, audit = sewn("geometric", 3.5)
    assert len(graph.colors) == 6
    fills = [o for o in graph.active if o.kind == "fill"]
    assert len(fills) == 8
    # Seven areas have straight sides. Only the disc has many corners.
    assert sum(len(o.polygon.exterior.coords) <= 7 for o in fills) == 7
    assert result["centerline"]["p95_mm"] < 0.15
    assert result["wrong_color_share"] < 0.05 and result["lost_marks"] == 0
    assert document["status"] == "supported"


def test_mirrored_linework_stays_mirrored():
    graph, document, result, audit = sewn("linework", 3.5)
    lines = [o for o in graph.active if o.kind == "line_drawing"]
    points = np.array([p for o in lines for s in o.strokes for p in s.points])
    other = points * [-1, 1]
    # In parts. All pairs at once need three gigabytes.
    gap = np.concatenate(
        [
            np.hypot(*np.moveaxis(points[None] - part[:, None], 2, 0)).min(axis=1)
            for part in np.array_split(other, 40)
        ]
    )
    assert np.quantile(gap, 0.95) < 0.35
    assert result["centerline"]["within_0.2_mm"] > 0.96
    assert audit["lost_marks"] == [] and document["status"] == "supported"


def test_published_ornaments_match_their_manifest():
    folder = ROOT / "datasets" / "ornaments"
    listed = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    for case in listed["cases"]:
        data = (ROOT / case["file"]).read_bytes()
        assert hashlib.sha256(data).hexdigest() == case["sha256"]
        assert "Original artwork" in case["license"]


# --- thread color beside another thread --------------------------------------


@pytest.mark.parametrize(
    "spool, matches", [((30, 30, 34), True), ((96, 52, 30), False)]
)
def test_a_line_between_two_threads_is_judged_by_its_own_pixels(spool, matches):
    """A soft picture browns a black line on orange. The spool must not follow."""
    size, over = 90, 8
    big = Image.new("RGB", (size * over, size * over), "white")
    pen = ImageDraw.Draw(big)
    pen.rectangle([15 * over, 15 * over, 75 * over, 75 * over], fill=(230, 120, 20))
    pen.rectangle([42 * over, 15 * over, 46 * over, 75 * over], fill=(30, 30, 34))
    soft = big.filter(ImageFilter.GaussianBlur(0.8 * over))
    soft = soft.resize((size, size), Image.Resampling.BOX)
    raw = io.BytesIO()
    soft.save(raw, "PNG")
    graph = interpret.interpret(
        raw.getvalue(), interpret.InterpretConfig(width_mm=40), name="line"
    )
    dark = min(graph.colors, key=lambda n: sum(graph.colors[n]))
    graph = replace(graph, colors=dict(graph.colors, **{dark: spool}))
    seen = source_audit.audit(raw.getvalue(), graph, digitize(graph)[0])
    row = seen["threads"][dark]
    assert (row["error"] <= object_conversion.THREAD_COLOR) == matches, row
    # The unfiltered number stays in the report.
    assert row["error_with_edges"] >= 0
