"""Areas that a person marks as artwork or as cloth. All pictures are drawn here."""

import io

import numpy as np
import pytest
from PIL import Image, ImageDraw
from stitchai_engine import picked_areas
from stitchai_engine.interpret import InterpretConfig, interpret
from stitchai_engine.object_conversion import convert, differences, undecided
from stitchai_engine.object_graph import GraphError, apply_edits

CLOTH, LEAF, PALE = (205, 198, 172), (70, 110, 70), (212, 206, 184)


def artwork():
    im = Image.new("RGB", (320, 200), CLOTH)
    pen = ImageDraw.Draw(im)
    pen.ellipse([20, 40, 120, 160], fill=LEAF)
    pen.rectangle([150, 40, 210, 160], fill=(150, 60, 70))
    # Nobody can tell this patch from the cloth by its contrast.
    pen.ellipse([240, 40, 300, 160], fill=PALE)
    grain = np.random.default_rng(4).normal(0, 2, (200, 320, 1))
    im = Image.fromarray(np.clip(np.asarray(im) + grain, 0, 255).astype(np.uint8))
    f = io.BytesIO()
    im.save(f, "PNG")
    return f.getvalue()


def box(x0, y0, x1, y1, kind):
    points = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
    return dict(kind=kind, points=points)


def oval():
    """The outline of the pale patch."""
    turn = np.linspace(0, 2 * np.pi, 40, endpoint=False)
    ring = np.stack([270.5 + 30 * np.cos(turn), 100.5 + 60 * np.sin(turn)], axis=1)
    return dict(kind="artwork", points=ring.round(2).tolist())


def spans(graph):
    """Left and right end of every filled object, in pixels of the picture."""
    scale = graph.metrics["mm_per_source_pixel"]
    middle = graph.metrics["center_source_px"][0]
    return sorted(
        tuple(round(v / scale + middle) for v in o.polygon.bounds[::2])
        for o in graph.objects
        if o.polygon is not None and o.kind != "mark"
    )


def test_pale_artwork_is_sewn_where_a_person_marked_it():
    raw = artwork()
    base = dict(width_mm=60, color_reading="colors")
    plain = interpret(raw, InterpretConfig(**base))
    assert all(b < 235 for _, b in spans(plain))
    area = oval()
    graph = interpret(raw, InterpretConfig(**base, areas=(area,)))
    assert any(abs(a - 240) < 6 and abs(b - 301) < 6 for a, b in spans(graph))
    assert graph.source["settings"]["areas"] == [area]


def test_an_area_marked_as_cloth_stays_bare():
    area = box(140, 30, 220, 170, "cloth")
    graph = interpret(artwork(), InterpretConfig(width_mm=60, areas=(area,)))
    assert len(graph.colors) == 1
    assert all(b < 130 for _, b in spans(graph))


def test_the_later_area_lies_on_top():
    out, hole = box(140, 30, 220, 170, "cloth"), box(150, 100, 211, 161, "artwork")
    art, cloth = picked_areas.masks((out, hole), (320, 200))
    assert art[130, 180] and not cloth[130, 180]
    assert cloth[60, 180] and not art[60, 180]
    assert not art[60, 60] and not cloth[60, 60]


def test_areas_follow_the_crop_and_the_reduction():
    art, _ = picked_areas.masks(
        (box(100, 100, 200, 200, "artwork"),), (100, 100), 0.5, (100, 50)
    )
    ys, xs = np.nonzero(art)
    assert (xs.min(), xs.max()) == (0, 49) or (xs.min(), xs.max()) == (0, 50)
    assert abs(ys.min() - 25) <= 1 and abs(ys.max() - 75) <= 1


def test_the_comparison_uses_the_same_areas():
    area = oval()
    done = convert(artwork(), InterpretConfig(width_mm=60, areas=(area,)))
    assert done.audit["missing_share"] < 0.02
    assert done.audit["extra_share"] < 0.02
    # The thread belongs to the picture only because a person said so.
    assert done.audit["source_ink_mm2"] > 400


def test_no_areas_leave_no_trace():
    graph = interpret(artwork(), InterpretConfig(width_mm=60, color_reading="colors"))
    assert "areas" not in graph.source["settings"]


@pytest.mark.parametrize(
    "area",
    [
        dict(kind="wall", points=[[0, 0], [1, 0], [1, 1]]),
        dict(kind="cloth", points=[[0, 0], [1, 0]]),
        dict(kind="cloth", points=[[0, 0], [1, 0], [float("nan"), 1]]),
        dict(kind="cloth", points=[[0, 0], [1, 0], [True, 1]]),
        dict(kind="cloth", points=[[0, 0]] * 401),
        dict(kind="cloth"),
    ],
)
def test_an_unclear_area_is_refused(area):
    with pytest.raises(ValueError):
        InterpretConfig(areas=(area,))


def test_too_many_areas_are_refused():
    with pytest.raises(ValueError, match="64"):
        InterpretConfig(areas=(box(0, 0, 9, 9, "cloth"),) * 65)


def failed(fixed, second, settled):
    good = dict(
        missing_share=0.0, extra_share=0.0, wrong_color_share=0.0, lost_marks=[]
    )
    good["threads"] = {}
    second = dict(good, extra_share=second, confirmed=settled)
    return dict(good, extra_share=fixed, semantic=second)


def test_both_comparisons_must_agree_or_a_person_decides():
    assert differences(failed(0.01, 0.01, False)) == []
    waiting = failed(0.09, 0.01, False)
    assert differences(waiting) and undecided(waiting)
    settled = failed(0.09, 0.01, True)
    assert differences(settled) == [] and not undecided(settled)
    # No answer of a person can wave through what both comparisons refuse.
    wrong = failed(0.09, 0.05, True)
    assert len(differences(wrong)) == 2 and not undecided(wrong)
    assert differences(failed(0.01, 0.05, True))


def test_the_answer_is_a_recorded_edit_that_changes_no_object():
    graph = interpret(artwork(), InterpretConfig(width_mm=60, color_reading="colors"))
    after = apply_edits(graph, [dict(op="confirm_ground")])
    assert after.objects == graph.objects
    assert after.edits[-1]["op"] == "confirm_ground"
    assert after.parent_sha256 == graph.sha256
    with pytest.raises(GraphError):
        apply_edits(graph, [dict(op="confirm_ground", object="x")])
