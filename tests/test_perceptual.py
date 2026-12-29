"""The visual check: known colors, known faults, and no alarm where nothing is wrong."""

import io
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image, ImageDraw
from stitchai_engine import perceptual
from stitchai_engine.interpret import InterpretConfig, interpret
from stitchai_engine.object_conversion import convert
from stitchai_engine.object_graph import apply_edits
from stitchai_engine.source_audit import scene

RED, PINK, BLUE, PALE = (190, 40, 50), (235, 150, 150), (40, 70, 160), (222, 216, 204)


def png(im):
    out = io.BytesIO()
    im.save(out, "PNG")
    return out.getvalue()


def picture(hatched=False):
    im = Image.new("RGB", (600, 600), "white")
    d = ImageDraw.Draw(im)
    d.rectangle((100, 100, 269, 269), fill=RED)
    d.rectangle((330, 100, 499, 269), fill=BLUE)
    d.rectangle((100, 330, 269, 499), fill=PINK)
    if hatched:
        for x in range(330, 500, 24):
            d.rectangle((x, 330, x + 11, 499), fill=(30, 30, 30))
    return png(im)


CFG = InterpretConfig(width_mm=40.0)


@pytest.fixture(scope="module")
def good():
    raw = picture()
    done = convert(raw, CFG)
    return raw, done


def look(raw, graph, document):
    return perceptual.assess(scene(raw, graph, document), graph)


def kinds(result):
    return {f["kind"] for f in result["findings"] if f["major"]}


@pytest.mark.parametrize(
    "a, b, expected",
    [
        # Reference pairs of Sharma, Wu and Dalal, 2005.
        ((50, 2.6772, -79.7751), (50, 0, -82.7485), 2.0425),
        ((50, 2.5, 0), (50, 0, -2.5), 4.3065),
        ((50, 2.5, 0), (73, 25, -18), 27.1492),
        ((60.2574, -34.0099, 36.2677), (60.4626, -34.1751, 39.4387), 1.2644),
        ((22.7233, 20.0904, -46.694), (23.0331, 14.973, -42.5619), 2.0373),
        ((2.0776, 0.0795, -1.135), (0.9033, -0.0636, -0.5514), 0.9082),
        ((50, -1, 2), (50, 0, 0), 2.3669),
        ((50, 2.49, -0.001), (50, -2.49, 0.0011), 7.2195),
    ],
)
def test_the_color_difference_equals_the_published_values(a, b, expected):
    found = float(perceptual.difference(np.array(a), np.array(b)))
    assert found == pytest.approx(expected, abs=2e-3)
    assert float(perceptual.difference(np.array(b), np.array(a))) == pytest.approx(
        found, abs=1e-4
    )


def test_faithful_stitches_raise_no_alarm(good):
    raw, done = good
    found = look(raw, done.graph, done.document)
    assert found["version"] == perceptual.VERSION and found["measured"]
    assert not found["doubtful"], found["findings"]
    assert found["likeness"] > 0.9 and found["edges_kept"] > 0.95
    assert found["advice"] == []
    again = look(raw, done.graph, done.document)
    assert found == again


def test_a_wrong_thread_is_named_with_its_place(good):
    raw, done = good
    other = apply_edits(
        done.graph,
        [dict(op="set_thread", color=color_of(done.graph, BLUE), rgb=[60, 60, 60])],
    )
    found = look(raw, other, done.document)
    assert found["doubtful"] and {"color_lost", "wrong_patch"} & kinds(found)
    assert "shades" in found["advice"]
    first = next(f for f in found["findings"] if f["kind"] == "color_lost")
    x0, y0, x1, y1 = first["places"][0]["box_mm"]
    # The blue field lies at the upper right.
    assert x0 > 0 and y0 > 0 and x1 - x0 > 15 and y1 - y0 > 15


def color_of(graph, rgb):
    return min(
        graph.colors,
        key=lambda n: sum(abs(a - b) for a, b in zip(graph.colors[n], rgb)),
    )


def test_two_colors_on_one_thread_are_found():
    im = Image.new("RGB", (600, 600), "white")
    d = ImageDraw.Draw(im)
    d.rectangle((100, 100, 299, 499), fill=(120, 90, 60))
    d.rectangle((300, 100, 499, 499), fill=(90, 100, 60))
    raw = png(im)
    done = convert(raw, CFG)
    names = [color_of(done.graph, c) for c in ((120, 90, 60), (90, 100, 60))]
    assert names[0] != names[1]
    chosen = [o.id for o in done.graph.active if o.color == names[1]]
    edits = [dict(op="set_color", object=k, color=names[0]) for k in chosen]
    merged = convert(
        raw, CFG, revisions=[dict(parent_sha256=done.graph.sha256, edits=edits)]
    )
    assert "colors_merged" in kinds(look(raw, merged.graph, merged.document))


def test_a_lost_pattern_is_found_although_the_mean_color_is_right():
    raw = picture(hatched=True)
    graph = interpret(raw, CFG)
    v = scene(raw, graph, dict(commands=()))
    shown = v.rgb.copy()
    # Every other part is perfect. Only the hatching became one gray field.
    k, part = v.k, np.s_[330:500, 330:500]
    gray = shown[part].reshape(-1, 3).mean(axis=0)
    names = ["gray", *(f"tone-{n}" for n in range(3))]
    owner = np.zeros(v.owner.shape, dtype=np.uint8)
    for n, (box, _) in enumerate(
        (
            ((100, 100, 270, 270), RED),
            ((330, 100, 500, 270), BLUE),
            ((100, 330, 270, 500), PINK),
        )
    ):
        x0, y0, x1, y1 = (c * k for c in box)
        owner[y0:y1, x0:x1] = n + 2
    owner[330 * k : 500 * k, 330 * k : 500 * k] = 1
    colors = dict(
        zip(names, [gray.astype(int).tolist(), list(RED), list(BLUE), list(PINK)])
    )
    fields = dict(vars(v))
    fields.update(owner=owner, sewn=owner > 0, names=names)
    found = perceptual.assess(
        SimpleNamespace(**fields),
        SimpleNamespace(colors=colors, source=graph.source, metrics=graph.metrics),
    )
    assert {"pattern_lost", "shading_lost"} & kinds(found), found["findings"]


def test_pale_parts_without_thread_are_listed():
    im = Image.new("RGB", (600, 600), "white")
    d = ImageDraw.Draw(im)
    d.rectangle((100, 100, 269, 499), fill=RED)
    d.rectangle((330, 100, 499, 499), fill=PALE)
    raw = png(im)
    done = convert(raw, CFG)
    chosen = [o.id for o in done.graph.active if o.color != color_of(done.graph, RED)]
    # Only the red field is sewn. Nobody decided to leave the pale one out.
    done.document["commands"] = [
        c for c in done.document["commands"] if c["region"][7:] not in chosen
    ]
    found = look(raw, done.graph, done.document)
    assert "not_sewn" in kinds(found) and "places" in found["advice"]
    x0, *_ = next(f for f in found["findings"] if f["kind"] == "not_sewn")["places"][0][
        "box_mm"
    ]
    assert x0 > 0


def test_closer_shades_give_a_shaded_shape_its_threads_back():
    im = Image.new("RGB", (600, 600), (236, 230, 214))
    d = ImageDraw.Draw(im)
    for k, tone in enumerate(((52, 78, 60), (74, 100, 78), (98, 124, 98))):
        d.rectangle((60 + 160 * k, 60, 219 + 160 * k, 540), fill=tone)
    raw = png(im)
    few = interpret(raw, InterpretConfig(width_mm=52.0, color_reading="colors"))
    close = interpret(
        raw, InterpretConfig(width_mm=52.0, color_reading="colors", shades="close")
    )
    assert len(close.colors) > len(few.colors)
    assert close.source["settings"]["shades"] == "close"
    # Older files do not know this setting, and nothing about them changes.
    assert "shades" not in few.source["settings"]
    with pytest.raises(ValueError):
        InterpretConfig(shades="many")


def test_the_drawn_picture_shows_thread_and_cloth(good):
    raw, done = good
    im = perceptual.drawn(scene(raw, done.graph, done.document), done.graph)
    w, h = im.size
    assert max(im.size) <= 1400
    red = im.getpixel((round(180 / 600 * w), round(180 / 600 * h)))
    assert sum(abs(a - b) for a, b in zip(red, RED)) < 60
    assert min(im.getpixel((2, 2))) > 240


def test_the_quick_ways_decide_like_the_whole_formula():
    rng = np.random.default_rng(5)
    colors = rng.uniform((0, -90, -90), (100, 90, 90), (40_000, 3)).astype(np.float32)
    whole = perceptual._difference
    for middle in colors[:12]:
        # Many colors close to the limit, on both sides of it.
        near = middle + rng.normal(0, 6, (20_000, 3)).astype(np.float32)
        mine = np.concatenate([colors, near])
        expected = whole(mine, middle)
        assert np.array_equal(perceptual._within(mine, middle, 8), expected <= 8)
        assert np.allclose(perceptual.difference(mine, middle), expected, atol=1e-4)
    a, b = colors[:20_000], colors[20_000:]
    assert np.allclose(perceptual.difference(a, b), whole(a, b), atol=1e-4)
    mask = rng.random((100, 200)) > 0.5
    a, b = a.reshape(100, 200, 3), b.reshape(100, 200, 3)
    found = perceptual._between(a, b, mask)
    assert np.allclose(found[mask], whole(a, b)[mask], atol=1e-4)
    assert not found[~mask].any()
