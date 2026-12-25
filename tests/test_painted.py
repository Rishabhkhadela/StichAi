"""Pictures on tinted or dark ground as solid thread colors. All pictures are drawn here."""

import io

import numpy as np
import pytest
import shapely
from PIL import Image, ImageDraw, ImageFilter
from shapely import union_all
from shapely.geometry import Polygon, box, shape
from stitchai_engine import imaging, object_graph, painted
from stitchai_engine.interpret import (
    InterpretConfig,
    _lattice,
    interpret,
    prepared_picture,
)
from stitchai_engine.object_graph import GraphError, polygon_record


def painting(ground=(214, 200, 150), size=(300, 260), noise=5.0, light=0.0, seed=3):
    """Leaves with shades, an outline and paper grain, as in a scanned gouache."""
    im = Image.new("RGB", size, ground)
    pen = ImageDraw.Draw(im)
    pen.ellipse([40, 40, 150, 150], fill=(60, 110, 160), outline=(30, 30, 35), width=5)
    pen.ellipse([170, 60, 260, 200], fill=(120, 140, 50), outline=(30, 30, 35), width=5)
    pen.rectangle([60, 180, 140, 230], fill=(190, 60, 70))
    im = im.filter(ImageFilter.GaussianBlur(0.8))
    rng = np.random.default_rng(seed)
    a = np.asarray(im).astype(float) + rng.normal(0, noise, (size[1], size[0], 1))
    # Brush shades inside the areas, and light that falls off to one side.
    a *= 1 + 0.06 * np.sin(np.arange(size[0]) / 9)[None, :, None]
    a -= light * np.linspace(0, 1, size[0])[None, :, None]
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def data(im):
    f = io.BytesIO()
    im.save(f, "PNG")
    return f.getvalue()


def nearest(palette, tone):
    return min(float(np.linalg.norm(np.array(p) - tone)) for p in palette)


@pytest.mark.parametrize("ground", [(214, 200, 150), (60, 55, 58), (150, 100, 50)])
def test_painting_on_any_ground_keeps_its_colors(ground):
    im = painting(ground)
    assert imaging.flat_art(im) is None or painted.wanted(im, imaging.flat_art(im))
    r = painted.read(im)
    assert nearest(r.art.palette[:1], ground) < 14
    for tone in ((60, 110, 160), (120, 140, 50), (190, 60, 70)):
        assert nearest(r.art.palette[1:], tone) < 26
    assert len(r.art.palette) - 1 <= 5
    assert np.allclose(r.art.coverage.sum(axis=0), 1, atol=1e-4)


def test_uneven_light_does_not_become_a_color():
    r = painted.read(painting(light=26))
    corner = r.art.coverage[0]
    assert corner[:, :25].mean() > 0.97 and corner[:, -25:].mean() > 0.97
    assert r.metrics["light_drift"] > 5


def test_white_ground_keeps_the_older_readings():
    pale = painting((252, 252, 252), noise=0.0)
    assert not painted.wanted(pale, None)
    assert painted.wanted(painting(), None)
    # Exact colors on dark ground are flat artwork, not a painting.
    im = Image.new("RGB", (120, 120), (20, 20, 60))
    ImageDraw.Draw(im).rectangle([30, 30, 90, 90], fill=(230, 40, 40))
    flat = imaging.flat_art(im)
    assert flat and not painted.wanted(im, flat)


def test_specks_are_joined_and_counted():
    im = painting(noise=0.0)
    pen = ImageDraw.Draw(im)
    for x, y in ((80, 90), (100, 100), (210, 120)):
        pen.rectangle([x, y, x + 2, y + 2], fill=(214, 200, 150))
    r = painted.read(im, smallest_px=4, inner_px=30)
    inside = imaging.erode(r.art.coverage.argmax(axis=0) > 0, 6)
    assert inside[85:105, 78:104].all()
    assert r.metrics["specks_joined"] >= 3
    assert any("too small to sew" in n for n in r.notes)


def test_reading_is_deterministic_and_reported():
    raw = data(painting())
    cfg = InterpretConfig(width_mm=80)
    a, b = interpret(raw, cfg), interpret(raw, cfg)
    assert a.sha256 == b.sha256
    assert a.metrics["color_reading"] == "shades reduced to solid colors"
    assert "color_reading" not in a.source["settings"]
    assert 3 <= len(a.colors) <= 5
    view = prepared_picture(raw, cfg)
    assert view.size == (300, 260)


def test_reading_can_be_chosen():
    raw = data(painting((252, 252, 252)))
    auto = interpret(raw, InterpretConfig(width_mm=80))
    solid = interpret(raw, InterpretConfig(width_mm=80, color_reading="colors"))
    assert auto.metrics["color_reading"] != "shades reduced to solid colors"
    assert solid.metrics["color_reading"] == "shades reduced to solid colors"
    assert solid.source["settings"]["color_reading"] == "colors"
    with pytest.raises(ValueError):
        InterpretConfig(color_reading="best")


def test_a_shape_the_library_cannot_round_is_still_stored(monkeypatch):
    real = shapely.set_precision
    ring = [(0, 0), (10, 0.00004), (10, 10), (0, 10)]
    hole = [(4, 4), (6, 4), (6, 6), (4, 6)]
    wanted = shape(polygon_record(Polygon(ring, [hole])))

    def fails(g, grid, mode="valid_output"):
        if mode == "valid_output":
            raise shapely.GEOSException("TopologyException: unable to assign free hole")
        return real(g, grid, mode=mode)

    monkeypatch.setattr(shapely, "set_precision", fails)
    got = shape(polygon_record(Polygon(ring, [hole])))
    assert got.is_valid and len(got.interiors) == 1
    assert got.symmetric_difference(wanted).area < 1e-3
    with pytest.raises(GraphError):
        object_graph._rounded(Polygon([(0, 0), (1e-6, 0), (0, 1e-6)]), 4)


def flat(tones, owner):
    """Picture and colors for the rules that work on finished areas."""
    colors = np.array(tones, dtype=np.float32)
    return colors[owner], colors


def test_thin_pale_stroke_gets_the_thread_it_is_a_blend_of():
    owner = np.zeros((40, 40), dtype=np.int64)
    rgb, colors = flat([(220, 210, 190), (30, 40, 120), (190, 40, 40)], owner)
    # One pixel wide, half ink and half paper.
    rgb[20, 5:35] = 0.5 * colors[0] + 0.5 * colors[1]
    seen = painted._visible(rgb, np.zeros(owner.shape, dtype=bool))
    out = painted._faint(rgb, owner, colors, seen)
    assert (out[20, 5:35] == 1).all()
    assert out.sum() == 30


def test_blended_seam_is_no_line_of_a_third_thread():
    owner = np.zeros((40, 40), dtype=np.int64)
    owner[:, 20:] = 1
    owner[:, 19] = 2
    rgb, colors = flat([(230, 215, 120), (30, 30, 30), (130, 122, 75)], owner)
    out = painted._fringe(rgb, owner, colors)
    assert not (out == 2).any()
    # A real area of the third color stays, and so does its own edge.
    owner[5:35, 4:14] = 2
    out = painted._fringe(colors[owner], owner, colors)
    assert (out[5:35, 4:14] == 2).all()


def test_true_thin_line_keeps_its_own_color():
    owner = np.zeros((40, 40), dtype=np.int64)
    owner[:, 20:] = 1
    owner[:, 19] = 2
    rgb, colors = flat([(230, 215, 120), (30, 30, 30), (200, 20, 40)], owner)
    assert (painted._fringe(rgb, owner, colors)[:, 19] == 2).all()


def test_area_like_the_ground_is_left_out_and_listed():
    owner = np.zeros((60, 60), dtype=np.int64)
    owner[10:30, 10:30] = 1
    owner[35:55, 35:55] = 2
    rgb, colors = flat([(220, 210, 190), (200, 190, 172), (60, 90, 40)], owner)
    seen = painted._visible(rgb, np.zeros(owner.shape, dtype=bool))
    out, left = painted._too_pale(rgb, owner, seen)
    assert not (out == 1).any()
    assert (out == 2).sum() == 400
    assert [tone for tone, _ in left] == [[200, 190, 172]]


def many(columns, rows, size, step=16, grain=4.0):
    im = Image.new("RGB", (columns * step + 20, rows * step + 20), (90, 60, 45))
    pen = ImageDraw.Draw(im)
    for i in range(columns):
        for j in range(rows):
            x, y = 14 + i * step, 14 + j * step
            pen.rectangle([x, y, x + size, y + size], fill=(230, 220, 190))
    if grain:
        rng = np.random.default_rng(2)
        a = np.asarray(im) + rng.normal(0, grain, (im.height, im.width, 1))
        im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    return data(im)


def test_too_many_shapes_are_refused_at_once_with_their_number():
    with pytest.raises(ValueError, match="more than 600 objects: .* 875 separate"):
        interpret(many(35, 25, 8), InterpretConfig(width_mm=200, max_objects=600))


@pytest.mark.parametrize("grain", [0, 4.0])
def test_marks_too_small_to_sew_do_not_use_up_the_object_limit(grain):
    raw = many(12, 10, 2, grain=grain)
    graph = interpret(raw, InterpretConfig(width_mm=30, max_objects=20))
    kinds = [o.kind for o in graph.objects]
    assert kinds.count("mark") > 20
    assert len(kinds) - kinds.count("mark") <= 20


def test_thread_color_stays_near_what_the_picture_shows():
    owner = np.zeros((60, 60), dtype=np.int64)
    owner[10:50:4] = 1
    owner[11:50:4] = 1
    rgb, colors = flat([(222, 213, 203), (30, 28, 25)], owner)
    rgb[owner == 1] = (110, 104, 96)
    spools = painted._spools(rgb, owner, colors, owner == 1)
    gap = painted._lab(spools[1:]) - painted._lab(np.array([[110, 104, 96.0]]))
    assert np.linalg.norm(gap) <= 11
    assert (spools[0] == colors[0]).all()
    # A solid area keeps its own color.
    rgb[owner == 1] = colors[1]
    assert (painted._spools(rgb, owner, colors, owner == 1) == colors).all()


def pencil(fade=0.3):
    """One long pencil line that fades in its middle, on tinted paper."""
    im = Image.new("RGB", (300, 120), (227, 212, 190))
    a = np.asarray(im).astype(np.float32).copy()
    for x in range(20, 280):
        middle = abs(x - 150) < 60
        weight = fade if middle else 0.75
        for y, part in ((59, 0.4), (60, 1.0), (61, 0.4)):
            a[y, x] += weight * part * (np.array([90, 88, 85]) - a[y, x])
    return a


def test_line_that_fades_is_followed():
    rgb = pencil()
    no = np.zeros(rgb.shape[:2], dtype=bool)
    seen = painted._visible(rgb, no)
    assert not seen[60, 110:190].any()
    more = painted.continued(rgb, seen, no)
    assert more[60, 110:190].mean() > 0.95
    # The line does not get wider, and nothing appears beside it.
    assert not more[:58].any() and not more[63:].any()


def test_faint_line_without_a_visible_part_stays_out():
    rgb = pencil()
    rgb[:, :95] = rgb[:, 205:] = (227, 212, 190)
    no = np.zeros(rgb.shape[:2], dtype=bool)
    assert not painted.continued(rgb, painted._visible(rgb, no), no).any()


def test_soft_edge_between_two_colors_is_no_thread():
    owner = np.zeros((60, 60), dtype=np.int64)
    owner[10:50, 10:50] = 1
    before = owner.copy()
    before[9:11, 10:50] = 2
    owner[9, 10:20] = 2
    rgb, colors = flat([(182, 185, 182), (105, 82, 65), (144, 134, 124)], owner)
    seen = painted._visible(rgb, np.zeros(owner.shape, dtype=bool))
    out = painted._no_blends(rgb, owner, before, colors, seen)
    assert not (out == 2).any()
    # An area of the same tone is a thread of its own.
    owner[52:59, 5:55] = 2
    out = painted._no_blends(colors[owner], owner, owner, colors, seen)
    assert (out == 2).sum() > 300


def test_scrolls_that_touch_are_no_lattice():
    """In a painting only openings of one size and shape are an open grid."""
    corners = [(x, y) for x in range(6, 310, 26) for y in range(6, 310, 26)]
    plate, bare = box(0, 0, 318, 318), np.zeros((400, 400))
    even = plate.difference(union_all([box(x, y, x + 20, y + 20) for x, y in corners]))
    # Openings of very different size, as between touching leaves.
    sizes = (20, 7, 4, 13)
    odd = plate.difference(
        union_all(
            [
                box(x, y, x + sizes[n % 4], y + sizes[n % 4])
                for n, (x, y) in enumerate(corners)
            ]
        )
    )
    assert _lattice(even, 0.1, bare, True)["holes"] == len(corners)
    assert _lattice(odd, 0.1, bare, True) is None
    # The older readings keep their rule.
    assert _lattice(odd, 0.1, bare) is not None


def test_each_area_gets_the_thread_closest_to_its_own_color():
    colors = np.array([[230, 225, 200], [60, 60, 50], [130, 140, 110]], np.float32)
    owner = np.zeros((60, 90), dtype=np.int64)
    owner[5:55, 5:25], owner[5:55, 35:55] = 1, 2
    owner[20:26, 70:76] = owner[40:46, 70:76] = 2
    rgb = colors[owner]
    # One small spot was read as olive, but the picture shows it nearly black.
    rgb[20:26, 70:76] = (75, 74, 62)
    seen = owner > 0
    got = painted._matched(rgb, owner, colors, seen)
    assert (got[20:26, 70:76] == 1).all()
    left = np.ones(owner.shape, dtype=bool)
    left[20:26, 70:76] = False
    assert (got[left] == owner[left]).all()
    # A color that differs from every thread stays: it is never forced into another.
    rgb[40:46, 70:76] = (200, 40, 160)
    assert (painted._matched(rgb, owner, colors, seen)[40:46, 70:76] == 2).all()


def test_a_border_moves_to_where_the_color_changes():
    colors = np.array([(230, 215, 130), (208, 203, 173), (116, 151, 145)], np.float32)
    owner = np.zeros((120, 200), dtype=np.int64)
    owner[20:100, 20:110], owner[20:100, 110:180] = 1, 2
    rgb = colors[owner]
    # The picture fades early. The cream thread was carried 25 pixels too far.
    rgb[20:100, 85:110] = (130, 158, 146)
    got = painted._borders(rgb, owner, colors, 12)
    assert (got[25:95, 88:108] == 2).all() and (got[25:95, 25:80] == 1).all()
    assert (got[owner == 0] == 0).all()
    # A spot of the other color that touches nothing of it is a figure of its own.
    rgb = colors[owner]
    rgb[50:60, 40:50] = (116, 151, 145)
    assert (painted._borders(rgb, owner, colors, 12) == owner).all()


def soft_edge(plateau):
    """Black beside gold. Between them lies a blurred edge, or a brown stripe."""
    colors = np.array([(240, 235, 225), (215, 179, 102), (49, 48, 44), (128, 110, 70)])
    colors = colors.astype(np.float32)
    rgb = np.empty((120, 200, 3), np.float32)
    x = np.arange(200, dtype=np.float32)
    # The blurred edge is seven pixels wide. The stripe has a middle of its own.
    t = np.clip((x - 97) / 7, 0, 1)
    if plateau:
        t = np.where((x > 94) & (x < 106), 0.5, (x >= 106).astype(np.float32))
    rgb[:] = colors[1] + t[None, :, None] * (colors[2] - colors[1])
    low, high = (94, 106) if plateau else (98, 102)
    owner = np.where(x <= low, 1, np.where(x >= high, 2, 3))
    owner = np.broadcast_to(owner, (120, 200)).copy()
    seen = np.ones(owner.shape, dtype=bool)
    return painted._no_blends(rgb, owner, owner, colors, seen)


def test_a_blurred_edge_is_no_color_of_its_own():
    assert set(np.unique(soft_edge(False))) == {1, 2}
    assert set(np.unique(soft_edge(True))) == {1, 2, 3}


def test_a_slanting_hairline_stays_one_line():
    colors = np.array([(222, 212, 204), (60, 56, 52)], dtype=np.float32)
    owner = np.zeros((80, 80), dtype=np.int64)
    n = np.arange(60)
    owner[10 + n, 10 + n] = 1
    owner[5 + n // 2, 75 - n] = 1
    rgb = colors[owner]
    none = np.zeros(owner.shape, dtype=bool)
    pieces = imaging.field_polygons(painted._coverage(rgb, owner, colors, none)[1])
    assert len(pieces) > 20
    closed = painted._corners(rgb, owner, colors, none)
    pieces = imaging.field_polygons(painted._coverage(rgb, closed, colors, none)[1])
    # Two lines that cross are one shape.
    assert len(pieces) == 1
    assert (closed[owner == 1] == 1).all()
    # Two broad areas that meet at a corner do not grow.
    assert (closed == 1).sum() < 2.2 * (owner == 1).sum()


def test_olive_leaves_beside_a_gold_stem_keep_their_thread():
    im = painting(ground=(214, 205, 192), noise=3.0)
    pen = ImageDraw.Draw(im)
    pen.rectangle([20, 120, 240, 140], fill=(176, 148, 114))
    for x in range(30, 230, 24):
        pen.ellipse([x, 88, x + 12, 118], fill=(168, 158, 84))
    reading = painted.read(im, smallest_px=12)
    for tone in ((176, 148, 114), (168, 158, 84)):
        assert nearest(reading.art.palette[1:], tone) < 14


def test_light_and_shadow_of_one_thread_stay_one():
    lit, shadow = (np.array(v, dtype=float) for v in ((66, 10, 40), (57, 7, 33)))
    assert painted._one_hue(lit, shadow)
    olive, gold = (np.array(v, dtype=float) for v in ((65, -2, 34), (63, 6, 21)))
    assert not painted._one_hue(olive, gold)


def paper(*shapes, green=(205, 213, 179), size=(300, 200)):
    """Drawn ellipses on green paper with a little grain: (box, tone, blur)."""
    im = Image.new("RGB", size, green)
    for spot, tone, blur in shapes:
        layer = Image.new("L", size, 0)
        ImageDraw.Draw(layer).ellipse(spot, fill=255)
        im.paste(
            Image.new("RGB", size, tone), mask=layer.filter(ImageFilter.BoxBlur(blur))
        )
    grain = np.random.default_rng(3).normal(0, 1.2, (size[1], size[0], 1))
    return Image.fromarray(np.clip(np.asarray(im) + grain, 0, 255).astype(np.uint8))


INK, WHITE = (59, 60, 51), (230, 223, 205)


def test_a_pale_part_with_a_clear_edge_is_sewn_and_told():
    im = paper(([20, 40, 140, 160], INK, 0), ([26, 46, 134, 154], WHITE, 0))
    r = painted.read(im)
    assert nearest(r.art.palette[1:], WHITE) < 14
    assert r.metrics["pale_inside_share"] < 0.01
    assert any("pale areas" in n and "are sewn" in n for n in r.notes)


def test_a_fainter_part_between_drawn_shapes_is_named():
    part = (227, 221, 201)
    im = paper(([20, 40, 140, 160], INK, 0), ([26, 46, 134, 154], part, 0))
    r = painted.read(im)
    share = np.pi * 54**2 / (300 * 200)
    assert r.metrics["pale_inside_share"] == pytest.approx(share, rel=0.15)
    assert any("not sewn" in n and "between drawn shapes" in n for n in r.notes)
    # A shape with nothing pale in it gets no such note.
    plain = painted.read(paper(([20, 40, 140, 160], INK, 0)))
    assert not plain.metrics["pale_inside"]
    assert not any("between drawn shapes" in n for n in plain.notes)


def test_a_stain_on_bare_paper_is_not_sewn():
    drawn = ([20, 40, 140, 160], INK, 0)
    clean = painted.read(paper(drawn))
    stained = painted.read(paper(drawn, ([170, 40, 290, 160], WHITE, 24)))
    assert len(stained.art.palette) == len(clean.art.palette)
    assert stained.metrics["calmness"]["faint_px"] == 0
