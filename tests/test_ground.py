"""Cloth color, surroundings and colors as bright as the cloth. All pictures are drawn."""

import io
import json

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFilter
from shapely.geometry import Polygon, box
from shapely.ops import unary_union
from stitchai_engine import necks, object_graph, painted, source_audit
from stitchai_engine.interpret import InterpretConfig, interpret
from stitchai_engine.object_conversion import convert
from stitchai_engine.object_graph import GraphError, polygon_record

MAUVE, OLIVE, WHITE = (133, 111, 105), (124, 129, 72), (232, 228, 214)


def grain(im, noise=2.5, seed=5):
    im = im.filter(ImageFilter.GaussianBlur(0.7))
    rng = np.random.default_rng(seed)
    a = np.asarray(im).astype(float) + rng.normal(0, noise, (im.height, im.width, 1))
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def leaves():
    """A white and an olive leaf. The olive one is as bright as the mauve paper."""
    im = Image.new("RGB", (300, 240), MAUVE)
    pen = ImageDraw.Draw(im)
    pen.ellipse([40, 60, 130, 180], fill=WHITE)
    pen.ellipse([170, 60, 260, 180], fill=OLIVE)
    return grain(im)


def panel(strip=4):
    """Gold figures on red cloth, photographed with a thin black strip beside it."""
    im = Image.new("RGB", (320, 240), (92, 10, 28))
    pen = ImageDraw.Draw(im)
    pen.rectangle([0, 0, 319, 239], outline=(140, 116, 80), width=5)
    pen.ellipse([90, 60, 230, 180], fill=(140, 116, 80))
    pen.rectangle([0, 240 - strip, 319, 239], fill=(2, 2, 2))
    pen.rectangle([320 - strip, 0, 319, 239], fill=(2, 2, 2))
    return grain(im, 1.0)


def data(im):
    f = io.BytesIO()
    im.save(f, "PNG")
    return f.getvalue()


def pixels(im):
    return np.asarray(im).astype(np.float32)


def nearest(palette, tone):
    return min(float(np.linalg.norm(np.array(p, float) - tone)) for p in palette)


def test_leaf_as_bright_as_the_paper_is_sewn():
    im = leaves()
    rgb = pixels(im)
    contrast = np.abs(rgb - source_audit._paper(rgb)).max(axis=2)
    # The older rule alone would call the olive leaf bare paper.
    assert np.median(contrast[80:160, 190:240]) < painted.VISIBLE
    r = painted.read(im)
    assert nearest(r.art.palette[1:], OLIVE) < 15
    assert r.art.coverage[0][100:140, 200:230].max() < 0.1
    assert not r.metrics["left_as_ground"]


def test_comparison_asks_for_the_same_leaf():
    raw = data(leaves())
    result = convert(raw, InterpretConfig(width_mm=40, crop=(0, 0, 300, 240)))
    assert result.audit["method"] == "source-pixels-5"
    assert result.audit["missing_share"] < 0.02
    assert result.audit["extra_share"] < 0.02
    # Without the thread of the olive leaf, the comparison notices the loss.
    graph, doc = result.graph, result.document
    olive = min(
        graph.colors,
        key=lambda n: np.linalg.norm(np.array(graph.colors[n], float) - OLIVE),
    )
    kept = [
        c for c in doc["commands"] if c["op"] != "STITCH" or c["color"][6:] != olive
    ]
    less = source_audit.audit(raw, graph, dict(doc, commands=kept))
    assert less["missing_share"] > 0.3


def test_shadow_and_stain_are_no_color_of_their_own():
    im = Image.new("RGB", (240, 200), (200, 186, 160))
    pen = ImageDraw.Draw(im)
    pen.ellipse([30, 30, 100, 100], fill=(40, 50, 90))
    # A shadow and a brownish stain of the paper.
    pen.ellipse([130, 30, 210, 100], fill=(168, 155, 132))
    pen.ellipse([130, 120, 210, 180], fill=(186, 166, 132))
    rgb = pixels(grain(im))
    paper = source_audit._paper(rgb)
    contrast = np.abs(rgb - paper).max(axis=2)
    own = source_audit._own_hue(rgb, paper, contrast)
    assert not own[:, 120:].any()


def test_gap_between_two_shapes_stays_bare():
    """A narrow white gap between red shapes is pink all the way through."""
    im = Image.new("RGB", (200, 160), (255, 255, 255))
    pen = ImageDraw.Draw(im)
    pen.rectangle([20, 20, 97, 140], fill=(210, 30, 40))
    pen.rectangle([102, 20, 180, 140], fill=(210, 30, 40))
    rgb = pixels(im.filter(ImageFilter.GaussianBlur(1.0)))
    paper = source_audit._paper(rgb)
    contrast = np.abs(rgb - paper).max(axis=2)
    assert not source_audit._own_hue(rgb, paper, contrast).any()


def test_edge_of_a_photo_is_no_cloth():
    im = panel()
    tone, mask = source_audit.surroundings(pixels(im))
    assert max(tone) < 12
    assert mask[-2:].all() and not mask[20:200, 20:290].any()
    r = painted.read(im)
    assert np.linalg.norm(np.array(r.art.palette[0]) - (92, 10, 28)) < 15
    assert r.metrics["around_rgb"] == [round(float(v)) for v in tone]
    # Neither the strip nor the cloth gets thread.
    assert r.art.coverage[0][-2:].min() > 0.9
    assert r.art.coverage[0][30:50, 30:290].min() > 0.9
    assert any("surroundings" in n for n in r.notes)


def test_wide_border_color_stays_the_cloth():
    assert source_audit.surroundings(pixels(leaves())) is None
    assert source_audit.surroundings(pixels(panel(strip=24))) is None


@pytest.mark.parametrize("noise", [0, 3])
def test_frame_drawn_along_the_edge_is_sewn(noise):
    """A thin line all around belongs to the artwork. Losing it would be silent."""
    im = Image.new("RGB", (300, 240), (255, 255, 255))
    pen = ImageDraw.Draw(im)
    pen.rectangle([0, 0, 299, 239], outline=(30, 45, 105), width=2)
    pen.ellipse([90, 60, 210, 180], fill=(190, 25, 49))
    im = grain(im, noise) if noise else im
    assert source_audit.thin_edge(pixels(im))[1]
    assert source_audit.surroundings(pixels(im)) is None
    result = convert(data(im), InterpretConfig(width_mm=60, crop=(0, 0, 300, 240)))
    colors = result.graph.colors.values()
    assert nearest(colors, (30, 45, 105)) < 30 and nearest(colors, (190, 25, 49)) < 15
    assert nearest(colors, (255, 255, 255)) > 60
    assert result.audit["missing_share"] < 0.02
    assert any("drawn frame" in n for n in result.graph.notes)


def stencil():
    """Brown lattice with bare gray fields. Nothing in it says which one is cloth."""
    im = Image.new("RGB", (300, 220), (107, 81, 66))
    pen = ImageDraw.Draw(im)
    for x in range(12, 280, 48):
        for y in range(12, 200, 50):
            pen.rectangle([x, y, x + 34, y + 36], fill=(196, 204, 204))
    return grain(im)


def test_named_cloth_turns_the_reading_around():
    raw = data(stencil())
    size = dict(width_mm=60, crop=(0, 0, 300, 220))
    usual = interpret(raw, InterpretConfig(**size))
    named = interpret(raw, InterpretConfig(**size, ground=(190, 200, 200)))
    assert nearest(usual.colors.values(), (196, 204, 204)) < 20
    assert nearest(named.colors.values(), (107, 81, 66)) < 20
    assert nearest(named.colors.values(), (196, 204, 204)) > 60
    assert named.source["settings"]["ground"] == [190, 200, 200]
    assert not {"ground", "around"} & set(usual.source["settings"])
    json.dumps(named.to_dict())


def test_named_cloth_counts_in_the_comparison():
    raw = data(stencil())
    cfg = InterpretConfig(width_mm=60, crop=(0, 0, 300, 220), ground=(190, 200, 200))
    audit = convert(raw, cfg).audit
    assert audit["missing_share"] < 0.02 and audit["extra_share"] < 0.02
    # The share of drawn area is that of the lattice, not that of the fields.
    fields = 6 * 4 * 35 * 37 / (300 * 220)
    assert abs(audit["source_ink_mm2"] / (60 * 44) - (1 - fields)) < 0.05


def test_uncertain_cloth_is_named_as_a_question():
    im = Image.new("RGB", (300, 200), (60, 90, 60))
    ImageDraw.Draw(im).rectangle([0, 0, 120, 199], fill=(150, 60, 60))
    ImageDraw.Draw(im).rectangle([100, 50, 220, 150], fill=(230, 220, 90))
    r = painted.read(grain(im))
    assert r.metrics["ground_could_be"]
    assert any("cloth color is uncertain" in n for n in r.notes)
    assert "ground_could_be" not in painted.read(leaves()).metrics
    sure = painted.read(grain(im), ground=(60, 90, 60))
    assert "ground_could_be" not in sure.metrics


def test_wall_beside_the_cloth_can_be_named():
    im = Image.new("RGB", (320, 240), (188, 192, 188))
    pen = ImageDraw.Draw(im)
    pen.rectangle([0, 40, 250, 239], fill=(170, 138, 70))
    pen.ellipse([60, 90, 180, 200], fill=(110, 30, 40))
    r = painted.read(grain(im), ground=(170, 138, 70), around=(188, 192, 188))
    assert r.art.coverage[0][5:30].min() > 0.9
    assert nearest(r.art.palette[1:], (110, 30, 40)) < 20
    assert nearest(r.art.palette[1:], (188, 192, 188)) > 60


@pytest.mark.parametrize("bad", [(1, 2), (0, 0, 256), (0.5, 1, 2)])
def test_invalid_ground_is_refused(bad):
    with pytest.raises(ValueError, match="invalid ground"):
        InterpretConfig(ground=bad)


def test_ground_that_the_picture_does_not_have_is_refused():
    with pytest.raises(ValueError, match="no area near the color"):
        interpret(data(leaves()), InterpretConfig(width_mm=40, ground=(0, 0, 255)))
    with pytest.raises(ValueError, match="solid colors"):
        cfg = InterpretConfig(width_mm=40, ground=MAUVE, color_reading="hue")
        interpret(data(leaves()), cfg)


def test_cut_that_the_overlap_heals_is_no_division():
    line = box(0, 0, 10, 0.3)
    parts = necks._parts(line, [box(9.8, -1, 9.81, 1)], 0.0)
    assert len(parts) == 2
    cut = (0.3, np.array([9.805, 0.15]), np.array([1.0, 0.0]))
    # One part would be the whole line again. Dividing it once more never ends.
    assert necks._lapped(line, parts, [cut]) == [line]
    middle = necks._parts(line, [box(5, -1, 5.01, 1)], 0.0)
    cut = (0.3, np.array([5.005, 0.15]), np.array([1.0, 0.0]))
    assert len(necks._lapped(line, middle, [cut])) == 2


def joined(size):
    """A large square and a small one, joined by a bridge thinner than the grid."""
    bridge = box(9.9, 5, 10.6, 5.00004)
    return unary_union([box(0, 0, 10, 10), bridge, box(10.5, 4.9, 10.5 + size, 5.1)])


def test_crumb_behind_a_hair_may_go_at_storage_precision():
    shape = joined(0.1)
    assert isinstance(shape, Polygon) and shape.is_valid
    kept = Polygon(polygon_record(shape)["coordinates"][0])
    assert kept.is_valid and abs(kept.area - 100) < object_graph.CRUMB


def test_real_part_behind_a_hair_is_never_dropped():
    with pytest.raises(GraphError, match="storage precision"):
        polygon_record(joined(2.0))


def test_service_reads_the_named_cloth(monkeypatch):
    """The API passes the color on, also when the reading is chosen automatically."""
    from stitchai_api import objects, pipeline
    from stitchai_api.config import Design, Problem, Settings
    from stitchai_api.editing import same_reading

    plain = Design(width_mm=60, interpretation="auto")
    named = Design(width_mm=60, interpretation="auto", cloth_rgb=(190, 200, 200))
    # A version saved before the setting existed keeps its exact hash.
    assert not {"cloth_rgb", "surroundings_rgb"} & set(plain.model_dump())
    assert named.model_dump(mode="json")["cloth_rgb"] == [190, 200, 200]
    assert Design(**named.model_dump()) == named
    assert not same_reading(plain, named)
    with pytest.raises(ValueError):
        Design(cloth_rgb=(0, 0, 256))
    limits = Settings(_env_file=None)
    seen = []

    def stop(data, cfg, **more):
        seen.append(cfg)
        raise ValueError("the picture has no area near the color [190, 200, 200]")

    monkeypatch.setattr(objects, "convert", stop)
    with pytest.raises(Problem, match="CLOTH_COLOR_NOT_FOUND"):
        pipeline.process(data(stencil()), named, limits)
    assert seen[0].ground == (190, 200, 200) and seen[0].around is None
