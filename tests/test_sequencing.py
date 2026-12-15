import copy
import itertools
import json
import math
from pathlib import Path
import sys

import pytest
from shapely.geometry import box
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from benchmark_phase8 import path, region, references
from stitchai_engine.sequencing import sequence, read_inputs, SequencingConfig
from stitchai_engine.sequencing_validation import replay
from stitchai_engine.sequence_cli import main


def test_exact_routing():
    a, _ = references()
    cfg = SequencingConfig(trim_weight=0, trim_policy="explicit-only")
    r = sequence([a], cfg, dict(paths=[["A", "B"], ["A", "C"]]))
    assert r["order"] == [("A", False), ("C", False), ("B", False)]
    assert r["baseline"]["validation"]["jump_mm"] == 48
    nodes, *_ = read_inputs([a], cfg, {})
    costs = []
    for keys in itertools.permutations(("B", "C")):
        for signs in itertools.product([False, True], repeat=3):
            points = [
                nodes[k].points[::-1] if rev else nodes[k].points
                for k, rev in zip(("A", *keys), signs)
            ]
            costs.append(
                sum(math.dist(p[-1], q[0]) for p, q in zip(points, points[1:]))
            )
    assert r["validation"]["jump_mm"] == min(costs) == 10
    assert r["validation"]["original_length_mm"] == 30


def test_color_constraints():
    _, colors = references()
    r = sequence(colors, SequencingConfig(color_weight=100))
    assert r["baseline"]["validation"]["command_counts"]["COLOR_CHANGE"] == 5
    assert r["validation"]["command_counts"]["COLOR_CHANGE"] == 1
    assert (
        sequence(colors[:3], constraints={"region_order": ["0", "1", "2"]})[
            "validation"
        ]["command_counts"]["COLOR_CHANGE"]
        == 2
    )


@pytest.mark.parametrize(
    "constraints,reason",
    [
        ({"paths": [("A", "B"), ("B", "C"), ("C", "A")]}, "dependency-cycle"),
        ({"regions": [("R", "unknown")]}, "missing region"),
        ({"paths": [("A", "unknown")]}, "missing dependency"),
        ({"groups": [["B", "B"]]}, "invalid locked group"),
        ({"typo": []}, "unknown ordering"),
    ],
)
def test_invalid_constraints(constraints, reason):
    a, _ = references()
    r = sequence([a], constraints=constraints)
    assert r["status"] == "invalid" and reason in r["errors"][0] and not r["commands"]


def test_orientations_groups_closed_entry():
    p = region(
        [
            path("A", [(5, 0), (1, 0)]),
            path("B", [(2, 0), (3, 0)]),
            path("C", [(8, 0), (9, 0)]),
        ]
    )
    r = sequence([p], constraints={"groups": [["A", "C"]]})
    ids = [k for k, r in r["order"]]
    assert ids.index("C") == ids.index("A") + 1
    a = region([path("loop", [(5, 0), (1, 0), (1, 1), (5, 0)])])
    v = sequence([a])
    assert v["order"] == [("loop", "entry:1")]
    assert v["validation"]["original_movements"] == 3
    a["layers"][0]["strategy"] = "satin"
    assert sequence([a])["order"] == [("loop", False)]


def test_hole_and_thread_exposure():
    g = box(0, 0, 10, 8).difference(box(4, 2, 6, 6))
    p = region([path("A", [(1, 4), (3, 4)]), path("B", [(7, 4), (9, 4)])], g)
    v = sequence([p], SequencingConfig(direct=True, hidden=True))["validation"]
    assert v["travel_stitches"] == 0 and v["command_counts"]["TRIM"] == 1
    v = sequence([p], SequencingConfig(trim_policy="explicit-only"))["validation"]
    assert len(v["exposed_spans"]) == 1
    p["layers"][0]["paths"][0] = path("A", [(1, 4), (7, 4)])
    assert sequence([p])["status"] == "invalid"


def test_status_and_limits():
    _, colors = references()
    colors[1]["status"] = "unsupported"
    assert sequence(colors)["status"] == "unsupported"
    partial = sequence(colors, SequencingConfig(partial=True))
    assert partial["status"] == "review" and partial["excluded"][0]["paths"] == ["1"]
    colors[1]["status"] = "review"
    assert sequence(colors, SequencingConfig(include_review=True))["status"] == "review"
    assert sequence(colors, SequencingConfig(max_paths=1))["status"] == "invalid"
    with pytest.raises(ValueError):
        SequencingConfig(threshold=float("nan"))


def test_tatami_short_connectors():
    paths = [
        path(
            str(i),
            [
                (x, 0.4 * i)
                for x in (range(0, 31, 3) if i % 2 == 0 else range(30, -1, -3))
            ],
        )
        for i in range(50)
    ]
    p = region(paths, box(0, -0.2, 30, 19.8), "tatami")
    cfg = SequencingConfig(direct=True)
    r = sequence([p], cfg)
    v = r["validation"]
    assert v["original_movements"] == 500 and v["original_length_mm"] == 1500
    assert v["travel_stitches"] == 0 and v["command_counts"]["JUMP"] == 49
    assert v["jump_mm"] == pytest.approx(19.6)
    assert sequence([p], cfg) == r


@pytest.mark.parametrize(
    "mutation",
    [
        "end",
        "movement",
        "duplicate",
        "color",
        "layer",
        "trim",
        "jump",
        "id",
        "reverse",
        "nan",
    ],
)
def test_independent_replay_mutations(mutation):
    _, plans = references()
    cfg = SequencingConfig(reinforce=True, stop=True)
    r = sequence(plans, cfg)
    nodes, edges, *_ = read_inputs(plans, cfg, {})
    cmds = copy.deepcopy(r["commands"])
    order = r["order"][:]
    i = next(i for i, c in enumerate(cmds) if c["tag"] == "original")
    if mutation == "end":
        cmds.pop()
    if mutation == "movement":
        cmds.pop(i)
    if mutation == "duplicate":
        cmds.insert(i, cmds[i].copy())
    if mutation == "color":
        cmds[i]["color"] = "other"
    if mutation == "layer":
        cmds[i]["layer"] = 9
    if mutation == "trim":
        cmds.pop(next(i for i, c in enumerate(cmds) if c["op"] == "TRIM"))
    if mutation == "jump":
        cmds[next(i for i, c in enumerate(cmds) if c["op"] == "JUMP")]["op"] = "STITCH"
    if mutation == "id":
        cmds[i]["id"] = 999
    if mutation == "reverse":
        order[0] = (order[0][0], not order[0][1])
    if mutation == "nan":
        cmds[i]["point"] = (math.nan, 1)
    assert replay(nodes, edges, cmds, order, cfg)["errors"]


def test_hidden_underlay_and_precedence():
    a, _ = references()
    l = copy.deepcopy(a["layers"][0])
    l.update(strategy="EDGE_WALK", role="UNDERLAY")
    l["paths"] = [path("U", [(0, 0), (1, 0)]), path("V", [(2, 0), (3, 0)])]
    a["layers"][0]["order"] = 1
    a["layers"].insert(0, l)
    cfg = SequencingConfig(hidden=True, reinforce=True)
    r = sequence([a], cfg)
    assert [k for k, v in r["order"]][:2] == ["U", "V"]
    assert any(c["tag"] == "hidden" for c in r["commands"])
    assert r["validation"]["reinforcement_stitches"] >= 4
    a["footprint"] = box(10, 0, 15, 1).__geo_interface__
    assert not any(c["tag"] == "hidden" for c in sequence([a], cfg)["commands"])


def test_cli_cleanup(tmp_path):
    a, _ = references()
    f = tmp_path / "source.json"
    f.write_text(json.dumps(a))
    out = tmp_path / "out"
    args = ["--input", str(f), "--output", str(out)]
    assert main(args + ["--reinforce"]) == 0
    with Image.open(out / "complete_stitch_plan.png") as img:
        assert max(img.size) >= 1200
    assert (out / "reinforcement_stitches.svg").exists()
    (out / "mine.txt").write_text("preserve")
    assert main(args) == 0
    assert (
        not (out / "reinforcement_stitches.svg").exists()
        and (out / "mine.txt").exists()
    )


def test_explicit_trim_and_reinforcement_density_fallback():
    a, _ = references()
    r = sequence(
        [a],
        SequencingConfig(
            optimized=False, trim_policy="explicit-only", trim_before=("C",)
        ),
    )
    assert r["validation"]["command_counts"]["TRIM"] == 1
    a["profile"]["density_limit"] = 1
    r = sequence([a], SequencingConfig(reinforce=True))
    assert r["status"] == "review" and r["warnings"]
    assert r["validation"]["errors"] == []


def test_transitive_overlap_order():
    _, colors = references()
    geom = box(-1, -1, 12, 1).__geo_interface__
    for p in colors[:3]:
        p["original"] = p["compensated"] = geom
    assert sequence(colors[:3])["status"] == "review"
    assert (
        sequence(colors[:3], constraints={"regions": [["0", "1"], ["1", "2"]]})[
            "status"
        ]
        == "supported"
    )


def test_scope_and_illegal_reversal():
    a, _ = references()
    a["layers"][0]["strategy"] = "satin"
    cfg = SequencingConfig()
    r = sequence([a], cfg)
    nodes, edges, *_ = read_inputs([a], cfg, {})
    order = r["order"][:]
    order[0] = (order[0][0], True)
    assert (
        "illegal reversal" in replay(nodes, edges, r["commands"], order, cfg)["errors"]
    )
    assert replay(nodes, edges, [{}], order, cfg)["errors"]
    a["layers"][0]["paths"][0]["needle_positions"][1]["x_mm"] = math.inf
    assert sequence([a])["status"] == "invalid"
