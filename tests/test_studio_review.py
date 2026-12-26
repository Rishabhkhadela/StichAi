"""Review file, accepted proposals, version approval and the page helpers."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest
from stitchai_engine.object_graph import GraphError, ObjectGraph, apply_edits
from test_local123 import client, finish
from test_object_studio import drawing, submit

from services.local import studio_runtime as runtime
from services.local.standalone import Store


def test_one_proposal_becomes_one_reviewable_version(tmp_path):
    store = Store(tmp_path)
    with client(store) as c:
        job = submit(c, drawing(specks=True), width_mm=60, interpretation="objects")
        assert finish(store, job["id"])["status"] == "done"
        base = f"/api/jobs/{job['id']}/"
        record = c.get(base + "editing.json").json()
        review = c.get(base + "review.json").json()
        assert [p["key"] for p in review["proposals"]] == ["grow_marks"]
        marks = [r for r in review["limits"]["features"] if r["feature"] == "mark"]
        assert marks and marks[0]["cause"] == "thread_limit"
        assert marks[0]["minimum_design_width_mm"] > 60
        assert review["larger"]["width_mm"] >= marks[0]["minimum_design_width_mm"]
        assert review["changes"] == []
        # Every thread is listed once, and every sewn object appears in the order.
        graph = ObjectGraph.from_dict(c.get(base + "object_graph.json").json())
        assert {t["color"] for t in review["threads"]} == {
            o.color for o in graph.active
        }
        sewn = {k for s in review["order"]["steps"] for k in s["objects"]}
        assert sewn == {o.id for o in graph.active if o.kind != "mark"}
        assert all(
            r["evidence"] in ("visible", "inferred", "user")
            for r in review["order"]["rules"]
        )

        path = base + "proposals/grow_marks"
        good = dict(accepted=True, expected=record["native"])
        # Nothing happens without an explicit yes, for another version or by name.
        assert c.post(path, json=dict(good, accepted=False)).status_code == 422
        assert c.post(path, json=dict(expected=record["native"])).status_code == 422
        assert c.post(path, json=dict(good, edits=[])).status_code == 422
        assert c.post(path, json=dict(good, expected="0" * 64)).status_code == 409
        assert c.post(base + "proposals/other", json=good).status_code == 404
        assert len(c.get("/api/jobs").json()) == 1

        second = c.post(path, json=good).json()
        assert finish(store, second["id"])["status"] == "done"
        after = f"/api/jobs/{second['id']}/"
        report = c.get(after + "validation.json").json()
        assert report["quality"] == "SUPPORTED"
        changed = c.get(after + "review.json").json()
        assert [v["op"] for v in changed["changes"]] == ["grow_mark"]
        assert not [r for r in changed["limits"]["features"] if r["feature"] == "mark"]
        assert c.get(after + "editing.json").json()["parent"] == job["id"]
        # The version before it is untouched.
        assert c.get(base + "review.json").json() == review
        assert c.get(base + "editing.json").json() == record


def test_an_approval_belongs_to_exactly_one_set_of_stitches(tmp_path):
    store = Store(tmp_path)
    with client(store) as c:
        job = submit(c, drawing(), width_mm=60, interpretation="objects")
        path = f"/api/jobs/{job['id']}/approval"
        assert finish(store, job["id"])["status"] == "done"
        first = c.get(path).json()
        assert first["approved"] is False and first["time"] is None
        wrong = c.post(path, json=dict(approved=True, expected="0" * 64))
        assert wrong.status_code == 409
        assert c.get(path).json()["approved"] is False
        body = dict(approved=True, expected=first["native"])
        assert c.post(path, json=body).json()["approved"] is True
        assert c.get(path).json()["time"] > 0
        # An edited version starts without an approval.
        edit = dict(op="set_spacing", object="column-001", spacing_mm=0.5)
        record = c.get(f"/api/jobs/{job['id']}/editing.json").json()
        key = record["regions"][0]["object"]
        got = c.post(
            f"/api/jobs/{job['id']}/objects",
            json=dict(edits=[dict(edit, object=key)], expected=record["native"]),
        )
        assert got.status_code == 200
        assert finish(store, got.json()["id"])["status"] == "done"
        child = c.get(f"/api/jobs/{got.json()['id']}/approval").json()
        assert child["approved"] is False and child["native"] != first["native"]
    # The decision is stored with the project, not in the page.
    again = Store(tmp_path)
    with client(again) as c:
        assert c.get(path).json()["approved"] is True
        assert c.post(path, json=dict(body, approved=False)).json()["approved"] is False
        assert c.get(path).json()["approved"] is False


def test_row_distance_is_limited_to_the_planner_range(tmp_path):
    from shapely.geometry import box
    from test_design_modes import small_graph, thing

    graph = small_graph(
        thing("a", "fill", box(0, 0, 9, 9), technique="directional_fill")
    )
    done = apply_edits(graph, [dict(op="set_spacing", object="a", spacing_mm=0.35)])
    assert done.get("a").intent.spacing_mm == 0.35
    assert graph.get("a").intent.spacing_mm == 0.4
    for bad in (0.29, 0.81, float("nan"), "0.4", None):
        with pytest.raises(GraphError):
            apply_edits(graph, [dict(op="set_spacing", object="a", spacing_mm=bad)])


@pytest.mark.parametrize(
    "stage, cause",
    [
        ("STALE_REGION_SELECTION", "older_reading"),
        ("CHOOSE_ONE_ARTWORK", "several_artworks"),
        ("CLOTH_COLOR_NOT_FOUND", "cloth_color"),
    ],
)
def test_a_refused_reading_says_what_to_do(stage, cause):
    got = runtime.explain("failed", stage, [])
    assert got["cause"] == cause
    assert got["title"] and got["advice"] and not got["can_convert_again"]


def test_page_helpers():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node is not installed")
    source = Path("apps/local/review.js").read_text(encoding="utf8")
    script = (
        source
        + """
const field = (machine, fits, turned, field_mm) =>
  ({ machine, fits, turned_90_degrees: turned, field_mm });
const report = { quality: "SUPPORTED", machine: "EXPORTED", stitches: 12345,
  diagnostics: { trims: [] },
  interpretation: { size_mm: [96, 79.55], moves: { cuts: 13 },
    details: { counts: { thread_limit: 2, picture_limit: 3 } },
    audit: { openings: 46, openings_kept: 44, missing_share: 0.0058,
      wrong_color_share: 0, extra_share: 0.001,
      openings_in_picture: { found: 52, kept: 48 } } } };
console.log(JSON.stringify([
  hoopFor([field("A", false, false, [10, 10]), field("B", true, true, [360, 200])]),
  hoopFor([field("B", true, false, [410, 393])]),
  hoopFor([field("A", false, false, [10, 10])]),
  Object.fromEntries(facts(report)),
  facts({ quality: "SUPPORTED" }),
]));
"""
    )
    run = subprocess.run(
        [node, "--input-type=module", "-"],
        input=script,
        capture_output=True,
        text=True,
        encoding="utf8",
        check=True,
    )
    turned, straight, none, table, regions = json.loads(run.stdout)
    assert turned == [200, 360] and straight == [410, 393]
    assert none is None and regions is None
    assert table["Openings kept"] == "48 of 52"
    assert table["Details not sewn as drawn"] == 5
    assert table["Without thread"] == "0.58%"
    assert table["Cuts"] == 13


def test_studio_makes_versions_from_places_and_modes(tmp_path):
    """The same rules as the hosted service: only published facts, only new versions."""
    from test_hosted_objects import pale

    store = Store(tmp_path)
    with client(store) as c:
        job = submit(c, pale(), width_mm=60, interpretation="objects")
        assert finish(store, job["id"])["status"] == "done"
        base = f"/api/jobs/{job['id']}/"
        record = c.get(base + "editing.json").json()
        review = c.get(base + "review.json").json()
        place = max(review["places"], key=lambda p: p["area_mm2"])
        good = dict(answers={place["id"]: "cloth"}, expected=record["native"])
        path = base + "places"
        assert c.post(path, json=dict(good, answers={})).status_code == 422
        assert c.post(path, json=dict(good, answers={"no": "cloth"})).status_code == 404
        assert c.post(path, json=dict(good, expected="0" * 64)).status_code == 409
        child = c.post(path, json=good).json()
        assert finish(store, child["id"])["status"] == "done"
        after = c.get(f"/api/jobs/{child['id']}/review.json").json()
        assert [v["op"] for v in after["changes"]] == ["decide_region"]
        # The petal is left out, so nothing large is disputed any more.
        assert not [p for p in after["places"] if p["area_mm2"] > 50]

        want = dict(mode="visits", expected=record["native"])
        look = c.post(base + "candidates", json=want).json()
        assert json.loads(look["config"])["visits"] == "brother-pr1050x-j5"
        assert finish(store, look["id"])["status"] == "done"
        same = c.get(f"/api/jobs/{look['id']}/editing.json").json()
        assert same["native"] == record["native"]
        for bad in (dict(want, mode="enlarged"), dict(want, profile="melco-j4")):
            assert c.post(base + "candidates", json=bad).status_code == 422
        # A version without offered changes has no other way to be sewn.
        keys = {p["key"] for p in review["proposals"] if not p.get("separate")}
        got = c.post(base + "candidates", json=dict(want, mode="optimized"))
        assert got.status_code == (200 if keys else 404)
        assert c.get(base + "review.json").json() == review
