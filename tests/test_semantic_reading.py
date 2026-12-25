"""What counts as drawn, and which thread small areas get. All pictures are drawn here."""

import io
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFilter
from stitchai_engine import painted, source_audit
from stitchai_engine.interpret import InterpretConfig, interpret


def picture(ground, draw, size=(300, 240), noise=3.0, blur=0.7, seed=5):
    im = Image.new("RGB", size, ground)
    draw(ImageDraw.Draw(im))
    im = im.filter(ImageFilter.GaussianBlur(blur))
    grain = np.random.default_rng(seed).normal(0, noise, (size[1], size[0], 1))
    return Image.fromarray(np.clip(np.asarray(im) + grain, 0, 255).astype(np.uint8))


def judged(contrast, least=40):
    contrast = contrast.astype(np.float32)
    skip = np.zeros(contrast.shape, dtype=bool)
    seen = contrast > source_audit.VISIBLE
    return seen, *source_audit.foreground(contrast, seen, skip, least)


def cloth(noise, middle=8.0, size=(200, 200), seed=1):
    rng = np.random.default_rng(seed)
    return np.abs(rng.normal(middle, noise, size))


def test_specks_of_a_coarse_weave_are_texture():
    c = cloth(11.0)
    c[50:90, 50:90] = 140
    seen, drawn, facts = judged(c)
    away = np.ones(c.shape, dtype=bool)
    away[45:95, 45:95] = False
    assert (seen & away).sum() > 20
    assert not (drawn & away & (c < facts["middle"] + 7 * facts["noise"])).any()
    assert drawn[50:90, 50:90].all()
    assert facts["texture_px"] > 0


def test_a_strong_small_mark_on_a_coarse_weave_stays():
    c = cloth(9.0)
    c[100:103, 100:103] = 160
    _, drawn, _ = judged(c)
    assert drawn[100:103, 100:103].all()


def test_a_pale_area_with_an_edge_on_calm_ground_is_drawn():
    c = cloth(1.5, middle=3.0)
    c[60:120, 60:120] = 36
    seen, drawn, facts = judged(c)
    assert not seen[60:120, 60:120].any()
    assert drawn[62:118, 62:118].mean() > 0.95
    assert facts["faint_px"] >= 3000


def test_a_stain_that_fades_out_is_not_drawn():
    c = cloth(1.5, middle=3.0)
    y, x = np.mgrid[:200, :200]
    c = c + 36 * np.exp(-((x - 100) ** 2 + (y - 100) ** 2) / (2 * 40**2))
    assert not judged(c)[1].any()


def test_ground_of_the_same_unrest_as_a_pale_area_hides_it():
    c = cloth(7.0)
    c[60:120, 60:120] += 20
    assert (judged(c)[1] == judged(c)[0]).mean() > 0.99


def test_a_picture_without_bare_ground_keeps_the_fixed_limit():
    c = np.full((80, 80), 120.0)
    seen, drawn, facts = judged(c)
    assert facts is None and (seen == drawn).all()


def flower(accent=(196, 154, 58)):
    def draw(pen):
        for x in (40, 200):
            pen.ellipse([x, 60, x + 70, 130], fill=(206, 118, 138))
            pen.ellipse([x + 28, 88, x + 42, 102], fill=accent)
        pen.ellipse([90, 150, 210, 215], fill=(120, 128, 72))

    return picture((132, 110, 104), draw)


def test_the_gold_middle_of_a_flower_keeps_its_thread():
    r = painted.read(flower(), smallest_px=30, inner_px=30)
    gaps = [np.linalg.norm(np.array(p) - (196, 154, 58)) for p in r.art.palette[1:]]
    assert min(gaps) < 25
    assert len(r.art.palette) - 1 <= 5


def test_an_accent_is_reported_and_the_reading_repeats():
    a, b = (painted.read(flower(), smallest_px=30, inner_px=30) for _ in range(2))
    assert a.metrics == b.metrics
    assert a.metrics["calmness"]["noise"] < 6
    assert isinstance(a.metrics["accents"], list)


def owners(tones, fill):
    owner = np.zeros((90, 90), dtype=np.int64)
    fill(owner)
    colors = np.array(tones, dtype=np.float32)
    return owner, colors


def accents(rgb, owner, colors, least=20, most=12):
    seen = owner > 0
    skip = np.zeros(owner.shape, dtype=bool)
    centers = painted._lab(colors)
    return painted._accents(rgb, owner, centers, seen, skip, skip, least, most)


def test_an_odd_area_moves_to_a_thread_that_fits():
    def fill(owner):
        owner[10:50, 10:50] = 1
        owner[60:85, 60:85] = 2

    owner, colors = owners([(225, 215, 200), (40, 90, 50), (190, 40, 50)], fill)
    rgb = colors[owner]
    rgb[20:32, 20:32] = colors[2]
    out, centers, added = accents(rgb, owner, colors)
    assert len(centers) == 3 and not added
    assert (out[22:30, 22:30] == 2).all()
    assert (out[36:48, 36:48] == 1).all()


def test_an_odd_area_of_a_new_color_gets_its_own_thread():
    def fill(owner):
        owner[10:70, 10:70] = 1

    owner, colors = owners([(225, 215, 200), (40, 90, 50)], fill)
    rgb = colors[owner]
    rgb[30:45, 30:45] = (205, 160, 40)
    out, centers, added = accents(rgb, owner, colors)
    assert len(centers) == 3
    assert (out[32:43, 32:43] == 2).all()
    assert np.abs(np.array(added[0][0]) - (205, 160, 40)).max() <= 3


@pytest.mark.parametrize("part", [0.75, 1.2])
def test_light_and_shadow_do_not_become_a_thread(part):
    def fill(owner):
        owner[10:70, 10:70] = 1

    owner, colors = owners([(235, 230, 225), (60, 100, 150)], fill)
    rgb = colors[owner]
    rgb[25:45, 25:45] = np.clip(colors[1] * part, 0, 255)
    out, centers, added = accents(rgb, owner, colors)
    assert not added and len(centers) == 2
    assert (out == owner).all()


def test_the_blend_between_two_shapes_is_no_accent():
    def fill(owner):
        owner[10:70, 10:39] = 1
        owner[10:70, 41:70] = 2
        owner[10:70, 39:41] = 1

    owner, colors = owners([(235, 230, 225), (30, 40, 120), (220, 200, 40)], fill)
    rgb = colors[owner]
    rgb[10:70, 38:42] = (colors[1] + colors[2]) / 2
    _, centers, added = accents(rgb, owner, colors)
    assert not added and len(centers) == 3


def test_small_dots_of_a_painting_are_sewn():
    def draw(pen):
        pen.rectangle([20, 20, 150, 200], fill=(150, 120, 190))
        pen.rectangle([170, 20, 280, 200], fill=(70, 120, 80))
        for i in range(6):
            pen.ellipse([40 + 16 * i, 60, 45 + 16 * i, 65], fill=(35, 30, 32))

    f = io.BytesIO()
    picture((220, 208, 176), draw, noise=2.5, blur=0.5).save(f, "PNG")
    cfg = InterpretConfig(width_mm=30, color_reading="colors")
    graph = interpret(f.getvalue(), cfg)
    dots = [o for o in graph.objects if o.label == "small dot"]
    marks = [o for o in graph.objects if o.kind == "mark"]
    assert len(dots) >= 4
    assert all(o.intent.technique == "bean" for o in dots)
    assert len(marks) <= 2


def near(reading, tone):
    return min(np.linalg.norm(np.array(p) - tone) for p in reading.art.palette[1:])


def test_dark_paints_that_are_close_keep_their_threads():
    olive, black, maroon, red = (80, 82, 60), (56, 52, 54), (92, 50, 62), (134, 74, 72)

    def draw(pen):
        for x in range(20, 280, 65):
            pen.ellipse([x, 20, x + 50, 90], fill=olive, outline=black, width=9)
            pen.ellipse([x, 100, x + 50, 150], fill=maroon)
            pen.ellipse([x, 170, x + 50, 220], fill=red)

    r = painted.read(picture((120, 86, 48), draw, noise=2.0), smallest_px=30)
    for tone in (olive, black, maroon, red):
        assert near(r, tone) < 12, tone


def test_shades_that_pass_into_each_other_are_no_two_paints():
    ramp = np.linspace(0, 1, 5000)[:, None]
    a, b = np.array([30.0, 0, 5]), np.array([50.0, 2, 12])
    assert not painted._two_paints(a + ramp * (b - a), a, b)
    grain = np.random.default_rng(2).normal(0, 1.5, (5000, 3))
    two = np.where(ramp < 0.5, a, b) + grain
    assert painted._two_paints(two, a, b)


def test_pale_stems_beside_white_flowers_get_their_own_thread():
    mauve, gray, white = (132, 110, 104), (160, 152, 142), (230, 226, 214)

    def draw(pen):
        for y in range(20, 230, 14):
            pen.line([20, y, 280, y + 6], fill=gray, width=4)
        for x in (60, 190):
            pen.ellipse([x, 70, x + 50, 120], fill=white)

    r = painted.read(picture(mauve, draw, noise=1.5), smallest_px=12)
    assert near(r, white) < 16 and near(r, gray) < 16


def test_a_dark_line_does_not_eat_the_pale_area_beside_it():
    c = cloth(1.0, middle=4.0)
    c[40:160, 40:160] = 34
    c[40:160, 60:160:16] = c[40:160, 61:160:16] = 160
    seen, drawn, _ = judged(c)
    inside = np.zeros(c.shape, dtype=bool)
    inside[44:156, 44:156] = True
    assert drawn[inside].mean() > 0.97 and not drawn[~inside][:2000].any()


def test_a_white_petal_is_not_sewn_in_the_thread_of_its_neighbor():
    white, violet = (232, 226, 206), (150, 140, 162)

    def draw(pen):
        pen.ellipse([30, 30, 160, 200], fill=violet)
        pen.ellipse([140, 30, 280, 200], fill=white)
        for x in range(150, 275, 18):
            pen.line([x, 60, x + 8, 170], fill=(40, 40, 38), width=3)

    r = painted.read(picture((205, 213, 179), draw, noise=1.2), smallest_px=12)
    assert near(r, white) < 16 and near(r, violet) < 26


def test_a_pale_flower_does_not_change_the_tone_of_the_paper():
    paper = np.empty((270, 270, 3), np.float32)
    paper[..., :] = np.linspace(200, 214, 270, dtype=np.float32)[:, None, None]
    spoiled = paper.copy()
    spoiled[95:175, 95:175] += (22, 6, 26)
    fixed = source_audit.even_paper(spoiled)
    assert np.abs(spoiled - paper).max() > 20
    assert np.abs(fixed - paper).max() < 4


def test_light_that_changes_slowly_stays_in_the_tone_of_the_paper():
    y, x = np.mgrid[0:1:270j, 0:1:270j].astype(np.float32)
    paper = np.repeat((190 + 25 * y + 12 * x * x)[..., None], 3, axis=2)
    assert np.abs(source_audit.even_paper(paper) - paper).max() < 3


def test_a_weaker_part_behind_a_dark_line_belongs_to_the_pale_flower():
    rgb = np.full((200, 200, 3), (205, 212, 178), np.float32)
    rgb += np.random.default_rng(2).normal(0, 1.5, (200, 200, 1))
    rgb[40:160, 30:98] += (34, 8, 30)
    rgb[40:160, 102:170] += (27, 6, 23)
    rgb[40:160, 98:102] = 40
    # A shade of another color beside it is no part of the flower.
    rgb[165:195, 30:98] -= 18
    ground = np.array((205, 212, 178), np.float32)
    contrast = np.abs(rgb - ground).max(axis=2)
    seen = contrast > source_audit.VISIBLE
    skip = np.zeros(seen.shape, dtype=bool)
    drawn, _ = source_audit.foreground(contrast, seen, skip, 40, rgb)
    assert drawn[45:155, 35:95].mean() > 0.95
    assert drawn[45:155, 107:165].mean() > 0.95
    assert drawn[168:192, 35:95].mean() < 0.05
    assert drawn[:30].mean() < 0.02


def test_a_crumb_beside_the_thread_is_listed_and_one_under_it_is_not():
    ink = np.zeros((60, 60), dtype=bool)
    ink[10:13, 10:14] = ink[40:43, 40:44] = True
    thread = np.zeros_like(ink)
    thread[40:50, 30:50] = True
    v = SimpleNamespace(unit=0.1, outside=np.zeros_like(ink))
    near = np.ones_like(ink)
    found = source_audit._separate(v, ink, near, thread, np.zeros_like(ink), 0.35)
    assert [(int(y.min()), int(x.min())) for y, x in found] == [(10, 10)]


def test_a_shadow_beside_an_object_gets_no_thread_and_a_pale_bud_does():
    def draw(pen):
        pen.polygon([(40, 30), (180, 30), (180, 170), (40, 170)], fill=(190, 150, 60))
        pen.rectangle((181, 70, 188, 100), fill=(161, 164, 160))
        pen.ellipse((230, 40, 262, 72), fill=(214, 190, 219))

    im = picture((187, 191, 188), draw, noise=1.5)
    reading = painted.read(im, smallest_px=30, inner_px=20)
    assert near(reading, (161, 164, 160)) > 20
    assert near(reading, (214, 190, 219)) < 12


@pytest.mark.parametrize(
    "rgb,light",
    [((165, 165, 159), True), ((120, 122, 120), True), ((190, 160, 190), False)],
)
def test_another_light_on_the_cloth_has_no_hue_of_its_own(rgb, light):
    ground, tone = painted._lab(np.array([[(188, 193, 189), rgb]], np.float32))[0]
    assert painted._only_light(tone, ground) is light


def test_worn_cloth_is_grayer_than_the_cloth():
    colors = [(115, 81, 46), (129, 110, 85), (150, 96, 40)]
    ground, worn, gold = painted._lab(np.array([colors], np.float32))[0]
    assert painted._only_light(worn, ground)
    assert not painted._only_light(gold, ground)


def test_a_lattice_of_thin_lines_takes_the_thread_of_its_paint():
    def draw(pen):
        pen.ellipse((20, 20, 420, 220), fill=(196, 194, 186))
        for k in range(0, 420, 36):
            pen.line((20 + k, 260, 20 + k, 460), fill=(196, 194, 186), width=5)
            if k < 210:
                pen.line((20, 260 + k, 420, 260 + k), fill=(196, 194, 186), width=5)

    im = picture((131, 89, 50), draw, size=(480, 480), noise=2.0, blur=1.0)
    im = im.resize((120, 120), Image.Resampling.BOX)
    reading = painted.read(im, smallest_px=6)
    assert reading.metrics["colors"] == 1


def test_a_thin_stripe_between_two_others_keeps_its_thread():
    owner = np.zeros((60, 60), np.int64)
    owner[10:50, 10:50] = 1
    owner[10:50, 12:50:6] = owner[10:50, 13:50:6] = 2
    colors = np.array([(222, 214, 200), (141, 56, 68), (212, 160, 149)], np.float32)
    rgb = colors[owner]
    out = painted._blurred(rgb, owner, painted._lab(colors[None])[0])
    assert (out == owner).all()


@pytest.mark.parametrize(
    "other,kept",
    [((106, 82, 60), False), ((60, 90, 160), True)],
)
def test_what_a_blur_thread_leaves_over_on_the_cloth_is_no_thread(other, kept):
    cloth, paint, mix = (130, 89, 51), (193, 190, 181), (163, 142, 122)
    colors = np.array([cloth, paint, mix], np.float32)
    owner = np.zeros((200, 200), np.int64)
    owner[20:180, 20:120:12] = 1
    for side in (-1, 1):
        owner[20:180, 20 + side : 120 + side : 12] = 2
    rgb = colors[owner]
    # A piece on its own, far from the lines.
    owner[150:160, 170:180] = 2
    rgb[150:160, 170:180] = other
    out = painted._blurred(rgb, owner, painted._lab(colors[None])[0])
    assert (out[20:180, 20:120:12] == 1).all()
    assert (out == 2).any() == kept
